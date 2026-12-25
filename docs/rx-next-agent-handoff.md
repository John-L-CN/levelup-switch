# LevelUp-NX 接手文档（截至 2026-12-25，9012 包已编译、待真机验证）

> 这是给下一位 AI / 开发者的**单页接手总览**。权威滚动交接仍是 `docs/rx-round-handoff.md`（§0 当前状态 + 文末 9011/9012 条目），完整根因与实验表是 `docs/rx-stutter-complete-solution.md`。本文件只汇总"现在是什么状态、还有什么没解决、下一步怎么做、哪些红线不能踩"。

## 0. 先读与现状一句话

- 阅读顺序：本文件 → `docs/rx-round-handoff.md` 的 §0 与 9011/9012 条目 → `docs/rx-stutter-complete-solution.md` 的假设状态表与各轮总表。
- 代码最新 `57241c5`（PR #39，9012 修复）；文档基线 `aaeb25e`（PR #42 本接手文档，9012 回写 `94a284e`）。
- **当前最新待测包：`v0.4.9012`**（本地 tag `v0.4.9012`，仅留本机，不推远端；源码 commit `8defec214136b06daf0981aaa94af8edfb041696`）。
- 已解决/待确认：手柄 `vPad id != 1` 无响应的**两个**确定性 bug 已先后在 9011/9012 修复，9012 待真机确认。
- **仍未解决**：掌机 1080P（profile=3）约 30 Mbps 下、CPU 固定 **1020/307/1331 MHz** 时视频仍卡顿/丢包；9012 没有动网络代码。

## 1. 当前包指纹与位置

- 交付 NRO：`E:/AICode/lianzidashi/levelup/Switch/dist/rx-test/9012-vpad-start-preserve/LevelUp-NX-v0.4.9012.nro`
  - 21,528,457 B；SHA-256 `519efbf38f35460c72ffa028b4cdef80a93c25da087c7384bc803c251851c1fd`
  - Build ID `60491ead1d66816169d38e30ccb8a26ea08d1bfc`；NACP `0.4.9012`
- 匹配 ELF（勿拷 SD）：`E:/AICode/lianzidashi/levelup/Switch/dist/rx-test/9012-vpad-start-preserve/symbols-v0.4.9012/LevelUp-NX-v0.4.9012.elf`（SHA-256 `1054bd9e3432ab0f2cddc42408766490b92bcaa583cb8ca20eb63345071e21bd`）
- 测试说明：`dist/rx-test/9012-vpad-start-preserve/9012-README-测试说明.md`；本地总索引：`dist/rx-test/RX-ROUNDS.md`（末尾 9012 条目）。
- 回退/对照包：
  - 兜底：`dist/rx-test/LevelUp-NX-v0.4.9005.nro`（逐包收 + prio38/core1，已知能进游戏）
  - 对照：9010 + `rx-single.flag`（`dist/rx-test/9010-early-probe-gate/LevelUp-NX-v0.4.9010.nro`，输入/菜单可用但 1020 视频仍卡）
  - 禁用/勿裸测：9004、9007（首包 `strcmp` 崩）、9009（启动 Logger 空指针崩）；9008/9010 默认 MMSG-on 失败勿裸测。

### 9012 改了什么（单变量）

- 只改 `app/src/levelup/switch_input_bridge.cpp`：`SwitchInputBridge::start()` 不再执行 `m_vpadId.store(1)` / `m_vpadId2.store(0)`，保留 `session_orchestrator.cpp:1001-1002` 在 `start()` 前设置的预配 vPad ID（默认值仍由成员初始化器提供）。
- `tests/test_m4_input_rumble.cpp` 第 13 节新增回归：预设 P1=4/P2=5 → `start()` 后仍为 4/5 → `stop()` 释放包实际 inner `10..11` 为 `04 00`/`05 00`、mask `01 00`。
- 网络侧（纯逐包 + cap=128 + 1 MiB 池）、`probesReady` 门控、字节序/掩码、键位表、NACK/RTCP/优先级/解码/画质/频率均未改。
- 验证：先红 `Assertion failed: bridge.vpadId() == 4 ... line 732`；后绿 `test_m4`（普通+ASan）、`test_rx_profile`（普通+ASan）、`test_m3_video_rtp` 全 PASSED，tools 3 tests OK，`ALL_9012_VERIFICATION_PASSED`。

