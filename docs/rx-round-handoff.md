# LevelUp-NX 1080P 卡顿逐轮交接文档（滚动更新）

本文件是 **Switch 1 1080P 卡顿排查链路的唯一权威滚动交接**。`docs/rx-stutter-complete-solution.md` 保存完整根因、原理与全轮次总结；本文件保存当前首选包状态、后续 Agent 规矩与逐轮追加记录。

> **配套本地资料**（不入 Git，仅本机）：`Switch/dist/rx-test/`（各轮 NRO 与测试说明）、`E:\AICode\lianzidashi\levelup\handoff-9003\`（原始日志、CSV、ELF 与任务书原件）。本地 `Switch/AGENTS.md` 已加入指向本文件的强制规矩，换会话后请先读本文件再动手。

---

## 0. 当前状态速览（每轮必须更新此块）

- **最新交接时间**：2026-12-25（9008 轮：修 9007 首包崩溃）。
- **当前首选真机测试包**：`LevelUp-NX-v0.4.9008.nro`（诊断 RX PROFILE=ON 构建，修复 `devoptab_list[]` 声明错误后真正可运行的 MMSG32 批收包）。
  - 交付路径：`Switch/dist/rx-test/9008-mmsg-devop-fix/LevelUp-NX-v0.4.9008.nro`（同目录 `symbols-v0.4.9008/` 内有匹配 ELF 与 `verification.json`）。
  - 本地构建提交/tag：`bca5a37f221bfd02b52f33019634e0d794d0fda2` / 本地 tag `v0.4.9008`（**不推送 tag**）；分支 `fix/rx-mmsg-devoptab-9008`，[PR #29](https://github.com/John-L-CN/levelup-switch/pull/29)；基线 `origin/main` = `e0497ee`（9007 MMSG32 已合入，但带首包崩溃 bug，已被本包取代）。
  - Build ID：`68fad779b76d4230a0d5a98be0d686fd049337c7`；NRO 21,520,265 B，SHA-256 `88448d8fe69e467557da831925b29ee5d45b017d5bfd9b579ec82d2f8bc4bafb`；NACP/APP 版本 `0.4.9008`。
  - **真机验证状态：已编译并完成主机/静态核验，待用户真机验证（第一步先验证能正常进游戏、不再 2168-0002 崩溃，再看 MMSG32 吞吐）。** 尚未宣称达成 1020 MHz 最终流畅门槛。
- **9007 包明确禁用**：`v0.4.9007`（Build ID `34924ab9...`）已两次真机复现一进游戏首个入向 UDP 包即 Data Abort `0x4A8 (2168-0002)`，根因是 `switch_rx_raw_bsd_fd` 把指针数组 `devoptab_list` 错声明为 `extern void *devoptab_list` 导致 `strcmp` 读机器码地址 `0xd65f03c0aa0303e0`，MMSG 实际收到 0 个媒体包。不要再拷 9007 包测试。
- **同包 A/B 回退方式**：在 SD 卡新建空文件 `sdmc:/switch/levelup-nx/rx-single.flag` 后重启客户端，即切换为同一二进制的旧逐包 `recvfrom` 路径（日志自检 `[RX4] mmsgMode=0` 且启动日志 `SWITCH-RX-MMSG32 init enabled=0`）；删除该文件后重启恢复 MMSG32（`[RX4] mmsgMode=1`）。OFF 普通构建运行时恒走旧逐包路径。
- **回退基线包**：`dist/rx-test/LevelUp-NX-v0.4.9005.nro`（逐包收 + prio38/core1，已知可进游戏）或本包加 `rx-single.flag`；9004 明确回归禁用；`dist/rx-test/LevelUp-NX-v0.4.9006.nro` 与 `9006-250ms/` 目录里的同名包是两个不同的本地实验，**不可混用 ELF**。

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
5. **libsysbase 的 `devoptab_list` 是 `const devoptab_t *[]` 指针数组（`sys/iosupport.h`，`STD_MAX=35`），禁止声明成 `extern void *devoptab_list;` 再强转索引**：C 链接器不校验对象尺寸/类型，错声明能链接通过但一跑就读进结构体函数字段并把机器码当 `name` 传给 `strcmp`（9007 首包崩溃根因）。优先直接 `#include <sys/iosupport.h>` 用官方 `__handle`、`__get_handle` 和 `devoptab_list[h->device]`；凡改动 devoptab/fd 转换代码，必须反汇编核对「数组基址 + index*8 单次 `ldr` 后再 `ldr name`」，并用 host mock 测试实跑。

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

