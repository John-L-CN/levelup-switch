# LevelUp-NX 1080P 卡顿逐轮交接文档（滚动更新）

本文件是 **Switch 1 1080P 卡顿排查链路的唯一权威滚动交接**。`docs/rx-stutter-complete-solution.md` 保存完整根因、原理与全轮次总结；本文件保存当前首选包状态、后续 Agent 规矩与逐轮追加记录。

> **配套本地资料**（不入 Git，仅本机）：`Switch/dist/rx-test/`（各轮 NRO 与测试说明）、`E:\AICode\lianzidashi\levelup\handoff-9003\`（原始日志、CSV、ELF 与任务书原件）。本地 `Switch/AGENTS.md` 已加入指向本文件的强制规矩，换会话后请先读本文件再动手。

---

## 0. 当前状态速览（每轮必须更新此块）

- **最新交接时间**：2026-12-24（9007 轮）。
- **当前首选真机测试包**：`LevelUp-NX-v0.4.9007.nro`（诊断 RX PROFILE=ON 构建，MMSG32 批收默认启用）。
  - 交付路径：`Switch/dist/rx-test/9007-mmsg32/LevelUp-NX-v0.4.9007.nro`（同目录 `symbols-v0.4.9007/` 内有匹配 ELF 与 `verification.json`）。
  - 本地构建提交：`a31d62e`（本地 tag `v0.4.9007`，**不推送 tag**）；分支 `perf/rx-zerocopy-mmsg-9007`，PR [#28](https://github.com/John-L-CN/levelup-switch/pull/28)；基线：`origin/main` = `f149835`（含 9005 收包线程 `prio=38/core1` 与 RX2/RX3/PRE 探针，不含未合并的 9006 两个本地 RR 实验）。
  - **真机验证状态：已编译并完成主机/静态验证，待用户真机测试。** 尚未宣称达成 1020 MHz 最终流畅门槛。
- **同包 A/B 回退方式**：在 SD 卡新建空文件 `sdmc:/switch/levelup-nx/rx-single.flag` 后重启客户端，即切换为同一二进制的旧逐包 `recvfrom` 路径（日志自检 `[RX4] mmsgMode=0` 且无 `mmsgIpcUs` 非零样本，启动日志有 `SWITCH-RX-MMSG32 init enabled=0`）；删除该文件后重启恢复 MMSG32（`[RX4] mmsgMode=1`）。OFF 普通构建不使用 MMSG32。
- **回退基线包**：`dist/rx-test/LevelUp-NX-v0.4.9005.nro`（逐包收 + prio38/core1）；9004 明确回归禁用；`dist/rx-test/LevelUp-NX-v0.4.9006.nro` 与 `9006-250ms/` 目录里的同名包是两个不同的本地实验，**不可混用 ELF**。

---

## 1. 给后续 Agent 的铁律（每轮必读、每轮必须遵守）

### 1.1 文档更新强制纪律（用户明确要求：每轮做了什么必须更新文档）

每一轮工作——无论是代码修复、诊断实验、纯日志分析，还是失败/回归/回滚——**结束前必须完成以下文档更新，缺一项视为本轮未完成**：

1. **更新本文件（`docs/rx-round-handoff.md`）**
   - 更新「§0 当前状态速览」：最新首选包、版本/tag、构建 commit、Build ID、真机验证状态、同包 A/B 开关、回退包。
   - 在「§4 逐轮追加记录」末尾**追加新轮次条目**，字段必须齐全：
     `日期 / 版本与本地 tag / 构建提交与合并 PR / Build ID 与 NRO SHA-256 / 匹配 ELF 路径 / 基线与独立 worktree 和依赖前缀 / 输入证据（日志路径与时长） / 本轮唯一主改动 / 主机测试原文结果 / ON 与 OFF 构建与静态核验 / 真机结果或“待真机验证” / 新排除的假设与仍未证实的点 / 下一轮判读条件与决策分支 / 产物路径与回退方式`。
2. **同步 `docs/rx-stutter-complete-solution.md`**
   - 若本轮证实了新根因、证伪了旧假设或改变了验收认知，更新「假设状态表」「各轮结果对照表」与根因链路，把结论归入「已证实」「已证伪」或「未证实」，不得含糊。
   - 若本轮只是测试包尚未真机验证，也要在版本记录里写明「已编译待测」，不得让旧轮次的“待测”一直挂着（例如 9005 早已实测完）。
3. **更新本地交接链（用户在本机查看和拷包的位置）**
   - 在 `Switch/dist/rx-test/RX-ROUNDS.md` 追加同样的本地轮次记录（本地绝对路径、真机原始日志副本路径、CSV 路径、SHA-256、给用户的一步拷包与标志文件说明）。
   - 历史轮次目录（如 `dist/rx-test/9006-250ms/9006-rounds.md`）保留原文件，只在末尾追加一条指向新记录与本论结果的索引/结果回写，**不改写、不删除历史条目**；旧结论有误时写「更正」并附证据。
   - 在 `dist/rx-test/` 下为本轮建独立目录或说明文件（如 `9007-mmsg32/`），不把不同构建混放进同一个裸文件名，也不覆盖旧包。
4. **原始日志处理**
   - 用户提供的 `levelup.log` 是只读证据，先复制到持久目录（`E:\AICode\lianzidashi\levelup\handoff-9003\`）再分析，不在原附件上修改。
   - 原始日志含账号 UID、内网/公网 IP 等标识，**不得提交进 Git、不得贴进公开 PR、不得放进 Release**；PR 与文档只写脱敏性能计数。
   - 每次重启客户端 `levelup.log` 会被截断：提醒用户每次测试后**退出客户端再复制日志另存**，然后跑 `python tools/rx_report.py LOG --csv ... --summary` 和 `python tools/rx_mmsg_report.py LOG --csv ... --summary`。

### 1.2 工程与 Git 规矩

- **GitHub Flow（全局最高优先级）**：分支 → Conventional Commit → `git push -u origin HEAD` → `gh pr create`（正文含 `## Summary` 与 `## Test`）→ `gh pr diff` 通读 + 本地验证原文评论 + `gh pr review --comment` 五项自审 → `gh pr merge --squash --delete-branch` → 同步 `main`。禁止直推 `main`。
- **原工作区保护**：`E:\AICode\lianzidashi\levelup\Switch` 主目录停在 detached `2623505`，有用户未提交改动（`api_client.cpp`、`lobby_activity.cpp`、`updater.cpp`、`tests/test_m2_protocol.cpp`、`extern/borealis` 与未跟踪文件）。**一律不 reset、不 checkout 覆盖、不清理、不提交这些文件。** 开发一律在独立干净 worktree（先 `git fetch origin`、`git worktree list` 确认分支未被别人占用），从最新 `origin/main` 拉分支。
- **子模块必须递归初始化**：`git submodule update --init --recursive extern/borealis extern/moonlight-common-c extern/CImg extern/mdns`。只初始化顶层会漏 `moonlight-common-c/enet` 和 `nanors`，导致 CMake 报 `add_subdirectory ... enet` 失败。Borealis 的振动/音频补丁由 `extern/CMakeLists.txt` 在配置期自动幂等打上，子模块变 `m` 是正常现象，`git add` 时只列明确文件，**禁止 `git add .`**。
- **独立依赖前缀**：复制既有前缀目录（如 `Switch-9005-deps` → `Switch-90XX-deps`）后修改 `build_libjuice.sh` 里的根目录路径再重编 libjuice。只改 libjuice 时核对 `libdatachannel.a`、`libsrtp2.a`、`libmbedtls.a` 等其它 `.a` 的 SHA-256 与源前缀完全一致。绝不覆盖共享 `Switch/build/deps` 或其它轮次的 worktree/prefix。不要在热路径实验里顺带改 Borealis 的 `switch_wrapper.c` 会话配置。
- **本地 tag 与版本号**：本地诊断 tag 用 `v0.4.90XX` 递增序列（先 `git tag -l` 和 `git ls-remote --tags origin` 查重），打本地 tag 后再跑 CMake（`LEVELUP_RX_PROFILE=ON` 在配置期用 `git describe --tags --exact-match` 把版本写进 APP_VERSION/NACP）。**900x tag 不推远端，不发布 OTA，不清理正式 Release，不把 `CMakeLists.txt:81` 的正式 `LEVELUP_VERSION` 改成 900x。** OFF 构建因为不启用 `LEVELUP_RX_PROFILE` 会沿用 `0.4.22`，这是既有 CMake 逻辑，属预期，验证 OFF 时不要误报版本号错误。
- **单变量原则**：一轮只验证一个主假设。能用同一二进制的 SD 标志文件做 A/B 就优先同包 A/B，并在日志里输出模式自检字段。回退条件不满足前不要叠加 NACK、优先级、分辨率、解码器或频率改动。
- **目标与验收红线**：默认 CPU 1020 / GPU 307 / EMC 1331 MHz、掌机 1920×1080 profile=3、高动态约 30 Mbps；不自动超频、不降画质/码率、不靠多压帧队列或关闭 NACK 换表面流畅。
  - 建议门槛：1020 MHz 高动态约 30 Mbps 连续 5 分钟，**平均实际呈现 ≥58 FPS**、无连续 ≥1 s 冻帧、无持续队列饱和、无反复 `reference broken`/等 IDR，音频（`plc`/`trim`）与输入（`poll`/`max`）无明显回退；随后 15 分钟热稳定 + 菜单/退出/二次进入/休眠唤醒。
  - **`[RX] decode=` 是窗口成功解码帧数，`[Perf] fps=` 是源/估计值，两者都不能单独证明屏幕实际呈现 FPS。** 9006 日志里 `decode` 常达 ~300/5s（≈60 fps）、`Perf fps` 为 58–60，但 `avq` 的 `drop/pskip` 仍以每秒数次持续增长，用户依然感觉卡。评估必须同时看 `avq drop/pskip/ovf/qwaitUs`、`reference broken` 次数、最长卡顿间隔和主观体验。