## 2. 未决问题 A：部分游戏手柄无响应（9012 待真机确认）

### 现象与证据

- 9010 真机日志（`handoff-9003/levelup-20261225-partial-gamepad-no-response.log`）：`gameId=o0o3cwtg` / `pkg=53189` 出现 `GameResource pre-allocated P1 vPad id=4`，输入线程与 DataChannel 发包健康，但游戏无响应；`id=1` 的游戏（`3f36y8jz`/pkg=48681）正常。
- 9011 真机日志（`handoff-9003/levelup-20261225-9011-gamepad-and-stutter.log`）：修完字节序后 o0o3cwtg 仍无响应。

### 两个已定位的根因（都在客户端）

1. **字段顺序写反（9011 修复）**：`app/src/levelup/input_packet.cpp` `buildGamepadPacket` 原先把 inner `10..11` 写成 `activeControllerCount`、`12..13` 写成 `vpadId`。依参考实现 `go-client/internal/input/input.go:227-234` 的实体手柄抓包，正确布局为 `inner 10..11 = vpadId`、`inner 12..13 = activeGamepadMask`（单手柄 `01 00`，双柄当前传 `3`）。9011 已修并加 `vpadId=4` 精确字节用例。
2. **启动时重置预配 vPad ID（9012 修复，待真机）**：`session_orchestrator.cpp:1001-1002` 在 `m_input.start()`（`1028`）之前 `setPlayerVPadId(0, m_vpadId=4)`，但 `switch_input_bridge.cpp` 的 `SwitchInputBridge::start()` 无条件 `m_vpadId.store(1); m_vpadId2.store(0);` 把 4 重置回 1；预分配路径已在 `session_orchestrator.cpp:830-835` 置 `m_allocatedVPad=true`，分配线程 `1220-1232` 会跳过，异步回调 `748` 不会再写回。所以 9011 实际发出的 inner `10..11` 仍是 `01 00`，云端期望 `04 00`。

### 下一步（先上机验证 9012）

1. SD 拷 `LevelUp-NX-v0.4.9012.nro`；`sdmc:/switch/levelup-nx/` 默认不建任何 flag（删掉 `rx-cap1000.flag`、`rx-mmsg.flag`、`udp-pool-default.flag`；`rx-single.flag` 留着无妨）。
2. 固定 `1020/307/1331 MHz`、1080P profile=3；先进 `o0o3cwtg`/pkg=53189（日志应见 `pre-allocated P1 vPad id=4`），确认手柄响应；再回归一个 `id=1` 游戏（`3f36y8jz`/pkg=48681）。
3. 日志自检：`version=0.4.9012`、`udp pool size=1048576 mode=1`、`SWITCH-RX-MMSG32 init enabled=0 ... flag=rx-mmsg.flag ver=3`、`SWITCH-RX-FAIRCAPP init cap=128 flag=rx-cap1000.flag`、`[RX4] mmsgMode=0`。
4. **先正常退出客户端**再复制 `sdmc:/switch/levelup-nx/levelup.log` 另存（不退出直接重启会覆盖）。

若 9012 后 `id=4` 仍无响应，再进入第二检查点（**不要提前叠加**）：
- 预分配复用路径跳过 Edge `/addVPad2`（`vpadCap=1`、`prealloc=1`）是否需要额外绑定；
- `activeGamepadMask` 对 `vpadId != 1` 是否仍应为 `1`（当前依 Go 实体抓包单柄写 1，双柄 3 为按位掩码推导，无 P2 抓包）；
- 不要顺手改 `input_packet.hpp` 的 `kPadA=0x1000` 等云端自定义键位常量/`abxyLayoutMode`/vPad 复用逻辑/`cmd=33` fallback 参数（`usage=0` vs Go `usage=2` 留到确有 `prealloc=0` 失败时再查）。

