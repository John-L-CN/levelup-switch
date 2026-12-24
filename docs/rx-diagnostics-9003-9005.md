# LevelUp-NX 1080P 卡顿排查工作记录（9003–9005）

记录日期：2026-12-24
工作区：`E:\AICode\lianzidashi\levelup\Switch`（主 checkout 为 detached `2623505`，保留用户未提交改动；本次工作全部在独立 worktree 完成）
基线：main 起点 `df7e5f8`（v0.4.9002 同源树），当前 main `e9f6315`（PR #26）
适用范围：Nintendo Switch 1（Horizon OS / Atmosphère + libnx），默认 CPU 1020 MHz、GPU 307 MHz、EMC 1331 MHz，掌机 1920×1080 目标 60 FPS / 约 30 Mbps，不自动超频、不降画质、不靠增加帧积压或关闭重传达标。

---

## 1. 结论摘要

1. **1020 MHz 下初始瓶颈是单线程 libjuice 收包循环里逐包 `recvfrom` 的墙钟耗时（BSD 服务 IPC + 线程被抢占）**，而不是 SRTP、`m_rtpMu` 锁竞争或 RTP 排序：
   - 9003 真机日志首丢包前，1000 包公平批次 `roundBusy` 达 368–400 ms；而同一批次 `agent_conn_recv` p95 仅 32–64 µs、`m_rtpMu` 等锁最大 1–6 µs、SRTP p99 上界 32 µs。
   - 9004 日志中 `recvUs` 平均值 361–514 µs/包（p95 1024 µs），即使 `recvmmsg` 每次返回 8 个包也没有下降。
2. **首次丢包发生在启动码率爬升阶段**：9003 在首帧后约 16 秒、窗口 RTC 仅 3.3 Mbps 时首次丢包；9004 更早（首帧后约 1.4 秒）。不是 30 Mbps 稳态带宽不足。
3. **NACK 是放大器而非初始原因**：9003 A 段 `lost` 8207、NACK 48405（重复 38897）；9004 退化后 A 段 `lost` 130821、NACK 219904（重复 150979），`reorderPeak` 长期贴上限 256，且 NACK/RR 在收包线程同步发送，单次墙钟耗时达毫秒级。
4. **9004 的 `recvmmsg` 批收是明确回归**：libnx `recvmmsg` 每次调用都做页对齐堆分配（8×4096 约 34 KB）+ `memset` + 序列化/反序列化，实测每包仍约 360 µs，且反馈发送/堆锁与低优先级叠加，导致 1.9 fps、RTT 最高 5.4 s、菜单呼不出。已完整回滚。
5. **9005 当前实验**：回滚 `recvmmsg`，恢复 9003 的 `recvfrom` 循环，并把 libjuice poll 线程从默认优先级 **59** 提升到 **0x26（38）**、绑定到 input 核（core 1）。设计上低于 UI（0x20）、HID 输入（0x1F）、NVDEC 解码（0x24），高于音频/编排/库默认线程（59），避免抢占关键线程。**9005 已编译，等待真机日志验证。**
6. 最终目标（1020 MHz 稳定 1080P/60/30 Mbps、无持续队列饱和、无反复等 IDR、音频/输入不回退）**尚未宣称达成**。

---

## 2. 任务书约束与工作方式

