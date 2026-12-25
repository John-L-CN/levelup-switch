# LevelUp-NX 1080P 卡顿逐轮交接文档（滚动更新）

本文件是 **Switch 1 1080P 卡顿排查链路的唯一权威滚动交接**。`docs/rx-stutter-complete-solution.md` 保存完整根因、原理与全轮次总结；本文件保存当前首选包状态、后续 Agent 规矩与逐轮追加记录。

> **单页接手总览（给新 AI/开发者）**：`docs/rx-next-agent-handoff.md`（问题清单、当前 9012 包状态、下一步分支与红线速查）。

> **配套本地资料**（不入 Git，仅本机）：`Switch/dist/rx-test/`（各轮 NRO 与测试说明）、`E:\AICode\lianzidashi\levelup\handoff-9003\`（原始日志、CSV、ELF 与任务书原件）。本地 `Switch/AGENTS.md` 已加入指向本文件的强制规矩，换会话后请先读本文件再动手。

---

## 0. 当前状态速览（每轮必须更新此块）

- **最新交接时间**：2026-12-25（9012 首包：单变量修复 `SwitchInputBridge::start()` 重置预配 vPad ID 的确定性 bug——9011 手柄字节序修复保留，网络/探针/调度一字未改。**已编译，待真机验证**）。
- **当前首选测试包**：`dist/rx-test/9012-vpad-start-preserve/LevelUp-NX-v0.4.9012.nro`（本地 tag `v0.4.9012` commit `8defec214136b06daf0981aaa94af8edfb041696`，Build ID `60491ead1d66816169d38e30ccb8a26ea08d1bfc`，NRO 21,528,457 B，SHA-256 `519efbf38f35460c72ffa028b4cdef80a93c25da087c7384bc803c251851c1fd`，NACP `0.4.9012`；匹配 ELF `E:{B}AICode{B}lianzidashi{B}levelup{B}Switch{B}dist{B}rx-test{B}9012-vpad-start-preserve{B}symbols-v0.4.9012{B}LevelUp-NX-v0.4.9012.elf`，SHA-256 `1054bd9e3432ab0f2cddc42408766490b92bcaa583cb8ca20eb63345071e21bd`）。真机状态：**已编译，待真机验证**。
- **9012 唯一改动**：`app/src/levelup/switch_input_bridge.cpp` `SwitchInputBridge::start()` 不再执行 `m_vpadId.store(1)`/`m_vpadId2.store(0)`（默认值由成员初始化器提供），保留 `session_orchestrator.cpp:1001-1002` 在 `start()` 前设置的 `GameResource` 预配 vPad ID（例如 `o0o3cwtg` 的 `id=4`）；P2 预配 ID 同样不再被清零。`tests/test_m4_input_rumble.cpp` 新增回归用例（先红后绿）：`start()` 保留 P1=4/P2=5，`stop()` 释放包实际 inner `10..11` 为 `04 00`/`05 00`、mask `01 00`。未改网络（纯逐包 + cap=128 + 1 MiB 池）、`probesReady` 门控、键位表、NACK/RTCP/优先级/解码。
- **9012 真机测试重点**：默认不建任何 SD flag（`rx-cap1000.flag`/`rx-mmsg.flag`/`udp-pool-default.flag` 删掉；`rx-single.flag` 留着无妨）；固定 1020/307/1331 MHz、1080P profile=3；先测 `gameId=o0o3cwtg`/pkg=53189（日志应出现 `GameResource pre-allocated P1 vPad id=4`）确认手柄有响应，再回归一个 `id=1` 游戏（如 `3f36y8jz`/pkg=48681）；视频侧 1020 排空赤字尚未解决（9011 已证实 cap=128 只改善 `roundBusy`/`pollRounds` 与输入菜单），仍卡属预期，重点先确认手柄恢复；**先正常退出客户端再另存 levelup.log**。可在同一网络加做 1020 vs 1581 分段对照隔离网络贡献。
- **SD 标志说明（默认全部不建）**：默认纯逐包 + cap=128 + 1 MiB 池；`rx-cap1000.flag` 恢复 1000（A/B）；`rx-mmsg.flag` opt-in MMSG（已知失败，不建）；`rx-single.flag` 仍强制逐包；`udp-pool-default.flag` 不建。
- **历史包状态备注**：9007/9009 禁用；9008 MMSG-on 卡首帧、小池逐包能进但卡；9010 默认 MMSG-on 失败，9010 `rx-single` 菜单可用但 1020 卡；9011 已测（cap=128 调度/输入改善，1020 仍卡；手柄字段序修复但对 id=4 因 `start()` reset 仍无响应）；9012 待测。
- **回退基线包**：`dist/rx-test/LevelUp-NX-v0.4.9005.nro`（兜底能进游戏）或 9010 + `rx-single.flag`（仅对照）；勿裸测 9008/9010 默认 MMSG；9011 可继续作 cap=128 对照包。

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

### 9008 真机结果回写（2026-12-25 追加，更正 9008「待真机验证」状态）

- 输入证据：用户提供的 `levelup.log`（51,635 B，SHA-256 前缀 `d95be9c3`）已持久化为 `E:\AICode\lianzidashi\levelup\handoff-9003\9008-user-run-levelup.log`；离线报告 CSV：`9008-user-run-rx.csv`、`9008-user-run-mmsg.csv`（均在同目录）。
- **重要日志覆盖事实**：该日志只含一次进程会话（`00:56:44.086` 启动，`version=0.4.9008`，`00:58:14.051` 正常退出），启动行明确为 `SWITCH-RX-MMSG32 init enabled=0`、各窗 `[RX4] mmsgMode=0`，即**只保留了带 `rx-single.flag`（逐包）那一轮的日志**；无 flag 卡首帧那一轮的 `levelup.log` 已被这次启动截断覆盖。MMSG32 卡首帧的失败表现来自用户口述，无该段 `[RX4]` 原始数值，**不得在文档里编造其 `mmsgIpc` 指标**。
- `rx-single.flag`（逐包）真机结果：
  - 能正常进游戏并出首帧：`00:56:56.363 /launch OK`，`00:56:56.849 ICE state: connected`，`00:56:56.928 DTLS handshake finished` / SRTP keying material derived，`00:56:56.941 video track open`，`00:56:56.973 [NVDEC] first decoded frame delivered!`，`[Perf] first frame after apply 2134ms`。确认 9008 已彻底消除 9007 的 `strcmp` 崩溃。
  - 线程自检：`rxThread=tid=6932 prio=38 core=-1 mask=0xf`（优先级 38 生效，affinity mask 显示 `0xf` 而非早期 9005 交接写的 `0x2`，此处只记录实测事实，本轮不改优先级/绑核）。
  - 低码率热身（前 5 窗，00:56:56–00:57:16）：均值 6.12 Mbps（窗口 0.64–8.75 Mbps），`decode` ~300/5s（均值 ~59 fps），`recvUs` 均值 227–299 µs，`pollWaitUs` 均值 5.2–6.4 ms，`roundBusy` 均值 0.6–2.1 ms，`fion` 166–717 B，lost=0。
  - 码率拉升后（00:57:21 起 9 个窗口）：均值 **21.50 Mbps**（17.6–24.6 Mbps），平均解码 **11.0 fps**（其中多个整窗 `decode=0/5s`），窗口 `lost` 汇总 20,529，`nack` 汇总 **108,027**（`repeatedNack` 汇总 85,233），首个 `reference broken` 于 **00:57:21.211**（`RTP seq gap (14 pkts)`，共 5 次 warning 事件），PLI 从 0 涨到 **48**，RTT 峰值 17–368 ms。
  - 收包墙钟与排空结构（根因坐实）：
    - `recvUs` 均值高负载窗 **355–409 µs/包**（p95 2048–4096 µs）；`agentRecvUs` 均值仅 **10–11 µs**，`depack` 3–12 µs，SRTP 本身 p99 ≤32 µs，`srtpErr=0`、`recvErr=0`。
    - 每个 5 秒高负载窗 `batches=12–14`、`capHits=11–14`、`pollRounds=12–14`（**`poll()` 每 5 秒只调 12–14 次，`pollWaitUs` 均值 58–94 µs**——直接证伪「高负载下 `poll()` IPC 次数太多导致卡」的说法）；`pktsPerBatch` 均值顶格 **1000**，`roundBusyUs` 均值 **366,560–415,370 µs（约 366–415 ms/批，最大 513 ms）**，每 5 秒几乎 100% 墙钟耗在 1000 包内的 `conn_poll_recv_udp` 循环里（`recvUs` 均值 × 包数 ≈ 4.9 s / 5 s ≈ **98%**）。有效排空上限卡在 **~2,500–2,800 pkt/s**。
    - `[RX-PRE]` 首丢前队列爬升实录：`ago=3445ms pkts=2935 fion=136940` → `ago=2445ms pkts=2870 fion=433345` → `ago=1445ms pkts=2914 fion=808538`（FIONREAD 达 **808,538 B ≈ 789 KiB**，证明内核队列确实能积到几百 KB，不只是 42 KiB 口径）→ `ago=445ms pkts=1257 fion=0`（此处 fion 是每秒抽样一次的瞬时值，样本稀疏）。
    - 因果链：到达从热身 ~3–8 Mbps 突增到 ~20–24 Mbps（~2900+ pkt/s）超过 ~2700 pkt/s 排空上限 → 队列 3 秒内堆到 43–81 万字节、单批 1000 包用 ~350 ms 倾倒 → RTP 序号缺口 → `reference broken` 停 P 帧等 IDR + 每 5 ms 无冷却 NACK 风暴（每秒 1.5–1.8 万个 NACK 序号）→ RTT 升到 300–370 ms、PLI/FIR 反复 → 解码多窗归零、用户体感「特别卡」。
- MMSG32 开启（无 `rx-single.flag`）卡首帧的代码审计（具体触发条件标为**未证实**，但缺陷明确）：
  - 9008 代码 `if (n <= 0)` 把 `bsdRecvMMsg` 的**所有**负返回（包括 `EINVAL`/`EBADF` 等非 EAGAIN 硬错误）一律转成 `ret = -SEAGAIN` 并保持 `conn_impl->switch_rx_mmsg = 1` 不退出批收。非阻塞 socket 若队列里还有未读包，`poll()` 立即返回 `POLLIN` → 下一轮又调用失败的 MMSG → 永远不进旧 `recvfrom`、0 包投递，无限循环在 `conn_poll_process_udp` 内。
  - libjuice `agent_conn_recv` 源码恒为 `agent_input(...); return 0; // ignore errors`：`agent_input` 内部 `agent_find_entry_from_record` 匹配不到 `src` 或 SRTP/解析失败只内部 `JLOG` 后返回 -1，`agent_conn_recv` 仍回 0，因此 9008 的 `if (ar != 0)` 告警/断开分支形同虚设。
  - 9008 `mmsgModeConfigured` 仅在 `conn_poll_init` 的 event 7 写入一次；即使运行时把 `switch_rx_mmsg` 置 0，`[RX4] mmsgMode` 也仍打印 `1`，会误导判读。
  - 9008 载荷长度直接用 `dataLen`（iov[0] 长度）而未参考 `msg_len`：若服务端只更新其中一个字段，另一个保留初始容量 4096，就会拿错包长（多带垃圾尾或错长度导致 SRTP/RTP 处理异常）。9009 用 `rx_mmsg_effective_data_len` 双字段取较小有效值并记录 `first-batch` 原始四元组彻底消除猜测。

### 9009 · 上游大 UDP 缓冲池（默认开启）+ MMSG32 NO-STALL v3 不可卡死硬回退