- **探针与崩溃安全铁律**：
  - 禁止未验证的原生 C++ `thread_local` 或直接在探针里读 `TPIDR_EL0`（9001 首包 Data Abort 根因）。libnx 的 `g_bsdErrno`/`__aarch64_read_tp` 与 `-mtp=soft` 编译参数可用；新增包装函数后必须用 `objdump` 确认 `__wrap_*` / `__wrap_bsd*` 无 `tpidr_el0` 指令。
  - 热路径禁止逐包格式化字符串、写 SD、分配堆内存或抓取包内容；新增 wire 缓冲必须一次分配、反复复用。
  - 每包保留匹配 ELF；崩溃先核对 Atmosphère 报告模块 ID 与 ELF Build ID（用 `readelf -n` 读，不要自己猜 NRO 偏移），再 `addr2line`。
  - 引用第三方实现（libnx、libjuice、libdatachannel）在注释/文档写明来源、基点 commit 与许可证，不删许可证头。

### 1.3 技术铁律（已被实验排除的路不要重走）

1. **禁止再用原生 `TPIDR_EL0` 探针 TLS**（9001 崩溃）。libjuice `threadGetCurHandle` 走 `tpidrro_el0` 是 libnx 线程句柄读取，不等同于 9001 的 `TPIDR_EL0` 栈对象访问。
2. **禁止原样重做 libnx POSIX `recvmmsg()` 热路径批收**（9004 已回归至 1.9 fps / RTT 5.4 s）。9004 失败根因是 libnx `recvmmsg()` 每次调用都 `_mmsgInitCommon` 做页对齐 `__libnx_aligned_alloc` + 全缓冲 `memset` + `_serializeMmsg` + `_deserializeMmsg` 拷贝 + `__libnx_free`。9007 是直接调用 `bsdRecvMMsg` 服务接口 + 预分配复用缓冲，**两者不是同一个东西**，核验 ELF 时要确认 `conn_poll_process_udp` 调的是 `bsdRecvMMsg` 而不是 `recvmmsg`。
3. **不要指望单纯降低 RR/REMB 频率解决首丢包**（9006-250ms B 模式已实测证伪：RR 从 9005 的 ~75/s 降到 ~3.8/s，`recvUs` 均值依旧 ~270–306 µs，仍发生首丢包与 IDR 恢复）。
4. **不要盲目提高 poll 线程优先级超过 UI/输入/解码，也不要直接放大 1000 包/轮公平上限**。当前 prio=`0x26`(38)、core=1（mask `0x2`）在 9005 已生效，先保持不变。