- 任务书：`dist/rx-test/handoff/LevelUp-NX-9003.md`（已复制到持久目录 `E:\AICode\lianzidashi\levelup\handoff-9003\` 后清理工作区 `dist`）。
- 约束：
  - 保留现有画质、音频、手柄、睡眠恢复与低延迟体验；不自动超频、不降码率、不靠积压更多帧或关掉重传达标。
  - 从 main 稳定实现出发，不整包合并 `refactor/rtcp-rtt-nack` 重构分支。
  - 任何代码改动走分支 → commit → push → PR → 自审 → squash 合并；禁止直推 main。
  - 独立 worktree 与独立依赖源码/前缀，不覆盖共享 `Switch/build/deps` 或 `Switch-rx-main` 的 junction。
  - 本地测试 tag `v0.4.900X`，不发布 OTA、不清理正式 Release；日志/崩溃包不上传第三方。
  - 诊断代码禁止未验证的原生 TLS（`TPIDR_EL0`）；保留每包对应 ELF，崩溃时按模块 ID 匹配后 `addr2line`。

---

## 3. 版本、分支与 PR 记录

| 包 | 本地 tag | 构建提交 | main 合并提交 | PR | 说明 |
|---|---|---|---|---|---|
| v0.4.9003 | `v0.4.9003` | `49b2e64` | `6572846` | [#24](https://github.com/John-L-CN/levelup-switch/pull/24) | P0 分段诊断包（[RX2]/[RX3]/[RX-PRE] + 日志报告工具） |
| v0.4.9004 | `v0.4.9004` | `88d9867` | `e5d5bcc` | [#25](https://github.com/John-L-CN/levelup-switch/pull/25) | `recvmmsg` 批收实验（真机回归，已由 9005 回滚） |
| v0.4.9005 | `v0.4.9005` | `3dc829d` | `e9f6315` | [#26](https://github.com/John-L-CN/levelup-switch/pull/26) | 回滚 `recvmmsg` + poll 线程调度修复（待真机验证） |

- 功能分支 `fix/rx-throughput-9003`、`perf/rx-batch-9004`、`fix/rx-thread-scheduling-9005` 均已 squash 合并并删除；对应 worktree 已移除；main worktree（`.agents/worktrees/dsh-e58e5bbc-2bc8`）已同步到 `e9f6315`。
- 9005 包含两个提交：`eabb2e7 revert(streaming): drop recvmmsg batching after 9004 regression`、`3dc829d fix(streaming): give the Switch libjuice poll thread a higher pinned lane`。
- 三个本地测试 tag 仅存在本地（未推送）；9001/9002 为交接前既有 tag。当前 `v0.4.9003/9004/9005` 的树分别与对应 main 合并提交一致（`git diff --stat <tag> <merge>` 为空）。

---

## 4. 9003：P0 分段诊断包

### 4.1 改动内容（commit `49b2e64` / PR #24）

1. **libjuice 收包循环探针**（`scripts/switch1/patch_webrtc_deps.py` 的 `patch_libjuice_rx_probe`，弱符号 `switch_rx_probe`，仅在 `LEVELUP_RX_PROFILE` 下由应用定义）：
   - 事件 1 `POLL_BEGIN`：poll 等待开始、超时、agent 数；
   - 事件 2 `POLL_END`：poll 返回、等待时长；
   - 事件 3 `BATCH_BEGIN`：media UDP fd、batch 开始；
   - 事件 4 `PACKET`：单包 `recvfrom` 耗时、`agent_conn_recv` 耗时、结果字节数；
   - 事件 5 `BATCH_END`：batch 包数、是否达 1000 包公平上限、最后返回值。
   - 热路径不格式化、不写 SD、不抓取媒体内容。
2. **应用侧分段探针**（`app/src/levelup/rx_profile.*`、`video_pipeline.cpp`、`rtc_session.cpp`）：
   - 保留 9002 的 `[RX]` 行字段顺序与语义，便于同口径比较；
   - 新增 `[RX2]`：media 包数/字节、EAGAIN、batches、capHits、pollRounds、pollTimeouts、FIONREAD 样本数、NACK calls/seqs、RR/REMB 数、收包线程 `tid/prio/core/mask`；
   - 新增 `[RX3]`：`pollWaitUs`、`roundBusyUs`、`pktsPerBatch`、`pktsPerRound`、`pktGapUs`、`agentRecvUs`、`trackCbUs`、`lockWaitUs`、`depackUs`、`nackSendUs`、`rrSendUs` 的 `n/p95/p99`（上界）以及 `maxUs[lock/agent/track/poll/rb]`；
   - 新增 `[RX-PRE]`：第一次 NACK/缺口证据出现时，由 watchdog 线程（非收包线程）打印此前至多 8 秒的每秒快照（`[RX-PRE] ago=... pkts=... bytes=... eag=... batches=... cap=... poll=... maxUs[...] pktsMax[...] nack=.../... fion=...`）；
   - `trackCb` 包住视频 track 回调入口→`pushRtp` 返回；`lockWait` 量 `m_rtpMu` 获取等待；`videoCb` 仍只包持锁后的 `m_reorder.push` 及同步回调；`depack` 量 `H264Depacketizer::push`（含 `onDepacked`）；`nackSend`/`rrSend` 量反馈发送同步路径。
   - 每秒一次 `ioctl(FIONREAD)` 采样，按原始值记录，未据此推断队列深度。
3. **离线日志报告工具**（`tools/rx_report.py`、`tools/test_rx_report.py`）：
   - 去 ANSI、按 `[BOOT] 1. main start` 分会话、解析 `[RX]/[RTC] alive/[Perf]`，生成 9002 同列 CSV（追加 `session,dur_ms,notes`），识别计数回退、频率切换与缺失 RTC 样本，输出 phase 汇总；
   - 默认 warmup 判定：首 RX + 30 s（与 9002 交接表的 6 个 warmup 窗一致）。
4. **主机测试**：`tests/test_rx_profile.cpp` 增补 `LossRing` 旋转/首丢失快照/重置断言。

### 4.2 验证结果

- 主机：
  - `test_rx_profile: ALL PASSED`
  - `test_m3_video_rtp: ALL PASSED`
  - `python -m unittest tools.test_rx_report -v`：2 tests OK
- 9002 参考日志回归（`C:\Users\Administrator\AppData\Local\Temp\levelup (5).log`）：
  - 生成 CSV 与交接 `9002-windows.csv` 比较：**38/38 行，0 个字段差异**；
  - phase 汇总与交接表一致：A 17 窗/85.8 s/25.54 Mbps/RTT 20–344 ms/lost 4527/NACK 34253/重复 28110/peak 256/empty 1370/decode 4071/47.5 fps；B 27.63 Mbps/60.1 fps/0 lost/0 NACK；C 23.71 Mbps/4.6 fps/lost 16115/NACK 75630/重复 59570/163 decoded。
- 构建（tag `v0.4.9003`，`LEVELUP_RX_PROFILE=ON`，独立依赖前缀 `Switch-9003-deps/switch`）：
  - `LevelUp-NX-v0.4.9003.nro`：21,516,169 字节，SHA-256 `953734777232F4D6D4EC926B36F314F142B1BA87DDAD9E715C1505A24559A403`
  - ELF：SHA-256 `3B00D29217A9F5F05F3EDC5009D18357358246C31E794BBAA114364384353D6D`
  - NRO build_id `7edb74a483939a05334ffc4825b186f4d0243fd1000000000000000000000000`；ELF GNU build-id `83939a05334ffc4825b186f4d0243fd100000000`
  - `NRO0` magic、ASET、NACP/APP_VERSION `0.4.9003` 校验通过；
  - `nm` 见 `__wrap_recvfrom`、`__wrap_setsockopt`、`__wrap_srtp_unprotect`、`switch_rx_probe`；`objdump` 见 `conn_poll_process_udp` 调用 `switch_rx_probe`；`__wrap_recvfrom` 与 `VideoPipeline::pushRtp` 无 `tpidr_el0` 访问。
  - OFF 构建：无 `--wrap` 链接参数、无 wrapper/probe 符号、NRO 无 `[RX2]/[RX3]/[RX-PRE]` 字符串。

### 4.3 9003 真机日志结论

日志：`handoff-9003/9003-run1.log`；CSV：`handoff-9003/9003-run1-rx.csv`（2026-12-24 22:05:05–22:06:36，一次启动约 80 秒，默认 1020 MHz，无切频）。

- phase 汇总（`rx_report.py`）：
  - warmup 6 窗 / 25.3 s / 均值 2.63 Mbps / RTT 19–93 ms / lost 387 / NACK 910 / 重复 758 / decode 1429 帧（56.6 fps）
  - A 11 窗 / 55.6 s / 均值 24.15 Mbps / RTT 20–338 ms / lost 8207 / NACK 48405 / 重复 38897 / peak 253 / empty 823 / decode 2102 帧（37.8 fps）
- 首丢包：watchdog 在 22:05:32.043 打印 `[RX-PRE] firstLoss buckets=8`，随后 22:05:32.078 报 `reference broken (RTP seq gap (1 pkts))`；对应窗口 i=3（22:05:25.266–30.300）RTC 仅 3314 kbps，i=4（30.300–35.399）`lost_delta=387`。
- 首丢包前 8 秒快照关键桶：
  - `ago=2491ms pkts=1833 bytes=2064237 eag=46 batches=47 cap=1 poll=48 pto=0 maxUs[recv/agent/cb/lock/track/poll/rb]=26118/2197/312/0/313/11510/368665 pktsMax[batch/round]=1000/1000 nack=0/0`
  - `ago=1491ms pkts=1273 bytes=1304164 eag=109 batches=110 cap=1 poll=109 maxUs=6183/108/483/1/484/11009/400560 pktsMax=1000/1000`
  - 之前低码率秒桶仅约 175 包、roundBusy 毫秒级。
- 未丢包但已高码率窗口 22:05:45（i=6，22.4 Mbps）：
  - `[RX2] mediaPkts=12773 mediaBytes=14338508 batches=184 capHits=9 pollRounds=185`
  - `[RX3] pollWaitUs=185/16384/16384 roundBusyUs=184/262144/524288 pktsPerBatch=184/512/1024 pktsPerRound=184/512/1024 agentRecvUs=12773/32/64 trackCbUs=11954/64/512 lockWaitUs=11954/1/1 depackUs=11954/64/256 maxUs[lock/agent/track/poll/rb]=1/830/531/16823/335109`
  - `[RX] udp=15069/1024/8192`、`srtp=14860/32/32`、`decode=303/16384/16384`
- 22:05:35（i=4）已丢包窗口：`lost=387`、`NACK=910`、`repeatedNack=758`、`reorderPeak=256`、`decode_n=256`（约 50 fps）；`nackSendUs=48/4096/8192`、`rrSendUs=151/8192/8192`，`[RX] udp=5617/1024/4096`。
- 22:06:00（i=8）后：`empty=0`、decode 归零或极低、NACK 持续上万；22:06:20 后仍周期性恢复但很快再丢。最后 22:06:30/36 窗口 `nack=0`、decode 305/299，但 RTT 仍 162–177 ms，说明丢包后状态未稳定恢复。
- 判断依据：
  - 同一 1000 包批次 `agent_conn_recv` p95 32–64 µs、SRTP p99 32 µs、`m_rtpMu` lockWait 最大 1–6 µs，说明包处理逻辑本身不是初始瓶颈；
  - `roundBusy` 335–400 ms 与 `[RX] udp` wall time（p95 1 ms、p99 2–8 ms）表明时间大量耗在 `recvfrom` syscall/调度；
  - `[RX2] rxThread=tid=... prio=59 core=-1 mask=0xf` 显示 poll 线程为默认最低档 pthread 优先级，未绑核，与 UI（0x20）/输入（0x1F）/解码（0x24）存在明显抢占关系。

---

## 5. 9004：recvmmsg 批收实验（回归）

### 5.1 改动（commit `88d9867` / PR #25）

- 在 Switch（HOS ≥ 7.0.0，libnx 提供 `recvmmsg`/`bsdRecvMMsg`）把 `conn_poll_process_udp` 的逐包 `recvfrom` 循环替换为 `recvmmsg`，每次最多 8 个 4096 B iov，保留 1000 包公平上限、EAGAIN/错误处理、地址还原与全部探针事件。
- 批缓冲放在 heap 分配的 `conn_impl_t` 中（`conn_poll_process_udp` 栈帧 304 B）。
- 探针增强：`Distribution` 增加窗口总时间；`[RX3]` 的 `n/p95/p99` 后追加 `/avgUs`；新增 `recvUs`（每包摊销批收时间）。保留 9003 所有诊断。

### 5.2 验证

- Host：`test_rx_profile: ALL PASSED`（新增 `Distribution.totalUs` 断言）、`test_m3_video_rtp: ALL PASSED`；`tools.test_rx_report` 2 项通过。
- 构建（tag `v0.4.9004`，依赖前缀 `Switch-9004-deps/switch`）：
  - NRO：21,520,265 字节，SHA-256 `4C6CD9B5E18CE34F0CCECB7DEFCF189BAD30AB4CED3F527F32B5C2D6EA8B4B8B`
  - ELF：SHA-256 `1D8CC9C941DFCC75536AFE6E3AEEDDB06AA51D2960E1BAE4F8B59D15C857F455`
  - NRO build_id `8ebaaf317edf795226b6755793ca74818a0a0fad000000000000000000000000`；ELF build-id `7edf795226b6755793ca74818a0a0fad00000000`
  - `conn_poll_process_udp` 反汇编含 `bl recvmmsg`、`bl switch_rx_probe`；OFF 构建无探针符号/字符串但保留 `recvmmsg`。

### 5.3 9004 真机日志结论（明确退化）

日志：`handoff-9003/9004-run1.log`；CSV：`handoff-9003/9004-run1-rx.csv`（2026-12-24 22:37:40–22:39:16，默认 1020 MHz，一次启动约 96 秒）。

- phase 汇总：
  - warmup 5 窗 / 20.9 s / 均值 3.91 Mbps / RTT 15–300 ms / lost 29 / NACK 664 / 重复 558 / decode 1025 帧（49.1 fps）
  - A 7 窗 / 66.7 s / 均值 8.70 Mbps / RTT 14–**5407 ms** / lost **130821** / NACK **219904** / 重复 **150979** / peak 256 / empty 0 / decode 128 帧（**1.9 fps**）
- 首丢包提前：首帧 22:37:49.284，22:37:54.898 即 `reference broken (RTP seq gap (1 pkts))`；22:37:54.932 出现 `[Perf] UI draw stall 54ms`；用户反馈 70% 丢包、菜单呼不出来。
- 关键 `[RX3]`：
  - 22:38:24.565（跨度 14.85 s）：`recvUs=40616/1024/1024/361`（p95 1024 µs，均值 361 µs/包）、`roundBusyUs=41/524288/524288/367019`（avg 367 ms）、`pktsPerBatch=41/1024/1024/1000`、`agentRecvUs=40616/8/16/3`、`trackCbUs=13448/8192/8192/745`、`depackUs=13299/4/64/2`、`nackSendUs=1771/16384/16384/5392`、`rrSendUs=376/16384/32768/11323`
  - 22:38:29.884：`mediaPkts=14400`、`batches=14`、`capHits=14`、`recvUs=14400/1024/1024/365`、`roundBusy avg=369005 µs`、`nackSendUs avg=5434 µs`、`rrSendUs avg=11208 µs`
  - 22:38:52.655：`mediaPkts=32336`、`batches=32`、`capHits=32`、`recvUs=32336/1024/1024/382`、`roundBusy avg=386448 µs`、`trackCb p95=8192 µs`、`nackSendUs avg=5758 µs`、`rrSendUs avg=12003 µs`
  - 早期低码率窗口 22:37:53.866：`recvUs=911/1024/4096/514`（每次仅约 1–2 包），`roundBusy avg=987 µs`、max 120782 µs。
- 分析：
  - `recvmmsg` 即使 8 包/次，每包仍计 361–514 µs、1000 包批次仍 367–475 ms，证明 libnx 的 `recvmmsg` 封装没有降低每包成本（其源码 `_mmsgInitCommon` 每次做页对齐 `__libnx_aligned_alloc` + `memset`，随后 `_serializeMmsg`、`bsdRecvMMsg`、`_deserializeMmsg`、`__libnx_free`）。
  - 同一收包线程上 `nackSend` 平均 5.4–6.2 ms/次、`rrSend` 平均 8–12 ms/次、`trackCb` p95 8–16 ms，叠加低优先级（59）与可能的堆锁/内存流量，使 ui/控制心跳（RTT 5.4 s）冻结。
  - `mediaPkts` 远高于 RTP 有效包（40616/14.85 s），大量是 NACK 触发的重复/重传；不可用 9004 继续调参，**直接回滚**。

---

## 6. 9005：回滚 + 收包线程调度实验

### 6.1 改动（commit `eabb2e7` + `3dc829d` / PR #26）

1. **回滚 recvmmsg**：
   - `scripts/switch1/patch_webrtc_deps.py` 恢复为 9003（`6572846`）内容，移除 `patch_libjuice_rx_batch` 与调用；
   - 依赖源码恢复单包 `conn_poll_recv_udp`/`recvfrom` 循环；`conn_poll_process_udp` 中无 `recvmmsg` 调用。
   - 保留 9004 的 `[RX3]` 平均值与 `recvUs`/`agentRecv` 分布、9003 的 `[RX2]/[RX3]/[RX-PRE]` 和离线工具。
2. **新增调度补丁**（`patch_libjuice_rx_sched`，Switch 专用，作用于 `conn_poll.c` 的 `conn_thread_entry`）：
   - 在 poll 线程入口读取当前 core mask，选允许的 ordinal 1（core 1，input 核）并 `svcSetThreadCoreMask(CUR_THREAD_HANDLE, target, 1ULL<<target)`；失败回退 preferred core + 原 mask。
   - `svcSetThreadPriority(CUR_THREAD_HANDLE, 0x26)`（十进制 38）。
   - 优先级依据：主线程 0x20（32）、input worker 0x1F（31）、decode 0x24（36），默认 pthread 为 59；38 介于 decode 与默认 pthread 之间，确保不会抢占 UI/输入/解码，同时高于音频/编排/库工作线程。
3. 未改 RTP 排序、NACK/重传策略、解码、音频、码率、频率或画质。

### 6.2 验证

- Host：`test_rx_profile: ALL PASSED`、`test_m3_video_rtp: ALL PASSED`；`tools.test_rx_report` 2 项通过。
- probe 构建（tag `v0.4.9005`，`LEVELUP_RX_PROFILE=ON`，依赖前缀 `Switch-9005-deps/switch`）：
  - NRO：21,516,169 字节，SHA-256 `89285A7885981DF3A1F2FD58287F0F5141CD5D4CEADD4C2C9CCCFBA25E458410`
  - ELF：SHA-256 `70A81A208F4675F966949364181EF30D7A3EA9B7D8525CDE17BBC20C96A1467C`
  - NRO build_id `f4a9a33b7e4f0955d636f07c502e21d18b84a576000000000000000000000000`；ELF build-id `7e4f0955d636f07c502e21d18b84a57600000000`
  - ELF 验证：`conn_poll_process_udp` 调用 `conn_poll_recv_udp`（无 `recvmmsg`；ELF 唯一 `bl recvmmsg` 在 libnx `recvmsg` 封装）；`conn_thread_entry` 含 `svcGetThreadCoreMask`、`svcSetThreadCoreMask`、`mov w1,#0x26`、`svcSetThreadPriority`；`nm` 含四个 wrapper/probe 符号；`__wrap_recvfrom`/`VideoPipeline::pushRtp` 无 `tpidr_el0` 访问。
  - OFF 构建：无 wrapper/probe 符号、NRO 无 `[RX2]/[RX3]/[RX-PRE]` 字符串；调度补丁与 recvfrom 循环保留。
