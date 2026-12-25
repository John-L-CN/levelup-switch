# LevelUp-NX Switch 1 1080P 卡顿完整解决文档

记录范围：从正式版 `v0.4.22`（提交 `2623505`，回滚至 v0.4.19 核心）在掌机 1080P 高码率下卡顿开始，到 `v0.4.9009`（上游大 UDP 池 + MMSG32 NO-STALL v3 硬回退）为止的全链路排查、实验、根因收敛与工程方法。
日期：2026-12-24（9009 更新于 2026-12-25；9011 已真机实测；9012 已编译待真机验证，更新于 2026-12-25） ｜ 平台：Nintendo Switch 1（Horizon OS 17.0.6 / Atmosphère / libnx，devkitA64）｜ 仓库：`John-L-CN/levelup-switch`

> **阅读顺序**：先读本文建立全局因果图；接手下一轮代码/测试时读滚动交接 `docs/rx-round-handoff.md`（含当前首选包、A/B 标志与强制文档更新规矩）；9003–9005 原始探针口径见 `docs/rx-diagnostics-9003-9005.md`。
> **目标未提前宣布达成**：9010 真机两轮补测已收敛：**① `msgLen` 长度修复与启动门控已证实**（MMSG 下 ICE 47 ms 连通、首帧 2313 ms；720p 低包率 MMSG 全程 ~60 fps 无丢包），**MMSG32 `bsdRecvMMsg` 在 1080p 高包率的吞吐摊薄已证伪**（摊销 306–490 µs/包）且默认 MMSG 引发菜单/输入卡死；**② 9010 `rx-single.flag`（1 MiB 池 `mode=1` + 纯逐包 `recvfrom` `mmsgMode=0`）A/B 已测**：输入/菜单恢复正常（输入循环 EMA ~4 ms，1020 下可正常呼出菜单退出），但 **1 MiB 池单独在 1020 MHz 下仍不达标（已证伪为单点解法）**——同包 1581 MHz 高码率段 7 窗 35.27 s 加权 27.20 Mbps / 60.03 fps / 单包 `recv` 159.7 µs / `lost=0`，切到 1020 MHz 后单包 `recv` 均值升到 333.5 µs、1000 包轮 `roundBusy` 均值最高 380 ms，45.53 s 内 `lost_delta` 累计 7,812。单包 `recvfrom` IPC 墙钟对 CPU 频率高度敏感成为当前最强事实（内核机制未证实）。另查明与网络无关的**部分游戏手柄无响应根因**：`input_packet.cpp` 把手柄包 inner `10..11`（应为 `vpadId`）与 `12..13`（应为 `activeGamepadMask`）写反，`vpadId=1` 碰巧同值正常，`vpadId=4` 发成 `controller=1, mask=4` 被云端丢弃；待 9011 修代码上机验证。

> **9011 真机结果（2026-12-25，两局 1080P profile=3 / 1020/307/1331 MHz / 新网络环境）**：① **手柄仍部分无响应，定位第二个确定性 bug**：9011 字节序修复正确，但 `SwitchInputBridge::start()`（`switch_input_bridge.cpp:891-892`）无条件把 `m_vpadId`/`m_vpadId2` 重置为 `1`/`0`，而 `session_orchestrator.cpp:1001-1002` 在 `m_input.start()`（`1028`）之前设置预配 `vpadId=4`，且预分配路径（`830-835`）跳过分配线程回调，结果 `o0o3cwtg`/pkg=53189（GameResource 预配 vPad `id=4`）实际仍发 `controller=1`，`id=1` 游戏碰巧正常；修正留待 9012。② **cap=128 调度生效但不救 1020 视频**：`roundBusy` 均值从 9010 的 350–380 ms 降到 30–54 ms，`pollRounds` 从 13–14/5 s 升到约 100–160/5 s，输入/菜单在 1020 保持正常（两次干净退出、`UI draw stall` 仅 46/62 ms 两次），但 `recv` 单包仍 320–415 µs、`capHits` 每 5 s 80–110、首丢前 `fion` 堆到 0.86–0.96 MiB≈1 MiB 满，局 1 `lost` 8,855、局 2 12,949，`reference broken` 16 次，解码 fps 低至 9–34——**cap=128 单独不解决 1020 排空赤字（已证伪为视频单点解）**。③ **新网络环境**：低载 RTT 43–57 ms（旧网络 13–37 ms）、高码率/队列积压时 1–4.5 s 尖峰，网络确实更差；但首丢前客户端 `fion` 已满且 `recv` 与旧 1020 段 ~333 µs 同量级，排空赤字可独立复现，网络环境是叠加放大因素而非唯一原因。

> **9012 首包（2026-12-25，已编译，待真机验证）**：单变量修复 `SwitchInputBridge::start()` 无条件 `m_vpadId.store(1)`/`m_vpadId2.store(0)` 的问题——9011 真机已证 `session_orchestrator.cpp:1001-1002` 在 `start()` 前设置的预配 `vpadId=4` 会被重置成 1，且预分配路径跳过异步回调不再写回，导致 `o0o3cwtg` 仍发 `controller=1`。9012 保留成员默认值、删除 `start()` 内重置，并在 `test_m4` 新增回归（先红 `bridge.vpadId() == 4` 失败，后绿且检查 `stop()` 释放包 inner `10..11` 为 `04 00`/`05 00`）；ON Build ID `60491ead1d66816169d38e30ccb8a26ea08d1bfc`，NRO SHA-256 `519efbf38f35460c72ffa028b4cdef80a93c25da087c7384bc803c251851c1fd`，`ALL_9012_VERIFICATION_PASSED`。网络侧（纯逐包 + cap=128 + 1 MiB 池）、`probesReady` 门控、键位表均未改。真机重点：`o0o3cwtg`（id=4）手柄恢复 + `id=1` 回归；1020 视频排空赤字本轮未动，仍卡属预期。

---

## 1. 问题定义与硬约束

- **症状**：Switch 1 掌机开启 `1920×1080`、准原生（`profile=3`）、约 28–30 Mbps 云游戏流时画面卡顿、周期性掉帧/冻结，严重时菜单响应慢；在正式 0.4.22 上即存在，不是 900x 诊断补丁引入的独有现象。
- **硬约束（历次交接与用户确认）**：
  - 默认频率 **CPU 1020 / GPU 307 / EMC 1331 MHz** 达标，不靠自动超频（1581 MHz 只能作手动对照）。
  - 不降分辨率、不降码率/画质，不靠加大帧积压或关闭重传/NACK 换表面流畅。
  - 保留音频低延迟、手柄 250 Hz 输入、菜单/退出、休眠唤醒与稳定性；每轮改动可回退、证据可复现。
- **最终验收门槛（须真机实测确认，5 秒窗口计数不能替代）**：
  1. 1020 MHz 高动态约 30 Mbps 连续 5 分钟：平均**实际呈现** ≥58 FPS（不是 `decode` 计数或 `Perf fps` 估计值），无连续 ≥1 秒冻帧，无持续队列饱和，无反复 `reference broken`/等 IDR，音频 `plc/trim` 与输入 `poll/max` 无明显回退。
  2. 通过后 15 分钟热稳定，再验证菜单、退出、二次进入、休眠唤醒。
  3. 任何一轮真机未跑或跑不满，交接文档只能写「已编译，待真机验证」，禁止写「已解决」。

---

## 2. 媒体数据链与测量点全景

### 2.1 数据路径（收包方向）

```
Wi-Fi/路由器 → Horizon bsd 服务（sysmodule，socket 队列在服务端）
  → [收包线程 juice poll（libjuice conn_poll.c）]
      poll(pfds)  → conn_poll_process_udp（持 registry->mutex，公平上限 1000 包/轮）
      → recvfrom → libnx socket.c _socketGetFd → bsdRecvFrom
          → sessionmgrAttachClient（锁+会话池）→ svcSendSyncRequest(IPC) → sessionmgrDetachClient
      → udp_recvfrom / addr_unmap_inet6_v4mapped → conn_poll_recv_udp
      → agent_conn_recv → libjuice ICE/STUN 分发 → libdatachannel IceTransport 回调入队
  → [libdatachannel 线程池 worker] DtlsTransport::doRecv → MbedTLS → srtp_unprotect
      → LevelUpRtcpHandler / Track 回调 → VideoPipeline::pushRtp（m_rtpMu）
  → RtpReorderBuffer（缺包触发 NACK，窗口 256，超时 gap）→ H264Depacketizer → NVDEC 硬解
  → AV 队列（Moonlight 渲染侧，avq）→ DKVideoRenderer / 呈现
```

反馈与发送方向（反压/共享资源点）：
`LevelUpRtcpHandler`（SR 触发 RR/REMB、NACK、PLI/FIR）→ `sendMedia`（`sendMutex`）→ ICE → `juice_send` → `conn_poll_send`（`send_mutex` + DSCP 检查）→ 非 Linux 路径每次先 `getsockname` 再 `sendto`（均走 `bsdSendTo`/`bsdGetSockName` 同步 IPC）。

### 2.2 关键探针与口径（切勿混用）