---

## 2. 9007 本轮设计细节与判读指南

### 2.1 9006-250ms B 真机结果（本轮输入，日志 `23:28:53`–`23:32:01`）

- 日志确认版本 `0.4.9006`，`[RX4] videoRR=B/250ms`，即 `build/n6` 的 250 ms 限频实验包（SHA-256 `2515eb05...eac5` 系列，具体以启动行核对）。
- 视频 RR 实发（按 `[RTC] alive` 的 `rr` 增量 / `t` 差）在高码率段只有 **3.76–3.96 次/s**（`vTimer` 5 次触发里大多数被 250 ms 门控跳过，`slotMiss=0`，RR/REMB 都写成功）。
- 结果：
  - 首高码率段（约 `23:29:28`–`23:29:53`）25.6–28.9 Mbps，RTT 从 35→71→88 ms，随后 `23:29:53` 窗口 RTT **262 ms**，`23:29:58.904` 首次 `reference broken (RTP seq gap (1 pkts))`，此后 `lost` 净增 992，之后又有多次缺口、PLI/FIR（到退出时 `pli=16`）与 `lost` 累计约 1850（`alive` 估计口径有回落）。
  - 所有高码率窗口 `recvUs` 均值仍 **259–308 µs**（和 9005 的 324/312 µs 同量级），`[BSD] recvSolo` 平均 **251–289 µs/包**；`recvWithTx` 只占成功读取的 **约 1–3%**（每 5 s 约 50–380 次，而 `recvSolo` 约 12,000–15,700 次）。这直接解释了为什么把发送减少 20 倍对 `recv` 几乎没影响。
  - `pollCpuUs/spanUs` 只有 **约 4.3–5.4%**（收包线程约 95% 时间在睡眠/阻塞等待，不是算力占满 CPU），`roundBusy` 均值在高负载轮次为 **17–167 ms**（单轮最大 ~373 ms），`pktsPerRound` 频繁顶满 1000。
  - 首丢包前 2.4 秒 `[RX-PRE]`：`ago=2369ms pkts=2887 batches=2 eag=0 fion=335617 recvTotalUs=966305`；`ago=1369ms pkts=2881 batches=3 eag=0 fion=759126 recvTotalUs=965097`。即**每秒约 96.5% 的墙钟时间花在 `recv` 上，而且一秒只读了两三批（约 2900 包），EAGAIN 几乎为 0，FIONREAD 还显示几十万字节未读**——接收端排空速度刚好卡在 ~2900–3200 pkt/s，而 30 Mbps（~1120–1150 B/包）需要 ~3300 pkt/s。