- 真机验证状态：**待测**。下一份日志应确认 `[RX2] rxThread` 变为 `prio=38 core=1 mask=0x2`（或 fallback mask），并比较 `recvUs` 平均值、1000 包 `roundBusyUs`、首丢包时间与菜单响应性。

---

## 7. 关键数据对照

| 指标 | 9002 A（交接） | 9003 A | 9004 A |
|---|---:|---:|---:|
| 窗口数 / 时长 | 17 / 约 86 s | 11 / 55.6 s | 7 / 66.7 s |
| CPU MHz | 1020 | 1020 | 1020 |
| 平均接收 Mbps | 25.54 | 24.15 | 8.70 |
| RTT ms | 20–344 | 20–338 | 14–5407 |
| lost 估计合计 | 4527 | 8207 | 130821 |
| NACK 序号合计 | 34253 | 48405 | 219904 |
| 同窗重复序号 | 28110 | 38897 | 150979 |
| 排序峰值 | 256 | 253 | 256 |
| empty 合计 | 1370 | 823 | 0（注意 9004 批收事件口径不同，不能直接当队列空读） |
| 成功解码输出 | 4071 | 2102 | 128 |
| 约 FPS | 47.5 | 37.8 | 1.9 |
| 收包方式 | recvfrom（9002 probe） | recvfrom | recvmmsg 8 包/批 |
| poll 线程 priority/core | 未记录 | 59 / 任意核 | 59 / 任意核 |