| 指标 | 位置 | 含义与边界 |
|---|---|---|
| `[RX] udp` | `__wrap_recvfrom`（9003 起链接包装） | 所有 POSIX `recvfrom` 成功返回的墙钟 µs。走 `bsdRecvMMsg` 后媒体包不经过 `recvfrom`，**该列 n 会变小甚至趋零，属预期**；看 `mediaPkts` 与 `recvUs`/`mmsgIpcUs`。 |
| `[RX] decode` | NVDEC 输出侧统计 | 窗口内成功解码输出帧数；除以窗口墙钟时长得到的是**解码输出速率**，不等于屏幕呈现 FPS。 |
| `[Perf] fps` | `session_orchestrator.cpp` | 源帧率/估计值，不能证明实际呈现帧率。 |
| `avq(drop/pskip/ovf/qwaitUs)` | Moonlight AV 队列统计 | 渲染队列丢帧、因节奏跳帧、溢出与队列等待时间。**画面解码到 60 但 `drop/pskip` 持续增长时用户照样感觉卡。** |
| `[RX2] mediaPkts / eagain / batches / capHits` | libjuice hook 事件 4/5 聚合 | 只统计媒体 UDP 收包循环；`eagain` 来自 kind=4 且 `res<=0` 的事件（MMSG 下每轮排空末尾发 1 次空标记，故 9007 的 `eagain` 是“排空结束的空轮次数”，不要直接和 9005 的逐包 EAGAIN 次数做绝对值对比）。 |
| `[RX3] recvUs` | 事件 4 `b`（ns） | 逐包模式下 = `conn_poll_recv_udp` 单包墙钟；9007 MMSG 模式下 = **该批 `bsdRecvMMsg` IPC 墙钟 ÷ 该批包数（摊销每包 IPC 墙钟）**。第四段是窗口均值 µs，p95/p99 是 2 的幂分桶上界。 |
| `[RX3] roundBusy` | `POLL_BEGIN` 与上次 `POLL_END` 差 | 含用户态处理与被抢占时间的轮次墙钟；`pollWait` 才是 `poll()` 内部等待。 |
| `[RX3] agentRecv / trackCb / lockWait / depack` | 各自包围函数 | 都是嵌套/分阶段墙钟，彼此或与 `recvUs` **不能相加当 CPU 总账**。 |
| `rxThread`（RX2 尾） | poll 线程自报 | `prio=38 core=1 mask=0x2` 表示 9005 调度补丁生效。 |
| `[RX-PRE]` | 首丢包证据环形桶快照 | 首缺口/NACK 前约 8 秒的秒级桶，`recvTotalUs` 是该桶内成功接收累计墙钟（可对比一秒 1,000,000 µs 看排空占空比），`fion` 是低频 `ioctl(FIONREAD)` 原始值。 |
| 9006 本地实验 `[BSD]` | `__wrap_bsdRecvFrom` 等包装 | `recvSolo` 只代表未观测到与跟踪的发送包装重叠（不证明无其它 socket 的 BSD 调用），`recvWithTx` 占比极低说明“收发同时发生”本身覆盖不了大多数慢读。9006 的两个本地分支未合入 main，9007 基线无 `[BSD]` 行。 |
| `[RX] empty` vs `recvErr` | `__wrap_recvfrom` 返回 -1 | 绕过 `recvfrom` 的 MMSG 批次不增加 `emptyReads`；`recvErr=0` 也不代表内核或 bsd 队列没丢包。 |

---

## 3. 根因树与当前假设状态表

### 3.1 假设状态（截至 9009 交付，每轮有新证据必须更新）