## 3. 未决问题 B：1080P 卡顿（1020 MHz 排空瓶颈，仍未解决）

### 当前最强证据（9010/9011 真机）

- **CPU 频率相关**：同包同池同 `mmsgMode=0` 纯逐包，1581 MHz 高码率段 7 窗 35.27 s 加权 27.20 Mbps / 60.03 fps / 单包 `recv` 159.7 µs / `lost=0`；切 1020 MHz 后单包 `recv` 均值 333.5 µs，`lost_delta` 7,812（45.5 s），1020 段 35.63 fps、`reference broken` 9 次。EMC 始终 1331、GPU 307，仅 CPU 变。
- **单包 `recvfrom` IPC 墙钟是硬约束**：1020 MHz 下 1/330 µs ≈ 3000 pkt/s 接近 1080P ~30 Mbps 的 ~3100–3300 pkt/s 到达率；5 s 窗 `pollRounds` 只有 13–14，单轮 `roundBusy` 均值最高 380 ms（`conn_poll_process` 持 `registry->mutex` 跑 1000 包）。
- **cap=128（9011 候选 A）实测**：`roundBusy` 均值降到 **25–54 ms**，`pollRounds` 升到 **92–329/5 s**，输入 `poll` EMA ~4 ms/`send` 0.03–5.5 ms，1020 下菜单两次正常开/退，`UI draw stall` 仅 2 次（46/62 ms）——调度/公平性改善已证实；但 `recv` 均值仍 **320–415 µs**，高码率窗 `capHits` 80–110/5 s，首丢前 `[RX-PRE] fion` 已 **955,383 / 861,984 B（≈1 MiB 满）**，局 1 `lost=8,855`、局 2 `lost=12,949`，`reference broken` 16 次，`decode_fps` 低至 9–34。**cap=128 单独不救 1020 视频（已证伪为视频单点解）**。
- **NACK 是放大器不是初始原因**：9011 两局 `nack` 60,584、`repeatedNack` 53,167，`sent PLI+FIR` 51 次；9010 MMSG 轮曾 62.93% 重复 NACK。首次缺口前 NACK=0。
- **网络环境注意事项**：9011 测试时用户换了网络环境，低载 RTT 从旧网络 13–37 ms 抬到 43–57 ms，高码率/队列积压时出现 1–4.5 s 尖峰。但首丢前客户端接收缓冲已堆满、`recv` 均值与旧 1020 段同量级，客户端排空赤字可独立复现；网络变差是叠加放大因素，**不能全归因于网络**。

### 已证伪 / 红线（不要重走）

- 已证伪：libnx POSIX `recvmmsg()` 批收（9004 回归 1.9 fps）、直调 `bsdRecvMMsg` MMSG32 吞吐摊薄（9010 摊销 306–490 µs/包且默认 MMSG 导致菜单/输入卡死）、单纯降低 RR/REMB 频率（9006-250ms）、1 MiB UDP 池单独救 1020 逐包（9010 `rx-single`）、把 poll 线程 prio 提到 38/绑 core1 当充分解（9005）、原生 `thread_local`/`TPIDR_EL0` 探针（9001 崩溃）、`SWITCH-DTLS-DEMUX-UNLOCKED` 旁路补丁、cap=128 单独解决 1020 视频（9011）。
- 红线：不要再用 libnx POSIX `recvmmsg()`；不要放大 1000（历史 1000 包上限）公平上限；不要把 poll 优先级提到 UI(0x20)/输入(0x1F)/解码(0x24) 之上；不要关 NACK 冒充流畅；不要靠超频宣布达标；不要整包合并 `refactor/rtcp-rtt-nack`；保留 9010 `probesReady` 启动门控（`userAppInit` 早于 `__libc_init_array`，早期不能碰 Logger/std::string）；热路径不逐包日志/分配/写 SD；新包装函数要 `objdump` 查无 `tpidr_el0`、`readelf -n` 核对 Build ID。

### 后续方向（按证据选，严守单变量）