> 9003 的 A 段只覆盖约 80 秒默认频率运行，没有 1581 对照；9002 的 B/C 段对照见交接文档。所有 `Distribution` 的 p95/p99 是按 2 的幂分桶的上界，不是均值。

---

## 8. 产物清单

### 8.1 真机包（工作区 `Switch/dist/rx-test/`）

| 文件 | 大小 | SHA-256 |
|---|---:|---|
| `LevelUp-NX-v0.4.9003.nro` | 21,516,169 | `953734777232F4D6D4EC926B36F314F142B1BA87DDAD9E715C1505A24559A403` |
| `LevelUp-NX-v0.4.9004.nro` | 21,520,265 | `4C6CD9B5E18CE34F0CCECB7DEFCF189BAD30AB4CED3F527F32B5C2D6EA8B4B8B` |
| `LevelUp-NX-v0.4.9005.nro` | 21,516,169 | `89285A7885981DF3A1F2FD58287F0F5141CD5D4CEADD4C2C9CCCFBA25E458410` |

- 9004 已确认回归，不要继续使用；9005 为首选测试包；9003 为回退诊断包；正式基线 `LevelUp-NX-v0.4.22.nro`。
- 900x 为本地测试序列，版本号高于正式 OTA；本轮未发布 OTA、未清理正式 Release。