| 假设 | 状态 | 关键证据 |
|---|---|---|
| 客户端 CPU 频率影响 1080p 吞吐（1020 卡、1581 顺） | **已证实相关，非根因本身** | 9002 同场景 1020 段 25.54 Mbps / ~47.5 fps / 重复 NACK 高，1581 段 27.63 Mbps / 60 fps / lost 0；回落 1020 又恶化。说明 1020 下某环节时间预算卡在临界。 |
| SRTP 解密、`m_rtpMu` 锁竞争、RTP 排序或组帧本身吃满预算 | **已排除为初始瓶颈** | 9003/9005/9006 各轮 `srtp` p99 ≤32 µs，`lockWait` 最大 0–6 µs，`depack` 均值 8–9 µs，`trackCb` 均值 13–15 µs，`agentRecv` 均值 10 µs。 |
| 逐包 `recvfrom`（底层 `bsdRecvFrom` 同步 IPC 往返）排空吞吐不足 | **当前最强证据支持的主瓶颈（9008 与 9010 纯逐包重复实证；MMSG 批收亦已证伪无效）** | 9006-250ms：每包 `recv` 均值 270–308 µs，但 `pollCpu` 只占 5% 左右（线程 ~95% 时间在阻塞/等待而非计算）；每 1 秒有 ~96.5% 墙钟花在 `recv` 里却只排走 ~2900 包；FIONREAD 原始值曾达 335 KB/759 KB，EAGAIN 近 0，大量 1000 包批顶满。吞吐天花板 ~3000–3200 pkt/s 正好卡在 30 Mbps 需求（~3300 pkt/s）附近。 **9010 `rx-single.flag`（1 MiB 池 `mode=1` + 纯逐包 `mmsgMode=0`）进一步证实**：同进程同包同池下，1581 MHz 高码率段 7 窗 35.27 s 加权 27.20 Mbps / 60.03 fps / `recv` 加权 159.7 µs / `capHits=0` / `lost_delta=0`；切回 1020 MHz 后 9 窗 45.53 s 加权 22.00 Mbps / 35.63 fps / `recv` 加权 333.5 µs / `capHits=92` / `lost_delta=7,812`（EMC 均 1331、GPU 均 307，仅 CPU 频率变化）。说明单包 IPC 墙钟对 CPU 频率极敏感，且缩小池上限无关——**1 MiB 池单独救不了 1020 排空**；1020 段 `pollRounds` 掉到 13–14 次/5 s（`conn_poll_process` 持 `registry->mutex` 跑 1000 包轮），超长轮与倾倒构成直接放大。 |
| `recv` 慢主要是和 RR/REMB/`sendto` 并发争抢 socket/BSD | **已证伪为主因（9006-250ms）** | RR 实发从 9005 的 ~75/s 降到 B/250ms 的 **3.76–3.96/s**，`recvSolo` 仍占成功读取的 **97–99%**（`recvWithTx` 仅 ~2%），`recvUs` 均值仍 ~280 µs，仍在首高码率 ~30 s 后首丢包。 |
| NACK 风暴是首次卡顿的初始原因 | **已证伪（是放大器）** | 9003/9005/9006-250ms 首丢包前 NACK=0 或极早窗口无 NACK，RTT 先从 14–46 ms 升到 71–283 ms、排空占空比已接近 100%，随后出现 1 包到 19 包 RTP 缺口，NACK 才激增（重复率 ~80%）。 |
| libnx POSIX `recvmmsg` 能降低每包成本 | **已证伪（9004 明确回归）** | 9004 实测 1.9 fps、RTT 峰值 5.4 s、`recvUs` 均值 361–514 µs/包。根因是 libnx `recvmmsg()` 封装每次批调用做页对齐堆分配 + 全页 `memset` + 序列化/反序列化拷贝 + 释放，8 包批耗时约 2.9 ms。 |
| 直接 `bsdRecvMMsg`（MMSG32）批收能把摊销每包墙钟降到 10–30 µs、突破逐包排空上限 | **已证伪（9010 真机实测各非空窗均值 306–490 µs/包）** | 9010 MMSG-on 真机日志（`levelup-20261225-menu-stuck-raw.log`）：`mmsgIpcUs` 单批均值 2.58–10.43 ms（p95/p99 常 16–65 ms），而每包摊销 `recvUs`（`ipcWall/n`）各非空窗均值在 306–490 µs（328–490 µs 为主），与逐包 `recvfrom`（259–409 µs）同量级；服务端 `RecvMMsg` 内部仍逐包花 ~300 µs，未实现批量出队摊薄。叠加 1000 包公平上限与 `conn_poll_process` 全程持 `registry->mutex`，坏窗 `roundBusy` 均值 85.8–320.6 ms、最大 1.316 s，`pktsPerRound` 均值最高 960，包成数百毫秒大块倾倒，`fion` 首丢前积压 653 KB，随后 `reference broken`、62.93% 重复 NACK 与 PLI 至 64 次风暴、多窗 `decode_fps` 0–3。结论：MMSG32 作为吞吐方向已证伪，不再继续调批大小/线程优先级。 |
| 9005 把 poll 线程 prio 提到 38、绑 core 1 就能解决 | **已证伪为“充分条件”（但是有益保留项）** | 9005 真机确认 `prio=38 core=1 mask=0x2` 生效，排空墙钟结构未变，仍会丢包卡顿；保留该调度配置不再盲目升优。 |
| 9001 式探针原生 `thread_local` 或 `SWITCH-DTLS-DEMUX-UNLOCKED` 可直接用 | **已证伪（崩溃/无画面回归）** | 9001 原生 TLS 首包 Data Abort；此前 `GEMINI_TASK.md` 记录的 DTLS `mSslMutex` 解锁旁路补丁 + 另一组 juice 绑核补丁导致 720p 有声音无画面、1080p 闪退，已全部撤回（其中的 RR 250ms 节流后来又以独立可切换实验验证，结论见上）。 |
| MMSG32 的 raw fd 解析可以直接 `void*` 声明 `devoptab_list` | **已证实是首包崩溃缺陷（9008 已修复代码，待上机）** | 9007 两次真机首包即 `Data Abort 0x4A8`：`strcmp` PC `Moonlight+0xe95a24`，X0=`0xd65f03c0aa0303e0`（`mov x0,x3; ret` 机器码）。根因是 `extern void *devoptab_list` 读出了 `devoptab_list[0]` 结构体再按 `device` 索引函数字段；`sys/iosupport.h` 实为 `const devoptab_t*[]`。 |
| 内核 `udp_rx_buf_size` 池上限（上游 1 MiB vs 我们默认 `0xA500`）决定微突发/抢占下是否溢出 | **1 MiB 池初始化/`mode=1` 已证实；单池 + 纯逐包在 1020 下不达标（已证伪为单点解法）** | 上游 `XITRIX/borealis f1d672b9` `switch_wrapper.c:30-127` 用 1 MiB→512 KiB→256 KiB + 4 socket loopback `udpProbe` 初始化 `udp_rx_buf_size`；我们 Borealis `ecd896f0` 保持默认 `0xA500`（42,240 B），`sb_efficiency=8`。libjuice 虽 `setsockopt(SO_RCVBUF,1MiB)` 且 `getsockopt` 回 1 MiB，上游注释指出 cap 回读值不代表底层 backing 足够。需独立单变量 A/B，不在 MMSG 轮顺带改。 **9010 真机补充**：默认启动 `[BOOT] udp pool size=1048576 mode=1 probeErr=0`，libjuice `SO_RCVBUF` 回读 `actual=1048576`；在 MMSG-on 下仍在首缺口前 1 s 出现 `fion` 653 KB 积压（池变大不替代排空吞吐）。 **9010 `rx-single.flag` 真机 A/B 已测**：`mmsgMode=0` + `udp pool size=1048576 mode=1` 下输入/菜单恢复正常，但 1020 9 窗（45.53 s）加权 22.00 Mbps / 35.63 fps、`lost_delta` 累计 7,812，1581 段则满 60 fps 零丢——证明大池不是 1020 瓶颈的单点解。 |
| 上游 Limelight `VideoStream.c` 原生 RTP/UDP 栈可直接替换 LevelUp 视频接收 | **不可直接替换（协议栈不同，已核实）** | LevelUp 云端 SDP 为 `m=video 9 UDP/TLS/RTP/SAVPF`、BUNDLE、ICE、DTLS-SRTP 与 `m=application` SCTP DataChannel（9008 日志实测 `DtlsSrtpTransport` SRTP keying derived）；Limelight `VideoStream` 走 Limelight 原生 RTP/RTSP/ENet，无 ICE/DTLS-SRTP，RTP 负载/包格式也不同。正确「改用上游做法」= 移植上游大 `udp_rx_buf_size` 池 + 吸收上游收包不卡死/低杂务原则，保留 WebRTC 协议栈。 |
| 9008 MMSG 卡首帧源于「`dataLen` 容量被当包长」还是「非 EAGAIN 错误被吞成 EAGAIN 死循环」 | **`dataLen=4096` 长度错误为本次真机根因（已证实）；非 EAGAIN 0 包死循环本次已证伪（代码缺陷仍在）** | 2026-12-25 12:40 轮 9008 MMSG-on 原始日志（`handoff-9003/levelup-20261225-firstframe-wait.log`）显示：MMSG 机械收包正常（`otherErr=0`、无崩溃，9007 `devoptab_list` 修复在 MMSG 分支亦生效），`12:40:41–12:40:56` 四窗交付 99/104/104/50 包，但 `mediaBytes` 严格等于 `4096 × mediaPkts`（405,504 / 425,984 / 425,984 / 204,800），即服务端回填的 `iov dataLen` 恒为槽容量 4096 而非实际报文长；9008 用 `v->len`(=4096) 而非 `v->msgLen`（wire 末尾 `mmsghdr.msg_len`）调 `agent_conn_recv`。libnx `_serializeMmsg`/`_deserializeMmsg` 反汇编核对 pack/parse 偏移无误，`dataLen` 与 `msgLen` 是两个独立字段；几十~几百字节 STUN 被按 4096 B 上交，在 `agent_input` 内被长度校验丢弃，而 `agent_conn_recv` 恒返回 0，故 `Agent receive failed` 不打、`ice=0/ctl=0/rtp=0` 持续到对端停发（`12:41:01` 后 `mediaPkts=0`），UI 卡 WaitingFirstFrame，用户手动退出后干净关机。期间 `mmsgPktsPerIpc=1.0`、非空窗 `roundBusy` 均值 ~1 ms，排除 0 包忙等死循环；`mmsgMode` 不变 0 只是 9008 未做运行时同步。9009 用 `rx_mmsg_effective_data_len` 取 `msgLen` 修正长度，并保留非 EAGAIN 即时回退、`mmsgMode` 同步与 `first-batch` 日志；注意 9009 的 64 轮零投递看门狗统计 `agent_conn_recv` 投递数（早于 `agent_input` 内部丢弃），若 `msgLen` 仍不正确不会触发 `reason=5`；而 `msgLen` 真值与 `rx_mmsg_effective_data_len` 疗效后续已被 9010 真机证实（`first-batch dLen=4096 msgLen=64 effLen=64`，MMSG 下 ICE 47 ms 连通、2313 ms 出首帧，见 9010 条目）。 |
| 收包循环内每轮 `poll()` IPC 与逐包同步 `agent_conn_recv` 链压缩排空窗口 | **已核实的架构差异（对卡顿贡献占比未分离）** | 上游 Limelight `VideoStream` 阻塞 socket + `SO_RCVTIMEO=100ms`，`useSelect=false` 排空时不插 `poll()`，循环内只做可选 AES-GCM 与 O(1) `RtpvAddPacket`，满帧队列（15）非阻塞拒绝不反压收包；我们 libjuice 非阻塞 `poll()` + 每包 `agent_conn_recv`。MMSG 批收摊薄了 `bsdRecv` IPC，但 `poll` 与批内 `agentRecv` 仍在，可用 RX3 `agentRecvUs`/`pollWaitUs` 量化。 |

| 每轮 1000 包公平上限 + `conn_poll_process` 持 `registry->mutex` 长轮是 1020 MHz 下的放大/阻塞因素（9011 候选 A：cap→128） | **部分证实（调度/公平性改善已真机证实）；作为 1020 视频单点解已证伪** | 9011 真机（两局 1020/307/1331，`SWITCH-RX-FAIRCAPP cap=128`、无 `rx-cap1000.flag`）：`roundBusy` 窗均值 24.97–54.37 ms（9010 同条件 350–380 ms）、`pollRounds/batches` ~92–329/5 s（9010 13–14/5 s）、输入 `poll` EMA ~4 ms、`max` 4–11 ms，菜单两次在 1020 正常呼出退出，`UI draw stall` 仅 2 次 46/62 ms——长轮持锁与菜单/输入阻塞已明显缓解。但 `recv` 单包仍 320–415 µs（与 9010 1020 的 333.5 µs 同量级）、`capHits` 80–110/5 s、首丢前 `[RX-PRE] fion` 955,383/861,984 B（≈1 MiB 满），局 1 `lost=8,855`、局 2 `lost=12,949`、`reference broken` 16 次、解码 fps 9–34——**缩小上限不提高单包 recv 吞吐，1020 视频仍不达标**。 |
| 手柄包 inner `10..11`/`12..13` 字段写反 + `SwitchInputBridge::start()` 重置预配 vPad ID 导致 `vpadId != 1` 游戏手柄无响应 | **两个 bug 均已证实；9011 已修字段序；9012 已修 `start()` 重置（主机测试先红后绿），真机疗效待验证** | ① 字节序：Go 参考 `go-client/internal/input/input.go:227-234` 实体手柄抓包为 `1a 00 | <controller> | 01 00 | 14 00`（inner `10..11`=vpadId，`12..13`=activeGamepadMask）；9011 修复并 `test_m4` 先红后绿（含 `vpadId=4` 精确字节）。② 真机 9011 仍无响应：`session_orchestrator.cpp:1001-1002` 在 `m_input.start()`（`1028`）前设置 `vpadId=4`，但 `switch_input_bridge.cpp:891-892` 的 `start()` 无条件 `m_vpadId.store(1); m_vpadId2.store(0)` 把 4 重置回 1；预分配路径（`session_orchestrator.cpp:830-835`）已置 `m_allocatedVPad=true` 跳过分配线程，异步回调不会再写回——实际包 inner `10..11` 仍是 `01 00`，云端期望 `04 00`，`id=1` 局碰巧正常。9012 删除 `start()` 内重置（保留成员初始化默认值），`test_m4` 新增第 13 节断言 start 后 P1=4/P2=5 且 stop 释放包 `vpadId` 为 4/5、mask 1（红→绿，普通+ASan 通过）；真机重点 `o0o3cwtg` id=4 与 `id=1` 回归待验证。 |
### 3.2 根因链条（当前模型）