### 9007 真机结果回写（2026-12-25 追加，更正原“待真机验证”状态）

- 输入证据（已持久化到 `E:\AICode\lianzidashi\levelup\handoff-9003\`，禁止上传 GitHub）：
  - `levelup.log` 原件持久副本 `levelup-latest-error.log`（14,243 B）：启动 `00:12:46` 版本 `0.4.9007`，`00:12:54.176` 打印 `SWITCH-RX-MMSG32 init enabled=1 wireBytes=139264 flag=rx-single.flag`，`00:12:54.331` 最后一条为 `ICE state: checking` / `PC state: connecting`；唯一一个 `[RX]` 窗口 `mediaPkts=0`、`decode=0`、`mmsgIpcUs=0`。`tools/rx_report.py` 与 `tools/rx_mmsg_report.py` 输出 CSV：`9007-error-windows.csv`、`9007-error-mmsg.csv`（均因首包即崩，无有效流窗口）。
  - 两份 Atmosphère 崩溃报告：`01798215174_05fcc94744bbb000.log`、`01798215158_05fcc94744bbb000.log`（文件名即 `sdmc:/atmosphere/crash_reports/` 原名）。两份均为 `Result 0x4A8 (2168-0002)` / `Data Abort`，Module Id `34924AB941841762539B8E8669D37C16B26CBBE3...` 与 9007 匹配 ELF Build ID `34924ab941841762539b8e8669d37c16b26cbbe3` 完全一致，且**两次崩溃线程 PC/LR/栈回溯完全相同**：
    - PC `Moonlight + 0xe95a24` → `addr2line` = `strcmp`，崩溃指令 `e95a24: ldr x2, [x0], #8`；
    - LR `Moonlight + 0xd3f278` → `conn_poll_process_udp`（`0xd3f274 bl strcmp` 之后）；
    - 返回链 `0xd3ffd8`（`conn_poll_process`）→ `0xd401dc`（`conn_poll_run`）→ `0xd40444`（`conn_thread_entry`）→ `0xdc1e04`（`__thread_entry`）→ `0xdab258`（`_EntryWrap`），确证崩在 libjuice 收包线程。
    - `X[00]` 寄存器 = `0xd65f03c0aa0303e0`（小端字节即指令 `aa0303e0` = `mov x0, x3` 与 `d65f03c0` = `ret`），`strcmp` 拿这段代码字节当字符串地址去读，立即触发 Data Abort。
- 根因闭环（已证实）：
  - 9007 `scripts/switch1/patch_webrtc_deps.py` 写 `extern void *devoptab_list;` 和 `((void **)devoptab_list)[h->device]`。真实符号在 libsysbase `sys/iosupport.h:78` 是 `extern const devoptab_t *devoptab_list[];`，在 ELF 中地址 `0x13a81d0`、符号尺寸 `0x118`（35 个 8 字节指针），GOT 项 `0x1380a80` 内容正是 `0x13a81d0`（`_socketGetFd` 在 `0xdc470c–0xdc4724` 通过 GOT 取数组基址后直接 `ldr x0, [x0, x1, lsl #3]` 索引 `devoptab_list[device]`）。
  - 错声明下，编译器先从 `&devoptab_list` 读出 `devoptab_list[0]` 的指针值（一个 `devoptab_t` 结构体地址），再按 `h->device` 索引**该结构体内部的函数字段**（函数指针），再解引用取 `.name` 读到函数入口的前 8 字节机器码 `0xd65f03c0aa0303e0`，最后 `strcmp` 读该野指针崩溃。
  - 崩溃发生在 MMSG 收到**第一个入向 UDP 包**解析 raw fd 之前，所以 9007 的 `bsdRecvMMsg` **一次都没执行成功过**（0 媒体包）。9007 真机状态既不是“流畅”也不是“MMSG 性能不达标”，而是**启动即崩的代码缺陷，吞吐假设完全未被真机检验**。

### 9008 · 修复 MMSG32 `devoptab_list[]` 声明错误的首包 `strcmp` 崩溃（附上游 Moonlight 对照）