- **根因收敛**：每次非阻塞 `recvfrom` → `bsdRecvFrom` 都是一次 `sessionmgrAttachClient`（互斥锁+会话池位）+ `svcSendSyncRequest` + `sessionmgrDetachClient` 的同步 IPC 往返，墙钟约 **270–290 µs/包**（其中客户端 CPU 只有十几微秒）。单个收包线程因此最多排空 ~3000–3300 pkt/s，长期低于或逼近 1080p 30 Mbps 的到达速率；队列缓慢累积 → 到达抖动成 ~300 ms 周期突发 → RTP 缺口 + 解码/渲染队列突发到达引发 `avq` 持续丢/跳帧 → 用户感知“还是卡”。NACK 是丢包后的放大器，不是初始触发因素。

> **顺带核实的配置事实**：Borealis `extern/borealis/library/lib/platforms/switch/switch_wrapper.c` 的 `userAppInit()` 在 `AppletType_Application`（日志 `appletType=0`）下已把 `cfg.num_bsd_sessions` 设为 **12**、`sb_efficiency` 设为 **8**（非 libnx 默认 3/4），`udp_rx_buf_size` 为默认 `0xA500`、libjuice 再 `SO_RCVBUF` 到 1 MiB（日志实测 `actual=1048576`）。因此“BSD 会话池只有 3 个”不是本案瓶颈。

### 2.2 9007 改动（单变量：收包方式从逐包 `recvfrom` 改为直调 `bsdRecvMMsg`）