1. **单次读取成本墙**：在 Horizon 上，非阻塞 `recvfrom` 不是从客户端内存环形缓冲直接拷贝，而是通过一次同步 `svcSendSyncRequest` 让 `bsd` sysmodule 代为出队并拷贝。单次 `bsdRecvFrom` 调用平均墙钟 **~270 µs**（EAGAIN 空读平均 ~60–100 µs），其中客户端进程 CPU 占用很低（poll 线程 5 秒只用 ~0.27 s CPU，即 ~5%）。即使 prio 提到 38 并固定 core 1，每次 IPC 的服务端调度/会话排队/上下文切换墙钟仍要 ~250 µs 量级。
2. **吞吐天花板逼近码率需求**：单线程一次只读 1 包，理论排空上限 `1 / 280 µs ≈ 3570 pkt/s`，实测有效周期（含处理、事件、循环与 poll 唤醒）约 **310–330 µs/包 ≈ 3000–3200 pkt/s**。而 1080p 准原生 ~28–30 Mbps（平均 RTP 包 ~1100–1150 B）稳态到达约 **3100–3350 pkt/s**，启动爬升或场景复杂时还会短时更高。
3. **累积与突发化**：只要到达速率短暂超过排空速率，socket 接收队列就开始净增长（`FIONREAD` 原始值上升、连续秒桶 `eag=0`、1000 包上限 `capHits` 增多）。收包线程一旦连续读满 1000 包（耗时 ~300–370 ms）才回到 `poll()`，包就以“300 ms 空窗 + 300 ms 密集倾倒”的方式被喂给后续 ICE/DTLS/SRTP/解码链（`pktGapUs` 平均 ~315 µs 但 p95/p99 或轮级间隔呈大块突发，`maxGapUs(udp/video)` 常态 ~27–32 ms，排队/处理抖动更大）。
4. **丢包与重传放大**：队列溢出或服务端重排导致 RTP 序号缺口（首缺口常仅 1–19 包）→ `reference broken` 停 P 帧等 IDR，同时 RTP 乱序/NACK 逻辑以 **5 ms 间隔、无单序号冷却**（main `f149835` 的 `h264_depacketizer.cpp:671` 仍是 5 ms 门槛）发出大量 NACK → 服务端重传进一步抬高到达包速率和 RTT → 形成正反馈，需要 PLI/FIR 等完整 IDR 恢复（9006 单次恢复在统计上对应数千个 RTP 序号间隔）。
5. **呈现层二次放大（为什么有时解码帧数看着还行却仍卡）**：周期性倾倒的 RTP 到达让解码输出成簇交付到 AV 队列（`avq sz` 在 1–5 间波动，`qwaitUs` 22–60 ms），AV 队列为了追赶节奏执行丢帧/跳帧（`drop`、`pskip` 持续累积，`ovf` 出现增长）；叠加偶发 `reference broken` 停 P 帧等 IDR，玩家体感就是持续顿挫、间歇卡住，即使 `decode` 5 秒均值接近 300、`Perf fps` 显示 58–60。

### 3.3 9007 为什么能打断链条第 1–2 环

- Horizon 原生 `bsdRecvMMsg` 服务接口允许在**一次** `svcSendSyncRequest` 中请求最多 **32 个报文**（`vlen` 上限 32，由 libnx `_mmsgInitCommon`/`recvmmsg` 反汇编确认 `1 <= vlen <= 32`）。它只进行一次 `sessionmgrAttachClient` / `svcSendSyncRequest` / `sessionmgrDetachClient`，而不是 32 次。
- 与 9004 的本质区别：
  - 缓冲**每 socket 只分配一次**（4 KiB 对齐 `memalign(0x1000, size)`，newlib `<malloc.h>`，`free` 释放，139,264 B），在 `conn_poll_init` 完成并 `memset` 一次，之后反复复用，`conn_poll_cleanup` 释放。没有每批 `__libnx_aligned_alloc` / `__libnx_free`，没有每次整页清零。
  - 我们自己写纯 C 请求头（32 条固定 4252 B 槽位，重写一次 <2 µs）和纯 C 游标解析器；不做 libnx `_mmsgInitCommon` 的逐槽尺寸扫描分配，也不做 `_deserializeMmsg` 里逐字段回写 56 B `msghdr/mmsghdr` 结构体。每个报文只向原有的栈 `buffer` 做一次 `memcpy` 并填一次轻量 `addr_record_t`。
  - 排空循环保持“读到 EAGAIN（`n<=0`）或累计 1000 包”的原公平语义，立即回到 `poll()`。预期 `mmsgIpcUs` 单批墙钟若仍在几百微秒级，但平均一批有 16–32 包，则摊销每包 IPC 墙钟降到 **10–30 µs/包**量级，32 包一轮排空只需亚毫秒到几毫秒，队列不再有机会累积到 1000 包顶格与 759 KB 积压。
  - 安全兜底：非 `LEVELUP_RX_PROFILE` 构建（OFF 普通包）恒走原逐包路径；SD 放 `rx-single.flag` 可在同一二进制内切回旧路径；运行时解析异常或打包/raw fd 解析失败自动停用 MMSG 并回退旧 `recvfrom` 循环，绝不调用 `agent_conn_fail` 把临时收包错误升级为 ICE 断开。

### 3.4 9007 首包崩溃根因与上游 Moonlight-Switch 30M+ 不卡对照（2026-12-25 补充）

1. **9007 为什么一进游戏就报错退出（已证实）**：两份 Atmosphère 报告（Module Id `34924ab9...` = 9007 Build ID）都在 `conn_poll_process_udp` 的 raw-fd 辅助函数里调 `strcmp` 时 Data Abort（PC `Moonlight+0xe95a24` = `strcmp+0x24` 的 `ldr x2,[x0],#8`），`X0=0xd65f03c0aa0303e0` 恰为函数入口机器码 `aa0303e0 d65f03c0`。原因是补丁写了 `extern void *devoptab_list;` 再 `((void**)devoptab_list)[h->device]`：先把指针数组首元素 `devoptab_list[0]`（一个 `devoptab_t*` 结构体地址）读成了 `void*`，再在这个结构体里按 `device` 下标取函数字段指针，又把函数指针当字符串首字段地址解引用得到机器码。libnx 真正的 `_socketGetFd`（ELF `0xdc46f0`）与 `sys/iosupport.h:78` 均为 `const devoptab_t *devoptab_list[]`，通过数组基址直接索引一次即得 `devoptab_t*`，再 `ldr [x0]` 取 `->name`。9008 直接 `#include <sys/iosupport.h>` 使用官方 `__handle`/`__get_handle`/`devoptab_list`/`STD_MAX`，消除了手写 ABI 与类型声明。9007 在第一个入向包（ICE 检查包）就死，因此 9007 的 `bsdRecvMMsg` 从未成功返回过媒体批，之前基于 9007 吞吐的任何推断都不成立。
2. **上游 Moonlight-Switch 接收方式与本项目的差异**（上游基线：`XITRIX/Moonlight-Switch` `5a53717d001ef2d42b1fc67911e59cb5956e6e7e`，子模块 `moonlight-common-c` `0f8d8f8a8ea174920790dfd46185483ccbe87a3a`）：