1. **先隔离网络贡献**：同一网络、同一 9012 包做 1020 vs 1581 MHz 同场景分段对照；若 1581 也掉帧/高 RTT，说明新网络也是当前瓶颈之一；若 1581 仍满 60 fps，则继续按客户端 1020 排空问题处理。
2. **候选 B（NACK 重发放大器）**：`app/src/levelup/h264_depacketizer.cpp` 的 `RtpReorderBuffer` NACK 只有 5 ms 全局间隔、无单序号冷却。单变量做法：首次缺失立即发 NACK（不加首次延迟），同一未确认序号加冷却窗（如 40–60 ms 或可配参数），局部改 `RtpReorderBuffer` + `tests/test_m3_video_rtp.cpp` 补「冷却期内不重复、冷却过后仍重发」测试。预期指标：`nackSeqs/repeatedNack`、`nackSendUs`、`send` 争用、RTT/恢复时长；它未必单独消除 1020 单包 `recvfrom` ~330 µs 的排空赤字。
3. 任何新网络改动都必须单变量、同二进制 SD flag A/B 优先、写清自检日志。
4. **验收口径不变**：固定 `1020/307/1331 MHz`、掌机 1080P profile=3、高动态 ~30 Mbps 连续 5 分钟平均实际呈现 ≥58 FPS、无连续 ≥1 s 冻结、无持续队列饱和/反复 `reference broken`/等 IDR；随后 15 分钟热稳定 + 菜单/退出/二次进入/休眠唤醒。`[RX] decode=` 与 `[Perf] fps=` 都不能单独证明屏幕实际呈现 FPS，必须同时看 `avq drop/pskip/ovf/qwaitUs`、`reference broken`、最长卡顿与主观体验。

## 4. 工程约束与操作手册（接手必读）

- **主目录保护**：`E:/AICode/lianzidashi/levelup/Switch` 停在 detached `2623505`，含用户未提交改动（`api_client.cpp`、`lobby_activity.cpp`、`updater.cpp`、`tests/test_m2_protocol.cpp`、`extern/borealis`、`GEMINI_TASK.md` 等）。**禁止 reset/checkout 覆盖/清理/提交这些文件**。开发一律从最新 `origin/main` 新建独立 worktree（`git fetch origin main` → `git worktree add ../Switch-90XX-work -b <type>/<topic> origin/main`）。
- **子模块**：新 worktree 必须 `git submodule update --init --recursive extern/borealis extern/CImg extern/mdns extern/moonlight-common-c`（含 borealis `SDL3`/`glfw`、moonlight-common-c `enet`/`nanors`；不必拉未用的 `extern/vcpkg`）。
- **独立依赖前缀**：复制既有前缀（如 `Switch-9012-deps` → `Switch-90XX-deps`），改 `build_libjuice.sh` 根目录路径再按需重编；改 libjuice 时核对其它 `.a` SHA-256 与 9005 前缀一致，不改 libjuice 时核对 `libjuice.a` 成员与上一轮逐字节一致。绝不覆盖共享 `Switch/build/deps` 或其它轮前缀。
- **本地 tag 与 CMake 时序**：`LEVELUP_RX_PROFILE=ON` 的 `LEVELUP_VERSION` 在 CMake 配置期靠 `git describe --tags --exact-match` 读取（`CMakeLists.txt:81-90`）。先提交源码并打本地 tag `v0.4.90XX`（`git tag -l` / `git ls-remote --tags origin` 查重；**只留本机，不推远端 tag，不动正式 `LEVELUP_VERSION` 和 Release**）→ 再跑 cmake 配置/构建 → 构建验证完成后才提交 docs → 再推分支开 PR。OFF 构建 NACP 为 `0.4.22` 属既有逻辑。
- **构建命令（MSYS2 bash）**：`C:/devkitPro/msys2/usr/bin/bash.exe -lc "bash <worktree>/build/build_on_off.sh"`；脚本内容可参考 `Switch-9012-work/build/build_on_off.sh`：
  `cmake -G "Unix Makefiles" -B build/ON -DCMAKE_BUILD_TYPE=Release -DCMAKE_DEPENDS_USE_COMPILER=FALSE -DPLATFORM_SWITCH=ON -DUSE_DEKO3D=ON -DLEVELUP_ENABLE_WEBRTC=ON -DLEVELUP_RX_PROFILE=ON -DLEVELUP_SWITCH_DEPS_PREFIX=<prefix>/switch`，再 `make -C build/ON LevelUp-NX.nro -j4`；OFF 同理。构建可能超过 10 分钟，建议后台跑并轮询日志。