### 8.2 持久目录 `E:\AICode\lianzidashi\levelup\handoff-9003\`

- 任务书原始副本：`LevelUp-NX-9003.md`、`9002-windows.csv`、`LevelUp-NX-9003-handoff.zip`
- 交付/测试说明：`9003-delivery.md`、`9004-delivery.md`、`9005-delivery.md`
- 对应 ELF：`LevelUp-NX-v0.4.9003.elf`、`LevelUp-NX-v0.4.9004.elf`、`LevelUp-NX-v0.4.9005.elf`
- 真机日志与解析：`9003-run1.log`、`9003-run1-rx.csv`、`9004-run1.log`、`9004-run1-rx.csv`
- 9002 回归输出：`regen-windows.csv`；比较脚本：`compare.py`、`nro_check.py`
- PR 正文/自审草稿：`pr-body-9004.md`、`pr-review-9004.md`、`pr-body-9005.md`、`pr-review-9005.md` 及 9003 对应内容
- 独立依赖前缀（构建用，不在仓库内）：`E:\AICode\lianzidashi\levelup\Switch-9003-deps`、`Switch-9004-deps`、`Switch-9005-deps`

### 8.3 仓库源码与文档（main `e9f6315`）

- `app/src/levelup/rx_profile.hpp` / `rx_profile.cpp`：探针数据结构（`Distribution`、`Peak`、`ArrivalClock`、`NackWindow`、`LossRing`）、libjuice hook 入口、`[RX]/[RX2]/[RX3]/[RX-PRE]` 输出、`summaryAvg`。
- `app/src/levelup/video_pipeline.cpp`：`pushRtp` 锁等待/耗时、`depack`、`lossRing.markEvidence`、watchdog 打印 `[RX-PRE]`。
- `app/src/levelup/rtc_session.cpp`：track 回调、NACK/RR 发送耗时与计数、NACK 重复窗口。
- `scripts/switch1/patch_webrtc_deps.py`：依赖补丁；当前包含 Switch 修补、`patch_libjuice_rx_probe`、`patch_libjuice_rx_sched`（9004 的 `patch_libjuice_rx_batch` 已移除）。
- `tools/rx_report.py`、`tools/test_rx_report.py`：ANSI 日志→9002 同列 CSV/phase 汇总与单测。
- `tests/test_rx_profile.cpp`：Distribution/LossRing 边界与并发测试。