| 维度 | 上游 Moonlight-Switch | LevelUp-NX（9008） | 证据位置与结论属性 |
|---|---|---|---|
| 收包调用 | 每包一次 `recvfrom`，无 mmsg 批收 | MMSG32 `bsdRecvMMsg`（≤32 包/IPC，`rx-single.flag` 切回逐包） | 上游 `VideoStream.c:85-247`；代码事实 |
| 内核缓冲池 `udp_rx_buf_size` | **1 MiB → 512 KiB → 256 KiB** 候选 + 4 socket loopback `udpProbe` 实测降级（XITRIX/borealis `f1d672b9`） | 默认 **`0xA500`（42,240 B）** 未改（Borealis `ecd896f0`，`sb_efficiency=8`）；libjuice `SO_RCVBUF` 请求 1 MiB | 上游注释明确“服务可接受更大 cap 但底层 backing 未必够”；代码差异已核实，对本项目疗效**未证实** |
| socket 阻塞与 `poll` | 阻塞 + `SO_RCVTIMEO=100ms`，正常 `useSelect=false` 排空不插 `poll()` | 非阻塞 FIONBIO + 每轮 `poll()` 同步 IPC | `PlatformSockets.c:186-236,296-301`、`udp.c:86-90`、`conn_poll.c`；代码事实 |
| 循环内每包工作 | 可选 AES-GCM + O(1) `RtpvAddPacket` 链表入队 | `agent_conn_recv`（ICE/DTLS/SRTP/libdatachannel 链）同步跑在收包循环 | 代码事实；耗时占比看 `[RX3] agentRecvUs` |
| 收包优先级/核 | pthread 默认 `0x3B`(59)，ideal core=core 1（保留全 mask） | juice poll `prio=0x26`(38)，独占绑 core 1 | `PlatformStuff.c:88-90,114-117`；我们配置已比上游更激进 |
| 解码解耦/反压 | 独立 `VideoDec`；`decodeUnitQueue` 容量 15，满即非阻塞拒绝并清队列请求 IDR | WebRTC 回调 + 自研 jitter/AV 队列 | `VideoDepacketizer.c:90,533-563`；上游模型不反压 `VideoRecv` |

   - **为什么上游纯逐包 `recvfrom` 也能 30M+ 不卡**：上游把「单包 IPC 之外的杂务」（每轮 `poll` IPC、循环内 ICE/SRTP 处理链）拿掉了，并用 **1 MiB 内核缓冲池**吸收关键帧突发与几十毫秒级的线程抢占抖动。单看 280 µs/包，纯逐包上限约 3570 pkt/s，30 Mbps（~3300 pkt/s）已占 ~92%，上游之所以能站住，靠的是突发不溢出 + 循环内工作极短，而不是它的 `recvfrom` 本身比 280 µs 快。
   - **本项目下一步含义**：9008 先让 MMSG32 真正跑起来验证批收摊薄效果；若批收摊销已很低但仍丢包，则优先单变量测试上游 `udp_rx_buf_size` 大缓冲池方案（移植 `f1d672b9` 思路时须保留 XITRIX/borealis Apache-2.0 版权/许可证声明并注明基点 commit `f1d672b9d9bb644feddd230ce4313abfd8f49484`，只参考接口流程并独立实现或按许可证保留声明），不要再去盲目提高线程优先级。

---

## 4. 各轮实验与证据总表