- **产物收集/核验**：`python scripts/ci/collect_release.py v0.4.90XX build/ON <out_dir>`（**位置参数**，不要用旧的 `--artifacts/--output`）；匹配 ELF 放同目录 `symbols-v0.4.90XX/`（勿拷 SD）。可复用/改写 `Switch-9012-work/build/verify_9012.py`：核对 NACP 版本、NRO 内嵌 Build ID=ELF `readelf -n`、ON 探针字符串/`probesReady` 门控/无 `tpidr_el0`/无 `recvmmsg`、OFF 无探针符号且 NACP `0.4.22`、依赖前缀哈希。
- **主机测试（VS BuildTools）**：可参考 `Switch-9012-work/build/run_m4_test.cmd`、`run_host_tests.cmd`：
  - `test_m4`（`test_m4_input_rumble.cpp` + `input_packet.cpp`、`rumble_switch.cpp`、`switch_input_bridge.cpp`、`audren_hub.cpp`、`ui_feedback.cpp`、`crypto_util.cpp`，宏 `LEVELUP_HOST_TEST LEVELUP_NO_RTC`），普通 + `/fsanitize=address`；
  - `test_rx_profile.cpp` 普通 + ASan；`test_m3_video_rtp.cpp` + `h264_depacketizer.cpp`、`video_pipeline.cpp`、`crypto_util.cpp`、`rtc_session.cpp`；
  - `python -m unittest tools.test_rx_report tools.test_rx_mmsg_report`。
- **GitHub Flow（全局强制）**：分支（从 `origin/main`）→ Conventional Commit → 只 `git add` 明确文件（禁止 `git add .`；CMake 会补丁 `extern/borealis`，`extern/cmake/stage_runtime_deps.cmake` 常有 CRLF 状态，不要提交）→ `git push -u origin HEAD` → 用 **`C:/Users/Administrator/.dsh/bin/ghx.cmd`** 全路径创建 PR（正文含 `## Summary` 和 `## Test`）→ `gh pr diff` 通读 + 验证评论 + `gh pr review --comment` 五项自审 → `gh pr merge --squash --delete-branch` → 在 `Switch/.agents/worktrees/dsh-e58e5bbc-2bc8` 里 `git pull --ff-only origin main` 同步（绝不在主目录 `Switch/` 操作）→ 清理临时 worktree/分支。写 PR 前对 `git diff origin/main...HEAD` 跑密钥模式与 IPv4 字面量扫描；**原始日志含 UID/IP，禁止入 Git、PR、Release**。
- **每轮结束文档三件套（强制，缺一视为未完成）**：
  1. `docs/rx-round-handoff.md`：更新 §0 当前状态 + 在文末模板前追加本轮完整条目（日期/版本 tag/commit/PR/构建 ID/SHA/ELF/worktree/deps/输入证据/唯一主改动/主机测试与 ON-OFF 验证原文/真机结果或"已编译待真机验证"/新证实-证伪-未证实/下一轮判读分支/产物与回退）。
  2. `docs/rx-stutter-complete-solution.md`：同步顶部状态、假设状态表（已证实/已证伪/未证实）、各轮结果总表。
  3. 本地 `Switch/dist/rx-test/RX-ROUNDS.md` 追加本轮记录（含持久日志副本/CSV 路径、SHA-256、给用户步骤），并在上一轮目录 README 末尾追加结果回写/跳转索引（历史只追加不删改）。