1. 新增 `app/src/levelup/rx_mmsg_wire.h`（纯 C99、无 libnx/TLS 依赖、`static inline`）：
   - 按 libnx `socket.c` 的 `_serializeMmsg`/`_deserializeMmsg` 反汇编逐指令核对出的线格式打包/解析：
     `byte0=8`；每条消息 `{ u32 nameLen, u8 name[], u32 iovCount, (u64 dataLen + data[i])*iovCount, u32 ctrlLen, u8 ctrl[], u32 flags, u32 msgLen }`，单条定长开销 28 B。
   - 常量：`vlen=32`（Horizon 上限 32），`nameCap=128`（`sockaddr_storage`），`iovCap=4096`（= libjuice `BUFFER_SIZE`），单槽预留 4252 B，总 wire 缓冲 `RX_MMSG_WIRE_SIZE = 139264 B`（34 个 4 KiB 页，总数据容量 128 KiB，远低于 `_mmsgInitCommon` 的 512 KiB 上限）。
   - 每次调用前重新写固定请求头（约几百次寄存器写，<2 µs），解析响应全部用“剩余长度比较后再推进指针”的边界检查，杜绝整数溢出/越界读。
2. `scripts/switch1/patch_webrtc_deps.py` 新增幂等补丁 `patch_libjuice_rx_mmsg`（sentinel `SWITCH-RX-MMSG32`，在 `patch_libjuice_rx_probe` 之后调用），并把 `rx_mmsg_wire.h` 复制到 libjuice `src/`：
   - `conn_impl_t` 每 socket 持有一个 `memalign(0x1000, 139264)`（newlib `<malloc.h>`，与 `free` 配对）分配的持久缓冲和 `switch_rx_mmsg` 开关；在 `conn_poll_init` 分配（非热路径），`conn_poll_cleanup` 释放。注：devkitPro newlib 不提供 `posix_memalign` 符号（首轮链接报 undefined，已改用 `memalign`）。无每次批收堆分配、无整页 `memset`、无 mmsghdr 结构序列化堆拷贝、无多余二次拷贝（只一次 `memcpy` 到原有栈 `buffer`）。
   - 原始 BSD socket fd 用 libsysbase 导出的 `__get_handle` + `devoptab_list` 解析（与 libnx 私有 `_socketGetFd` 完全相同的偏移与 `"soc"` 名称校验），**每次 32 包 IPC 只查一次**（不是每包查），编译后只走 `__aarch64_read_tp`（为 0 次原生 TLS 访问）。
   - 调用 `bsdRecvMMsg(rawFd, wire, size, want, 0, &ts{0,0})` 一次拿最多 32 个报文。`n <= 0` 视为本轮排空（`ret = -SEAGAIN`，不会因为一次非 EAGAIN 临时错误调用 `agent_conn_fail` 杀掉 ICE）。`n > 0` 时先严格解析 `n` 条记录再逐个 `agent_conn_recv`；解析异常或 raw fd/打包失败时自动停用本 socket MMSG（后续轮走原逐包 `recvfrom` 兜底），首包前失败当轮立即回退旧路径。
   - 保留 1000 包/轮公平上限、`BATCH_BEGIN`/`PACKET`/`BATCH_END` 探针事件（`recvUs` 在 MMSG 下记录**摊销到每包的 `bsdRecvMMsg` IPC 墙钟** `batchNs/n`，`agentRecv` 记录每个包真实 `agent_conn_recv` 耗时）、`rx-single.flag` 同二进制 A/B。仅 `switch_rx_probe != NULL`（即 `LEVELUP_RX_PROFILE=ON`）启用 MMSG，OFF 构建运行时恒走旧路径。
3. `app/src/levelup/rx_profile.cpp` 新增事件 6（MMSG IPC 墙钟与返回包数、EAGAIN/其它错误分类）与事件 7（模式初始化），每 5 秒输出一行 `[RX4]`（不影响 `[RX]/[RX2]/[RX3]` 字段顺序与 `tools/rx_report.py`）：
   ```
   [RX4] mmsgMode=1 mmsgIpcUs=n/p95/p99/avgUs mmsgPktsPerIpc=n/p95/p99/avg emptyIpcUs=n/p95/p99/avgUs otherErr=... lastErrno=...
   ```
   - `mmsgIpcUs` = 非空 `bsdRecvMMsg` IPC 的平均墙钟（`n` 为本次窗口非空批次数）；`mmsgPktsPerIpc` = 每批平均拿到几个报文；`emptyIpcUs` = 排空后空返回批次的次数（看它的 `n`）和平均耗时；`otherErr/lastErrno` 为转换后 newlib errno 的非 EAGAIN 错误计数与最近错误码。