- 日期：2026-12-25。
- 版本 / 本地 tag / 源码 commit / 合并 PR：
  - 本地 tag `v0.4.9008`（不推远端 tag、不发 OTA、不动正式 Release），指向源码提交 `bca5a37f221bfd02b52f33019634e0d794d0fda2`；分支 `fix/rx-mmsg-devoptab-9008`，PR [#29](https://github.com/John-L-CN/levelup-switch/pull/29)（squash 合并 commit 见 PR 页与本地 `RX-ROUNDS.md` 回写）。NACP/APP 版本 ON = `0.4.9008`，OFF = `0.4.22`（既有 CMake 非 PROFILE 分支逻辑，预期）。
- Build ID（`readelf -n`）/ NRO 字节数与 SHA-256 / 匹配 ELF 绝对路径：
  - ON Build ID `68fad779b76d4230a0d5a98be0d686fd049337c7`；NRO `21520265` B；NRO SHA-256 `88448d8fe69e467557da831925b29ee5d45b017d5bfd9b579ec82d2f8bc4bafb`；ELF SHA-256 `020bfb0f734f2fcde4fd7826b129ed64ada756081096576b2a6c3b0fb6d8780c`。NRO 偏移 `64..96` Build ID 与 ELF `readelf -n` 一致，NACP 与 `Moonlight.nacp` 一致。
  - 匹配 ELF（只留电脑，勿拷 SD/上传）：`E:\AICode\lianzidashi\levelup\Switch\dist\rx-test\9008-mmsg-devop-fix\symbols-v0.4.9008\LevelUp-NX-v0.4.9008.elf`；同目录 `verification.json` 已记录全部哈希。
  - OFF Build ID `5ecd0982f823631c41c9271f7c613726922c5631`，OFF NRO SHA-256 `ed08073011db8394f24b3198c0ea8e1a6026283d029f951aee9bfc405f6add85`。
- 基线 commit / 独立 worktree / 独立依赖前缀（其它 `.a` 哈希是否不变）：
  - 基线 `origin/main` `e0497ee`；独立 worktree `E:\AICode\lianzidashi\levelup\Switch-9008-work`（子模块已递归初始化：borealis、CImg、mdns、moonlight-common-c 含 enet/nanors）；未触碰主目录 `Switch/` 的用户未提交改动。注意 CMake 配置期自动给 `extern/borealis` 打既有振动/音频补丁使子模块显示 `m`，属预期，未 `git add`。
  - 独立依赖前缀 `E:\AICode\lianzidashi\levelup\Switch-9008-deps`（复制自 `Switch-9005-deps`，改 `build_libjuice.sh` 路径；在干净 9005 probe+sched `src/libjuice` 上用新 `patch_libjuice_rx_mmsg` 重新打补丁并全量清空 `libjuice-obj/*.o` 重编 `libjuice.a`）。`libjuice.a` SHA-256 `2511f3a3bc93c6a69edd325f6c25ec340592e28980fb9250501c98589be8db12`；`libdatachannel.a` `3a26cbb3275e17919288da24eaf1dec2e38f764d0dab7b5cc43bea292f47ef43`，除 `libjuice.a` 外所有 `.a` 与 9005 前缀哈希完全一致（`verification.json` `non_juice_prefix_libs_identical_to_9005: true`）。
- 本轮输入证据：见上方「9007 真机结果回写」（`levelup-latest-error.log` 与两份崩溃报告；崩溃 Build ID 精确匹配，根因已闭环证实，非猜测）。
- 本轮唯一主改动（与未改动的部分）：
  - 只改 `switch_rx_raw_bsd_fd` 相关声明/实现（`scripts/switch1/patch_webrtc_deps.py`）：删除 `extern void *devoptab_list;`、错误强转索引与手写 `switch_nx_handle_view_t`；改用 `<sys/iosupport.h>` 官方 `__handle`、`__get_handle(int)`、`devoptab_t`、`devoptab_list[]` 与 `STD_MAX`(35)；直接 `const devoptab_t *devop = devoptab_list[h->device];`，检查 `fd in [0,0x3ff]`、`h != NULL`、`fileStruct != NULL`、`device < STD_MAX`、`devop/name != NULL` 且 `strcmp(name,"soc")==0` 后返回 `*(const int *)h->fileStruct`。
  - 补丁新增 sentinel `SWITCH-RX-MMSG32-DEVOP-FIX`：已打新版补丁的目录二次运行 `[skip]`；对 9007 旧版 `SWITCH-RX-MMSG32` 文本支持原地替换 include 与 helper 升级。
  - 未改动：wire 打包/解析 `rx_mmsg_wire.h`、批大小 `vlen<=32`、139,264 B 持久 wire buffer、`rx-single.flag` A/B 与失败兜底语义、1000 包公平上限、`prio=38/core=1`、NACK/RR/PLI/IDR、解码/渲染、码率/分辨率、Borealis `switch_wrapper.c` 会话配置与正式 OFF 默认。`libjuice` MPL-2.0 版权头未动。
- 主机测试与 ON/OFF 构建核验原文：
  - `python -m unittest tools.test_rx_mmsg_patch tools.test_rx_report tools.test_rx_mmsg_report -v`：`Ran 6 tests` → `OK`。其中新增 3 项覆盖：新装补丁幂等且无旧错误声明、9007 旧文本原地升级幂等、提取补丁生成的真实 `switch_rx_raw_bsd_fd` C 代码用 MSVC `/W4 /WX` 编译并对 mock `devoptab_list[35]`/`__get_handle` 实跑（slot 7 `"soc"` 返回 54321；slot 0 `"fat"`、device 35/34/0xffffffff、NULL entry/name/fileStruct/handle、非法 fd 全返回 -1），输出 `RX_MMSG_DEVOP_HOST_TEST_PASSED`。
  - MSVC host：`test_rx_profile: ALL PASSED`（普通与 `/fsanitize=address` 均通过）；`test_m3_video_rtp: ALL PASSED`。
  - 交叉编译：`aarch64-none-elf-gcc`（同 `build_libjuice.sh` 参数外加 `-Werror`）单编 `conn_poll.c` 输出 `STRICT_WERROR_OK`（既有 ice.c/udp.c 警告不在本文件）。
  - 链接后 `Moonlight.elf` 与 `libjuice-obj/conn_poll.o` 反汇编：`conn_poll_process_udp` 含 `bsdRecvMMsg` 与 `strcmp`、不含 `recvmmsg`、无 `tpidr_el0`；`strcmp` 前指令序列为 `__get_handle` → `ldr w0,[x0]`(device) → `cmp w0,#0x22; b.hi` → 数组基址直接 `ldr x0,[x1,w0,uxtw #3]`（无自解引用）→ `ldr x0,[x0]`(`devop->name`) → `strcmp` → `bsdRecvMMsg`。`ar t libjuice.a` 仅 1 个 `conn_poll.o`，无多余 `.o` 混入。OFF 无 `switch_rx_probe` 定义与 `__wrap_*` 符号、无 `[RX2]/[RX3]/[RX4]` 字符串。完整核验末行 `ALL_9008_VERIFICATION_PASSED`。
- 真机结果：**待真机验证**。9008 尚未上机；MMSG32 批收能否把摊销每包 IPC 压到 <60 µs 并消除首丢包仍未证实。
- 上游 Moonlight-Switch 为什么 30M+ 不卡（代码级对照，区分已核实差异与未证实疗效）：
  - 上游基线：`XITRIX/Moonlight-Switch` master `5a53717d001ef2d42b1fc67911e59cb5956e6e7e`，其 `moonlight-common-c` 子模块 pin `0f8d8f8a8ea174920790dfd46185483ccbe87a3a`（与本仓库子模块同一 commit，但本仓库主串流走 libdatachannel+libjuice WebRTC，未走上游 `VideoStream` 原生 RTP 线程）。
  - **上游也是每包一次 `recvfrom`**，无 `recvmmsg`/`bsdRecvMMsg` 批收；`VideoRecv` 线程保持 pthread 默认优先级 `0x3B`(59)（比我们 juice poll 的 `0x26`=38 低），仅把 ideal core 设为 ordinal 1（core 1）且保留全 affinity mask（`moonlight-common-c/src/VideoStream.c:85-247`、`PlatformStuff.c:88-90,114-117`、`PlatformSockets.c:186-236`）。因此“上游靠更高优先级/批收才不卡”不成立。
  - **已核实的最大差异 1 — 内核 UDP 接收缓冲池 `udp_rx_buf_size`**：
    - 上游 pin 的 Borealis 是 `XITRIX/borealis` `f1d672b9d9bb644feddd230ce4313abfd8f49484`，其 `library/lib/platforms/switch/switch_wrapper.c`（Apache-2.0）在 `userAppInit()` 调 `socketInitializeLargeUdp`：按 **1 MiB (`1<<20`) → 512 KiB → 256 KiB → 默认** 候选设置 `cfg.udp_rx_buf_size`，每次 `socketInitialize` 后跑 `udpProbe`（开 4 个真实 UDP socket 设 `SO_RCVBUF`、bind、loopback 收发实测，`poll` 100 ms），失败 `socketExit()` 换下一档（`:30-127`）。原注释明确写：默认配置把 UDP 接收缓冲 cap 在 `0xA500` 远不够关键帧突发，且“服务可能接受一个更大的 cap 但仍无力在底层 backing 它”，所以必须实测。
    - 我们 Borealis `ecd896f068efe1899c09cf7b14ba548507fe7cec` 的 `switch_wrapper.c:31-44` 只设 `num_bsd_sessions=12`、`sb_efficiency=8`，`udp_rx_buf_size` 保持默认 `0xA500`（42,240 B ≈ 41.25 KiB）。libjuice `udp.c:82-83` 请求 `SO_RCVBUF=1 MiB` 且忽略返回值，9007 日志 `getsockopt` 回读 `actual=1048576`——这正好对应上游注释说的“接口回报了 cap，但 backing 不一定够”的现象，不能用 `actual=1048576` 证明内核真有 1 MiB 可用接收深度。
    - 上游 Limelight 请求 `SO_RCVBUF = 2048×(1392+16) = 2,883,584 B`（约 2.75 MiB），失败按 16 KiB 步长递减直到 ≤1 MiB 池能支持的大小（`VideoStream.c:333-335`、`PlatformSockets.c:370-408`）；`udp_rx_buf_size` 还参与 `bsdInitialize` TransferMemory 预算 `sb_efficiency × align(... + udp_rx_buf_size)`（`sb_efficiency=8` 时 0xA500 档约 4.41 MiB，1 MiB 档约 12.12 MiB）。
    - **疗效未证实**：`udp_rx_buf_size` 差异是代码事实，但“它单独能修好 LevelUp 卡顿”尚未真机 A/B 证实，且交接纪律禁止本轮顺带改 `switch_wrapper.c` 会话配置，故留作 9009 单变量候选。
  - **已核实的差异 2 — 收包循环热路径**：
    - 上游是**阻塞 socket + `SO_RCVTIMEO=100 ms`**（`VideoStream.c:102-109`、`Limelight-internal.h:91`），`useSelect=false` 时 `recvfrom` 自己阻塞睡眠，排空时**没有每轮额外 `poll()`（`bsdPoll` IPC）**；包处理只有可选 AES-GCM 解密 + O(1) 链表插入 `RtpvAddPacket`，不在收包线程上跑 ICE agent/DTLS-SRTP/通道回调。
    - 我们是非阻塞 socket（`udp.c:86-90`）+ 每轮 `poll()` IPC + 每包紧接同步 `agent_conn_recv()`（ICE/DTLS/SRTP/回调链）。9007/9008 的 MMSG 把每 32 包的接收 `bsd` IPC 合并成 1 次，但**每轮的 `poll()` 与批内 32 次 `agent_conn_recv` 仍串行在收包循环里**（由 `[RX3]` 的 `agentRecvUs` 和 `pollWaitUs` 观测）。
  - **已核实的差异 3 — 下游反压隔离**：上游解码在独立 `VideoDec` 线程，解码队列容量 **15** 个 decode unit，满即拒并清队列请求 IDR（`VideoDepacketizer.c:90,533-563`、`LinkedBlockingQueue.c:100-103`），绝不反压 `VideoRecv`；ping/loss/IDR 线程 preferred core 都放 core 0 避开收包 core 1（`PlatformStuff.c:91-109`）。
  - **算术约束**：280 µs/包的逐包 IPC 理论上限约 3570 pkt/s，上游 30 Mbps（~3300 pkt/s）已占 ~92% 单线程时间预算；上游能稳靠的是「1 MiB 池吸收微突发 + 无 poll 杂务 + 极短循环内处理」。我们的 MMSG32 批收用于突破单线程逐包 IPC 上限方向是对的，只是 9007 被 fd 转换 bug 杀死在起跑线；9008 才是真正第一次上机检验 MMSG32。
- 本轮新排除的假设 / 新证实的事实 / 仍未证实的假设：
  - 已证实：9007 进不去游戏是 `devoptab_list` 错声明引发 `strcmp` Data Abort（两份崩溃报告 + ELF Build ID + 指令字节 + 反汇编完全闭环），与码率高低无关。
  - 已证伪/更正：9007 交接中“待真机验证 MMSG32 流畅效果”从未发生——9007 连一个包都没收上来；旧结论不得沿用，以本轮回写为准。
  - 仍未证实：9008 的 MMSG32 真机吞吐/流畅度；`udp_rx_buf_size` 1 MiB 池对 LevelUp 的疗效；`agent_conn_recv` 批内串行耗时占比。
- 下一轮判读分支与步骤（给用户）：
  1. 拷 `LevelUp-NX-v0.4.9008.nro` 到 `sdmc:/switch/LevelUp-NX-v0.4.9008.nro`，确认 `sdmc:/switch/levelup-nx/rx-single.flag` **不存在**。固定 **1020/307/1331 MHz**、掌机 **1080P profile=3**、同一游戏高动态路线。
  2. 启动后核对日志：`version=0.4.9008`、`SWITCH-RX-MMSG32 init enabled=1`，**能进游戏不崩溃**，且有媒体包后 `[RX4] mmsgMode=1` 且 `mmsgIpcUs`/`mmsgPktsPerIpc` 非零。
  3. B（MMSG32 开）先跑 **≥90 秒**（最好 3 分钟高动态），**先正常退出客户端**再复制 `sdmc:/switch/levelup-nx/levelup.log` 另存为 `9008-mmsg-on.log`（每次启动会截断旧日志！）。在电脑上跑 `python tools/rx_report.py 9008-mmsg-on.log --csv 9008-rx.csv --summary` 和 `python tools/rx_mmsg_report.py 9008-mmsg-on.log --csv 9008-mmsg.csv --summary`。
  4. 同包 A/B/A：B 若仍卡，建空文件 `rx-single.flag` → 重启跑 ≥90 秒 → **退出客户端**另存日志 `9008-mmsg-off.log`（确认 `[RX4] mmsgMode=0`）→ 删 flag 复测 B。不要同时测两次却不退出客户端（日志会被截断只剩最后一段）。
  5. 决策分支：
     - 若 B 流畅：B 延长到 **5 分钟**（平均实际呈现 ≥58 FPS、无连续 1 s 冻结、无反复 `reference broken`、音频输入不回退）+ **15 分钟热稳定**和菜单/退出/二次进入/休眠唤醒。验收未达前不写“已修复”。
     - 若 B 不崩但 `mmsg` 未生效（`mmsgMode` 变成 0 或 raw fd 回退）：检查日志 `otherErr`/`lastErrno` 与 `mmsg_init_modes`，查 wire 解析或 fd 转换兜底原因。
     - 若 B 生效且摊销每包 IPC（`mmsg_ipc_avg_us / mmsg_pkts_per_ipc_avg`）已 <60 µs、`round_busy` 大降、`agentRecvUs` 也低，**但仍丢包/RTT 涨/卡**：下一轮（9009）单变量验证上游 `udp_rx_buf_size` 1 MiB→512 KiB→256 KiB 探测初始化（注明 XITRIX/borealis `f1d672b9` 与 Apache-2.0 许可证、保留原版权头；优先做成可 A/B 或独立补丁实验，不叠 MMSG 以外的第二个新变量进正式默认）。
     - 若摊销每包 IPC 已低但 `agentRecvUs` 明显升高或批内耗时吞掉收益：下一轮查 `agent_conn_recv` 批内串行处理/SRTP 或批大小（例如 vlen 对比），不要动线程优先级超 UI/解码红线。
     - 若 9008 仍崩溃：**立即建 `rx-single.flag` 用同包逐包模式验证能否进游戏**；若同包逐包也崩，回退 `dist/rx-test/LevelUp-NX-v0.4.9005.nro`。保留 `sdmc:/atmosphere/crash_reports/` 新报告与 `levelup.log`（先另存再重启！），对照本包 `symbols-v0.4.9008/LevelUp-NX-v0.4.9008.elf` 的 Build ID 与 `addr2line` 定位，不在坏基线上叠补丁。
- 产物路径、SD A/B 标志文件与回退包：
  - NRO：`E:\AICode\lianzidashi\levelup\Switch\dist\rx-test\9008-mmsg-devop-fix\LevelUp-NX-v0.4.9008.nro`（拷到 SD 保留带版本名，勿改名覆盖旧包）。
  - 匹配 ELF：`E:\AICode\lianzidashi\levelup\Switch\dist\rx-test\9008-mmsg-devop-fix\symbols-v0.4.9008\LevelUp-NX-v0.4.9008.elf`（及同目录 `verification.json`）。
  - SD A/B 标志：`sdmc:/switch/levelup-nx/rx-single.flag`（有 = 同包逐包 `mmsgMode=0`；无 = MMSG32 `mmsgMode=1`）。
  - 回退包：`dist/rx-test/LevelUp-NX-v0.4.9005.nro`（9007 包禁用；9004 禁用）。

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