- 日期：2026-12-25（用户明确要求「既然上游不存在这个问题，我们直接改成上游的做法不就好了」）。
- 版本 / 本地 tag / 源码 commit / 合并 PR：
  - 本地 tag `v0.4.9009`（不推远端 tag、不发 OTA），源码构建 commit `ef59a9c2d1bb4ed2c2f1562d21c445251425e6ac`；分支 `feat/rx-upstream-pool-mmsg-safe-9009`，[PR #30](https://github.com/John-L-CN/levelup-switch/pull/30)。ON NACP `0.4.9009`，OFF NACP `0.4.22`（预期）。
- Build ID / NRO 字节数与 SHA-256 / 匹配 ELF：
  - ON Build ID `d523f6f68a839f013ee8090f85beb3ecad048a77`；NRO `21524361` B；NRO SHA-256 `f5122ec89a004b2a0f3fc2704936c6af38460363bb05b9ecd33cc7df83c96b54`；ELF SHA-256 `646a096cd290c3f44b906f2af50c5ab14ac6f7f3e39a20f943ff90d4fa2a254d`。
  - 匹配 ELF：`E:\AICode\lianzidashi\levelup\Switch\dist\rx-test\9009-upstream-pool-mmsg-safe\symbols-v0.4.9009\LevelUp-NX-v0.4.9009.elf`（同目录 `verification.json`）。
  - OFF Build ID `dd7b1f140aad9fe5d4d46db6ae2a9e878280cef4`，OFF NRO SHA-256 `9e17aa4c31677dc1e342974c7a5d7a0508045421ed66ea35cea1dd68c5117a62`。
- 基线 / worktree / 独立依赖前缀：
  - 基线 `origin/main` `af26e81`（含 #29）；worktree `E:\AICode\lianzidashi\levelup\Switch-9009-work`（递归子模块已初始化）；依赖前缀 `E:\AICode\lianzidashi\levelup\Switch-9009-deps`（复制自 `Switch-9005-deps`，在干净 9005 probe+sched libjuice 源码上用 v3 脚本重打补丁并全量清空 `libjuice-obj` 重编 `libjuice.a`）。`libjuice.a` SHA-256 `ccd10f38a3818837b124017d3203f8710937dd574a8bd5563cab7402896e3085`，`libdatachannel.a` `3a26cbb3275e17919288da24eaf1dec2e38f764d0dab7b5cc43bea292f47ef43`，其它所有 `.a` 与 9005 哈希一致。
- 本轮输入证据：见上方 9008 回写（`9008-user-run-levelup.log` 与两份 CSV）及用户口述的 MMSG-on 卡首帧现象。
- 「直接改成上游的做法」落地范围与为什么不直接换 `VideoStream.c`：
  - **协议栈硬约束（源码/日志实证，非主观）**：LevelUp 云端走的是 **WebRTC**——本轮日志 Offer 明确为 `m=video 9 UDP/TLS/RTP/SAVPF`、带 `ice-ufrag`/DTLS fingerprint、`a=group:BUNDLE 0 1 2`、`m=application ... webrtc-datachannel`；握手日志有 `DTLS handshake finished`、`DtlsSrtpTransport::postHandshake: Deriving SRTP keying material`、`ICE state: completed`。而上游 `moonlight-common-c` 的 `VideoStream.c` 是 **Limelight 原生 RTP/UDP**（自定义 NVENC RTP 包格式、RTSP 协商、ENet 控制流、可选 AES-GCM），**没有 ICE、没有 DTLS-SRTP、不认 WebRTC SDP 信令**。把上游 `VideoStream.c` 直接替换 `rtc_session`/`libdatachannel` 会导致与 LevelUp 云端根本无法完成握手与 SRTP 解密，属于协议层不可替换，而非简单的工程麻烦。本项目视频 RTP 组包/格式也是 YTCX 自定义标记（见 `h264_depacketizer.hpp`），同样不同于 Limelight。
  - 因此正确落地「上游做法」是把上游已被真机证明的网络缓冲与收包可靠性机制完整搬进我们的 WebRTC 链路，同时保留 WebRTC 协议栈。本轮两处主改动：
    1. **上游大 UDP 池（默认开启）**：新增 `scripts/patch_borealis_udp_pool.py`，挂入 `extern/CMakeLists.txt`（`PLATFORM_SWITCH` 配置期执行，锚点不匹配非零退出并触发 CMake `FATAL_ERROR`），改编移植 `XITRIX/borealis` `f1d672b9d9bb644feddd230ce4313abfd8f49484` `switch_wrapper.c`（**Apache-2.0**；保留原文件版权头 natinusala/WerWolv/p-sam 与许可证声明，注释注明来源 commit 与修改点）：`udp_rx_buf_size` 候选 `1 MiB → 512 KiB → 256 KiB` + 4 个真实 UDP socket `SO_RCVBUF`/`bind` + loopback `poll`/`recv` 探测（`udpProbe`），失败 `socketExit()` 降档，全失败回退默认 `0xA500`；`num_bsd_sessions=12`、`sb_efficiency=8` 不变。`udp-pool-default.flag` 强制默认池供同包 A/B；状态访问器 `levelup_udp_pool_size/mode/error` 在 `main.cpp` 打一行 `[BOOT] udp pool size=... mode=... probeErr=...`（ON/OFF 均有）。改动通过配置期补丁作用于工作区 `switch_wrapper.c`（子模块 gitlink commit 不变，`m` 脏标记与既有 borealis 补丁同类）。
    2. **MMSG32 NO-STALL v3**（`patch_libjuice_rx_mmsg` 重写为干净装、禁止脏树部分覆盖；sentinel `SWITCH-RX-MMSG32-NO-STALL`）：
       - `n < 0` 区分 `convErr = _convert_errno(g_bsdErrno)`：`EAGAIN/EWOULDBLOCK` 才算排空（event 6 `d` 传 EAGAIN，记入 `mmsgEmptyIpcUs`）；任何非 EAGAIN 错误打一次 `first-error` 日志，调 `switch_rx_mmsg_disable(reason=3, convErr)` 停用并置 `runLegacy=1`、`ret=-SEAGAIN`，**同一轮内继续跑旧 `while (left--)` `recvfrom` 循环**。pack(1)、rawFd(2)、parse(4) 失败同样当轮 `runLegacy=1` 回退，绝不会调 `agent_conn_fail`。
       - **零投递看门狗**：`switch_rx_packets` 只统计真正送进 `agent_conn_recv` 的非空包；若 MMSG 启用期间一个 POLLIN 轮次投递 0 包则累计 `switch_rx_empty_rounds`，达到 **64** 轮立即停用以 `reason=5` 永久回退旧逐包（日志 `no-delivery watchdog triggered`）。
       - `switch_rx_mmsg_disable` 同时发 event 7 `b=0` 使 `mmsgModeConfigured=0`，`[RX4] mmsgMode` 从此与真实运行模式一致；日志输出 `SWITCH-RX-MMSG32 disable -> legacy recvfrom reason=<1..5> detail=<n>`。
       - 包长用 `rx_mmsg_effective_data_len(v->len, v->msgLen)`（当 `0 < msgLen < dataLen` 取 `msgLen`，否则取 `dataLen`；`msgLen=0` 不抹掉正 `dataLen`）；跳过条件要求 `pktLen>0`、`data`/`name` 非空、`pktLen<=4096`、`nameLen<=sizeof(sockaddr_storage)`。每 socket 首次拿到有效批次打 **1 行** `SWITCH-RX-MMSG32 first-batch n=... rawFd=... nameLen=... dLen=... msgLen=... effLen=... nameHex=... dataHex=...`（`nameHex`/`dataHex` 为各自前 ≤4 字节的内存值，能直接核对 `sa_len/sa_family` 与 RTP/DTLS 首字节）。
       - init 行追加 `ver=3`；`rx-single.flag` 语义不变；wire 打包/解析主体、批 32、公平上限 1000、prio=38、NACK/RTCP、解码/码率/分辨率均不改。
- 主机测试与 ON/OFF 构建核验原文：
  - `python -m unittest tools.test_rx_mmsg_patch tools.test_borealis_udp_pool tools.test_rx_report tools.test_rx_mmsg_report -v`：`Ran 8 tests` → `OK`（含 MSVC `/W4 /WX` 编译提取的真实 `switch_rx_raw_bsd_fd` 对 mock 表实跑 `RX_MMSG_DEVOP_HOST_TEST_PASSED`；5 条 `runLegacy=1` 分支/看门狗/event 7 同步源码断言；脏 MMSG 树抛 `RuntimeError` 且文件不变；pool 补丁 CRLF 幂等、保留版权/Apache-2.0、缺锚点失败不写文件）。
  - MSVC host：`test_rx_profile: ALL PASSED`（普通与 `/fsanitize=address` 均通过，新增 6 条 `rx_mmsg_effective_data_len` 断言）；`test_m3_video_rtp: ALL PASSED`。
  - 交叉 `aarch64-none-elf-gcc` `-Wall -Wextra -Werror`：`conn_poll.c` 单编 `STRICT_WERROR_OK`，`switch_wrapper.c` `-fsyntax-only` 检查 `WRAPPER_SYNTAX_WERROR_OK`；`conn_poll.o` 无 `tpidr_el0`。
  - 干净上游 libjuice `b89c792e3612faf2f12cf35bcc56857313a06be3` 跑完整补丁链 `patch_libjuice` → `rx_probe` → `rx_sched` → `rx_mmsg` 成功，二次 `rx_mmsg` 幂等跳过（`CLEAN_B89C792_FULL_CHAIN_OK`）。
  - CMake 配置日志确认 `borealis large UDP pool: already patched (crlf)`（首次为 `patched (crlf)`）；ON/OFF 完整核验（含 ELF 存在 `T levelup_udp_pool_size/mode/error`、`udp-pool-default.flag`/`udp pool size=`/`ver=3`/`first-batch`/`disable -> legacy recvfrom` 字符串、Build ID 与 NRO 头一致、`conn_poll_process_udp` 直接数组索引 `devoptab_list` 且调 `bsdRecvMMsg` 保留 `recvfrom` 兜底、OFF NACP `0.4.22` 且也含大池配置）末行 `ALL_9009_VERIFICATION_PASSED`。
- 真机结果：**待真机验证**（9009 尚未上机；不宣称已解决卡顿）。
- 本轮新证实 / 新排除 / 仍未证实的点：
  - 已证实（9008 逐包日志）：9008 `devoptab_list` 修复有效（逐包模式正常 ICE/DTLS/首帧 2.13 s）；卡顿在 `rx-single.flag` 逐包模式下仍由 `recvfrom` 355–409 µs/包的墙钟排空上限（~2.7k pkt/s）触发，**不是 `poll()` 次数多**（高负载 `poll` 仅 12–14 次/5 s，单次 pollWait 均值 ~60 µs），也不是 SRTP/锁/组帧（agentRecv 均值 ~10 µs、depack ~4 µs）；FIONREAD 积压实测达 808 KB，说明小内核队列不是唯一解释，**排空吞吐低于突发到达速率才是直接原因**。
  - 新排除/更正的旧说法：「上游不靠批收而我们必须靠 `udp_rx_buf_size` 单点解决」被过度简化——上游能站住靠大缓冲池吸收突发 + 循环内无 ICE/SRTP 杂务；而我们稳态到达包速超过逐包排空上限时，只有批收摊薄 `bsd` IPC 才能从根上抬高 pkt/s 上限（1 MiB 池负责吸突发、MMSG 负责抬高稳态排空速率，两者互补，不互相替代）。
  - 未证实：MMSG32 批收本身在 LevelUp 真机上的吞吐与流畅度（9007 首包崩、9008 MMSG 卡首帧，均未产出有效 MMSG 媒体窗口）；9008 MMSG 卡首帧究竟由非 EAGAIN `n<0` 死循环还是其它路径触发（9009 有 `first-error`/`first-batch`/`disable reason`/`mmsgMode` 同步日志可直接定案）；上游大 UDP 池对 LevelUp 的实际增益。
- 下一轮判读条件与步骤：
  1. 默认配置（**两个 flag 都不建**）：确认 `sdmc:/switch/levelup-nx/` 下既没有 `rx-single.flag` 也没有 `udp-pool-default.flag`，拷 `LevelUp-NX-v0.4.9009.nro` 到 `sdmc:/switch/`。固定 1020/307/1331 MHz、1080P profile=3，跑同一游戏 ≥90 秒（最好 3 分钟高动态），**先正常退出客户端**再复制 `levelup.log` 另存为 `9009-default.log`。
  2. 日志自检预期：`version=0.4.9009`、`[BOOT] udp pool size=1048576 mode=1 probeErr=0`（若 mode=2/3 说明内核不支持 1M 自动降档，若 mode=-1 说明误留了 `udp-pool-default.flag`）、`SWITCH-RX-MMSG32 init enabled=1 ... ver=3`，以及一行 `SWITCH-RX-MMSG32 first-batch ...`。
  3. 判读分支：
     - 若 MMSG 正常工作且画面流畅：延长 B 到 **5 分钟**（实际呈现均值 ≥58 FPS、无连续 1 s 冻结、无反复 `reference broken`、音频输入不回退）+ **15 分钟热稳定**与菜单/退出/二次进入/休眠唤醒；验收达标前不写「已修复」。
     - 若日志出现 `first-error ... convErr=...` 或 `disable -> legacy recvfrom reason=...`：9009 已自动切到旧逐包（`[RX4] mmsgMode=0`），能把游戏进起来；把 `convErr`/`reason` 和 `first-batch` 发回来，下一轮针对该确切 errno/wire 字段修 MMSG，不再盲目试。
     - 若 `first-batch` 显示 `dLen`/`msgLen` 与真实 RTP 长度不符或 `dataHex` 不是 RTP/DTLS 首字节（DTLS 记录首字节通常 `0x14`/`0x16`、RTP 首字节通常 `0x80`/`0x81` 等 v2 位）：据此直接修 wire 解析偏移；若因此触发了看门狗回退（`reason=5`），游戏仍不会卡首帧。
     - 若 MMSG 正常跑（`mmsgMode=1`、`mmsgPktsPerIpc` 高、`mmsgIpcUs` 摊销远低于 280 µs）但仍丢包/卡：做同包 A/B 测大池贡献——只新建 `udp-pool-default.flag`（保留无 `rx-single.flag`）重启跑 ≥90 秒，退出后另存 `9009-pool-off.log`（应见 `mode=-1`、`mmsgMode=1`），对比丢包/RTT/`avq`/主观流畅度；再决定是保留大池默认还是转查 `agentRecv` 批内串行处理/呈现链。
     - 若只想要「纯上游缓冲池 + 纯旧逐包」对照：建 `rx-single.flag`（不建 `udp-pool-default.flag`）重启跑，得到「大池 + 逐包 `mmsgMode=0`」组合，可与之前 9008「小池 + 逐包」日志直接对比大池效果。
- 产物路径、SD 标志与回退包：NRO `E:\AICode\lianzidashi\levelup\Switch\dist\rx-test\9009-upstream-pool-mmsg-safe\LevelUp-NX-v0.4.9009.nro`；ELF `E:\AICode\lianzidashi\levelup\Switch\dist\rx-test\9009-upstream-pool-mmsg-safe\symbols-v0.4.9009\LevelUp-NX-v0.4.9009.elf`；SD 标志 `rx-single.flag`（切逐包）与 `udp-pool-default.flag`（切默认 `0xA500` 池）彼此独立；回退包 `dist/rx-test/LevelUp-NX-v0.4.9005.nro`。9007 禁用。

### 9008 MMSG-on 首帧卡死日志定案（2026-12-25 追加，纯日志分析，无新包）

- 日期：2026-12-25（真机测试时段 12:40:24.086–12:41:41.342，进程时长约 77.3 s；其中 `/launch OK` 12:40:36.070 到用户手动退出 12:41:33.234 约 57 s 一直卡「等待云端首帧 H.264 解码」）。
- 版本 / 本地 tag / 源码 commit / 合并 PR：被测包为 9008（本地 tag `v0.4.9008`，源码 commit `bca5a37f221bfd02b52f33019634e0d794d0fda2`，PR #29 合并 `af26e81`）。本条为纯分析记录，不产新 900x 包、不打新 tag；仅改两份交接文档（PR 见本条 Git 历史）。
- Build ID / NRO 字节数与 SHA-256 / 匹配 ELF 绝对路径：被测包 Build ID `68fad779b76d4230a0d5a98be0d686fd049337c7`；NRO 21,520,265 B，SHA-256 `88448d8fe69e467557da831925b29ee5d45b017d5bfd9b579ec82d2f8bc4bafb`（与电脑端 `dist/rx-test/9008-mmsg-devop-fix/LevelUp-NX-v0.4.9008.nro` 实测 sha256sum 一致）；匹配 ELF `E:\AICode\lianzidashi\levelup\Switch\dist\rx-test\9008-mmsg-devop-fix\symbols-v0.4.9008\LevelUp-NX-v0.4.9008.elf`（本次 libnx 反汇编即用此 ELF）。
- 基线 commit / 独立 worktree / 独立依赖前缀：文档分支从 `origin/main` `ba2a6adf425c6d179ac4913702c28dd38f68f7d8` 新建 `docs/rx-9008-mmsg-firstframe-rootcause`，worktree `E:\AICode\lianzidashi\levelup\Switch-9008-mmsg-doc-work`；主目录 `Switch/`（detached `2623505` + 用户未提交改动）与 9008 依赖前缀 `Switch-9008-deps` 均未触碰、未重编。
- 本轮输入证据：
  - 原始日志持久副本 `E:\AICode\lianzidashi\levelup\handoff-9003\levelup-20261225-firstframe-wait.log`（34,471 B，单 session，正常退出；原始日志含 UID/IP，禁止上传）。
  - 离线 CSV：`E:\AICode\lianzidashi\levelup\handoff-9003\20261225-9008-firstframe-rx.csv` 与 `20261225-9008-firstframe-mmsg.csv`（用 `Switch-9009-work/tools/rx_report.py`、`rx_mmsg_report.py` 生成）。
  - 模式自检：日志 `[BOOT] version=0.4.9008 launchPath=sdmc:/switch/LevelUp-NX-v0.4.9008.nro`；`12:40:36.484 SWITCH-RX-MMSG32 init enabled=1 wireBytes=139264 flag=rx-single.flag`（无 `ver=3`，确为 9008；行尾 `flag=rx-single.flag` 是固定格式串，**不代表 SD 上存在该 flag**——`enabled=1` 与各窗 `[RX4] mmsgMode=1` 证明 `rx-single.flag` 不存在，跑的是 MMSG32 ON）。频率 `1020/307/1331 MHz`，掌机 `1920x1080 (mode=handheld, profile=3)`。云端启动正常：`/launch OK sigPort=26315 enc=1920x1080`、`BE heartbeat ACK` 持续正常，WebSocket 信令 `sig=1` 正常。
- 本轮唯一主改动：无代码改动；仅做日志指标核对、CSV 汇总、用匹配 9008 ELF 反汇编 `bsdRecvMMsg`(`0xdb3be0`) / `_mmsgInitCommon`(`0xdc4bf0`) / `_serializeMmsg`(`0xdc4cf0`) / `_deserializeMmsg`(`0xdc4770`) / `recvmmsg`(`0xdc6520`) 逐字段核对 wire 布局，并更新交接文档。
- 主机测试与离线核验原文：
  - `rx_report.py --summary`：`1 session(s), 12 RX sample(s)`，`warmup/A` 各 6 窗 `avgMbps 0.00`、`rtt -`、`decode 0`、`fps 0.0`，`windows=12 mmsg_init_modes=[1] first_reference_broken=None`。
  - `rx_mmsg_report.py --summary`：`mmsgMode=1` 贯穿全程，`mmsg_init_modes=[1]`；非空窗口原文数值：`12:40:41.200 mediaPkts=99 mediaBytes=405504 batches=98 mmsgIpcUs均值688 mmsgPktsPerIpc均值1.0`，`12:40:46.220 mediaPkts=104 mediaBytes=425984 batches=104 mmsgIpcUs均值726 mmsgPktsPerIpc均值1.0`，`12:40:51.238 mediaPkts=104 mediaBytes=425984 batches=104 mmsgIpcUs均值685 mmsgPktsPerIpc均值1.0`，`12:40:56.255 mediaPkts=50 mediaBytes=204800 batches=50 mmsgIpcUs均值666 mmsgPktsPerIpc均值1.0`；此后各窗 `mediaPkts=0 batches=0`。
  - 长度恒等式脚本核验输出（去 ANSI 后逐行匹配 `[RX2]`）：
    ```text
    12:40:41.2 pkts=99 bytes=405504 bytes/pkt=4096.0 exact4096=True batches=98
    12:40:46.2 pkts=104 bytes=425984 bytes/pkt=4096.0 exact4096=True batches=104
    12:40:51.2 pkts=104 bytes=425984 bytes/pkt=4096.0 exact4096=True batches=104
    12:40:56.2 pkts=50 bytes=204800 bytes/pkt=4096.0 exact4096=True batches=50
    ```
  - 匹配 ELF 反汇编核对结论：`_serializeMmsg` 在 byte0 写 `8`，随后每槽依次写 `u32 msg_namelen + name 字节`、`u32 msg_iovlen + 每 iov { u64 iov_len + data 字节 }`、`u32 msg_controllen + ctrl 字节`、`u32 msg_flags`、`u32 mmsghdr.msg_len`；`_deserializeMmsg` 按完全相同顺序解析（iov 循环读 `u64` 长度并步进 `8+len`，末尾 `[x19,#4]` 读 s32 `msg_len` 存入 `mmsghdr+48`），与 9007/9008/9009 共用的 `rx_mmsg_wire.h` 打包/解析偏移**逐字节一致**。`bsdRecvMMsg` 本体只把该缓冲作为 Pointer 描述符发给 `bsd` 服务（`vlen` 上限 32），返回的 `n` 为服务端实际填充槽数。
- 真机结果（同口径）：
  - 收包机械路径正常、无 9007 崩溃：`devoptab_list` 修复在 MMSG 分支同样生效，`otherErr=0 lastErrno=0`、`recvErr=0 srtpErr=0`，MMSG 累计交付 357 个“包”（99+104+104+50）未崩溃。
  - **ICE/DTLS/SRTP/RTP 全链路未启动**：从 `12:40:36.497 ICE state: checking` 起，`[RTC] alive` 全程 `ice=0 ctl=0 rtt=-1ms echo=0 dcRecv=0 rtp=0 kbps=0 lost=0 rr=0 remb=0 pli=0 nack=0`；没有 `ICE state: connected`、没有 DTLS handshake / SRTP keying、没有 track open；`[Video] waiting first frame: rtp=0 gaps=0 depacked=0 skipped=0 fed=0 decoded=0 err=0 needKey=0` 每 3 s 重复直至退出。因此**不是 NVDEC/H.264 解码器卡死，而是没有任何一个有效包通过 ICE**。
  - 信令与候选时间线：本地 host candidate 于 `12:40:36.514` 解析成功（IP 已脱敏）；远端 candidate #1 为 srflx 类型（`12:40:36.509` 应用），远端 host candidate #2 直到 `12:40:38.532`（约 2.1 s 后）才到达应用（具体 IP/端口均脱敏，见本机原始日志）。MMSG 在 `12:40:41–12:40:56` 四个窗口收到 99/104/104/50 个包（平均约 20 pkt/s，符合 STUN 连通性检查重传量级），但 ICE 毫无进展；`12:41:01` 起 `mediaPkts=0`、`pollTimeouts=10/10`、`pollWaitUs` 均值 ~500 ms（纯超时），说明对端已停止发送 STUN 检查包。
  - 其它指标：`agentRecvUs` 均值 32–33 µs（p99 64 µs）、`trackCbUs=0`；`nack/rr/remb/pli` 全 0，`reference broken` 未发生（从未进入 RTP 阶段，无 `avq` 统计）；BE 心跳 `12:41:29.565 #12 err=0` 仍正常；用户按返回 `12:41:33.234 [StreamView] dismissPauseOverlay: exitAfter=true`，随后 `stopGame OK`、`union release OK`、`SHUTDOWN: complete` 干净退出，**不是闪退/系统崩溃**。
- 本轮新证实的事实 / 新排除的假设 / 仍未证实的假设：
  - **新证实（9008 MMSG-on 卡首帧的直接根因）**：9008 代码 `memcpy(buffer, v->data, v->len); agent_conn_recv(agent, buffer, (size_t)v->len, &src)` 用的是 `v->len`（wire 中 `iov[0]` 的 `dataLen`），而真机日志证明服务端回填的 `dataLen` 对每一个数据报都是槽位容量 **4096 B**（`mediaBytes` 严格 = `4096 × mediaPkts`）。真实数据报长度在最后一个字段 `mmsghdr.msg_len`（解析器已存入 `v->msgLen`，9008 却没用）。于是几十到几百字节的 STUN Binding 报文被以 **4096 B** 长度交给 libjuice；`agent_input`/STUN 解析因报文长度与头部长度字段不符在内部返回错误，而 libjuice `agent_conn_recv` 恒为 `agent_input(...); return 0;`，所以既不触发 `Agent receive failed`，也不改变连接状态，表现为 `agentRecvUs` 正常几十 µs 但 `ice=0`、STUN 全部石沉大海，最终对端停发、客户端无限等首帧。这同时解释了 9008 上一轮 MMSG-on「卡首帧、无 `Agent receive failed`」现象。
  - **新证伪（针对本次日志的具体触发项）**：9008 代码确实存在「`n<=0` 把非 EAGAIN 错误也当排空且不关 MMSG」的静态缺陷，但**本次卡首帧不是该缺陷导致的 0 包死循环**——本日志 MMSG 每批真实返回 `n>0`（`mmsgPktsPerIpc` 均值 1.0、`mediaPkts>0`），`roundBusyUs` 均值仅约 0.86–1.22 ms、后续空轮均值 4 µs，`pollTimeouts` 正常发生，没有忙等死循环；`eagain` 与 `batches` 相等是每轮排空末尾一次空读的正常计数。此前文档「9008 MMSG 卡首帧具体触发项未证实」据此更新为已定案。
  - **顺带说明（不作为 MMSG 吞吐结论）**：本阶段只有稀疏 STUN（~20 pkt/s），所以 `mmsgPktsPerIpc` 均值 1.0 属到达速率使然；单次 `bsdRecvMMsg` 要映射 139,264 B（34 页）wire 缓冲，稀疏阶段单次 IPC 均值 ~0.67–0.73 ms（`mmsgIpcUs`）摊到 1 包上显得比 `recvfrom` 还贵，**不能拿这段 ICE 前窗口评判 MMSG 在 30 Mbps 媒体批下的摊销能力**。
  - **仍未证实**：真机上 `msgLen` 字段的具体数值（按 mmsghdr 语义与 `_deserializeMmsg` 应为真实数据报长度；需 9009 的 `first-batch` 行打印 `dLen/msgLen/effLen` 实测确认）。**9009 机制边界提醒**：9009 的 64 轮零投递看门狗统计的是 `conn_poll` 层 `switch_rx_packets`（送进 `agent_conn_recv` 就 `++`，早于 `agent_input` 内部丢弃），因此「长度错但仍被 `conn_poll` 投递」不会触发 `reason=5` 看门狗；9009 对本次根因的真正修复依赖 `rx_mmsg_effective_data_len(v->len, v->msgLen)` 取到正确 `msgLen`（另加非 EAGAIN 错误即时回退与 `mmsgMode` 同步），必须用 9009 真机日志验证，不能提前写「已修复」。
- 下一轮判读条件与决策分支：
  1. 直接测已编译的 9009 默认配置（**`rx-single.flag` 与 `udp-pool-default.flag` 都不建**），1020/307/1331 MHz、1080P profile=3，先正常退出再另存 `9009-default.log`（勿直接重启覆盖日志）。
  2. 重点核对：`version=0.4.9009`、`[BOOT] udp pool size=...`、`SWITCH-RX-MMSG32 init ... ver=3`、唯一一行 `SWITCH-RX-MMSG32 first-batch n=... nameLen=... dLen=... msgLen=... effLen=... nameHex=... dataHex=...`。
     - 若 `first-batch` 显示 `dLen=4096` 而 `msgLen`/`effLen` 为真实小长度（STUN 首字节常见 `0x00/0x01`，后续 DTLS `0x14/0x16`、RTP `0x80/0x81`）且 `ICE state: connected` → 首帧根因闭环；再按 5 分钟均值实际呈现 ≥58 FPS、无连续 1 s 冻结、无反复 `reference broken` 与 15 分钟热稳定做正式验收。
     - 若 `first-batch` 显示 `msgLen` 也是 4096 或 0、或 `dataHex`/`nameHex` 不是合理首字节/sockaddr → 说明服务端 wire 字段语义与假设仍有出入，下一轮（9010）按 `first-batch` 原始字节直接修长度/偏移，不再猜测；若因此卡首帧且看门狗未触发，临时用 `rx-single.flag` 进游戏并回传日志。
     - 若出现 `SWITCH-RX-MMSG32 disable -> legacy recvfrom reason=... detail=...`（或 `first-error ... convErr=...`）→ 9009 已当轮切回旧 `recvfrom`（后续 `[RX4] mmsgMode=0`），游戏应能靠逐包进起来；把 `reason`/`convErr` 与 `first-batch` 发回定位。
     - 若 MMSG 正常且 `mmsgMode=1` 但仍卡/丢包 → 再按 9009 原计划单变量加 `udp-pool-default.flag` 分离 1 MiB 大池与 MMSG 的贡献。
  3. 回退：9007 永久禁用；9008 MMSG-on 已确认失败勿再裸测（要测 9008 只能加 `rx-single.flag`）；已知可进游戏的兜底包为 `dist/rx-test/LevelUp-NX-v0.4.9005.nro`。
- 产物路径、SD A/B 标志与回退包：本轮不产新包；首选测试包 `E:\AICode\lianzidashi\levelup\Switch\dist\rx-test\9009-upstream-pool-mmsg-safe\LevelUp-NX-v0.4.9009.nro`（SHA-256 `f5122ec89a004b2a0f3fc2704936c6af38460363bb05b9ecd33cc7df83c96b54`，Build ID `d523f6f68a839f013ee8090f85beb3ecad048a77`），匹配 ELF 在同目录 `symbols-v0.4.9009\`；SD 开关 `sdmc:/switch/levelup-nx/rx-single.flag`（切逐包）与 `udp-pool-default.flag`（切旧 `0xA500` 池）默认都不建；回退包 `E:\AICode\lianzidashi\levelup\Switch\dist\rx-test\LevelUp-NX-v0.4.9005.nro`。

### 9010 · 修复 9009 启动期大池探测触发 `__wrap_setsockopt` 空 Logger 崩溃

- 日期：2026-12-25
- 版本 / 本地 tag / 源码 commit / 合并 PR 与 squash commit：
  - 被修复包 9009：本地 tag `v0.4.9009`、源码 commit `ef59a9c2d1bb4ed2c2f1562d21c445251425e6ac`（PR #30 合并 `ba2a6ad`），真机启动即崩，**9009 包禁用**。
  - 本轮 9010：本地 tag `v0.4.9010`（未推远端 tag），源码构建 commit `ab9c3922c70fb66021490a678579891f9c3bb82e`，分支 `fix/rx-early-init-probe-gate-9010`（从 `origin/main` `e59c248` 新建），PR #32（squash 合并哈希在本地 `RX-ROUNDS.md` 与本节末尾回写）。
- Build ID / NRO 字节数与 SHA-256 / 匹配 ELF 绝对路径：
  - ON Build ID `c91052dd3c2708ba393354218eb6c1cfa39a0e87`；NRO 21524361 B，SHA-256 `f88df59db61cf9a9c5ab6ac815ffa0a093ec9dffa531e27a00be34f2e998d095`；NACP `0.4.9010`。
  - 匹配 ELF（勿拷 SD）：`E:\AICode\lianzidashi\levelup\Switch\dist\rx-test\9010-early-probe-gate\symbols-v0.4.9010\LevelUp-NX-v0.4.9010.elf`（SHA-256 `9e9d16963a1113bf2802d4a5a17488487de241b8b41efad0a7a8a8005436b721`）。
  - OFF 构建 NACP `0.4.22`（既有 CMake 非 PROFILE 分支逻辑，非错误），Build ID `a3325bb0c4a7e42dca766b2f63b423d32f227d33`。
- 基线 commit / 独立 worktree / 独立依赖前缀（其它 `.a` 哈希是否不变）：
  - 基线 `origin/main` `e59c248`（已含 PR #31 的 9008 MMSG-on 定案文档）；独立 worktree `E:\AICode\lianzidashi\levelup\Switch-9010-work`，子模块已递归初始化（跳过未用的 `extern/vcpkg`）。主目录 `Switch/` 用户未提交改动未触碰。
  - 独立依赖前缀 `E:\AICode\lianzidashi\levelup\Switch-9010-deps`（复制自 `Switch-9005-deps` 并更新 `build_libjuice.sh` 内路径，libjuice 源码同步为 9009 已验证的 `b89c792` + probe + sched + MMSG v3 补丁树，与 `Switch-9009-deps/src/libjuice/src` `diff -rq` 为空，全量删 `.o` 重编 `libjuice.a`）。核验：`libjuice.a` 的 **21 个 `.o` 成员内容与 9009 已验证 `libjuice.a` 逐字节一致**（归档容器头元数据不同导致整体归档 SHA 不同，`a9658694…`），除 `libjuice.a` 外所有 `.a` SHA-256 与 9005 前缀完全一致。
- 本轮输入证据（原始崩溃报告持久路径、Module Id、PC/LR、复现方式）：
  - 用户提供两份 Atmosphère 崩溃报告（9009 进不去程序、直接报错），持久副本：
    - `E:\AICode\lianzidashi\levelup\handoff-9003\01798260506_0100f8d01a06e000.log`（12,338 B；Process `hbloader` `0100f8d01a06e000`，栈上时间 `12:48:26.077`）
    - `E:\AICode\lianzidashi\levelup\handoff-9003\01798260471_05fcc94744bbb000.log`（12,441 B；Process `Application` 前端标题 `05fcc94744bbb000`，栈上时间 `12:47:50.076`）
  - 两份报告指纹完全相同：Result `0x4A8 (2168-0002)`、`Type: Data Abort`、Fault Address `0xb0`（Address 字段 `0xb0`/`0x0` 区域，寄存器 `X4=0` 即 `FILE*` 指针为 NULL）；Module 00 `Name: Moonlight`、Module Id `D523F6F68A839F013EE8090F85BEB3ECAD048A77...` = 9009 Build ID `d523f6f68a839f013ee8090f85beb3ecad048a77`；PC `Moonlight+0xe88de8`、LR `Moonlight+0xdd8064`、栈回溯 `+0xdd812c/+0x17b924/+0x1e94d8/+0x22f77c/+0x2fdb28/+0xdcf014`。
  - 原始 `levelup.log` 未附（进程在 `userAppInit` 阶段即死，`main` 里打开 `sdmc:/switch/levelup-nx/levelup.log` 的代码尚未执行，因此 SD 上只可能残留上一轮 9008 旧日志——这也是为什么本次崩在进主界面之前、旧 `levelup.log` 不会被本次启动覆盖）。
- 本轮唯一主改动（根因与未改动部分）：
  - 根因（已由匹配 9009 ELF 的 `addr2line -i` 与反汇编闭环证实）：libnx `__libnx_init`（`init.c:188`，`0xdcf014`）先 `bl __appInit` 再尾跳转 `__libc_init_array`（反汇编实测 `0xdceff0–0xdcf018`：`bl __appInit` at `0xdcf010`，`b __libc_init_array` at `0xdcf018`），故 `userAppInit` 跑在所有 C++ 全局构造函数之前。9009 在 `userAppInit` 的 `levelup_socketInitializeLargeUdp` → `levelup_udpProbe`（`switch_wrapper.c:80/116/150`）首个探测 socket 调 `setsockopt(SO_RCVBUF, 1MiB)`，被链接器 `--wrap=setsockopt` 导进 `__wrap_setsockopt`（`rx_profile.cpp:223`，`0x22f5c0`，在 `0x22f778` `bl brls::Logger::info` 返回地址 `0x22f77c` 即栈上 ReturnAddress[04]）。`brls::Logger::logOut`（`logger.hpp:177` 的 `inline static std::FILE *logOut = stdout;`）依赖 `.init_array` 动态初始化从 `stdout` 取值，此时仍是零初始化的 `NULL`，于是 `fmt::print(NULL, ...)` → `fmt::print`/`fwrite`（`0xdd812c`/`0xdd8064`）→ `_fwrite_r`（`0xe88da0`）在 `e88de8: ldr w0, [x19, #176]`（`x19=x4=0`，`176=0xb0`）空指针解引用，读 `[0xb0]` 触发 Data Abort `0x4A8`。崩溃时寄存器 `X4=0`、`X2=1`、`X3=0x58`（88 字节日志文本长度）完全吻合。
  - 结论属性：**9009 崩在启动探测的日志包装器，1 MiB UDP 缓冲池参数本身从未被测试到，MMSG v3 更未运行**。不能用 9009 崩溃推断「上游 1 MiB 大池在 Switch 上不可用」。
  - 9010 唯一修复（其余 9009 逻辑一字不改）：`rx_profile.hpp` 新增 `inline constinit std::atomic<bool> probesReady{false};`（`constinit` 编译期强制无动态初始化器）与内联 `probesEnabled()`/`setProbesReady(bool)`；`rx_profile.cpp` 的 `__wrap_srtp_unprotect`、`__wrap_recvfrom` 在函数首行未就绪时直接 `return __real_*`（不计数、不读全局时钟对象），`__wrap_setsockopt` 只在 `probesEnabled()` 为真时才进入 `SO_RCVBUF` 的 `getsockopt`+`logInfo` 分支（未就绪时连 `getsockopt` 都不多发），`switch_rx_probe` 首行 `if (!probesEnabled()) return;`。`main.cpp` 在 `main` 的 `brls::Logger::setLogOutput(log)` 设置之后、`[BOOT] 1` 日志之前调 `levelup::rx::setProbesReady(true)`（`main` 执行必然已过 `__libc_init_array`，`logOut` 已构造）。libjuice MMSG v3、wire 解析、`udp_rx_buf_size` 1M/512K/256K 探测池、prio=38/core1、NACK/RTCP/解码均未改。
- 主机测试与 ON/OFF 构建核验原文：
  - Python 回归：`python -m unittest tools.test_rx_early_probe_gate tools.test_rx_mmsg_patch tools.test_borealis_udp_pool tools.test_rx_report tools.test_rx_mmsg_report` → `Ran 11 tests` `OK`（新增 `test_rx_early_probe_gate` 3 项断言：`constinit` 声明存在；4 个入口 `probesEnabled()` 均早于计数/`__real_` 或 `logInfo`/`to_string`；`main` 中 `setProbesReady(true)` 位于 `setLogOutput` 之后且在 `[BOOT] 1` 之前）。
  - MSVC 主机测试（VS 18 BuildTools `/std:c++20`）：`test_rx_profile: ALL PASSED`（普通 `/DLEVELUP_HOST_TEST` 与 `/fsanitize=address` ASan 各一遍均通过，含新增开关默认 false/切换断言）；`test_m3_video_rtp: ALL PASSED`。
  - libjuice 交叉严格单编：`aarch64-none-elf-gcc ... -Wall -Wextra -Werror -c src/libjuice/src/conn_poll.c` → `STRICT_WERROR_OK`；`conn_poll.o` 反汇编含 `bsdRecvMMsg`、无 `recvmmsg` 调用、无 `tpidr_el0`。
  - `build/verify_9010.py` 全量核验末行 `ALL_9010_VERIFICATION_PASSED`：ON NACP `0.4.9010` 且 NRO/ELF `readelf -n` Build ID 一致；ELF 含 `switch_rx_probe`、`levelup_udp_pool_*`、`__wrap_*`；`readelf -sW`/`nm` 确认 `probesReady` 为单个 WEAK OBJECT 位于 `.bss`（无运行时构造）；`objdump -dr` 对 `rx_profile.o` 逐函数核验 `__wrap_setsockopt` 内 `probesReady` 引用早于所有 `brls::Logger`/`to_string`/`operator new` 重定位且真实 `setsockopt` 调用在其前，其余 3 个包装器/`switch_rx_probe` 均引用 `probesReady` 门控且无 `tpidr_el0`；`main.o` 含写 `probesReady` 重定位；`conn_poll_process_udp` 保留 `devoptab_list` 数组直接索引 + `strcmp` + `bsdRecvMMsg` + 旧 `recvfrom` 兜底且无 `recvmmsg`/`tpidr_el0`；非 juice 前缀库哈希与 9005 一致、libjuice 成员与 9009 一致；OFF NRO NACP `0.4.22`、含大池字符串、无 `[RX2]/[RX3]/[RX4]` 字符串与探针/`__wrap_*` 符号。产物经 `python scripts/ci/collect_release.py v0.4.9010 build/ON <OUT>`（位置参数）生成。
- 真机结果：**已编译并完成主机/静态核验，待真机验证**（9009 两份报告只覆盖「进主界面前崩」这一事实，9010 尚未上机）。
- 本轮新排除的假设 / 新证实的事实 / 仍未证实的假设：
  - 新证实：9009 启动崩溃 100% 复现于两条启动路径（hbloader 直接启动 `.nro` 与桌面标题前端启动），同一 Build ID、同一 PC/LR；根因是 C++ 动态初始化顺序（`__appInit`/`userAppInit` 早于 `__libc_init_array`）叠加链接期包装器里未门控的 `brls::Logger` 调用，与 `dataLen/msgLen`、MMSG、Wi-Fi、云端账号均无关。
  - 新排除/更正：「9009 启动崩说明 1 MiB `udp_rx_buf_size` 内核池不被支持」不成立——崩溃发生在第一个探测 socket 的 `setsockopt` 拦截日志处，`levelup_udpProbe` 尚未做 bind/loopback 测试，池是否兼容仍未被真机检验。
  - 仍未证实：9010 修复后 `userAppInit` 大池探测能否通过（预期 `[BOOT] udp pool size=1048576 mode=1` 或自动降档 `mode=2/3`）；9009 引入的 MMSG `rx_mmsg_effective_data_len` 取 `msgLen` 后能否让 ICE 连通并出首帧；批收在 30 Mbps 下的真实吞吐与 1 MiB 池对流畅度的贡献（全部待真机）。
- 下一轮判读条件与决策分支：
  1. 测 9010 默认配置（`rx-single.flag` 与 `udp-pool-default.flag` 都不建），1020/307/1331 MHz、1080P profile=3。先确认能进主界面不崩。
  2. 进同一游戏：若出画面跑 ≥90 s（最好 3 分钟高动态）；若仍卡首帧等 40–60 s 后退出。**先正常退出客户端再另存 `levelup.log`**（9010 已能执行到 `main` 打开日志，下次启动会截断旧日志）。
  3. 日志分支判读：
     - 看到 `[BOOT] udp pool size=... mode=...`（`mode=1/2/3` 表示池探测通过，`-1` 表示误建池 flag，`0` 表示池探测失败落回默认池）→ 9010 启动门控生效、大池初始化完成。
     - 若 ICE 连通并出首帧 → 检查 `SWITCH-RX-MMSG32 first-batch` 的 `dLen/msgLen/effLen/dataHex`（预期 `dLen=4096`、`msgLen/effLen` 为真实小长度）、`mmsgMode=1` 下的 `mmsgPktsPerIpc`、`mmsgIpcUs` 摊销、`recvUs`/`avq`/`lost`/RTT 与主观流畅度；流畅则继续做 5 分钟均值实际呈现 ≥58 FPS 与 15 分钟热稳定验收。
     - 若仍卡首帧但有 `first-batch` → 把 `first-batch` 行与 `disable -> legacy recvfrom reason=...`（如有）发回：若 `msgLen` 也是 4096/0 或 `dataHex` 非预期首字节，下一轮直接按真实 wire 字段修长度/解析；若出现 `disable reason` 且 `mmsgMode=0` 能进游戏，则说明硬回退按预期保住了可用性。
     - 若启动仍崩 → 保留 `sdmc:/atmosphere/crash_reports/` 最新报告与本包匹配 ELF（Build ID 核对）回传，不叠盲目补丁；临时回退 `dist/rx-test/LevelUp-NX-v0.4.9005.nro`（或 9008 + `rx-single.flag` 已知能进游戏）。
- 产物路径、SD A/B 标志文件与回退包：
  - NRO：`E:\AICode\lianzidashi\levelup\Switch\dist\rx-test\9010-early-probe-gate\LevelUp-NX-v0.4.9010.nro`（拷到 SD `sdmc:/switch/` 保留版本名）。
  - 说明：`dist/rx-test/9010-early-probe-gate/9010-README-测试说明.md`。
  - SD 标志：`rx-single.flag`（有=逐包 `mmsgMode=0`；无=MMSG v3，默认无）与 `udp-pool-default.flag`（有=旧 `0xA500` 池 `mode=-1`；无=1M/512K/256K 探测池）彼此独立，默认都不建。
  - 回退包：`E:\AICode\lianzidashi\levelup\Switch\dist\rx-test\LevelUp-NX-v0.4.9005.nro`。9007、9009 包均禁用；9008 不裸测 MMSG-on。

### 9010 真机结果回写：MMSG32 吞吐证伪与菜单/输入卡死分析（2026-12-25 追加，纯日志分析，无新包）

- 日期：2026-12-25（真机进程 `13:13:30.092–13:14:57.159`，时长约 87.07 s，正常退出关机；测试时段 13:13–13:15）。
- 版本 / 本地 tag / 源码 commit / 合并 PR 与 squash commit：被测包为 9010（本地 tag `v0.4.9010`、源码 commit `ab9c3922c70fb66021490a678579891f9c3bb82e`，PR #32 合并 `81eecc3`）。本条为纯日志分析，无新 900x 构建、无新 tag；文档分支 `docs/rx-9010-menu-freeze-mmsg-disproved`（从 `origin/main` `81eecc3` 新建），PR 号与合并哈希见本分支 Git 历史及本地 `RX-ROUNDS.md`。
- Build ID / NRO 字节数与 SHA-256 / 匹配 ELF 绝对路径：被测 9010 Build ID `c91052dd3c2708ba393354218eb6c1cfa39a0e87`（日志版本 `0.4.9010`），NRO 21,524,361 B、SHA-256 `f88df59db61cf9a9c5ab6ac815ffa0a093ec9dffa531e27a00be34f2e998d095`；匹配 ELF `E:\AICode\lianzidashi\levelup\Switch\dist\rx-test\9010-early-probe-gate\symbols-v0.4.9010\LevelUp-NX-v0.4.9010.elf`（无新崩溃报告，无需 addr2line）。
- 基线 commit / 独立 worktree / 独立依赖前缀：本轮不改代码、不重编 libjuice/NRO；仅新建文档 worktree `E:\AICode\lianzidashi\levelup\Switch-9010-doc-work`（基线 `origin/main` `81eecc3`）更新两份 `docs/` 文档；主目录 `Switch/` 用户未提交改动与既有各 deps 前缀均未触碰。分析源码核对使用 `Switch-9010-work` 与 `Switch-9010-deps/src/libjuice`（只读）。
- 本轮输入证据：
  - 原始日志持久副本：`E:\AICode\lianzidashi\levelup\handoff-9003\levelup-20261225-menu-stuck-raw.log`（48,559 B，441 行，去 ANSI 后单 session；含 UID/IP，禁止上传 GitHub）。
  - 离线 CSV：`E:\AICode\lianzidashi\levelup\handoff-9003\20261225-9010-menu-stuck-rx.csv` 与 `20261225-9010-menu-stuck-mmsg.csv`（用 `Switch-9010-work/tools/rx_report.py`、`rx_mmsg_report.py` 生成）。
  - 模式自检：`version=0.4.9010`、`[BOOT] udp pool size=1048576 mode=1 probeErr=0`（**1 MiB 大池探测通过、真实生效**）；`SWITCH-RX-MMSG32 init enabled=1 wireBytes=139264 ... ver=3`，各窗 `[RX4] mmsgMode=1`（无 `rx-single.flag`，跑的是 9010 默认 MMSG v3 ON）；无 `disable -> legacy` 回退行。频率起始 `1020/307/1331 MHz`，最后一个大窗口 `13:14:49.596` 变为 `1581/307/1331 MHz`（用户手动超频 CPU）；掌机 `1920x1080 (mode=handheld, profile=3)`。
- 本轮唯一主改动：无代码改动；仅跑离线 CSV 报告、Python 指标求和/核验、只读核对 libjuice `conn_poll.c`（`registry->mutex`/`send_mutex`/`conn_poll_send`）、`udp.c`（`udp_sendto` 非 Linux 分支）、`rx_sched` 补丁与 `app` 的 `RtpReorderBuffer` NACK 逻辑、`switch_input_bridge.cpp` 与 `rtc_session.cpp` 的 `sendControl` 链，并更新交接文档。
- 主机测试与离线核验原文：
  - `rx_report.py --summary`：`1 session(s), 9 RX sample(s)`；`warmup n=5 dur=26.5s avgMbps=5.75`；`A n=3 dur=15.3s avgMbps=5.92`；`transition n=1 dur=29.7s avgMbps=5.37`；备注 `i=8 cpu 1020->1581`；`windows=9 mmsg_init_modes=[1] first_reference_broken=13:13:42.539`。
  - `rx_mmsg_report.py --summary`：`mmsgMode=1` 全程，`mmsg_init_modes=[1]`，非空窗口（`end dur_s media_mbps cap_hits recv_avg_us mmsg_ipc_avg_us mmsg_pkts_per_ipc_avg round_busy_avg_us decode_fps`）：
    - `13:13:43.248 dur=5.022s mbps=7.273 cap=3 recv=436 mIpc=3523 mpk=8 rb=4868 decFps=45.8`
    - `13:13:48.258 dur=5.010s mbps=6.793 cap=2 recv=408 mIpc=2578 mpk=6 rb=4078 decFps=55.49`
    - `13:13:53.399 dur=5.141s mbps=11.840 cap=4 recv=328 mIpc=3602 mpk=11 rb=5009 decFps=50.38`
    - `13:14:04.687 dur=11.288s mbps=27.559 cap=29 recv=306 mIpc=8918 mpk=29 rb=85787 decFps=2.48`（**窗口墙钟长达 11.288 s**，名义 5 s 报告被推迟）
    - `13:14:09.871 dur=5.184s mbps=12.696 cap=5 recv=490 mIpc=10425 mpk=21 rb=22746 decFps=3.09`
    - `13:14:14.924 dur=5.053s mbps=27.115 cap=15 recv=329 mIpc=10273 mpk=31 rb=320604 decFps=0.0`
    - `13:14:19.944 dur=5.020s mbps=12.648 cap=5 recv=383 mIpc=5143 mpk=13 rb=8566 decFps=20.52`
    - `13:14:49.596 dur=29.652s mbps=26.098 cap=76 recv=331 mIpc=9830 mpk=30 rb=112336 decFps=1.45`（**窗口墙钟 29.652 s**，含 1581 MHz 超频段，且即便超频 `recv` 均值仍 331 µs/包）
  - Python 去 ANSI 精确求和输出：`nackCalls sum=1833 nackSeqs sum=53305 repeatedNack sum=33547 repeat_ratio=62.93%`（alive 最后 `nack=53305` 与 `nackSeqs` 总和一致，证明 alive `nack` 计的是 NACK 序号个数而非 RTCP 包数；重复序号 33,547 占总请求序号 **62.93%**）。
  - `UI draw stall` 共 20 条（代码有 2 s 节流：`levelup_stream_view.cpp:770` 处 `now - s_lastWarn >= 2s` 且 `gapMs>=45` 才打，所以实际 ≥45 ms 的 UI 帧数远多于 20 次），打印值列表 `[58, 49, 66, 49, 73, 56, 56, 2040, 62, 53, 51, 46, 53, 51, 58, 45, 63, 47, 82, 157]` ms，最大 **2040 ms**（13:14:17.898 焦点恢复时）。`sent PLI+FIR` 日志共 **64** 条（`pli=1..64` 连续，`fir=1..64`）。
- 真机结果（同口径完整链路）：
  - **已打通并被真机证实的环节**：9010 启动门控修复生效（正常进大厅、无崩溃）；上游 1 MiB `udp_rx_buf_size` 池在 `userAppInit` 探测通过并生效（`size=1048576 mode=1 probeErr=0`，libjuice 后续 `setsockopt` 也回读 `actual=1048576`）；`rx_mmsg_effective_data_len` 修复有效——`first-batch` 实测 `dLen=4096 msgLen=64 effLen=64 nameLen=16 dataHex=2c000101`（`dLen` 确为容量 4096，`msgLen` 为真实 STUN 长 64，首两字节 `01 01` 对应 STUN Binding Success 类型 0x0101 小端读出），于是 ICE 在 `13:13:38.521` checking → `13:13:38.568` connected（约 47 ms）→ `38.586` completed，`38.652` DTLS finished，SRTP 密钥派生成功，`38.717 [NVDEC] first decoded frame delivered!`（`first frame after apply 2313ms`）。前 3 个约 5 s 窗（`7.27/6.79/11.84 Mbps`）解码输出约 **45.8 / 55.5 / 50.4 fps**。**9008 MMSG 卡首帧根因定案与 `msgLen` 修复至此已获真机证实。**
  - **首次丢包/断参考链时间点**：首帧（`38.717`）后约 **3.8 s**，`13:13:42.539 [Video] reference broken (RTP seq gap (3 pkts))`。`[RX-PRE]` 首缺口前桶显示：`ago=3992ms pkts=179`、`ago=2992ms pkts=174`、`ago=1992ms pkts=709 bytes=696380`、`ago=992ms pkts=2447 bytes=2726600 eag=5 batches=8 cap=3 pktsMax=1000/1000 fion=653226 maxUs rb=476826`——最后 1 s 内单批顶到 1000 包、内核队列积压 **653,226 B**、单轮 `roundBusy` 最大 **476.8 ms**，随后出现 3 包 RTP 缺口。
  - **MMSG32 吞吐核心证伪**：MMSG 每批 `bsdRecvMMsg` 平均耗时 `mmsgIpcUs` = **2.58–10.43 ms**（p95/p99 常达 16,384–65,536 µs），摊到每包后的 `recvUs`（代码里就是 `amortizedNs = (t1-t0)/n`）各非空窗均值全部在 **306–490 µs/包**（列表 436/408/328/306/490/329/383/331），远未降到预期的 10–30 µs。对比旧 `recvfrom` 的 259–409 µs/包，**直接 `bsdRecvMMsg` 在 Horizon `bsd` 服务内部并未省去每包约 300 µs 的处理成本**（`mpk=31` 的批 IPC 均值 10.27 ms ≈ 331 µs/包，`mpk=29` 批 8.92 ms ≈ 307 µs/包），只合并了客户端 IPC 外壳、还要处理 139 KiB 请求/响应线缓冲。稀疏期 `n=1` 时单 IPC 又要 ~0.69 ms（上一轮已测），综合得不偿失。
  - **1000 包公平上限 + `registry->mutex` 长持锁放大倾倒**：`conn_poll_process`（`conn_poll.c:750–786`）在遍历所有 agent 时**全程持 `registry->mutex`** 调 `conn_poll_process_udp`（内含最多 1000 包排空循环）。MMSG 下 `roundBusy` 均值在坏窗口达 **85.8 / 320.6 / 112.3 ms**（`maxUs rb` 达 **380 ms–1.316 s**），`pktsPerRound` 均值达 **275–960 包**，`capHits` 每窗 15–76 次，`pollRounds` 在 5 s 窗内只剩 **15–128 次**（`pollTimeouts=0`）。包因此以几百毫秒大块倾倒给上层（`pktGapUs` p95 达 8–16 ms，视频 `maxGapUs` 峰值 2,055,162 µs ≈ 2.06 s），并拉长 ICE/定时器节拍导致 RTT 出现 **818 ms、942 ms** 尖峰。
  - **NACK 重发风暴与发送 IPC 放大（画面二次崩塌主放大器）**：`RtpReorderBuffer`（`h264_depacketizer.cpp:671`）只有 `nowMs - m_lastNackMs >= 5` 的 **5 ms 全局间隔**，**没有单序号冷却**，每次扫最多 64 个缺口重发 NACK。结果 1,833 次 NACK 调用请求了 **53,305 个序号**（均值 29.1 序号/次），其中 **33,547 个（62.93%）是重复序号**；`nackSeqs` 峰值 30,902/窗。每次 NACK/RR/PLI 发送走 `juice_send` → `conn_poll_send`（`send_mutex`）→ `udp_sendto`，而 libjuice `udp.c` 的非 Linux 分支**每次发送先 `getsockname` 再 `sendto`（两次同步 BSD IPC）**，又排在被持续 10 ms 级 `RecvMMsg` 占满的 `bsd` 服务后面：`nackSendUs` 均值 **14.0–19.8 ms**、`rrSendUs` 均值 **12.7–45.6 ms**。同时 `reference broken` 反复发生并穿插 `watchdog needKey retry`，`pli`/`fir` 一路发到 **64** 次仍恢复不了稳定参考链，`vid dec` 多次停在同一帧数不动（`dec=914` 持续多个 5 s 统计桶、`[Perf] fps=0` 反复出现），`avq qwaitUs` 达 46–181 ms，`lost` 从 0 涨到 **122,188**。
  - **菜单打不开与输入卡死的链路证据**：所有发送（RTCP NACK/RR/PLI 与手柄输入）汇聚在 `send_mutex`、慢的两次 IPC `sendto` 以及 `bsd` 服务端排队上；手柄输入 `m_sendFn` 调 `rtc_session.cpp:1042 sendControl` → `dc->send`（DataChannel 配置 `unordered=0 maxRetransmits=none maxLifeMs=none`，即**无限重传的可靠 DataChannel**），在 ICE RTT 尖峰 818–942 ms、丢包严重的情况下进一步阻塞：输入线程 `inputToSendUs`（`sendPkt` 从采包完成到 `dc->send` 返回的 EMA）峰值 **158,634 µs（158.6 ms）**，`maxPollGapUs` 多次打到探针截断上限 **999,999 µs**（表示单次循环间隔 **≥1.0 s**；非卡顿时 `poll` EMA 又回到 3.9–8 ms）。同时 UI 主循环 draw 间隔 20 次 ≥45 ms（45–157 ms + 2040 ms），且负责 `[Perf]/[RX]/[RTC] alive` 上报的循环出现 **11.288 s 与 29.652 s 的无上报空窗**（而 PLI 日志在空窗内仍持续约每 0.8 s 一条），说明系统存在秒级到数十秒级的整体卡顿/线程阻塞。1020 MHz 下用户菜单打不开；`13:14:49.596` 窗口 CPU 变为 `1581 MHz`（用户超频）后，`13:14:53.528` 成功触发 `dismissPauseOverlay: exitAfter=true` 退出串流，`stopGame OK`、`union release OK`、`SHUTDOWN: complete`（`13:14:57.159`）正常结束。**超频不是达标手段，这里只作为「卡顿来自调度/吞吐与发送阻塞而非面板/渲染器坏掉」的旁证**。
  - 其它观察事实：`rxThread=tid=7478 prio=38 core=-1 mask=0xf`——优先级 38 生效，但 `captureRxThread` 首次采样时线程核心掩码仍是 `0xf`（理想核 `-1`），即 `rx_sched` 的绑 core 1 结果**未体现在自报掩码里**（与早期文档写的 `core=1 mask=0x2` 不一致，如实记录，本轮不改调度红线）。
- 本轮新证实的事实 / 新排除的假设 / 仍未证实的假设：
  - 新证实：① 9010 启动门控有效；② 1 MiB UDP 池探测与 `mode=1` 生效；③ `rx_mmsg_wire.h` 的 `msgLen` 有效长度逻辑正确、MMSG 下 ICE/DTLS/SRTP/首帧全通（9008 卡首帧根因彻底闭环）；④ 上游 1 MiB 池在真机网络初始化阶段不会崩。
  - 新证伪（真机已证实）：**「直接调用 `bsdRecvMMsg`（MMSG32）能把摊销每包 IPC 墙钟降到 10–30 µs、从而突破逐包排空上限」在 Horizon `bsd` 服务上被证伪**——摊销 `recvUs` 实测各非空窗均值 306–490 µs（非空窗内逐包均值 328–490 µs 为主），与逐包 `recvfrom` 同量级；且在 1000 包轮次与 `registry->mutex` 下产生 86–321 ms 均值、最高 1.3 s 的超长排空轮，叠加无序号冷却的 NACK 风暴后造成严重画面冻结与菜单卡死。MMSG32 收包方向到此不应再作为吞吐解法推进。
  - 新证实的放大机制（因果贡献占比部分待分离）：62.93% 重复 NACK 序号 + 每次发送双 BSD IPC（`getsockname`+`sendto`）+ 共享 `send_mutex`/`bsd` 服务争用，使 RTCP 发送墙钟涨到 14–45 ms，并与可靠 DataChannel `dc->send` 争用把输入发送 EMA 推高到 158 ms、输入循环最大间隔推到 ≥1 s；这与菜单按键无响应在时间上高度一致（`send_mutex` 本身的持锁时长未单独探针测量，属于有强间接证据支持的机制）。
  - 仍未证实：**「1 MiB 大 UDP 池 + 纯旧逐包 `recvfrom`（不用 MMSG）」在 LevelUp 1080p 上能否明显改善或达标**——上游正是纯逐包 `recvfrom` + 1 MiB 池（外加无每轮 `poll`、循环内极短处理、小解码队列满即丢），而我们从未单测过「1 MiB 池 + 纯 `recvfrom`」组合（9008 逐包是 `0xA500` 小池，9010 默认是 MMSG）；也不知道去掉 MMSG 后输入 `dc->send` 阻塞是否随 NACK/RTT 缓解而消失。
- 下一轮判读条件与决策分支（严格单变量，先用同二进制 A/B，不急着出新包）：
  1. **立即测（零等待、同 9010 二进制）**：保留 `sdmc:/switch/LevelUp-NX-v0.4.9010.nro`，在 `sdmc:/switch/levelup-nx/` **只新建空文件 `rx-single.flag`**（确认 `udp-pool-default.flag` 不存在）→ 频率**回到固定 1020/307/1331 MHz（不另外超频，这是验收基线）** → 1080P profile=3 跑 ≥90 秒（若菜单能正常呼出也一并测试呼出/关闭菜单）→ **先正常退出客户端**再另存 `levelup.log` 为 `9010-single-1m-pool.log`。自检日志应有 `version=0.4.9010`、`udp pool size=1048576 mode=1`、`SWITCH-RX-MMSG32 init enabled=0`、`[RX4] mmsgMode=0`。
  2. 判读分支：
     - **若 `mmsgMode=0` + 1 MiB 池明显变顺或达标**：证实「大池 + 纯逐包」路线有效，而 MMSG 是干扰项；下一轮（9011）把默认改为 **关闭 MMSG（纯逐包）+ 保留 1 MiB 大池默认**，再按 5 分钟均值实际呈现 ≥58 FPS 与 15 分钟热稳定正式验收。
     - **若 `mmsgMode=0` + 1 MiB 池仍首丢包卡顿，但输入/菜单比 MMSG 轮好**：说明大池单独不够，排空 ~300 µs/包上限仍是主因；下一轮 9011 候选**单变量**转向已证实的放大器——**NACK 单序号冷却/重发预算（消除 62.93% 重复 NACK 与 `send_mutex` 洪泛）**（仅改 `RtpReorderBuffer` NACK 请求策略，首次 NACK 仍照常发，不关 NACK、不降码率/画质）。
     - **若 `mmsgMode=0` 下输入 `inputToSendUs` 仍高或菜单仍卡**：再查 `sendControl` 的可靠 DataChannel 阻塞与 `udp_sendto` 每次 `getsockname` 双 IPC（可把 `AF_INET` 目的地址直连 `sendto`、省去一次 `getsockname` IPC 作为独立单变量项评估），不与 NACK 冷却混在一轮同时改多个变量。
     - 任何分支验收前都不靠超频到 1581 MHz 宣布达标；1020 MHz 未达标一律如实写未达标。
- 产物路径、SD A/B 标志与回退包：本轮无新 NRO。复用包 `E:\AICode\lianzidashi\levelup\Switch\dist\rx-test\9010-early-probe-gate\LevelUp-NX-v0.4.9010.nro`；SD 开关 `sdmc:/switch/levelup-nx/rx-single.flag`（有=逐包 `mmsgMode=0`；无=MMSG v3）与 `udp-pool-default.flag`（有=旧 `0xA500` 池 `mode=-1`；无=1 MiB 池）独立，下一步测试**只建 `rx-single.flag`**。回退兜底包 `E:\AICode\lianzidashi\levelup\Switch\dist\rx-test\LevelUp-NX-v0.4.9005.nro`。9007/9009 禁用；9010 默认 MMSG-on 与 9008 MMSG-on 均已真机失败勿再裸测。

### 9010 双日志回写（`rx-single.flag` A/B + 1581/1020 分段 + 部分游戏手柄无响应字节序根因）与新会话交接（2026-12-25 追加，纯日志分析，无新包）

- 日期：2026-12-25（日志 A 进程 `13:18:39.085–13:21:32.433` 约 173 s；日志 B 进程 `13:25:21.094–13:27:59.621` 约 158.5 s，均正常退出 `SHUTDOWN: complete`，无崩溃报告）。
- 版本 / 本地 tag / 源码 commit / 合并 PR 与 squash commit：
  - 两份日志被测包都是 **9010**（本地 tag `v0.4.9010`，源码 commit `ab9c3922c70fb66021490a678579891f9c3bb82e`，PR #32 合并 `81eecc3`）。本轮纯分析，无新构建、无新 tag。
  - 文档分支 `docs/rx-gamepad-order-and-single-pool-results`（从 `origin/main` `3dfccea` 新建，走 GitHub Flow 合并；合并哈希见本地 `RX-ROUNDS.md` 末尾与本节回写）。
- Build ID / NRO 字节数与 SHA-256 / 匹配 ELF 绝对路径：9010 Build ID `c91052dd3c2708ba393354218eb6c1cfa39a0e87`，NRO 21,524,361 B，SHA-256 `f88df59db61cf9a9c5ab6ac815ffa0a093ec9dffa531e27a00be34f2e998d095`；匹配 ELF `E:\AICode\lianzidashi\levelup\Switch\dist\rx-test\9010-early-probe-gate\symbols-v0.4.9010\LevelUp-NX-v0.4.9010.elf`（SHA-256 `9e9d16963a1113bf2802d4a5a17488487de241b8b41efad0a7a8a8005436b721`）。
- 基线 commit / 独立 worktree / 独立依赖前缀：本轮不改代码不重编；文档 worktree `E:\AICode\lianzidashi\levelup\Switch-handoff-doc-work`（基线 `origin/main` `3dfccea`）。源码核对只读使用 `Switch-9010-work`、`Switch-9010-deps/src/libjuice` 及同级 Go 参考 `E:\AICode\lianzidashi\levelup\go-client`；主目录 `Switch/`（detached `2623505` 与用户未提交文件）未触碰。
- 本轮输入证据（两份原始日志均已先复制持久化再分析，含 UID/IP 严禁上传）：
  - **日志 A（用户称「部分游戏手柄没反应」）**：持久副本 `E:\AICode\lianzidashi\levelup\handoff-9003\levelup-20261225-partial-gamepad-no-response.log`（69,188 B，448 行）；CSV 同目录 `20261225-gamepad-noresp-rx.csv`、`20261225-gamepad-noresp-mmsg.csv`。
    - 模式：9010 **MMSG-on**（`SWITCH-RX-MMSG32 init enabled=1 ... ver=3`，`mmsg_init_modes=[1]`，`mmsgMode=1`），1 MiB 池 `mode=1`；用户选 `profile=1`（`[Lobby] video profile=1`，`target resolution 1280x720 (mode=handheld, profile=1)` 720p）。
    - 游戏：`gameId=o0o3cwtg`、`pkg=53189`、`tier=0`、`startGame OK`、`Edge resource Edge-IP-已脱敏 basePort=38400 region=西南地区 vpadTotal=4 prealloc=1`、**`GameResource pre-allocated P1 vPad id=4 dpad=0`**、`/launch OK ... vpadCap=1 maxVpad=4`、`[Input] routing: hh=1 w=[0,0,0,0] -> p1=(hh=1,w=-1) p2=(w=-1) p2Hw=0 vpad2=0`。
  - **日志 B（用户称「不开超频还是卡，刚开始开的超频不卡，后面就开始卡」）**：持久副本 `E:\AICode\lianzidashi\levelup\handoff-9003\levelup-20261225-oc-start-later-stutter.log`（88,157 B，689 行）；CSV 同目录 `20261225-oc-stutter-rx.csv`、`20261225-oc-stutter-mmsg.csv`。
    - 模式：9010 **`rx-single.flag` 开启**（`SWITCH-RX-MMSG32 init enabled=0 ... ver=3`，`mmsg_init_modes=[0, 0]`，`mmsgMode=0` 纯逐包 `recvfrom`），1 MiB 池仍开（`udp pool size=1048576 mode=1`）。**正是上一轮指定的零新包 A/B 组合（1 MiB 大池 + 纯逐包）**。
    - 单进程两局：第 1 局 `13:25:25.066` 起 `gameId=3f36y8jz pkg=48681 tier=0 profile=1` 720p，预分配 `P1 vPad id=1 dpad=0`，首帧 `13:25:29.711`（2455 ms），`13:25:33.233` 用户退出；`13:25:38.584 [Lobby] video profile=3` 改画质后第 2 局 `13:25:43.173` 起同一 `gameId=3f36y8jz pkg=48681 tier=1` **1080P**（预分配 `vPad id=1`），首帧 `13:25:47.161`（`first frame after apply 2088ms`），一直玩到 `13:27:49.800` 退出（1080P 串流约 122.6 s）。
- 本轮唯一主改动：无代码改动；跑两套离线 CSV 报告、Python 字节布局模拟与分段加权统计、核对 Switch 手柄打包/vPad 生命周期/输入链源码并对照同级已实测 Go 客户端源码与实体手柄抓包注释、更正本地 `.devdocs/PROTOCOL_SPEC.md` §6.3 表（该文件**未被 Git 跟踪**，故本 Git 条目内已写入全部更正内容，保证独立 worktree 的新会话也能读到），并更新两份 Git 交接文档。
- 主机测试与离线核验原文：
  - 日志 A `rx_report.py`：`29 windows`，`mmsg_init_modes=[1] first_reference_broken=None`；`rx_mmsg_report.py` 全部非空窗 `decode_fps` 在 **54.74–60.35**（除首个不满窗 54.74 外其余 28 窗全部 59.83–60.35），`lost` 全 0、`nack` 汇总仅 10、`peak(reorderPeak)` 最大 7、RTT 27–37 ms、`cap_hits` 全 0、码率多数 0.09–3.4 Mbps、末 4 窗爬到 7.42–12.93 Mbps（证明 MMSG 在低码率/720p 包率下完全顺畅，故障只在高包率）。
  - 日志 A Python 字节模拟原文（复刻当前 `input_packet.cpp` push 顺序 vs Go `input.go:227` 抓包布局）：
    ```text
    vpadId=1: current inner[8..15]=1a 00 01 00 01 00 14 00 (10..11 ctrl?=1 12..13 mask?=1)
              Go-capture inner[8..15]=1a 00 01 00 01 00 14 00 (10..11 controller=1 12..13 mask=1)
    vpadId=4: current inner[8..15]=1a 00 01 00 04 00 14 00 (10..11 ctrl?=1 12..13 mask?=4)
              Go-capture inner[8..15]=1a 00 04 00 01 00 14 00 (10..11 controller=4 12..13 mask=1)
    ```
  - 日志 B `rx_report.py`：`1 session(s), 26 RX sample(s)`，`mmsg_init_modes=[0, 0]`，`first_reference_broken=13:26:04.724`，备注 `i=17 cpu 1581->1020`（窗口索引 17 即 `13:27:07.290` 结束窗）；`rx_mmsg_report.py` 全程 `mmsgMode=0`。
  - 日志 B 按 CSV 真实 `dur_s` 与 `[RX] emcMHz` 配对加权的精确分段输出原文：
    ```text
    cpu=1581/307/1331 n=16 dur=93.006s endRange=13:25:46.731..13:27:02.244 avgMbps=13.21 decFpsWavg=50.61 recvWavg=170.1us capHitsSum=1 lostDeltaSum=0
    cpu=1020/307/1331 n=9 dur=45.528s endRange=13:27:07.290..13:27:47.772 avgMbps=22.00 decFpsWavg=35.63 recvWavg=333.5us capHitsSum=92 lostDeltaSum=7812
    1581 high-rate segment (>20Mbps): n=7 dur=35.269s avgMbps=27.20 decFpsWavg=60.03 recvWavg=159.7us capSum=0 lostDeltaSum=0 span=13:26:21.949..13:26:52.177
    ```
  - 日志 B 1020 段（结束时间窗 `13:27:12.343` 起）关键计数：每窗 `pollRounds` 从 `13:27:12` 的 251 掉到 `13:27:22.448` 的 **14**、后续窗 **90 / 27 / 18 / 13 / 13**；`roundBusy` 均值随后为 **355,490 / 50,324 / 186,247 / 286,182 / 380,314 / 380,527 µs**；`lost_delta` 逐窗为 **12 / 1,728 / 942 / 1,256 / 1,903 / 1,971**（alive `lost` 到 7,812），`nack` alive（序号口径）从 390 涨到 **43,231**，`pli` alive 从 3 涨到 **31**；`reference broken` 在 1581 段仅早期一次（`13:26:04.724` 缺 24 包，随后 PLI 2→3 恢复且后续 50 余秒 `lost=0`），在 1020 段发生 **9 次**（`13:27:12.124` 至 `13:27:49.522`）；`decode_fps` 逐窗掉到 `39.16 / 20.54 / 38.36 / 25.87 / 17.36 / 6.11`。
  - 主机基线测试验证（确认旧测试锁定错误断言）：在 `Switch-9010-work` 用 MSVC VS18 BuildTools 跑 `test_m4_input_rumble`（未改源码）→ `test_m4_input_rumble: ALL PASSED`。可复现命令（在任一仓库根目录用 `.cmd` 调 `vcvars64.bat` 后执行，避免 Git Bash 直接调 cl 环境不全）：
    ```bat
    call "C:\Program Files (x86)\Microsoft Visual Studio\18\BuildTools\VC\Auxiliary\Build\vcvars64.bat"
    cl /nologo /EHsc /std:c++20 /utf-8 /DLEVELUP_HOST_TEST /DLEVELUP_NO_RTC /Iapp\src /Iapp\include /Fo:build\host-m4\ /Fe:build\host-m4\test_m4.exe tests\test_m4_input_rumble.cpp app\src\levelup\input_packet.cpp app\src\levelup\rumble_switch.cpp app\src\levelup\switch_input_bridge.cpp app\src\levelup\audren_hub.cpp app\src\levelup\ui_feedback.cpp app\src\levelup\crypto_util.cpp && build\host-m4\test_m4.exe
    ```
- 真机结果：
  - **日志 A（手柄没反应的根因链）**：
    - 视频流毫无问题：MMSG 在 720p 低包率下全程 ~60 fps 解码、`lost=0`、无断参考链，画面卡顿/收包瓶颈**不是**本次手柄无反应的原因。
    - 本地输入采集与网络发送全部健康：输入线程循环 `poll` EMA 稳定 ~3.99 ms（`max` 多数 4–7 ms），`dc->send` 耗时 EMA（`send`）约 350–500 µs（短暂最高 2.4 ms）；输入累计发包 `pkts` 空闲时按心跳每 5 s +50（10 Hz）稳定增长，在手柄活动段（`13:20:54`–`13:21:14`）增速升到每 5 s +57 / +68 / +100（约 20 Hz，证明按键/摇杆变化被本地采到并多发包）。`control DataChannel open`、握手已发（`VQ_FIRST=1 ok=1`）、`DC 1537 first echo RTT=29ms`、BE 心跳 ACK 持续到 #24。**包确实从 Switch 经 DataChannel 发出去了，是云端游戏没把它们当成对应手柄的输入。**
    - 字节级根因（三方互证：代码 + Go 实体手柄抓包 + 日志 `vpadId=4` 对照）：
      - Go 参考 `go-client/internal/input/input.go:227` 给出实体手柄 GameSir-Nova Lite 实测抓包：`00 00 00 1e | 0c 00 00 00 | 1a 00 | <controller> | 01 00 | 14 00 | <buttons>`；对应代码 `input.go:233-234` 先 `append(controller)`（u16le）再 `append(1, 0) // activeGamepadMask`。即 **inner `10..11` = `controller/vpadId`，inner `12..13` = `activeGamepadMask`（单手柄为 `0x0001`）**。
      - Switch `app/src/levelup/input_packet.cpp` 的 `buildGamepadPacket`（注释约 120–122 行、push 约 139–143 行）却写成先 `activeControllerCount`（inner `10..11`，外层 `pkt` 字节 `18..19`）再 `vpadId`（inner `12..13`，`pkt` 字节 `20..21`），注释误称对应 Android `PacketCreator.a(short activeCount, short vpadId, ...)` 参数顺序。本地 `.devdocs/PROTOCOL_SPEC.md` 旧 §6.3 也写错了这两个字段，是共同错误来源（已本地更正）。
      - 日志 A `m_vpadId` 取自 `GameResource` 预分配（`session_orchestrator.cpp:830-835` 把 `m_vpadId` 存为 `res.vpadInfo[0].vpadId` = **4**，`proto_lite.cpp:279-280` 解析 `PadInfo` field1=`vpadId`、field2=`dpadId` 无误），并在 `session_orchestrator.cpp:1001` `setPlayerVPadId(0, m_vpadId)` 与 `switch_input_bridge.cpp` `m_vpadId.load()` 传进 `buildGamepadPacket`。于是 `vpadId=4` 的局发出 `01 00 04 00`：云端按抓包格式读出「手柄号 controller = 1、活跃掩码 mask = 4」，而本会话真正分配的预手柄是 **4**、P1 掩码应为 **1** → 游戏忽略所有手柄包。对照组 `vpadId=1` 的局（`3f36y8jz` 预分配 `id=1`）两个字段恰好都是 `01 00`，写反了也完全看不出来——**这就是「部分游戏手柄没反应、部分游戏正常」的精确原因**。
    - vPad 生命周期旁证（非本次主因，但新会话要了解）：Switch 代码只要 `GameResource.vpadInfo[0]` 非空就置 `m_allocatedVPad=true` 和 `m_vpad1FromLs=false`，因此 vPad 分配线程里的 `while (!m_allocatedVPad.load() ...)`（`session_orchestrator.cpp:1221`）**跳过了 Edge `/addVPad2` 与 BE `cmd=33`**（即使 `/launch` 返回 `vpadCap=1`），退出时因 `fromLs=false` 走 BE `FreeVPad`（两份日志均 `FreeVPad Rsp cmd=36 err=0`）。Go `be.go:65` 注释允许「已有 PadInfo(vpadId>0) 则直接复用」，且能工作的 `id=1` 局也是同一跳过逻辑——所以**本轮先修字节序这个确定性错误，不动预分配复用分支**（列为后续若 `id` 修正后仍有个别游戏失败的第二检查点）。
  - **日志 B（`1 MiB 池 + 纯逐包` A/B 与 1581/1020 分段结果）**：
    - 1581 MHz（开局即超频）下：高码率 >20 Mbps 的 7 窗（35.27 s）加权 **27.20 Mbps、解码 60.03 fps、单包 `recvfrom` 均值 159.7 µs、1000 包顶格 0 次、`lost_delta=0`**；整个 1581 读数段（含前后低码率/过渡共 93 s 报告跨度）alive `lost` 始终为 0，`pollRounds` 维持 ~630–805 次/5 s，`roundBusy` 均值多为 0.6–4.5 ms，码率 25.2–29.3 Mbps 持续段稳定满 60 fps。用户「刚开始开超频不卡」与日志一致（仅开局 13:26:04 有一次 24 包缺口经 PLI 恢复）。
    - 频率切到 **1020 MHz**（`13:27:07.290` 结束窗首次报 `1020/307/1331`，对应用户「不开超频还是卡/后面开始卡」）后：前约 10 秒靠缓冲维持（`recv` 272–312 µs），随后 `13:27:12.124` 起反复 `reference broken`，`13:27:22.448` 起 `lost` 快速增长（累计到 7,812），每轮顶 1000 包、`pollRounds` 只剩 13–90 次/5 s、`roundBusy` 均值最高 380 ms，解码 fps 掉到 6–39 区间。**同一份日志、同一个包、同一个 1 MiB 池、同样的 `mmsgMode=0` 纯逐包，只隔着 CPU 频率变化**：EMC 始终 1331 MHz、GPU 始终 307 MHz，只有 CPU 1581→1020，单包 `recvfrom` 墙钟均值就从 ~160–170 µs 翻倍到 ~333 µs。这定量坐实了**单包 `recvfrom` 的 `svcSendSyncRequest`/`bsd` 往返墙钟对 CPU 频率高度敏感**，1 MiB 缓冲池只能推迟约 10–15 秒首丢、无法弥补稳态排空速率赤字。
    - 输入/菜单在 `rx-single.flag` 下恢复：1020 卡顿段输入 `poll` EMA 仍 ~3.99 ms、`send` EMA 只有 1.7–3 ms（远低于 MMSG 轮的 158 ms），`max` 间隔多在 6–28 ms（切换瞬间一次 138 ms），用户最终在 1020 MHz 正常呼出菜单并 `exitStream` 干净退出。**上一轮菜单打不开主要是 MMSG 默认长排空/风暴阻塞输入，而不是纯逐包本身。**
- 本轮新证实的事实 / 新证伪的假设 / 仍未证实的假设：
  - 新证实：① 部分游戏手柄无响应是客户端打包字段顺序错误（`vpadId` 与 `activeGamepadMask` 写反）叠加「`vpadId=1` 时恰好同值掩盖 bug」所致；② Switch `test_m4_input_rumble` 旧断言同样按错顺序写，所以测试绿灯没拦住；③ 1 MiB 池 + 纯 `recvfrom` 下输入线程和菜单恢复正常；④ 单包 `recvfrom` 墙钟在 1581（~160 µs）与 1020（~333 µs）下相差约 2 倍，CPU 频率是高码率排空的决定性外因（内核 `bsd`/调度侧机制尚未证实）。
  - 新证伪：① **「1 MiB 大 UDP 池单独 + 纯逐包即可在 1020 MHz 跑稳 1080p 30 Mbps」被证伪**（池 `mode=1` 确认生效仍丢包卡死）；② 「1020 卡是因为 `poll` 次数本身太多或只有 RR 太频繁」进一步弱化——纯逐包 1581 下每秒 ~135 次 `poll`、RR ~70–79/s 却能满 60 fps，瓶颈在单包接收墙钟与排空预算，而 1020 下又退化为超长 1000 包轮次。
  - 仍未证实：① 9011 修正手柄字节序后在该 `vpadId=4` 游戏及其他 `vpadId!=1` 游戏上真机手柄表现（需上机验证）；② 预分配复用跳过 `/addVPad2` 是否在个别游戏上还需额外 `/addVPad2` 绑定（本次 `id=4` 先由字节序解释，不提前叠加改动）；③ 1020 下缩小每轮公平上限或 NACK 单序号冷却各自能挽回多少流畅度（均待单变量真机测）；④ `cmd=33` fallback 参数差异（Switch `usage=0`/`dpadId` field4 vs Go `usage=2`）是否影响 `prealloc=0` 的游戏（本日志游戏有 prealloc 未走 fallback，**未证实相关**）。
- 下一轮判读条件与决策分支 + 新会话实施指南（交接重点）：
  1. **给新会话的起手阅读顺序（新会话第一件事按此读，不要先翻主目录旧工作树代码）**：
     - 先读工作区 `Switch/AGENTS.md` 的「工程纪律 / 编译与构建 / 发布纪律 / 1080P 卡顿排查轮次铁律」（含主目录未提交文件保护与已证伪红线）。
     - 用 `git fetch origin main` 后读 **`git show origin/main:docs/rx-round-handoff.md`** 的 §0 与本条（`9010 双日志回写…`），再读 `git show origin/main:docs/rx-stutter-complete-solution.md` 的假设状态表。**不要直接拿主目录 `Switch/` 里的旧文件当最新源码基线**（主目录停在 detached `2623505` 且有用户未提交改动）；一律从最新 `origin/main` 新建独立 worktree 开发。若要看原文/CSV，读本条目「输入证据」里的本机持久绝对路径（均在主目录外 `E:\AICode\lianzidashi\levelup\handoff-9003\`，任何 worktree 都能读）。
     - 协议更正：`.devdocs/PROTOCOL_SPEC.md` **不入 Git**（独立 worktree 没有它），其 §6.3 已在本机 `E:\AICode\lianzidashi\levelup\Switch\.devdocs\PROTOCOL_SPEC.md` 更正；本条目已内嵌正确的字节偏移，不依赖 `.devdocs` 也能干活。
  2. **确定性修复：9011 手柄 46 字节包字节序（改动清单与防坑）**：
     - `app/src/levelup/input_packet.cpp` `buildGamepadPacket`：把 inner `10..11` 改为写 **`vpadId`（LE u16）**、inner `12..13` 改为写 **`activeGamepadMask`（LE u16）**，删掉/更正 `PacketCreator.a(short activeCount, short vpadId...)` 的旧注释，改为引用 `go-client/internal/input/input.go:227-234` 实体抓包 `1a 00 | <controller> | 01 00 | 14 00`（注明参考来源与许可证，遵循开源署名规范）。其余字节（`0..9`、`14..15=0x14`、buttons/LT/RT/axes、`156`、`85`、`appendTail`、`wrapPacket`）一律不动。
     - `app/src/levelup/input_packet.hpp` 与调用方：末参 `activeControllerCount = 1` 语义改为掩码（建议改名 `activeGamepadMask = 1` 或保留参数名但在注释标明掩码语义，避免无关重构）。**核对所有传 `activeCount`（1 或 2 数量）的调用点**：`switch_input_bridge.cpp` 约 927/930 行（全零释放包传 1）、约 948–950 行与 1458–1485 行（把 `activeCount` 传进包的地方）——Go `input.go:234` 固定写 `01 00`（掩码 1），本轮单手柄/P1 直接传掩码 `1` 最贴近已验证抓包；P2 的掩码若按位掩码语义推导，在代码注释写明推导依据并默认保守值，不要继续把「数量 2」原样塞进 `12..13` 而不说明。
     - **同步改测试（关键！旧测试锁住了 bug）**：`tests/test_m4_input_rumble.cpp:122-123`（`vpadId=2` 用例，外层偏移 `pkt+18`、`pkt+20`）当前断言 `+18 == 1 (count)`、`+20 == 2 (vpadId)`，必须改为 **`readU16LE(pkt.data()+18) == vpadId`（此例 2）**、**`readU16LE(pkt.data()+20) == activeGamepadMask`（单手柄 1）**；`605-608` 双柄用例同理把 `+8+10` 改为 vpadId、`+8+12` 改为掩码。并**新增 `vpadId=4` 断言**（本次真机失败值）：`readU16LE(pkt.data()+18) == 4` 且 `readU16LE(pkt.data()+20) == 1`。建议先改测试跑一次确认旧实现失败（红），再改实现跑绿。
     - **不要顺手改的东西（避免污染验证）**：不要改 `input_packet.hpp` 的 `kPadA=0x1000` 等云端自定义键位常量或 `abxyLayoutMode`/`swapAbXy`（Go 的 XInput `0x0001` 常量是另一语境，不能照搬）；不要顺手改 `vpad` 预分配复用/`/addVPad2` 跳过逻辑；不要顺手改 `sendAllocVPad` 的 fallback 参数（`usage=0` vs Go `usage=2` 留作 `prealloc=0` 游戏仍失败时的下一候选）。真机验证手柄时，请用户找一个日志里 `GameResource pre-allocated P1 vPad id=` **不等于 1**（例如本次出问题的 `gameId=o0o3cwtg` / `pkg=53189`，日志出现 `id=4`）的游戏测，同时回归一个 `id=1` 的游戏。
  3. **1020 视频卡顿后续单变量路线（网络实验严守单变量，不靠超频达标）**：
     - 基线收敛：MMSG 吞吐已证伪且默认 MMSG 引发输入/菜单风暴，后续网络基线应统一为 **纯逐包 `recvfrom`（MMSG 默认关）**，再在其上每次只叠 **一个** 网络改动（手柄字节序修复只改已发包内部 controller/mask 两字段，不影响网络吞吐/RTT，但为遵守「一轮一件事」，建议新会话与用户确认是先单独出 9011 手柄修复包快速验证，还是与唯一一个网络改动分两个本地 tag 包顺序测；不要在同一轮里同时叠多个网络变量）。
     - **网络候选 A（直接针对本轮 1020 实测的 350 ms 长轮与持锁）**：缩小 `conn_poll_process_udp` 的每轮公平上限 `left`（`conn_poll.c` 当前 `int left = 1000;`，例如单变量降到 **128** 或 **256**）。红线原文只禁止「放大 1000 包公平上限」，缩小不触红线。依据：1020 纯逐包段 `pollRounds` 掉到 13–14 次/5 s、`roundBusy` 均值 350–380 ms（持 `registry->mutex` 跑完才回 `poll`/定时器维护），而 1581 顺时 `pollRounds` 高达 ~670/5 s 循环开销也很轻。建议做成 SD flag A/B 或独立 libjuice 补丁并在独立 deps 重编 `libjuice.a`，观测 `pollRounds`、`roundBusy` 均值/p99、`pktGapUs` p95/p99、RTT、首丢时间、`lost`/`avq` 与主观卡顿；若 `poll` IPC 次数开销抵消收益，如实记录。
     - **网络候选 B（NACK 重发放大器，不是首次排空根因）**：`app/src/levelup/h264_depacketizer.cpp:671` `RtpReorderBuffer` 的 NACK 只有 5 ms 全局间隔、无单序号冷却（本轮 9010 默认 MMSG 轮 62.93% 重复序号；纯逐包 1020 轮 NACK 序号也涨到 43,231）。单变量做法：首次缺失立即发 NACK（不加首次延迟），同一未确认序号加冷却窗（例如 40–60 ms，或可配参数）抑制重复重发。**严禁整包合并 `refactor/rtcp-rtt-nack` 分支**（红线），只局部改 `RtpReorderBuffer` 及其单测（`tests/test_m3_video_rtp.cpp` 相关断言同步补测「冷却期内不重复、冷却过后仍重发」）。预期指标看 `nackSeqs/repeatedNack`、`nackSendUs`、`send` 发送争用、RTT 与恢复时长；须如实承认它未必单独消除 `recvfrom` ~330 µs 的首次排空瓶颈。
  4. **工程与构建防坑清单（前几轮刚踩过，新会话务必照做）**：
     - GitHub Flow 全流程：`origin/main` → `git switch -c <type>/<topic>` → 只 `git add` 明确文件（禁止 `git add .`；CMake 会自动补丁 `extern/borealis` 使子模块显示 `m`，`extern/cmake/stage_runtime_deps.cmake` 可能有 CRLF 换行状态，都不要提交）→ Conventional Commit → `git push -u origin HEAD`（只推分支）→ `ghx pr create`（`C:\Users\Administrator\.dsh\bin\ghx.cmd` 全路径调用最稳，已配好 token 注入；GitHub 代理正常）→ `gh pr diff` 通读 + 验证原文评论 + 五项自审 `gh pr review --comment` → `gh pr merge --squash --delete-branch` → 同步本地 `main`（主工作树分支 checkout 在 `Switch/.agents/worktrees/dsh-e58e5bbc-2bc8`，在该目录 `git pull --ff-only origin main` 同步，不要在主目录 `Switch/` 切分支/reset）。日志/UID/IP 不上 GitHub（写 PR 前对 `git diff origin/main...HEAD` 跑密钥和 IPv4 扫描）。
     - 子模块：新 worktree 执行 `git submodule update --init --recursive extern/borealis extern/CImg extern/mdns extern/moonlight-common-c`（不必拉未用的 `extern/vcpkg`；确认 `moonlight-common-c` 下 `enet`/`nanors` 与 `borealis` 下 `SDL3`/`glfw` 已初始化）。
     - **本地 tag 与 CMake 版本读取时序（9010 踩过）**：`LEVELUP_RX_PROFILE=ON` 的 `LEVELUP_VERSION` 在 **CMake 配置期**靠 `git describe --tags --exact-match` 读取。必须在 **运行 cmake 之前** 把源码 commit 提交并打本地 tag `v0.4.9011`（先 `git tag -l` 查重），且**在 ON/OFF 的 cmake 配置完成之前不要往分支上追加未打 tag 的 docs 提交**（否则 HEAD 不再 exact-match tag，重配时版本号会退回 `0.4.22`）。tag 只留本地不推远端；OFF 构建 NACP `0.4.22` 是既有逻辑非错误。文档在验证打包完成后单独 commit，再推分支开 PR。
     - 独立依赖前缀：按规矩复制 `Switch-9005-deps` 到 `Switch-9011-deps` 改 `build_libjuice.sh` 内路径；若本轮不改 libjuice，重编后与 9005/9010 的 libjuice 关系如实核对（改 `conn_poll` 则重编并核对其它 `.a` SHA-256 与 9005 完全一致）。在 MSYS2 bash（`C:\devkitPro\msys2\usr\bin\bash.exe`）下构建，参照 `scripts/build_switch1_local.ps1` 或前轮 `build_on_off.sh`（`cmake -DPLATFORM_SWITCH=ON -DUSE_DEKO3D=ON -DLEVELUP_ENABLE_WEBRTC=ON -DLEVELUP_RX_PROFILE=ON -DLEVELUP_SWITCH_DEPS_PREFIX=<9011前缀>/switch`），`collect_release.py` 用**位置参数**：`python scripts/ci/collect_release.py v0.4.9011 build/ON dist/rx-test/9011-<topic>`（不要照抄 `--artifacts`）。交付文件名 `LevelUp-NX-v0.4.9011.nro`，匹配 ELF 放同目录 `symbols-v0.4.9011/`（勿拷 SD），核对 `readelf -n` Build ID 与 NRO 头一致、`objdump` 检查 `__wrap_*` 与 `conn_poll` 无 `tpidr_el0`、无 `recvmmsg`（除非计划本身否则不应出现）、OFF 无探针符号。
     - 探针与红线：保留 9010 已有的 `probesReady` 启动门控（`userAppInit` 早于 `__libc_init_array`，早期任何 C++ Logger/std::string 都禁碰）；不新增原生 `thread_local`；不重走 `recvmmsg`、不放大 1000 上限、不把 poll 优先级提到 UI(0x20)/输入(0x1F)/解码(0x24) 之上、不关 NACK 冒充流畅；验收口径固定 **1020/307/1331 MHz** 5 分钟平均实际呈现 ≥58 FPS（无 1 s 冻结、无持续饱和/反复等 IDR）+ 15 分钟热稳定，未测完一律写「已编译，待真机验证」。
  5. **每轮结束文档三件套**：更新 Git `docs/rx-round-handoff.md`（§0 + 文末按模板追加新轮次，历史只追加）与 `docs/rx-stutter-complete-solution.md`（假设表/总表/顶部状态同步），并更新本地 `Switch/dist/rx-test/RX-ROUNDS.md`（末尾追加）与上一轮目录 README 的追加结果回写（旧原文保留）。原始日志先复制到 `handoff-9003` 再分析并提醒用户退出客户端后再拷日志。
- 产物路径与回退：本轮无新 NRO。持久证据路径见上方「输入证据」。临时可用/回退：`dist/rx-test/LevelUp-NX-v0.4.9005.nro`（兜底能进游戏）；9010 + `rx-single.flag`（`dist/rx-test/9010-early-probe-gate/LevelUp-NX-v0.4.9010.nro` 加 SD 空文件 `rx-single.flag`，菜单/输入可用但 1020 视频仍卡，仅作对照不作达标）。9007、9009 禁用；9008/9010 默认 MMSG 不裸测。测完 9010 的 `rx-single.flag` 后用户可保留该 flag 直到新包说明（新包若默认关 MMSG 则不建 flag 也应走纯逐包，以新包 README 为准）。

### 9011 · 手柄包字节序修复 + 纯逐包默认基线 + `conn_poll` 每轮公平上限 1000→128（已编译，待真机验证）

- 日期：2026-12-25。
- 版本 / 本地 tag / 源码 commit / 合并 PR 与 squash commit：本地 tag `v0.4.9011`（仅留本机，不推远端 tag）→ 源码 commit `94d70abad024e90c53f6516ceae3fc216673aef5`；分支 `fix/rx-9011-gamepad-bytes-and-fair-cap`（从 `origin/main` `23ef5b5` 新建），PR [#35](https://github.com/John-L-CN/levelup-switch/pull/35)，squash 合并 `ccedc9b`（`fix(input): correct gamepad vpadId/mask byte order and cap UDP RX round (#35)`）。
- Build ID（`readelf -n`）/ NRO 字节数与 SHA-256 / 匹配 ELF 绝对路径：ON Build ID `4ce15df7a7357f897443ed8c7574129cc5983212`；NRO 21,528,457 B，SHA-256 `b149a0e7e3a96177988bb73b8d9e7d4a0e4df59d031f2962608798b60eee2575`；NACP `0.4.9011`。OFF Build ID `74a4bf3681df56efe9d113a89db76338542f680d`，OFF NRO 21,479,305 B（NACP `0.4.22`，既有逻辑）。匹配 ELF：`E:\AICode\lianzidashi\levelup\Switch\dist\rx-test\9011-gamepad-order-faircap\symbols-v0.4.9011\LevelUp-NX-v0.4.9011.elf`（SHA-256 `6f12ceea37a6e9058141939fc441373e0d7ae19c2c2f24af5a111ee58cb66264`，勿拷 SD）。
- 基线 commit / 独立 worktree / 独立依赖前缀（其它 .a 哈希是否不变）：基线 `origin/main` `23ef5b5`；独立 worktree `E:\AICode\lianzidashi\levelup\Switch-9011-work`（子模块递归初始化含 borealis SDL3/glfw、moonlight-common-c enet/nanors）；独立依赖前缀 `E:\AICode\lianzidashi\levelup\Switch-9011-deps`（复制自 9010-deps 改 `build_libjuice.sh` 路径，应用新补丁 `patch_libjuice_rx_fair_cap` 后全量重编）。核验：`libjuice.a`（SHA-256 `6f24ed9406c3ad77ed127e26fa93e5d3633d9014ca563714ff90500090d4e3d4`）21 个 `.o` 成员与 9010 `libjuice.a` 仅 `conn_poll.o` 不同；除 `libjuice.a` 外全部 `.a` 与 9005 前缀 SHA-256 完全一致。主目录 `Switch/`（detached `2623505` + 用户未提交改动）未触碰。
- 本轮输入证据（原始日志持久路径、模式自检行、时长、频率/画质/场景）：本轮为代码修复与构建轮，无新真机日志；输入依据为 9010 双日志（`handoff-9003/levelup-20261225-partial-gamepad-no-response.log` 与 `levelup-20261225-oc-start-later-stutter.log`）及同级参考 `E:\AICode\lianzidashi\levelup\go-client`（`internal/input/input.go:227-234`，commit `8fa8c66`；该仓库无顶层 LICENSE 文件，仅按实体手柄抓包字节布局改写，未复制其代码）。
- 本轮唯一主改动（与未改动的部分）：
  1. **手柄字节序（确定性与网络正交）**：`app/src/levelup/input_packet.cpp` `buildGamepadPacket` inner `10..11` 写 `vpadId`、`12..13` 写 `activeGamepadMask`（引用 Go 实体手柄抓包）；`input_packet.hpp` 末参改名 `activeGamepadMask = 1`；`switch_input_bridge.cpp` 三处调用改传掩码（单柄 `1`、双柄 `3`，注释注明按位掩码推导）；未改键位表/`abxyLayoutMode`/vpad 复用/`cmd=33` fallback。
  2. **网络单变量候选 A**：`scripts/switch1/patch_webrtc_deps.py` 新增幂等补丁 `patch_libjuice_rx_fair_cap`（sentinel `SWITCH-RX-FAIRCAPP`，`conn_poll.c`）：`conn_poll_process_udp` 每轮公平上限 `1000 → 128`（`rx-cap1000.flag` 恢复 `1000`），`batchHitCap` 按配置上限统计；同步把默认收包基线收敛为纯逐包（`switch_rx_mmsg` 默认 0，`rx-mmsg.flag` opt-in，`rx-single.flag` 仍强制逐包）；启动新增 `SWITCH-RX-FAIRCAPP init cap=%d flag=rx-cap1000.flag` 自检行。未改 NACK/RTCP/优先级/解码/画质/频率与 9010 `probesReady` 门控。
  3. **测试**：`tests/test_m4_input_rumble.cpp` 先改为正确断言（`+18=vpadId`、`+20=mask`）并在 `vpadId=2` 与双柄用例（传掩码 `3`）同步，新增 `vpadId=4` 精确字节断言（`04 00 01 00 14 00`）。
- 主机测试与 ON/OFF 构建核验原文（含 nm/objdump/Build ID/NACP 检查）：
  - 先红：改测试、未改实现时运行 `test_m4` → `Assertion failed: readU16LE(pkt.data() + 18) == 2, file tests\test_m4_input_rumble.cpp, line 123`。
  - 后绿：实现修复后 `test_m4_input_rumble: ALL PASSED`（普通与 `/fsanitize=address` 均 PASSED）；`test_rx_profile: ALL PASSED`（普通 + ASan）；`test_m3_video_rtp: ALL PASSED`；`python -m unittest tools.test_rx_report tools.test_rx_mmsg_report` → `Ran 3 tests ... OK`；`conn_poll.c` `-Wall -Wextra -Werror` 单编 `STRICT_WERROR_OK`。
  - ON/OFF 均编译成功（MSYS2 + devkitPro），`build/verify_9011.py` 末行 `ALL_9011_VERIFICATION_PASSED`：ON NACP `0.4.9011`、NRO 内嵌 Build ID 与 ELF 一致；ON 字符串含 `SWITCH-RX-FAIRCAPP`、`flag=rx-cap1000.flag`、`flag=rx-mmsg.flag`、`[RX2]/[RX3]/[RX4]`；`probesReady` 仍为单个 `.bss` WEAK OBJECT 且 4 个包装器/`switch_rx_probe` 均门控、`__wrap_setsockopt` 中门控早于 Logger 且无 `tpidr_el0`；`conn_poll_process_udp` 保留 devoptab 索引 + `strcmp` + `bsdRecvMMsg`（opt-in）+ `recvfrom` 回退、无 `recvmmsg`、无 `tpidr_el0`；`conn_poll.o` 反汇编无 `tpidr_el0`/`recvmmsg`；OFF NACP `0.4.22`、无探针字符串/符号。产物经 `python scripts/ci/collect_release.py v0.4.9011 build/ON <OUT>` 生成。
- 真机结果：**已编译，待真机验证**（手柄修复与 1020 cap 改动均未上机）。
- 本轮新排除的假设 / 新证实的事实 / 仍未证实的假设：本轮无新真机排除；新证实的是代码层根因与测试：旧 `test_m4` 断言按错序编写，改正后旧实现稳定见红；修复后 `vpadId=4` 精确输出 `inner[10..15]=04 00 01 00 14 00`、单柄/双柄掩码分别为 `1`/`3`。仍未证实：① `vpadId!=1`（尤其 `o0o3cwtg`/pkg=53189 `id=4`）真机手柄是否恢复且 `id=1` 游戏无回归；② cap 128 在 1020 MHz 下对 `roundBusy`/`pollRounds`/首丢/`lost`/`avq`/主观卡顿的真实收益（预期改善 350–380 ms 长轮持锁与输入/菜单响应；未必消除单包 `recvfrom` ~333 µs 的排空赤字）；③ 更小 `poll` 轮次带来的额外 `poll()` IPC 开销是否抵消收益；④ P2 掩码 `3` 的真机行为（无实体抓包，按位掩码推导）。
- 下一轮判读分支（如果 X 则做 Y，若回归则回退到哪个包）：
  1. 默认测试（不建任何 flag，纯逐包 + cap=128 + 1 MiB 池）：先验证手柄——重点测日志出现 `GameResource pre-allocated P1 vPad id=4`（或任一 `!=1`）的 `o0o3cwtg`/pkg=53189，并回归一个 `id=1` 游戏；同时看 1020 MHz 视频 ≥90 s（最好 3–5 分钟高动态）。日志自检：`version=0.4.9011`、`udp pool size=1048576 mode=1`、`SWITCH-RX-MMSG32 init enabled=0`、`SWITCH-RX-FAIRCAPP init cap=128`、`[RX4] mmsgMode=0`。
  2. 若手感/流畅度改善但未达 5 分钟 ≥58 FPS 验收 → 同包 A/B 建空文件 `rx-cap1000.flag` 复测同一场景，对比 `pollRounds`、`roundBusy` 均值/p99、首 `reference broken` 时间、`lost`/`avq`、输入 `poll/send`；再决定候选 B（NACK 单序号冷却，仅局部改 `RtpReorderBuffer`）。
  3. 若明显回归（额外 poll IPC 使排空更差）→ 下次构建撤回 cap 改动（恢复 1000 默认）或保留 flag 对照；兜底回退 `dist/rx-test/LevelUp-NX-v0.4.9005.nro` 或 9010 + `rx-single.flag`。
  4. 手柄若 `id=4` 仍无响应但 `id=1` 正常 → 下一候选是预分配复用跳过 `/addVPad2` 的绑定问题（不预先叠加）；若 `id=4` 恢复则不改。
- 产物路径、SD A/B 标志文件与回退包：NRO `E:\AICode\lianzidashi\levelup\Switch\dist\rx-test\9011-gamepad-order-faircap\LevelUp-NX-v0.4.9011.nro`；匹配 ELF 同目录 `symbols-v0.4.9011/LevelUp-NX-v0.4.9011.elf`（勿拷 SD）+ `verification.json`；说明 `9011-README-测试说明.md`。SD 标志（默认全部不建）：`rx-cap1000.flag` = 公平上限回 1000（A/B）；`rx-mmsg.flag` = 启用 MMSG32（已知失败）；`rx-single.flag` = 仍强制逐包（留着无妨）；`udp-pool-default.flag` 不建。回退 `dist/rx-test/LevelUp-NX-v0.4.9005.nro`。

### 9011 真机结果回写（手柄第二 bug：`start()` 重置 vpadId=1；cap=128 降轮时长但 1020 排空仍卡；新网络环境 RTT 抬高）

- 日期：2026-12-25。
- 版本 / 本地 tag / 源码 commit / 合并 PR 与 squash commit：被测包为 **9011**（本地 tag `v0.4.9011`，源码 commit `94d70abad024e90c53f6516ceae3fc216673aef5`，PR #35 squash `ccedc9b`）；本轮纯日志分析，无新构建、无新 tag。文档分支 `docs/rx-9011-field-results-vpad-reset`（从 `origin/main` `2285bbc` 新建），PR [#37](https://github.com/John-L-CN/levelup-switch/pull/37)，squash 合并 `758c2c7`。
- Build ID / NRO 字节数与 SHA-256 / 匹配 ELF 绝对路径：9011 ON Build ID `4ce15df7a7357f897443ed8c7574129cc5983212`，NRO 21,528,457 B，SHA-256 `b149a0e7e3a96177988bb73b8d9e7d4a0e4df59d031f2962608798b60eee2575`；匹配 ELF `E:\AICode\lianzidashi\levelup\Switch\dist\rx-test\9011-gamepad-order-faircap\symbols-v0.4.9011\LevelUp-NX-v0.4.9011.elf`（SHA-256 `6f12ceea37a6e9058141939fc441373e0d7ae19c2c2f24af5a111ee58cb66264`）。无新崩溃报告。
- 基线 commit / 独立 worktree / 独立依赖前缀：本轮不改代码、不重编；源码只读核对使用本地 `main` worktree（`Switch/.agents/worktrees/dsh-e58e5bbc-2bc8`，`2285bbc`）与 `Switch-9011-work`（`ccedc9b`）；文档 worktree `E:\AICode\lianzidashi\levelup\Switch-9011-result-doc-work`。主目录 `Switch/`（detached `2623505` + 用户未提交改动）未触碰。依赖/构建沿用 9011 基线（`Switch-9011-deps`）。
- 本轮输入证据（原始日志持久路径、模式自检行、时长、频率/画质/场景）：
  - 持久日志副本 `E:\AICode\lianzidashi\levelup\handoff-9003\levelup-20261225-9011-gamepad-and-stutter.log`（100,588 B，752 行，SHA-256 `2b781ac08141ef6e1cbb8582b6d6b7b55439689fd3f2b46bc3af4d29120118ac`）；离线 CSV `E:\AICode\lianzidashi\levelup\handoff-9003\20261225-9011-gamepad-stutter-rx.csv` 与 `20261225-9011-gamepad-stutter-mmsg.csv`（由 `tools/rx_report.py` / `tools/rx_mmsg_report.py` 生成）。原始日志含 UID/IP，严禁上传 GitHub/Release。
  - 单进程两局，全程 `version=0.4.9011`、`udp pool size=1048576 mode=1 probeErr=0`、`SWITCH-RX-MMSG32 init enabled=0 ... flag=rx-mmsg.flag ver=3`、`[RX4] mmsgMode=0`、`SWITCH-RX-FAIRCAPP init cap=128 flag=rx-cap1000.flag`、`1020/307/1331 MHz`、`1920x1080 profile=3`。
  - 局 1 `gameId=3f36y8jz pkg=48681`（`GameResource pre-allocated P1 vPad id=1`）：首帧 `14:50:58.217`，退出 `14:52:20.643`，串流约 82 s；首丢 `14:51:28.039`（缺口 143 包），`lost` 累计 8,855，5 次 `reference broken`。
  - 局 2 `gameId=o0o3cwtg pkg=53189`（`pre-allocated P1 vPad id=4`）：首帧 `14:52:46.108`（3335 ms），退出 `14:53:59.017`，串流约 73 s；首丢 `14:53:26.018`（缺口 47 包），`lost` 累计 12,949，11 次 `reference broken`。
  - 两局均 `[Input] routing: hh=0 w=[1,0,0,0] -> p1=(hh=0,w=0) p2=(w=-1)`（无线手柄）；输入 worker 正常（`in(poll≈3986–3996µs max≈4–11ms send≈34–5512µs)`，`pkts` 10 Hz 基线增长且活动段有额外变化包）。全程 `sent PLI+FIR` 51 次；`nack` 汇总 60,584、`repeatedNack` 53,167；`UI draw stall` 仅 2 次（46/62 ms，均在局 2 丢包后）。
- 本轮唯一主改动：无代码改动。完成两份 CSV、分段加权统计、源码定位（手柄 reset bug）与三处文档更新。
- 主机测试与离线核验原文：
  - `python tools/rx_report.py <log> --csv ... --summary`：`1 session(s), 32 RX sample(s)`，带一条 `i=17 nack rollback 28948->0 rr rollback 4256->0 pli rollback 15->0`（两局切换导致聚合回滚）；`rx_mmsg_report.py`：`windows=32 mmsg_init_modes=[0, 0] first_reference_broken=14:51:28.039`。
  - 分局统计：局 1 首丢前 `[RX-PRE]` 末桶 `fion=955383`（≈1 MiB 满），`recv` 窗均值 295–386 µs，`roundBusy` 窗均值 24.97–49.87 ms（p95/p99 偶达 131 ms），`batches/pollRounds` 100–159/5 s，`capHits` 80–110/5 s，`decode_fps` 丢包窗 14.6/26.1/32.9/34.2；局 2 首丢前 `fion=861984`，`recv` 321–415 µs，`roundBusy` 36.16–54.37 ms，`batches/pollRounds` 92–123/5 s，`capHits` 89–110/5 s，丢包后 `decode_fps` 16.5→9.2。对比 9010 `rx-single` 1020 段：`recv` 333.5 µs、`roundBusy` 均值最高 380 ms、`pollRounds` 13–14/5 s、`lost_delta` 7,812（45.5 s）。
  - 网络环境对照：本轮开局低码率 RTT 43–57 ms（旧网络 9010 同包 1581 段 13–37 ms），高码率/队列积压后 RTT 出现 1,093→1,696→3,689→4,510 ms（局 2 4,464 ms），`alive echo` 计数停滞；RTT 尖峰与 `fion` 逼近 1 MiB 同步出现。
- 真机结果：
  - **手柄（仍未解，定位第二确定性 bug）**：局 2 为 `pre-allocated P1 vPad id=4` 的 `o0o3cwtg`。代码链路：`session_orchestrator.cpp:1001-1002` 在 `m_input.start()`（`1028`）之前调用 `m_input.setPlayerVPadId(0, m_vpadId=4)`，而 `switch_input_bridge.cpp:891-892` 的 `SwitchInputBridge::start()` 无条件 `m_vpadId.store(1); m_vpadId2.store(0);` 把 4 重置回 1；预分配路径已在 `session_orchestrator.cpp:830-835` 置 `m_allocatedVPad=true`，分配线程 `1220-1232` 的 `while (!m_allocatedVPad.load())` 直接跳过，异步回调 `748` 不会再调用 setter。因此 9011 实际发出的手柄包 inner `10..11` 仍是 `01 00`（vpadId=1），而非云端要求的 `04 00`；id=1 的游戏碰巧不受影响。这就是「部分游戏手柄依然没反应」的精确原因。局 1/局 2 都是无线手柄 `w=[1,0,0,0]`，输入线程与发包正常。
  - **视频 + cap=128**：cap=128 达到预期调度效果（`roundBusy` 均值 30–54 ms、`pollRounds` ~100–160/5 s、输入/菜单 1020 下正常、两次干净退出），但 `recv` 单包仍 320–415 µs，高码率下每 5 s 触顶 80–110 次，`fion` 堆到 0.86–0.96 MiB 后首丢，之后 `reference broken` 16 次、`lost` 8,855+12,949、解码 fps 掉到 9–34，体感仍卡。
  - **是否网络环境原因**：不能只归因网络——首丢前 `fion` 已满、`recv` 与 9010 旧网络 1020 段同量级（~330 µs）、`RX-PRE` 每秒只排 2.5–2.9k 包，客户端 1020 排空赤字独立复现；但新网络基础 RTT 抬高（43–57 ms）且抖动/尖峰明显更差，是叠加放大因素。隔离办法：同一网络、同一 9011 包做 1020 vs 1581 分段对照。
- 本轮新证实 / 新证伪 / 仍未证实：
  - 新证实：① cap=128 显著缩短 `conn_poll_process` 单轮持锁时长（`roundBusy` 均值从 ~350–380 ms 降到 ~30–54 ms，`pollRounds` 升到 ~100–160/5 s），输入/菜单响应正常；② 9011 手柄无响应是 `SwitchInputBridge::start()` 重置预配 vPad ID（id=4→1）的第二个确定性 bug；③ 新网络环境基础 RTT/抖动明显差于旧网络（41–57 ms 低载基线、4.5 s 尖峰）。
  - 新证伪：① 「9011 修字节序后 `vpadId=4` 手柄即恢复」被证伪（reset bug 仍发 controller=1）；② 「cap=128 单独可救 1020 视频」被证伪（`recv` 均值未降、仍大量丢包）；③ 「纯网络环境问题」不能解释全部（客户端 1020 排空赤字独立复现）。
  - 仍未证实：① 9012 修 reset 后 `o0o3cwtg`（id=4）真机手柄恢复与 `id=1` 回归；② 新网络下 1581 是否仍满 60 fps（隔离网络贡献）；③ 1020 达标还缺哪一环（NACK 冷却/单包 IPC/调度）；④ P2 预配 vPad 同样会被 `start()` 重置（代码可见，未真机）。
- 下一轮判读条件与决策分支：
  1. **9012 单变量确定性修复（优先）**：去掉/条件化 `SwitchInputBridge::start()` 的 `m_vpadId.store(1)`/`m_vpadId2.store(0)`（构造期设默认或把 `setPlayerVPadId` 挪到 `start()` 之后），补 `test_m4` 回归断言「start() 保留预配的 P1/P2 vPad id（含 id=4）」，可加首包一次性 `vpadId/mask` 自检日志；不改网络代码。真机重点再测 `o0o3cwtg`/pkg=53189（id=4）并回归 `id=1` 游戏。
  2. **视频/网络**：先在同一网络用 9011（或 9012）做 1020 vs 1581 同场景对照，确认新网络对 1581 是否也掉帧/高 RTT；之后才按单变量推进候选 B（`RtpReorderBuffer` 单序号 NACK 冷却，局部改 + `test_m3` 补「冷却期内不重复、冷却后仍重发」），严禁整包合并 `refactor/rtcp-rtt-nack`、不关 NACK、不超频宣布达标。验收仍固定 1020/307/1331 MHz 5 分钟平均实际呈现 ≥58 FPS + 15 分钟热稳定。
  3. 若 9012 修复后 `id=4` 仍无响应，第二检查点才是预分配跳过 `/addVPad2` 的绑定问题或 `activeGamepadMask` 推导（当前先不叠加）。
- 产物路径、SD A/B 标志与回退包：本轮无新 NRO。复用 `E:\AICode\lianzidashi\levelup\Switch\dist\rx-test\9011-gamepad-order-faircap\LevelUp-NX-v0.4.9011.nro`；SD 标志同前（默认不建；`rx-cap1000.flag` A/B；`rx-mmsg.flag` 不建）。回退 `dist/rx-test/LevelUp-NX-v0.4.9005.nro` 或 9010 + `rx-single.flag`（对照）。

### 9012 · `SwitchInputBridge::start()` 保留预配 vPad ID（单变量修复手柄 `id != 1` 无响应；已编译，待真机验证）

- 日期：2026-12-25。
- 版本 / 本地 tag / 源码 commit / 合并 PR 与 squash commit：本地 tag `v0.4.9012`（仅留本机，不推远端 tag）→ 源码 commit `8defec214136b06daf0981aaa94af8edfb041696`；分支 `fix/rx-9012-preserve-vpad-id-9012`（从 `origin/main` `9eb5581` 新建），PR [#39](https://github.com/John-L-CN/levelup-switch/pull/39)，squash 合并 `57241c5`；文档分支 `docs/rx-9012-vpad-start-preserve`（从 `origin/main` `57241c5` 新建），PR [#40](https://github.com/John-L-CN/levelup-switch/pull/40)，squash 合并 `d9e060f`。
- Build ID（`readelf -n`）/ NRO 字节数与 SHA-256 / 匹配 ELF 绝对路径：ON Build ID `60491ead1d66816169d38e30ccb8a26ea08d1bfc`；NRO 21,528,457 B，SHA-256 `519efbf38f35460c72ffa028b4cdef80a93c25da087c7384bc803c251851c1fd`；NACP `0.4.9012`。OFF Build ID `adc079ec701e95c8e6af6da9da2a0f84fca8c10c`，OFF NRO 21,479,305 B（NACP `0.4.22`，既有逻辑）。匹配 ELF：`E:\AICode\lianzidashi\levelup\Switch\dist\rx-test\9012-vpad-start-preserve\symbols-v0.4.9012\LevelUp-NX-v0.4.9012.elf`（SHA-256 `1054bd9e3432ab0f2cddc42408766490b92bcaa583cb8ca20eb63345071e21bd`，勿拷 SD）。
- 基线 commit / 独立 worktree / 独立依赖前缀（其它 .a 哈希是否不变）：基线 `origin/main` `9eb5581`；独立 worktree `E:\AICode\lianzidashi\levelup\Switch-9012-work`（子模块递归初始化含 borealis SDL3/glfw、moonlight-common-c enet/nanors）；独立依赖前缀 `E:\AICode\lianzidashi\levelup\Switch-9012-deps`（复制自 9011-deps 并更新 `build_libjuice.sh` 路径后重跑；`libjuice.a` 21 个 `.o` 成员与 9011 逐字节一致，容器 SHA 因 `ar` 重打包为 `2b7ad2261731939b6145b247adb7c54d4169229a740ed3e895e5cb95bad7c11a`；除 `libjuice.a` 外全部 `.a` 与 9005 SHA-256 完全一致）。主目录 `Switch/`（detached `2623505` + 用户未提交改动）未触碰。
- 本轮输入证据（原始日志持久路径、模式自检行、时长、频率/画质/场景）：无新真机日志（本轮为代码修复+构建轮）；输入依据为 9011 真机日志 `E:\AICode\lianzidashi\levelup\handoff-9003\levelup-20261225-9011-gamepad-and-stutter.log` 与源码链路 `session_orchestrator.cpp:1001-1002`（start 前设 `m_vpadId=4`）/`:1028`（`m_input.start()`）/`switch_input_bridge.cpp:891-892`（start 内重置 1/0）/`session_orchestrator.cpp:830-835`（预分配置 `m_allocatedVPad=true` 跳过回调）。
- 本轮唯一主改动（与未改动的部分）：`app/src/levelup/switch_input_bridge.cpp` `SwitchInputBridge::start()` 删除 `m_vpadId.store(1); m_vpadId2.store(0);`（默认值仍由成员初始化器 `m_vpadId{1}`/`m_vpadId2{0}` 提供），并加注释说明保留会话预配 vPad ID；`tests/test_m4_input_rumble.cpp` 第 13 节新增回归：默认 1/0 → 预设 P1=4/P2=5 → `start()` 后仍为 4/5，`stop()` 释放包 inner `10..11` 实际分别 `04 00`/`05 00`、`12..13` `01 00`。网络侧（纯逐包、cap=128、1 MiB 池、`rx-cap1000.flag`/`rx-msg.flag`）、`probesReady` 门控、输入字节序/掩码逻辑、键位表、NACK/RTCP/优先级/解码/画质/频率均未改。
- 主机测试与 ON/OFF 构建核验原文（含 nm/objdump/Build ID/NACP 检查）：
  - 先红（仅改测试、未改实现）：`Assertion failed: bridge.vpadId() == 4, file tests\test_m4_input_rumble.cpp, line 732`。
  - 后绿（修复后）：`test_m4_input_rumble: ALL PASSED`（普通 + `/fsanitize=address`）、`test_rx_profile: ALL PASSED`（普通 + ASan）、`test_m3_video_rtp: ALL PASSED`、`python -m unittest tools.test_rx_report tools.test_rx_mmsg_report` → `Ran 3 tests ... OK`。注：首版测试因 `sent` 在 `bridge` 之后析构触发 ASan `stack-use-after-scope`（测试自身问题），已把 `sent` 声明移到 `bridge` 之前并重跑通过。
  - ON/OFF 均编译成功，`build/verify_9012.py` 末行 `ALL_9012_VERIFICATION_PASSED`：ON NACP `0.4.9012`、NRO 内嵌 Build ID 与 ELF 一致；ON 字符串含 `SWITCH-RX-FAIRCAPP`/`flag=rx-cap1000.flag`/`flag=rx-mmsg.flag`/`[RX2]/[RX3]/[RX4]`；`probesReady` 仍为单个 `.bss` WEAK OBJECT 且 4 个包装器/`switch_rx_probe` 门控、`__wrap_setsockopt` 中门控早于 Logger 且无 `tpidr_el0`；`conn_poll_process_udp` 保留 devoptab 索引 + `strcmp` + `bsdRecvMMsg`（opt-in）+ `recvfrom` 回退、无 `recvmmsg`/`tpidr_el0`；libjuice 21 成员与 9011 逐字节一致；OFF NACP `0.4.22`、无探针字符串/符号。产物经 `python scripts/ci/collect_release.py v0.4.9012 build/ON <OUT>` 生成。
- 真机结果：**已编译，待真机验证**（9012 手柄 reset 修复未上机；1020 视频排空赤字本轮未动，仍卡属预期）。
- 本轮新证实 / 新排除 / 仍未证实：本轮无新真机结论；代码层先红后绿证实 `start()` 会覆盖预配 vPad ID 且修复后保留。仍未证实：① `o0o3cwtg`（预配 id=4）真机手柄是否恢复、`id=1` 游戏无回归；② 若 `id=4` 仍无响应，下一检查点是预分配跳过 `/addVPad2` 的绑定或 `activeGamepadMask` 推导（本轮未叠加）；③ 1020 视频达标路径（需先同网络 1020 vs 1581 隔离网络，再考虑候选 B NACK 单序号冷却或单包 recv 方向）。
- 下一轮判读条件与决策分支：
  1. 默认无 flag 上机 9012：先测 `o0o3cwtg`/pkg=53189（`vPad id=4`）手柄响应，再回归 `id=1` 游戏（`3f36y8jz`/pkg=48681）；日志自检 `version=0.4.9012`、`udp pool size=1048576 mode=1`、`SWITCH-RX-MMSG32 init enabled=0`、`SWITCH-RX-FAIRCAPP init cap=128`、`[RX4] mmsgMode=0`、`[Input] routing` 正常。**先正常退出客户端再另存 levelup.log**。
  2. 若 `id=4` 恢复 → 手柄问题闭环；视频仍待 1020 排空方案（同网络 1020 vs 1581 对照后，候选 B `RtpReorderBuffer` 单序号 NACK 冷却作为下一网络单变量，严禁整包合并 `refactor/rtcp-rtt-nack`、不关 NACK、不超频宣布达标）。
  3. 若 `id=4` 仍无响应 → 下一轮才检查预分配跳过 `/addVPad2` 绑定（vpadCap=1/prealloc=1）或 `activeGamepadMask` 语义，不提前叠加。
  4. 若明显回归 → 回退 `dist/rx-test/LevelUp-NX-v0.4.9005.nro` 或 9010 + `rx-single.flag`。
- 产物路径、SD A/B 标志文件与回退包：NRO `E:\AICode\lianzidashi\levelup\Switch\dist\rx-test\9012-vpad-start-preserve\LevelUp-NX-v0.4.9012.nro`；匹配 ELF 同目录 `symbols-v0.4.9012/LevelUp-NX-v0.4.9012.elf`（勿拷 SD）+ `verification.json`；说明 `9012-README-测试说明.md`。SD 标志默认全部不建：`rx-cap1000.flag`（公平上限回 1000 A/B）；`rx-mmsg.flag`（启用 MMSG32，已知失败）；`rx-single.flag`（仍强制逐包，留着无妨）；`udp-pool-default.flag` 不建。回退 `dist/rx-test/LevelUp-NX-v0.4.9005.nro`。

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