4. 新增离线工具 `tools/rx_mmsg_report.py`（及单测 `tools/test_rx_mmsg_report.py`）：兼容 9005 无 `[RX4]` 和 9007 有 `[RX4]` 的日志，忽略 `[RX] udp rcvbuf...` 非采样行，正确处理紧贴时间戳的 ANSI 颜色码与 `t=123ms`/`rtt=20ms` 单位，输出每窗 `media_mbps`、`rr_per_s`、`lost_delta`、`recv_avg_us`、`mmsg_ipc_avg_us`、`mmsg_pkts_per_ipc_avg`、`round_busy_avg_us`、`decode_fps`、`avq_drop_per_s` 等 CSV。

### 2.3 9007 真机测试步骤（给用户）

1. 将 `dist/rx-test/9007-mmsg32/LevelUp-NX-v0.4.9007.nro` 拷到 SD 卡 `sdmc:/switch/LevelUp-NX-v0.4.9007.nro`（用带版本名，避免拿错）。
2. 确认 `sdmc:/switch/levelup-nx/rx-single.flag` **不存在**。固定 **1020/307/1331 MHz**、掌机 **1080P 准原生（profile=3）**、同一游戏与高动态路线。启动后日志应出现：
   - `[BOOT] version=0.4.9007`
   - `SWITCH-RX-MMSG32 init enabled=1`
   - `[RX4] mmsgMode=1 ... mmsgIpcUs` 的 `n` 与均值非零。
3. 先跑 **B（MMSG32 开启）≥ 90 秒**，最好覆盖 3 分钟以上高动态场景。结束后**先退出客户端**（日志才会完整 flush/关闭），把 `sdmc:/switch/levelup-nx/levelup.log` 复制出来另存为 `9007-mmsg-on.log`。
4. 同包 A/B/A 对照：在 `sdmc:/switch/levelup-nx/` 建空文件 `rx-single.flag` → 重启客户端跑 ≥ 90 秒 → 退出另存日志 `9007-mmsg-off.log`（确认 `[RX4] mmsgMode=0`）→ 删除 `rx-single.flag` 再跑一次 B。若 B 已明显流畅，B 段延长到 **5 分钟**，再做 **15 分钟热稳定**和菜单/声音/手柄/退出/二次进入/休眠唤醒检查。
5. 若 MMSG32 生效后仍卡，同时观察：
   - 若 B 段 `mediaPkts` 明显下降（例如远低于 ~15,000/5s）且 `otherErr` 不增：可能是服务端/网络降档或 Wi-Fi 环境差异，**不能据此宣称修好了吞吐**。
   - 若 `rr` 实发频率、`kbps` 与之前基本一致，而 `mmsg_ipc_avg_us / mmsg_pkts_per_ipc_avg` 远低于 280 µs/包、`round_busy_avg_us` 大幅下降但仍卡 → 接收排空已不再是瓶颈，下一轮应集中查渲染呈现链（`avq` 队列等待/丢帧、`DKVideoRenderer` 帧节奏、NVDEC 输出延迟与参考帧恢复策略），单变量改渲染侧。

---

## 3. 9007 构建与静态核验记录（构建后填写）

- 分支：`perf/rx-zerocopy-mmsg-9007`，worktree：`E:\AICode\lianzidashi\levelup\Switch-9007-work`（从 `origin/main` `f149835` 新建，未触碰 `Switch/` 主目录脏文件）。
- 独立依赖前缀：`E:\AICode\lianzidashi\levelup\Switch-9007-deps`（复制自 `Switch-9005-deps`，`libjuice.a` 用原 `build_libjuice.sh` 参数重编；其它 `.a` 与 9005 哈希一致）。
- 本地构建提交/tag：`a31d62e` / `v0.4.9007`（本地 tag，不推远端）。后续只追加 `tools/` 离线脚本与 `docs/` 文档提交，不改已编译源码（用 `git diff v0.4.9007 <merge> -- app extern scripts CMakeLists.txt` 验证已编译输入零差异）。
- 主机测试：
  - `test_rx_profile: ALL PASSED`（含新增 wire 打包/解析、多 iov、零长报文、IPv4/IPv6 地址长度、全长度逐字节截断、20,000 轮随机破坏+guard 字节检查；MSVC `/fsanitize=address` 复跑同样 `ALL PASSED`）。
  - `test_m3_video_rtp: ALL PASSED`。
  - `python -m unittest tools.test_rx_report tools.test_rx_mmsg_report -v`：3 项全部 OK。
  - 补丁幂等：在 9005 已补丁源码上连跑两次 `patch_libjuice_rx_mmsg`（第一次 `[ok]`，第二次 `[skip]`）；在干净上游 libjuice `b89c792` 上跑完整 `patch_libjuice` + probe + sched + mmsg 全部成功，二次复跑全部 `[skip]`，并用 `-Wall -Wextra -Werror` 严格编译 `conn_poll.c` 通过。
  - libjuice `conn_poll.o` 反汇编：调用 `bsdRecvMMsg`、`__get_handle`、`__aarch64_read_tp`、`_convert_errno`，无 `recvmmsg`、无 `tpidr_el0`；`libjuice.a` 含未定义符号 `bsdRecvMMsg`、`__get_handle`、`devoptab_list`、`_convert_errno`（均由 libnx/libsysbase 提供）和弱符号 `switch_rx_probe`。