| 轮次/包 | 来源与版本控制状态 | 单轮变量 | 真机关键指标 | 结论 |
|---|---|---|---|---|
| 正式 `v0.4.22` | `2623505`（main 历史 #20） | 回滚到 0.4.19 核心 | 能进游戏和退出，1080p 高码率仍卡 | 不是最近节能/精简补丁单独造成 |
| `v0.4.9001` | 本地 `6ae3c2d`，不推送 | 重构分支 + 原生 TLS 探针 | 首包 Data Abort（模块前缀 `8FA51E8CBF3DE3BA`，PC `__wrap_recvfrom`） | 原生 `thread_local` 探针永久禁用 |
| `v0.4.9002` | 本地 `fd11d02`，与 `df7e5f8` (#23) 同源 | 原子时间戳替代 TLS；1020→1581→1020 | A(1020) 25.54 Mbps/47.5 fps/lost 4527；B(1581) 27.63 Mbps/60 fps/lost 0；C(回1020) 23.71 Mbps/4.6 fps/lost 16115 | 频率敏感确立；B/C 边界与切频混合窗需谨慎归因 |
| `v0.4.9003` | `49b2e64`，合并 #24 `6572846`，main 文档 #27 `f149835` | RX2/RX3/RX-PRE 分段探针 + `rx_report.py` | A 段 24.15 Mbps/37.8 fps，首丢包时 RTC 仅 3.3 Mbps 或爬升后，`roundBusy` 335–400 ms，`agentRecv` p95 32–64 µs；poll 线程 `prio=59` 未绑核 | 锁定耗时在收包循环的 syscall/调度而非 SRTP/锁/组帧 |
| `v0.4.9004` | `88d9867`，合并 #25 `e5d5bcc` | libnx `recvmmsg` 每次 8 包 | A 7 窗平均 8.70 Mbps、**1.9 fps**、RTT 最高 **5407 ms**、lost **130,821**、NACK 序号 **219,904**；`recvUs` 均值 361–514 µs，`nackSend` 均值 ~5.4 ms | 明确回归，PR #26 已回滚；不重做 libnx 封装 |
| `v0.4.9005` | `3dc829d` + 回滚 `eabb2e7`，合并 #26 `e9f6315` | 回滚逐包收；poll prio=38、core=1（mask 0x2） | 首高码率两窗 26.54/27.12 Mbps（recv 均值 324/312 µs，RR ~74/s），RTT 139→283 ms，无 NACK 下首 19 包缺口；后六窗平均 23.48 Mbps、28.1 解码 fps | 调度提优单独不足以解决；`recvUs` 空读耗时不降 |
| `v0.4.9006` 250 ms 版 | 本地 `build/n6` `dae7906`（未推送），交付于 `dist/rx-test/9006-250ms/` | 视频 RR/REMB 250 ms 共享门控（`rtcp-legacy.flag` 切 A）；RX4/BSD 测量 | **本轮真机已测 B**：RR 实发 **3.76–3.96/s**，`recvSolo` 均值 251–289 µs 且占 97–99% 包数；首丢包前 RTT 262 ms、首 `reference broken` 于 23:29:58.904；`recvUs` 均值仍 259–308 µs，poll CPU ~5%；多次 PLI/FIR（退出前 pli=16），`avq drop/pskip` 持续上涨 | **证伪 RR 频率主因说**；坐实逐包 `bsdRecvFrom` IPC 墙钟排空瓶颈与 AV 队列丢/跳帧现象 |
| `v0.4.9006` 另一同名版 | 本地 `build/rx9006`（未推送） | ~400 ms 定时反馈 | 与 250 ms 版同名不同哈希，不可混用 | 交接时标明区分，不作为基线 |
| `v0.4.9007` | `a31d62e`（本地 tag `v0.4.9007`），分支 `perf/rx-zerocopy-mmsg-9007`，[PR #28](https://github.com/John-L-CN/levelup-switch/pull/28)（main 合并 `e0497ee`） | **零分配直调 `bsdRecvMMsg` 最多 32 包/IPC**（同二进制 `rx-single.flag` A/B），基线回 `origin/main` `f149835` 不带未合并的 250 ms 门控 | **真机失败（未收到任何媒体包）**：两次进游戏首包 Data Abort `0x4A8`，Build ID `34924ab9...` 匹配；PC `strcmp`（`+0xe95a24`），LR `conn_poll_process_udp`（`+0xd3f278`），X0=`0xd65f03c0aa0303e0`；日志停在 ICE `checking`，`mediaPkts=0` | 补丁自身 `devoptab_list` 声明错为单指针导致 `strcmp` 读函数指令字节崩溃；MMSG32 吞吐假设**完全未被检验**，9007 包禁用 |
| `v0.4.9008` | `bca5a37`（本地 tag `v0.4.9008`），[PR #29](https://github.com/John-L-CN/levelup-switch/pull/29) 合并 `af26e81` | 修 `switch_rx_raw_bsd_fd` 的 `devoptab_list[]` 声明；MMSG32 参数不变 | **真机结果分化**：`rx-single.flag` 逐包模式正常进游戏（首帧 2134 ms），但高负载 9 窗平均 21.50 Mbps、解码均值 **11.0 fps**（多窗 0 fps）、`lost` 汇总 20,529、`nack` 汇总 **108,027**、RTT 峰值 368 ms、PLI 涨到 48、首 `reference broken` 00:57:21.211；`recvUs` 均值 355–409 µs，每 5 s 仅 12–14 批且批均 ~1000 包（`roundBusy` 均值 366–415 ms），FIONREAD 积压至 **808 KB**；MMSG-on 第二轮原始日志已补证：57 s 卡首帧，`ice=0 ctl=0 rtp=0 decode=0`，MMSG 交付 99/104/104/50 包但每包长度恒 **4096 B**（`dataLen` 容量误作包长，`msgLen` 未用），STUN 在 `agent_input` 内部被丢，约 20 s 后对端停发，用户手动正常退出 | 彻底证明逐包 `recvfrom` 墙钟排空上限 ~2.7k pkt/s 是硬瓶颈，**且高负载 `poll()` 次数极少（12–14/5s）不是瓶颈**；9008 MMSG-on 卡首帧根因已定为 `v->len` 取容量 4096（非 EAGAIN 死循环在该轮已证伪）；9009 的 `effective_data_len` 修复待真机验证 |
| `v0.4.9009` | `ef59a9c`（本地 tag `v0.4.9009`），[PR #30](https://github.com/John-L-CN/levelup-switch/pull/30) 合并 `ba2a6ad` | 默认 1M/512K/256K UDP 池 + MMSG32 NO-STALL v3（`effective_data_len` 取 `msgLen`、`first-batch`、即时回退） | **真机启动即崩（两次复现，Build ID `d523f6f6…`）**：`hbloader` 与标题前端各一次均 Result `0x4A8` Data Abort，PC `Moonlight+0xe88de8`（`_fwrite_r` 读 `[NULL+0xb0]`），`X4(FILE*)=0`；`userAppInit` 早于 `__libc_init_array` 执行大池探测首个 `setsockopt`，被 `__wrap_setsockopt`（`+0x22f77c`）调 `brls::Logger`（`logOut=NULL`）捕获 | 崩溃根因是启动早期日志包装器而非 1 MiB 池本身；大池与 MMSG v3 均未进入测试，9009 包禁用 |
| `v0.4.9010` | `ab9c392`（本地 tag `v0.4.9010`），[PR #32](https://github.com/John-L-CN/levelup-switch/pull/32) 合并 `81eecc3` | `constinit` 启动门控；默认 1 MiB 池 + MMSG v3；同二进制 SD `rx-single.flag` 可切纯逐包 | **两种模式均已真机实测**：默认 MMSG-on 首帧 2.31 s 出但随后 1000 包长轮 + 62.93% 重复 NACK 导致画面/菜单卡死（超频 1581 才退出）；`rx-single.flag`（1 MiB 池 + 纯逐包）下输入/菜单恢复（循环 EMA ~4 ms、1020 正常开菜单退出），但 1581 段 >20 Mbps 7 窗 35.27 s 满 60.03 fps（`recv` 159.7 µs、`lost=0`）而 1020 段 9 窗 45.53 s 掉到 35.63 fps（`recv` 333.5 µs、`lost_delta` 7,812、PLI 3→31）。另用手柄测试日志发现 `input_packet.cpp` inner `10..11`/`12..13` 字段写反导致 `vpadId=4` 游戏手柄无响应（根因三方互证，待 9011 修复验证） | 启动门控与 `msgLen` 长度修复已证实；**MMSG32 吞吐摊薄、1 MiB 池单独救 1020 逐包两个单点假设均已证伪**；纯逐包可保留作基线（避免默认 MMSG 卡输入/菜单），CPU 频率对单包 IPC 墙钟影响成为新关键线索；手柄根因明确与网络瓶颈正交 |
| `v0.4.9011` | `94d70ab`（本地 tag `v0.4.9011`，仅本机不推远端），分支 `fix/rx-9011-gamepad-bytes-and-fair-cap`，PR [#35](https://github.com/John-L-CN/levelup-switch/pull/35)，squash 合并 `ccedc9b`（9011 真机结果回写 PR [#37](https://github.com/John-L-CN/levelup-switch/pull/37)，squash `758c2c7`） | ① 手柄字节序修复（inner `10..11`=vpadId、`12..13`=activeGamepadMask；调用点传掩码 1/3）；② 网络单变量候选 A：`conn_poll_process_udp` 公平上限 1000→128（`rx-cap1000.flag` 恢复 1000）；③ 默认收包收敛为纯逐包（MMSG32 改 `rx-mmsg.flag` opt-in） | **真机已测（新网络环境，两局 1020/307/1331、1080P profile=3）**：`roundBusy` 均值降到 25–54 ms、`pollRounds` 升到 92–329/5 s、输入/菜单正常（两次干净退出）；但 `recv` 仍 320–415 µs、`fion` 堆满 1 MiB 后首丢，局 1（`3f36y8jz` id=1）`lost=8,855` / 5 次 `reference broken`、局 2（`o0o3cwtg` id=4）`lost=12,949` / 11 次 `reference broken`，`decode_fps` 最低 9.2，仍卡。手柄：局 2 仍无响应，定位 `SwitchInputBridge::start()` 重置 `m_vpadId` 4→1 的第二个 bug。RTT 43–4,510 ms（新网络变差） | cap=128：**公平性/输入菜单改善已证实，1020 视频单点解已证伪**；手柄：字节序修复正确但被 `start()` 重置 bug 掩盖，待 9012 单变量修复；网络环境是叠加放大因素而非唯一原因 |
| `v0.4.9012` | `8defec2`（本地 tag `v0.4.9012`，仅本机不推远端），分支 `fix/rx-9012-preserve-vpad-id-9012`，PR [#39](https://github.com/John-L-CN/levelup-switch/pull/39)，squash 合并 `57241c5`（9012 文档回写 PR [#40](https://github.com/John-L-CN/levelup-switch/pull/40)，squash `d9e060f`） | 单变量修复：`SwitchInputBridge::start()` 不再重置 `m_vpadId`/`m_vpadId2`（保留预配 vPad ID，含 `id=4`）；`test_m4` 新增第 13 节回归；网络/探针/调度一字未改 | **已编译，待真机验证**（ON Build ID `60491ead1d66816169d38e30ccb8a26ea08d1bfc`，NRO SHA-256 `519efbf38f35460c72ffa028b4cdef80a93c25da087c7384bc803c251851c1fd`；先红 `Assertion failed: bridge.vpadId() == 4 ... line 732`，后绿 `test_m4`/`test_rx_profile` 普通+ASan、`test_m3` 全 PASSED，`tools` 3 tests OK；`ALL_9012_VERIFICATION_PASSED`） | 手柄 `id!=1` 无响应第二个 bug 的确定性修复；真机 `o0o3cwtg` id=4 恢复与 `id=1` 回归待验；1020 视频排空赤字未动 |

---

## 5. 9007 技术实现与安全性说明

### 5.1 线格式与逆向依据（无猜测成分）

对照 `C:\devkitPro\libnx\lib\libnx.a`（本机 devkitPro libnx）`aarch64-none-elf-objdump -dr` 的以下符号逐指令核对：
- `recvmmsg`：校验 `vlen` 满足 `1..32`；`_socketGetFd` 转原始 fd；调 `_mmsgInitCommon`（总数据量限制 `<= 0x80000` 即 512 KiB，缓冲按 4096 对齐分配并 `memset`）；调 `_serializeMmsg(buf, mmsg, vlen, 0)`；调 `bsdRecvMMsg(rawFd, wire, alignedSize, vlen, flags, timeout)`（`timeout == NULL` 时传 `{0,0}` 的 `timespec`）；成功条件为返回 `0 <= ret <= vlen` 后调 `_deserializeMmsg(mmsg, ret, wire, alignedSize, 1)`；`bsdRecvMMsg` 失败返回 `-1` 并设置 libnx 的 `g_bsdErrno`（BSD errno），libnx 在 `recvmmsg` 里用 `_convert_errno` 转 newlib errno。
- `_serializeMmsg`（recv 模式 `w27=0`）与 `_deserializeMmsg`：
  - 首字节固定写/跳 `8`。
  - 每条消息顺序为：`u32 nameLen` + `nameLen` 字节地址 → `u32 iovCount` + 每个 iovec 的 `(u64 dataLen + dataLen 字节数据)` → `u32 ctrlLen` + `ctrlLen` 字节控制数据 → `u32 msg_flags` → `u32 msg_len`，下一条紧接其后（无任何额外 padding 对齐）。
  - 因此无控制数据、单 iovec 时每条记录固定开销恰为 `4+4+8+4+4+4 = 28` 字节，与 `_mmsgInitCommon` 尺寸公式 `(nameLen+8) + (dataLen+8) + (ctrlLen+12)` 完全相等。
- `bsdRecvMMsg` 本身使用 `sessionmgrAttachClient` + `svcSendSyncRequest` + `sessionmgrDetachClient`（命令字 `0x1d` 区域），一次请求携带整个 `buf` 与 `size`。
- `msghdr`/`mmsghdr` 布局在目标编译器用 `_Static_assert` 编译期验证（`sizeof(msghdr)=48`、`sizeof(mmsghdr)=56` 等）；我们自写的 `rx_mmsg_wire.h` 只用 `memcpy` 读写定长整数与游标，不做结构体位域强转。

### 5.2 链接符号与 TLS 安全

- `bsdRecvMMsg`（libnx.a，`T`）、`_convert_errno`（libnx.a，`T`）、`__get_handle`（libsysbase.a，`T`）、`devoptab_list`（libsysbase.a，`D`）均已用 `nm` 核实存在且会被现有链接命令解析。
- `__get_handle` 在 libsysbase 内部只拿 `__hndl_lock` 锁查表（不访问 `TPIDR_EL0`）；我们每次批 IPC（而非每包）调用一次，且检查 `fd <= 0x3ff`、`device` 索引与 devoptab 名 `"soc"`、`fileStruct` 非空后才读取原始 BSD socket ID。
- `g_bsdErrno` 用 `extern __thread int` 声明于 `<switch/services/bsd.h>`，libjuice 按既有参数 `-mtp=soft -ftls-model=local-exec` 编译为 `bl __aarch64_read_tp`（已在 `conn_poll.o` 反汇编核实，**无任何 `tpidr_el0` 直接访问**）。
- 原始日志/SD 标志：`rx-single.flag` 用 `fopen("sdmc:/switch/levelup-nx/rx-single.flag", "rb")` 探测（libnx devoptab 路径上 `fopen` 一定可靠，避免 newlib `access()` 对 devoptab 支持差异）。

### 5.3 对后向指标与工具的影响（后续 Agent 必读）

- `tools/rx_report.py` 继续可用，`[RX]` 行格式未改；但 MMSG 开启时 `[RX] udp` 的 `n` 不再代表媒体包数（媒体不再走 `recvfrom` 包装），`[RX] empty` 也趋零。**评估接收排空请使用 `[RX2] mediaPkts/mediaBytes`、`[RX3] recvUs`、`[RX4] mmsgIpcUs/mmsgPktsPerIpcUs`**。
- 优先使用新增工具 `python tools/rx_mmsg_report.py LOG --csv out.csv --summary`：它专门适配 MMSG 与 9005/9006 各格式，计算 `media_mbps`（按 `mediaBytes` 和时间差）、`rr_per_s`、`recv_avg_us`、`mmsg_ipc_avg_us`、`mmsg_pkts_per_ipc_avg`、`empty_ipc_count/avg`、`decode_fps`、`avq_drop_per_s` 等，并单独报告 `mmsg_init_modes`（启动时是否配置了 MMSG）和 `first_reference_broken` 时间。

---

## 6. 复现构建、测试与核验命令

### 6.1 干净工作树与依赖（在独立 worktree 中执行）

```powershell
# 主仓库 Switch/ 保持不动（detached 2623505 + 用户未提交改动）
git fetch origin
git worktree list
git switch main 2>$null; git pull --ff-only origin main  # 在 main 未被 worktree 占用时；否则直接基于 origin/main 建分支
git switch -c perf/rx-<topic>-90XX origin/main
git worktree add E:\AICode\lianzidashi\levelup\Switch-90XX-work -b perf/rx-<topic>-90XX origin/main
cd E:\AICode\lianzidashi\levelup\Switch-90XX-work
git submodule update --init --recursive extern/borealis extern/moonlight-common-c extern/CImg extern/mdns
```

libjuice 重编（沿用 9005 的独立前缀与脚本参数，9007 实例）：
- 复制 `E:\AICode\lianzidashi\levelup\Switch-9005-deps` → `Switch-9007-deps`（只把 9005 目录替换路径写进复制后的 `build_libjuice.sh`）。
- 对已含 9005 补丁的 `src/libjuice` 调用 `patch_webrtc_deps.patch_libjuice_rx_mmsg(Path(...))`（或在干净上游 libjuice `b89c792` 上按 `main()` 顺序跑完整 libjuice 系列补丁）；第二次运行必须全部 `[skip]`。
- 在 devkitPro MSYS2 bash 中运行 `bash build_libjuice.sh`（参数：`-mcpu=cortex-a57+crypto -mtp=soft -ftls-model=local-exec -O2 -DNDEBUG -D__SWITCH__` 等，见 `Switch-9007-deps/build_libjuice.sh`）。若脚本末尾因管道/`grep` 返回非零但已输出 `DONE` 且 `.a` 已更新，用 `nm`/`ar t` 和对象时间戳直接复核，不要只看退出码猜测。

### 6.2 主机单测（VS x64 开发者命令提示符）

```bat
call "C:\Program Files (x86)\Microsoft Visual Studio\18\BuildTools\VC\Auxiliary\Build\vcvars64.bat"
set flags=/nologo /EHsc /std:c++20 /utf-8 /DLEVELUP_HOST_TEST /DLEVELUP_NO_RTC /Iapp\src
cl %flags% /Fo:build\ /Fe:build\rx.exe tests\test_rx_profile.cpp && build\rx.exe
rem 可选但推荐（内存安全模糊验证）：
cl %flags% /fsanitize=address /Zi /Fo:build\ /Fe:build\rx_asan.exe tests\test_rx_profile.cpp && build\rx_asan.exe
cl %flags% /Fo:build\ /Fe:build\m3.exe tests\test_m3_video_rtp.cpp app\src\levelup\h264_depacketizer.cpp app\src\levelup\video_pipeline.cpp app\src\levelup\crypto_util.cpp app\src\levelup\rtc_session.cpp && build\m3.exe
python -m unittest tools.test_rx_report tools.test_rx_mmsg_report -v
```
注意：不要定义 `NDEBUG` 跑主机测试（断言必须生效）。

### 6.3 Switch ON/OFF 交叉编译（devkitPro MSYS2）

先提交源码改动并打本地精确 tag（`v0.4.9007` 只在本地）：
```bash
export DEVKITPRO=/opt/devkitpro DEVKITA64=/opt/devkitpro/devkitA64
export PATH=/opt/devkitpro/tools/bin:/opt/devkitpro/devkitA64/bin:/opt/devkitpro/msys2/usr/bin:/usr/bin:/bin:$PATH
cd /e/AICode/lianzidashi/levelup/Switch-90XX-work
PREFIX=/e/AICode/lianzidashi/levelup/Switch-90XX-deps/switch

cmake -G "Unix Makefiles" -B build/ON -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_DEPENDS_USE_COMPILER=FALSE -DPLATFORM_SWITCH=ON -DUSE_DEKO3D=ON \
  -DLEVELUP_ENABLE_WEBRTC=ON -DLEVELUP_RX_PROFILE=ON -DLEVELUP_SWITCH_DEPS_PREFIX=$PREFIX
make -C build/ON LevelUp-NX.nro -j4

cmake -G "Unix Makefiles" -B build/OFF -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_DEPENDS_USE_COMPILER=FALSE -DPLATFORM_SWITCH=ON -DUSE_DEKO3D=ON \
  -DLEVELUP_ENABLE_WEBRTC=ON -DLEVELUP_RX_PROFILE=OFF -DLEVELUP_SWITCH_DEPS_PREFIX=$PREFIX
make -C build/OFF LevelUp-NX.nro -j4

# 用位置参数收集（本分支 collect_release.py 不支持 --artifacts/--output 选项）
python scripts/ci/collect_release.py v0.4.9007 build/ON ../../dist/rx-test/9007-mmsg32
```

### 6.4 交付前静态核验清单

1. `build/ON/LevelUp-NX.nro`：偏移 `0x10` 为 `NRO0`；`0x18` 指向 ASET；NACP 区与 `Moonlight.nacp` 一致；NACP 版本字段为 `0.4.9007`，数据区包含字符串 `0.4.9007`。
2. ELF `readelf -n` 的 GNU Build ID 等于 NRO 头偏移 `64..96` 处 32 字节 Build ID（NRO 直接内嵌）。ELF 的 SHA-256 与交付 `.nro` 的 SHA-256 记录到 `verification.json`；**匹配 ELF 放 `dist/rx-test/9007-mmsg32/symbols-v0.4.9007/` 留电脑备崩溃定位，不要拷进 SD 或 Release**。
3. ON ELF `nm` 有 `T switch_rx_probe` 与三个链接包装符号；`objdump -d --disassemble=conn_poll_process_udp` 显示 `bl bsdRecvMMsg`，同时保留回退路径（`conn_poll_recv_udp` / `recvfrom`），无 `recvmmsg` 调用、无 `tpidr_el0`；`__wrap_recvfrom` 与 `VideoPipeline::pushRtp` 无 `tpidr_el0`。
4. ON ELF 含字符串 `SWITCH-RX-MMSG32`、`[RX4]`、`[RX2]`、`[RX3]`。
5. OFF ELF/ NRO：无 `T switch_rx_probe`（弱未定义 `w` 不属定义）、无 `__wrap_bsdSendTo`/`__wrap_recvfrom` 定义，NRO 数据无 `[RX2]`/`[RX3]`/`[RX4]`；OFF 的 NACP/APP 版本为 `0.4.22`（见 §1.2 说明，属预期）。
6. 依赖隔离核对：`Switch-9007-deps/switch/lib` 下除 `libjuice.a` 外的静态库与 `Switch-9005-deps/switch/lib` 对应文件 SHA-256 一致；补丁脚本在干净上游 libjuice `b89c792` 上全流程可跑且幂等。

---

## 7. 9009 真机判读与下一轮决策树（按证据选，不乱叠加）

拿到新日志后先跑两个离线脚本，并按下表定位（详细 A/B 方法见 `docs/rx-round-handoff.md`）：

0. **先看版本、UDP 池和是否发生自动回退**：`[BOOT] version=0.4.9009`、`[BOOT] udp pool size=1048576 mode=1`（默认应为 1 MiB）、`SWITCH-RX-MMSG32 init enabled=1 ... ver=3`，以及仅一行的 `SWITCH-RX-MMSG32 first-batch ...`。若看到 `disable -> legacy recvfrom reason=<1..5>`，说明 MMSG 已自动回退且 `[RX4] mmsgMode` 应为 `0`，游戏仍应正常进入；记录 `reason`/`detail` 用于定案。
1. **先看 MMSG32 是否真的生效**：`mmsg_init_modes` 是否为 `[1]`、`[RX4] mmsgMode` 是否为 `1`、`mmsg_pkts_per_ipc_avg` 是否显著大于 1（高负载下预期 10–32）。
   - 若 `mmsg_init_modes` 为 `[0]`：检查 SD 上是否误留了 `rx-single.flag` 或路径不对。
2. **看摊销每包 IPC 墙钟是否下降**：`mmsg_ipc_avg_us / mmsg_pkts_per_ipc_avg`（同时 `[RX3] recv_avg_us` 就是摊销每包均值）。
   - **若摊销每包降到 <60 µs 且 `round_busy_avg_us` 降到毫秒级、1000 包顶格大幅减少**：
     - 接收排空瓶颈已被解决。若首 `reference broken` 消失、`avq_drop_per_s` 接近 0、5 分钟主观流畅且呈现达标 → 进入验收确认与 OFF 正式化讨论（届时才评估是否把 MMSG 默认推广到非诊断构建并补独立开关/测试，不能未验收直接改正式默认）。
     - 若接收指标已好但仍卡/掉帧：转向**呈现/解码与参考链**排查——在下一独立实验里测 `DKVideoRenderer` 实际呈现间隔（在渲染提交处统计相邻帧间隔直方图与 `>33 ms/>50 ms` 计数）、NVDEC `decodeQ`/`decUs` 长尾与 `avq` 排队参数（`qwaitUs` 30–60 ms 偏大），或检查为什么 `Perf fps` 是估计值而非真实呈现。不要在渲染链实验里回退已见效的接收修复。
     - 若只是偶发缺口后 NACK 放大明显（`repeatedNack` 占比高）：下一轮可单变量移植 NACK 批间隔 15 ms + 单序号 40 ms 冷却 + 单批最多 32 个（参考 `refactor/rtcp-rtt-nack` 局部逻辑或此前 `GEMINI_TASK` 的 Test 8/9 用例），先离线回放环绕/迟到/IDR 再真机 A/B。注意 main `f149835` 当前仍是 **5 ms 无冷却**，不要误以为冷却已经在 main 上。
   - **若 `mmsg_ipc_avg_us` 本身很大（例如一批 32 包仍要 8–10 ms）或 `otherErr` 非零**：
     - 看 `mmsg_last_errno`（newlib errno）与 `SWITCH-RX-MMSG32 init` 行；检查是否某些时刻 `n` 很小（平均 `mmsg_pkts_per_ipc_avg` 低说明到达本身就稀或队列已空，不是批收无效，要结合当时 `media_mbps` 看）。
     - 若大批 `bsdRecvMMsg` 单次 IPC 耗时异常长：考虑一次 `poll` 唤醒只取 1 批固定小批量（如 `vlen=8`）对比 `vlen=32`，或在局域网固定包长/固定节奏 UDP 基准（无反馈/模拟反馈/完整 WebRTC 三组）测出 Horizon `bsd` 的批大小—延迟曲线。
3. **回退纪律**：任何实验出现闪退、黑屏/有声音无画面、音频持续 PLC/trim、输入延迟明显恶化或服务端码率被压低，立即停用该实验（用同包 `rx-single.flag` 或拷回 9005/正式 0.4.22），保留原始日志与匹配 ELF，先写交接文档记录失败证据再做下一轮，不要在坏基线上继续叠补丁。

- **若摊销每包 IPC 已低但仍有首丢/RTT 抬升/丢包**：优先检查 `udp_rx_buf_size` 内核缓冲池差异（上游 1 MiB 池 vs 本机 `0xA500`）作为 9009 单变量候选，并同时核对 `[RX3] agentRecvUs`（批内逐包 `agent_conn_recv` 耗时）与 `pollWaitUs`。若 `agentRecvUs` 高，说明批内处理链本身占了排空间隙，应先针对批内处理或批大小单变量优化，而非再叠 NACK/优先级改动。

---

## 8. 产物、证据与隐私位置索引（本机）

- Git 内权威文档：
  - `docs/rx-stutter-complete-solution.md`（本文）
  - `docs/rx-round-handoff.md`（滚动交接与铁律）
  - `docs/rx-diagnostics-9003-9005.md`（9003–9005 原始交接记录）
- 本地测试与真机证据（不入 Git，勿外传）：
  - `Switch/dist/rx-test/`：各轮 `.nro`（注意同名 9006）、`9007-mmsg32/`（9007 崩溃包留档勿测）、`9008-mmsg-devop-fix/`（9008 留档，逐包能进但卡、MMSG 卡首帧）、`9009-upstream-pool-mmsg-safe/`（9009 当前首选包、`symbols-v0.4.9009/`、`verification.json` 与说明）、`RX-ROUNDS.md`。
  - `E:\AICode\lianzidashi\levelup\handoff-9003\`：
    - 原始任务书与历史 CSV/ELF/PR 草稿；
    - `9006-250ms-run1.log`（本轮用户提供的 9006 B/250ms 原始日志持久副本，83,413 B，2026-12-24 23:28:53–23:32:01）；
    - `9006-250ms-mmsg-windows.csv`、`9006-250ms-rx.csv`（9006 离线分析输出）；
    - 9007 崩溃证据持久副本：`levelup-latest-error.log`（14,243 B）、Atmosphère 报告 `01798215174_05fcc94744bbb000.log` 与 `01798215158_05fcc94744bbb000.log`，及 `9007-error-windows.csv` / `9007-error-mmsg.csv`；
    - `9003-run1.log`、`9004-run1.log`、`9005-log9-rx.csv` 等既往真机证据。
  - 独立构建与依赖目录（本机）：
    - 9005 依赖源：`E:\AICode\lianzidashi\levelup\Switch-9005-deps`（9005 已打补丁 libjuice 源码与静态库）
    - 9007 独立依赖：`E:\AICode\lianzidashi\levelup\Switch-9007-deps`（重编了含 MMSG32 的 `libjuice.a`）
    - 9007 独立 worktree：`E:\AICode\lianzidashi\levelup\Switch-9007-work`（分支 `perf/rx-zerocopy-mmsg-9007`，本地 tag `v0.4.9007`）
    - 9008 独立依赖：`E:\AICode\lianzidashi\levelup\Switch-9008-deps`（复制自 9005，重编了修好 `devoptab_list` 的 MMSG32 `libjuice.a`）
    - 9008 独立 worktree：`E:\AICode\lianzidashi\levelup\Switch-9008-work`（本地 tag `v0.4.9008`）
    - 9008 真机日志持久副本与 CSV：`handoff-9003\9008-user-run-levelup.log`、`9008-user-run-rx.csv`、`9008-user-run-mmsg.csv`（只含 `rx-single.flag` 逐包段）
    - 9009 独立依赖：`E:\AICode\lianzidashi\levelup\Switch-9009-deps`（重编 MMSG32 NO-STALL v3 `libjuice.a`）
    - 9009 独立 worktree：`E:\AICode\lianzidashi\levelup\Switch-9009-work`（分支 `feat/rx-upstream-pool-mmsg-safe-9009`，本地 tag `v0.4.9009` 在 `ef59a9c`）

## 9. 开源来源与许可证说明

- `libjuice`（收包循环所在依赖）：`https://github.com/paullouisageneau/libjuice`，基点 commit `b89c792e3612faf2f12cf35bcc56857313a06be3`，许可证 **MPL-2.0**（各源文件保留原 MPL-2.0 头与链接）。本项目通过 `scripts/switch1/patch_webrtc_deps.py` 在构建源码阶段应用幂等补丁，保留所有原版权与许可证声明。
- `libdatachannel`：`https://github.com/paullouisageneau/libdatachannel`，基点 `2afeedc70878043bcd59d2d726e1476824f687c3`，许可证 MPL-2.0（本轮未改）。
- 上游参考与改编来源：`XITRIX/Moonlight-Switch`（`https://github.com/XITRIX/Moonlight-Switch`，参考 commit `5a53717d001ef2d42b1fc67911e59cb5956e6e7e`）、`moonlight-common-c`（commit `0f8d8f8a8ea174920790dfd46185483ccbe87a3a`，**GPLv3**；9009 仅对照阅读，未复制其代码进收包实现）、`XITRIX/borealis`（`https://github.com/XITRIX/borealis`，`switch_wrapper.c` commit `f1d672b9d9bb644feddd230ce4313abfd8f49484`，许可证 **Apache-2.0**，版权 natinusala / WerWolv / p-sam）。**9009 的 `scripts/patch_borealis_udp_pool.py` 改编移植了其 `udpLoopback`/`udpProbe`/`socketInitializeLargeUdp` 流程**：保留目标文件原版权头与 Apache-2.0 许可声明，在新补丁代码注释和脚本 docstring 中注明来源仓库、commit、许可证与修改点（增加 SD `udp-pool-default.flag` 分支与状态访问器），符合 Apache-2.0 第 4 条再分发/衍生声明要求。
- `libnx`：`https://github.com/switchbrew/libnx`（服务接口 `bsdRecvMMsg`、BSD 错误码语义、`_socketGetFd`/`bsd` 行为参照；不同文件采用 libnx ISC 或 newlib BSD-3-Clause 声明，详见各上游文件头），`devkitPro libsysbase`（devoptab 句柄表符号）。`rx_mmsg_wire.h` 为按观测到的线格式独立实现的纯 C 编解码器，未复制上游函数体代码，并在文件头注明参考来源与格式规格。
- Borealis：`https://github.com/XITRIX/borealis`（Apache-2.0）。9009 通过 `extern/CMakeLists.txt` 配置期幂等补丁修改工作区 `switch_wrapper.c` 的 socket 初始化（子模块 gitlink 固定 commit 未变，与既有 `patch_borealis_rumble.py`/`patch_borealis_audio.py` 机制一致）。