---

## 9. 复现与构建命令

### 9.1 主机测试（VS x64 Developer Command Prompt）

```bat
cl /nologo /EHsc /std:c++20 /utf-8 /DLEVELUP_HOST_TEST /DLEVELUP_NO_RTC /Iapp\src /Fo:build\ /Fe:build\rx.exe tests\test_rx_profile.cpp && build\rx.exe
cl /nologo /EHsc /std:c++20 /utf-8 /DLEVELUP_HOST_TEST /DLEVELUP_NO_RTC /Iapp\src /Fo:build\ /Fe:build\m3.exe tests\test_m3_video_rtp.cpp app\src\levelup\h264_depacketizer.cpp app\src\levelup\video_pipeline.cpp app\src\levelup\crypto_util.cpp app\src\levelup\rtc_session.cpp && build\m3.exe
python -m unittest tools.test_rx_report -v
```

### 9.2 Switch 构建（MSYS2 devkitPro，独立前缀，示意）

```bash
export DEVKITPRO=/opt/devkitpro DEVKITA64=/opt/devkitpro/devkitA64
export PATH=/opt/devkitpro/tools/bin:/opt/devkitpro/devkitA64/bin:/opt/devkitpro/msys2/usr/bin:/usr/bin:/bin:$PATH
cmake -G "Unix Makefiles" -B build/switch -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_DEPENDS_USE_COMPILER=FALSE -DPLATFORM_SWITCH=ON -DUSE_DEKO3D=ON \
  -DLEVELUP_ENABLE_WEBRTC=ON -DLEVELUP_RX_PROFILE=ON \
  -DLEVELUP_SWITCH_DEPS_PREFIX=/e/AICode/lianzidashi/levelup/Switch-9005-deps/switch
make -C build/switch LevelUp-NX.nro -j"$(nproc)"
python scripts/ci/collect_release.py v0.4.9005 build/switch dist/rx-test
```