- ON 交付包核验（tag `v0.4.9007` → commit `a31d62e`，`LEVELUP_RX_PROFILE=ON`，链接独立前缀 `Switch-9007-deps/switch`）：
  - `LevelUp-NX-v0.4.9007.nro`：21,520,265 字节，SHA-256 `79b0a93905365b6508d585f4de2b0cc2e9740561112dc9f6748823696d8425f1`。
  - 匹配 ELF：SHA-256 `a07324f0103c40bcbac4432bb28f3c4c9da2ffa8b655335a7d164237f4c25ddb`，GNU Build ID（`readelf -n`）`34924ab941841762539b8e8669d37c16b26cbbe3`，与 NRO 偏移 64..96 内嵌 Build ID 完全一致；NACP 与 APP_VERSION 均为 `0.4.9007`。
  - `verification.json` 已写入上述 ELF/库哈希；链接行确认使用 `Switch-9007-deps/switch/lib/libjuice.a` 与 `-Wl,--wrap=recvfrom/setsockopt/srtp_unprotect`。
- OFF 核验（同一 worktree `build/OFF`，`LEVELUP_RX_PROFILE=OFF`）：NACP/APP 版本 `0.4.22`（既有 CMake 非 PROFILE 分支逻辑），NRO 21,475,209 字节，SHA-256 `93534aa304b9db77f1c05120b00fcae1658eda30972b1a7e155ae3853320fdac`，Build ID `4572b1a5a6b81b6de4da6ffc9e1f1b34a524787a`；无 `T switch_rx_probe` 与 `__wrap_recvfrom/__wrap_srtp_unprotect/__wrap_setsockopt` 定义，NRO 不含 `[RX2]/[RX3]/[RX4]`/`mmsgMode` 字符串，`conn_poll_process_udp` 保留旧 `conn_poll_recv_udp`/`recvfrom` 路径（MMSG 分支因弱符号 `switch_rx_probe` 为 NULL 在运行时不进入）。
- 完整核验脚本输出末行：`ALL_9007_VERIFICATION_PASSED`；`libjuice.a` SHA-256 `fe0b23f024a81a1bfc249793b5f8108fafe24075488430c7b82a7006e8966efa`；`libdatachannel.a` 哈希 `3a26cbb3275e17919288da24eaf1dec2e38f764d0dab7b5cc43bea292f47ef43`（与 9005 前缀一致），脚本确认非 `libjuice.a` 前缀库全部与 9005 哈希相同（`non_juice_prefix_libs_identical_to_9005: true`）。

---

## 4. 逐轮历史与追加记录

### 既往轮次摘要（详细证据见 `docs/rx-diagnostics-9003-9005.md` 与 `docs/rx-stutter-complete-solution.md`）