- **原始日志处理**：用户日志是只读证据，先复制到 `E:/AICode/lianzidashi/levelup/handoff-9003/` 并记录 SHA-256 再分析；跑 `python tools/rx_report.py LOG --csv ... --summary` 与 `python tools/rx_mmsg_report.py LOG --csv ... --summary`；提醒用户**先正常退出客户端再复制 `levelup.log`**（每次启动会截断）。
- **探针与安全**：不新增原生 `thread_local`/`TPIDR_EL0`；不重走 `recvmmsg`；不把 poll 优先级提到 UI/输入/解码之上；不关 NACK/超频冒充达标；保留 `probesReady` 启动门控；崩溃先按 Atmosphère 报告 Module ID/ELF Build ID 匹配 ELF 再 `addr2line`。引用第三方代码保留许可证与基点 commit（libjuice MPL-2.0，基点 `b89c792`）。

## 5. 关键文件索引（当前 `main 94a284e`）

- `app/src/levelup/input_packet.cpp` / `input_packet.hpp`：`buildGamepadPacket`（inner 布局、`activeGamepadMask` 参数、键位常量不可乱改）。
- `app/src/levelup/switch_input_bridge.cpp`：`SwitchInputBridge::start()`（~888，9012 已删除 vPad ID 重置）、`setPlayerVPadId`（~960）、workerLoop 输入采集与发包（~1016 起，两处路由/发包约 1450–1490）、`[Input] routing` 日志。
- `app/src/levelup/session_orchestrator.cpp`：GameResource 预分配 vPad 解析（830–835）、`setPlayerVPadId` 调用（1001–1002）、`m_input.start()`（1028）、vPad 分配线程/跳过逻辑（1132–1275）、BE 分配回调（742–765）。
- `app/src/levelup/h264_depacketizer.cpp`：`RtpReorderBuffer`（约 620–760，NACK 触发与全局 5 ms 限频约 671 起）——未来候选 B 改这里 + `tests/test_m3_video_rtp.cpp`。
- `scripts/switch1/patch_webrtc_deps.py`：libjuice 补丁链（`patch_libjuice_rx_probe`、`patch_libjuice_rx_sched`、`patch_libjuice_rx_mmsg`、`patch_libjuice_rx_fair_cap`）。9011 起默认纯逐包，`rx-mmsg.flag` 才启用 MMSG；`rx-cap1000.flag` 恢复 cap=1000。
- 依赖前缀 `Switch-9012-deps/src/libjuice/src/conn_poll.c`（含 SWITCH-RX-FAIRCAPP/cap=128、RX 探针、probesReady 依赖应用侧弱符号）。
- 探针/日志：`app/src/levelup/rx_profile.{hpp,cpp}`、`app/src/levelup/main.cpp`（`setProbesReady(true)`）。
- 工具：`tools/rx_report.py`、`tools/rx_mmsg_report.py`（及其单测）。
- 测试：`tests/test_m4_input_rumble.cpp`（手柄包/桥接回归）、`tests/test_m3_video_rtp.cpp`（RTP 重组/NACK）、`tests/test_rx_profile.cpp`。

## 6. 下一位 AI 的最短启动流程

1. 读本文件、`docs/rx-round-handoff.md` §0 与末尾 9011/9012 条目、`docs/rx-stutter-complete-solution.md` 的假设状态表。
2. 确认用户是否已给 9012 真机日志；若有：复制到 `handoff-9003/` → 跑两份 `rx_report`/`rx_mmsg_report` → 按 9011 同格式统计两局（手柄是否响应、`[Input] routing`、`pkts` 增长、`reference broken`、`lost`、`fio`、`recv`/`roundBusy`/`pollRounds`、RTT、`avq`、音频 plc/trim）→ 更新三处文档（GitHub Flow PR）。
3. 若手柄 `id=4` 在 9012 已恢复 → 转向 1020 视频：先同网络 1020 vs 1581 分段对照隔离网络；然后按单变量候选 B（NACK 单序号冷却）或其他单变量方案，遵守上述红线与验收口径。
4. 若手柄仍未恢复 → 按 §2 第二检查点排查（预分配跳过 `/addVPad2` 绑定或 mask 语义），先不要叠加网络改动。
5. 任何代码改动：新建 worktree/独立 deps 前缀/本地 tag/构建/主机测试/`verify` 脚本 → GitHub Flow → 三处文档 → 告诉用户拷哪个 NRO、SD flag 怎么放、先正常退出再另存 `levelup.log`。