- 诊断构建的 CMake 在配置期执行 `git describe --tags --exact-match --match "v[0-9]*"`，因此需先对构建提交打精确 tag（`v0.4.9003/9004/9005`）。
- 依赖 libjuice 从受控源码 `libdatachannel/deps/libjuice`（基点 `b89c792`）经 `scripts/switch1/patch_webrtc_deps.py` 应用补丁后用 `aarch64-none-elf-gcc` 编译（`Switch-9xxx-deps/build_libjuice.sh`），再链接独立前缀的 `libdatachannel.a/libjuice.a/...`。
- 离线日志：`python tools/rx_report.py 9004-run1.log --csv out.csv --summary`。

---

## 10. 未解决问题与下一步

1. **先验证 9005**：需要一份 1020 MHz、覆盖启动与稳态（60–90 秒以上）的真机日志；确认线程调度是否生效、`recvUs`/`roundBusy` 是否下降到可接受范围，以及 UI/菜单/输入/音频是否正常。
2. 若 9005 仍卡：
   - 查看 `nackSendUs`/`rrSendUs`（9003/9004 已达毫秒级单次）；优先把 NACK/PLI/RR/REMB 发送从收包线程移出，采用有界队列由独立线程发送，并参考 `refactor/rtcp-rtt-nack` 的批间隔 15 ms、同序号冷却 40 ms、每批最多 32 个做离线回放与真机对比（只局部移植，不整包合并重构）。
   - 评估把 1000 包/轮公平上限降到更小（如 64/128），避免 poll 线程长批次持锁/长时间不让出；需保证顺序、停止与休眠恢复。
   - 复核 `m_rtpMu` 之外的其他锁（`registry->mutex` 跨整个 poll 批处理）和 `FIONREAD` 语义；考虑增大 `SO_RCVBUF`（如 bsd 服务允许）仅作为吸收调度抖动的辅助手段，不替代降低每包成本。
   - 只有在前述证据指向调度时再微调优先级/绑核（当前 0x26 + core1 为待测假设，不可盲目继续提高以免饿死 UI/输入/解码）。