| 轮次 | 版本 / PR / 提交 | 做了什么 | 真机结果与教训 |
|---|---|---|---|
| 9001 | 本地 `6ae3c2d` | 重构分支 + 第一版 `__wrap_recvfrom` 探针 | 首包 Data Abort 0x10（PC `__wrap_recvfrom`，`rx_profile.cpp:73`）：原生 `thread_local` 读取 `TPIDR_EL0` 不适配 libnx。禁止重蹈。 |
| 9002 | 本地 `fd11d02` / main 同源 `df7e5f8` (#23) | 去原生 TLS，用原子时间戳探针；1020→1581→1020 三段对照 | 1581 MHz 稳态 ~27.63 Mbps、60 解码 fps、lost 0；1020 段 25.54 Mbps、47.5 fps、大量重复 NACK。证明对 CPU 频率/调度敏感。 |
| 9003 | `6572846` (#24) / tag `v0.4.9003` (`49b2e64`) | P0 分段探针（libjuice 弱符号 hook、RX2/RX3/PRE）、`tools/rx_report.py` | 首丢包出现在启动爬升低码率后（首帧后 ~16s），`roundBusy` 300–400 ms，`agentRecv`/`depack`/`lock` 都只有 µs 级；`prio=59` 未绑核。 |
| 9004 | `e5d5bcc` (#25) / tag `v0.4.9004` (`88d9867`) | libnx `recvmmsg` 8 包/批实验 | 严重回归：~1.9 解码 fps、RTT 峰值 5.4 s、lost 13 万、NACK 21.99 万；每包摊销仍 361–514 µs（批调用 ~2.9 ms，源于每次 alloc+memset+序列化）。已由 #26 回滚。 |
| 9005 | `e9f6315` (#26) / tag `v0.4.9005` (`3dc829d`) | 恢复逐包 `recvfrom`，poll 线程 prio=38 (0x26)、core=1（硬亲和 mask `0x2`） | 真机确认 `prio=38 core=1 mask=0x2` 生效，首丢包推迟/有所改善但仍卡：后六窗约 23.48 Mbps、28.1 解码 fps，首丢包前 RTT 已从 46→283 ms（无 NACK）。 |
| 9006-a | 本地 `build/rx9006`（未推送） | ~400 ms 定时反馈实验（同名 `v0.4.9006` NRO 在 `dist/rx-test/` 根目录） | 与 9006-250ms 同名不同包，不可混用 ELF；非本轮基线。 |
| 9006-b | 本地 `build/n6` 分支 `perf/rtcp-9006` 提交 `dae7906`（未推送/未合并） | 视频 RR/REMB 250 ms 共享门控（SD 标志 `rtcp-legacy.flag` 切 A），新增 `[RX4]` 反馈来源、`[BSD]` `recvSolo/recvWithTx`/`pollCpuUs` | **本轮已真机验证（B/250ms）**：RR 降至 ~3.8/s，但 `recvUs` 仍 ~280 µs，`recvSolo` 占 97–99%，仍首丢包和等 IDR。证伪“RR 过密与收包竞争是主因”，暴露单包 IPC 往返瓶颈。另有一份 `9006-diagnostics.md` 的 400ms/200ms 描述属于早期未上机或另一本地分支草稿，以 `9006-250ms/` 目录交付包和实测日志为准。 |

### 9007 · 零分配直调 `bsdRecvMMsg`（MMSG32）批收

- 日期：2026-12-24。
- 改动与核验：见 §2、§3。源码 commit `a31d62e`。
- 真机结果：**待用户测试**（测试步骤与判读分支见 §2.3）。

### 下轮追加模板（复制到本节末尾填写，不要删模板）

```markdown
### 90XX · <一句话主题>

- 日期：
- 版本 / 本地 tag / 源码 commit / 合并 PR 与 squash commit：
- Build ID（readelf -n）/ NRO 字节数与 SHA-256 / 匹配 ELF 绝对路径：
- 基线 commit / 独立 worktree / 独立依赖前缀（其它 .a 哈希是否不变）：
- 本轮输入证据（原始日志持久路径、模式自检行、时长、频率/画质/场景）：
- 本轮唯一主改动（与未改动的部分）：
- 主机测试与 ON/OFF 构建核验原文（含 nm/objdump/Build ID/NACP 检查）：
- 真机结果（同口径窗口表、首缺口前后 10s 对比、RR 实发、recv 与 roundBusy、avq drop/pskip、RTT、lost、NACK、音频 PLC、输入 max、主观卡顿；未测就写“待真机验证”）：
- 本轮新排除的假设 / 新证实的事实 / 仍未证实的假设：
- 下一轮判读分支（如果 X 则做 Y，若回归则回退到哪个包）：
- 产物路径、SD A/B 标志文件与回退包：
```