3. **最终验收门槛（需用户确认）**：默认 1020 MHz、高动态 30 Mbps 持续 5 分钟，平均呈现 ≥58 FPS、无连续 1 秒冻结、无持续队列饱和、无反复等 IDR，音频/输入无明显回退；再连续 15 分钟看热稳定性。目前没有达到该门槛，也没有完整 1581 对照的 9003/9004/9005 新数据。

---

## 11. 证据边界与注意事项

- `Distribution` 的 p95/p99 是 2 的幂分桶上界，非均值/非 CPU 时间；9004 起 `[RX3]` 追加 `/avgUs` 是窗口内墙钟总时间/样本数（包含被抢占时间）。
- `roundBusy` 是上一次 `POLL_END` 到下一次 `POLL_BEGIN` 的墙钟时间，包含调度延迟；`pollWait` 是 `poll()` 调用墙钟时间。
- `[RX-PRE]` 是收包线程在首次 NACK/gap 时复制到内存的近似 1 秒桶快照，由 watchdog 线程打印；打印有最多约 1 秒延迟。
- `FIONREAD` 只记录原始样本（`fion=`），尚未证明在 Horizon UDP socket 上返回的是队列总字节还是下一包长度，不能当队列深度结论。
- `[RX] empty` 在 9002/9003 统计 `recvfrom` 的 EAGAIN/EWOULDBLOCK；9004 改为批收后未对 `recvmmsg` 的 EAGAIN 发出 `PACKET` 事件，因此 9004 `empty=0` 不能与 9003 直接比较（9005 已恢复 recvfrom 口径）。
- 9004 的 `[RX3]` 平均值来自 `Distribution::totalUs`；因部分报告间隔被卡顿拉长（最长 14.85 秒），窗口数值的“5 秒”含义不再严格，比较时应结合 `[RTC] alive t` 的时间差。
- 9003/9004 的日志含设备/账号标识（UID 等），**不要上传到公开渠道或打包进 Release**；本工作记录与 PR 只摘录性能计数，不含凭据/UID。
- 本地测试 tag 未推送远端；900x 版本号高于正式 OTA，测完切回正式包。
