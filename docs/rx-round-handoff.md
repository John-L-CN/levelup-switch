# 重构分支逐轮交接

## 0. 当前状态速览

- 2026-12-29 首选测试包 9032-balance-3min，v0.4.9032 / de90258，Build ID 63cada51cdd191e7b83250ecb87333d63d8c24b9，NACP 0.4.9032，8790213 B，NRO SHA-256 e2e8a1b622c692553843d08761743321c028bbf10da36f2ed6bb3878538bac30，匹配 ELF b9862c2508de08eade867ba8f1c58aec0cc190d1dfd3cd569ad2d895b2b3c537。已编译并已落盘 SD（PUT 201），待真机验证。唯一新改动：串流内低余额「续费通知」横幅显示时长由 1 分钟改为 3 分钟（`min(60, remainSeconds)` → `min(180, remainSeconds)`）；保留 9031 的 1080p 准原生超频提示与 9030 双缓冲 2 图（`rx-swap3.flag` 回 3）。沿用两份密钥与 rx-age-off.flag，回退 9031/9030/9028。以下为历史状态。

- 2026-12-29 历史 9031-cpu-hint，v0.4.9031 / 5e6d3b6，Build ID dcb3bbddac4155f07633e52d628e4cf5069b4387，NACP 0.4.9031，NRO 8790213 B，SHA-256 ee959bdc…，ELF 34557b0c…。真机已启动确认（BOOT `0.4.9031` + `[Swap] images=2`）；用户对当前结果满意，720p 准原生三局与 1080p 准原生一局均稳定（详见末尾 9031 回写）。唯一改动为 1080p 准原生超频提示（设置页「画质」下方 + 确认弹窗）。以下为历史状态。

- 2026-12-29 历史 9030-swap2，v0.4.9030 / 9f87b09，Build ID 3db743671ec4ea7c0b97ceb9ed72703a5e94971e，NACP 0.4.9030，NRO 8790213 B，SHA-256 5f9f3799…，ELF f28ed9ae…。2026-12-29 22:25 真机已验证：BOOT `0.4.9030` + `[Swap] images=2`（2 图默认生效）。单局约 5 分钟全程 1020/307/1331（华北 Edge 116.136.46.152）：整体 fresh 56.60（含两段链路风暴窗 29.1/38.0 fps，broken=16），干净窗（maxGap<50ms）33 窗均值 58.59（9029 3 图 46 窗 59.44、9028 纯局 38 窗 59.35），7/33 窗 <58；用户主观反馈按键跟手明显改善（2 图省约一帧显示队列延迟的代价是干净窗节奏约 -0.85 fps）。recvfrom 占窗中位 72.5%（p90 86.1%、max 97.0%）、recvAvg 228 µs，1020 收包瓶颈未变；心跳 RTT 中位 36/p90 101/max 339，尖峰 339/154/194/160/159/101/258 均与 reference broken gap（10/84/71/17/13 等）同窗，该局 nackCalls 中位 0、总 NACK 3469，链路风暴独立于频率。用户同时观察到打开 sys-clk/插件控制菜单严重卡顿且某核 90%（与 recvfrom 占窗 72.5–97% 吻合）。以下为历史状态。

- 2026-12-29 历史 9029-pin-recv-core1，v0.4.9029 / a35f90b，Build ID d0b5b32104efc75259f602e514aed0882b036222，已合并 PR #61 但用户下一局仍在 9028 进程内（BOOT 0.4.9028），未取得 9029 真机数据；且 libjuice 收包线程已由 SWITCH-RX-SCHED 固定 core1，新增 pin 仅重复固定。以下为历史状态。

- 2026-12-29 历史首选 9028-input-2ms，v0.4.9028 / ca5fdae，Build ID fd158d393bf84be82ca1e25e9dabed81d11ead04。9028 真机（华东 Edge 27.222.10.176）：2 ms 轮询生效（poll≈1989 µs），1581 段 RTT 30–41 ms、recv util 52.8%、input maxPollGap 2 ms；1020 段 RTT 风暴 215–253 ms、recv util 89.7–95.1%、input maxPollGap 最高 139.5 ms、30 broken；draw workEmaUs 43–78 µs、workMaxUs<250 µs。以下为历史状态。

- 2026-12-29 历史首选 9027-input-fixed5，v0.4.9027 / 77af998，Build ID 6e2fc7531a31c7c94bed1bea4a79357e63c92269。9027 真机短局确认固定 5 ms（poll=4992us max=5009us），但本次为 1581 超频、华东 Edge，出现 gap 717 包与大量乱序/NACK；下一轮测试需在 1020 默认频率对照。以下为历史状态。

- 2026-12-29 历史首选 9026-socket-budget，v0.4.9026 / 993daf8，Build ID b29fc255a31a6e0ebb9bf8d89a5f2be754125b4e。9026 真机已验证游玩时长/消耗恢复显示，串流暂停监听与回大厅恢复监听生效；默认 1020 MHz 仍有链路/收包瓶颈丢包，切 1581 MHz 后干净。以下为历史状态。

- 2026-12-29 历史首选 9025-age-depth3，v0.4.9025 / e7c0b2a，Build ID 5d620482899fe5e2ad282fb6cc67f6aa22c708de。9025 真机已测：1080P 30 Mbps 干净窗 fresh 59.32、qwait 10.6–17.2 ms，帧龄 depth≥3 有效；本次链路丢包重（gap 747/91 包，7 broken），且 consumeData 仍 curl=7 socket 失败（见 9025 回写）。以下为历史状态。

- 2026-12-29 历史首选 9024-live-log，v0.4.9024 / 9091b87，Build ID 29415d15e3d304a3eca42dd0d36e3e7f8f1ba8d3。9024 真机已取整局日志并完成 1080P 30 Mbps 对照；本轮只作为历史与回退包。以下为历史记录。

- 2026-12-29 首选诊断包 9023-lan-accept，本地 v0.4.9023 / 3eb3e94，Build ID 19f22cc68f29b97fc7591aec4ece8f10b104cc54。已编译，待真机验证。沿用 rx-age-off.flag 和两份密钥，回退 9022。以下为历史状态。

- 2026-12-29 首选测试包 9022-lan-age，本地 v0.4.9022 / 3aab9f7，Build ID 51045a1f003f9db8a436f5daf6985607638ae4e5。已编译，待真机验证。默认 eager-age，rx-age-off.flag 回退 eager，整包回退 9021 或正式 v0.4.25。以下为历史状态。

- 2026-12-29 日志诊断首选 9021-log-http（本地 v0.4.9021 / 62fc732，Build ID 8cefcc1235e1ed483eb8649e8462d3a60a16d06c），已编译，待真机验证。用 log-http.key 启停，回退正式 v0.4.25。以下 9016 为历史记录。

- 首选包仍为 dist/rx-test/9016-srtp-pacing/LevelUp-NX-v0.4.9016.nro（本地 tag v0.4.9016 / d50eb57d3befc4999a89f7058abd04e51e776790，Build ID 9fb87a97169be1534fcd0af22c46764a95082c27，NACP 0.4.9016，8728773 B，NRO SHA-256 94b41549…；匹配 ELF 949d5634…）。本轮为 9016 真机回写：无新构建、无新 tag、未改代码。
- 9016 真机日志（2026-12-25 19:44–19:47，两局全程 1020/307/1331 未切频）：持久副本 E:\AICode\lianzidashi\levelup\handoff-9003/20261225-9016-defaultclock-levelup.log（62572 B，618 行，SHA-256 ff978dd6eb6555e914f64d5d795f3f130afb3150cd04e1b621cf57c2911b3c3f）；CSV 同目录 20261225-9016-defaultclock.csv（SHA-256 f8ef14f5787f9875382d286e86133cb84c1c3b135d425eb7577fe23a4d054f6d）。BOOT version=0.4.9016 launchPath=sdmc:/switch/LevelUp-NX-v0(1).4.9016.nro；启动自检 `[RX] srtp probe=1 autoReset=1 flag=rx-srtp-reset-off.flag`、`[RX] pacing llReserveOne=1 flag=rx-pace-legacy.flag`，未建任何 flag。原始日志含 UID/IP，禁入 Git/PR/Release。
- rx_field_report.py：session=1 draw_windows=16 broken=2 fresh_draw_fps=57.00 max_gap_us=200076；session=2 draw_windows=14 broken=2 fresh_draw_fps=56.66 max_gap_us=1383311。玩家反馈：明显不卡了，手柄正常。
- 手柄：S1 o0o3cwtg（pkg=53189，预配 id=4）Perf changes 8→61、pressedPkts 6→24；S2 3f36y8jz（pkg=48681，预配 id=1）changes 17→23、pressedPkts 22→28。S1 中途有 P2 路由/断开事件（19:45:15–28，vpad2=3），未影响 P1。双柄与震动仍未验收。
- 1 帧储备呈现生效：S1 1020 低/中载 11 窗 55.8 s（media 278/s、recvAvg(加权) 202 µs、util 5.6%、echoMax ≤56 ms、NACK 1 次）→ fresh 59.84 fps（10 窗 59.2–60.0、draw 调用 60.04/s、maxGap 33 ms、gaps100ms 0），9015 同条件为 41.67 fps；S2 高载恢复后 9 窗 45.1 s → fresh 58.45 fps（56.4–60.0、maxGap 50 ms、gaps100ms 0）。Perf 19:45:22（S1）：avq empty=1、hold=95、pskip=86、ovf=9、drop=95、qwaitUs 34385–39118 µs（较 9015 的 9–15 ms 约增 1 帧）、decUs 5.3 ms；S2 19:46:28 empty=105 全来自 1.38 s 缺口，19:46:58 仍 105。
- 1020 高载本次未崩：S1 高载 6 窗 30.2 s（media 2987/s、recvAvg 240 µs、util 71.7%、recvMax 最高 209.5 ms、echoMax ≤163 ms、RTT 26–41 ms、NACK 1 次/7274 µs）→ fresh 52.28 fps（49.6–54.8）、broken 2（19:45:24.351 FU-A frame dropped、19:45:36.475 gap 2）均由 IDR 快速恢复、maxGap 200 ms。S2 恢复后高载 9 窗 45.2 s（media 3040/s、recvAvg 215 µs、util 65.2%、recvMax ≤19.5 ms、echoMax ≤63 ms、RTT 13–38 ms、NACK 0）→ fresh 58.45 fps；含缺口窗 19:46:24 单独 5.0 s（2821/s、276 µs、util 77.7%、NACK 82 次）。S1 与 S2 差别在网络/边缘：S1 西南 101.206.243.50（RTT 37–41 ms、单窗 recvMax 209 ms、pskip 86/ovf 9 引起 ≥4 帧积压丢弃），S2 华北 116.136.46.140（RTT 13–38 ms、无 NACK）。
- S2 一次缺口：19:46:19.679 gap 92 pkts、19:46:20.988 gap 38 pkts；NACK 窗（19:46:24.686）82 次/212165 µs（4.2% 窗）、recvAvg 275 µs、recvMax 55.7 ms、hbSendUs 20.3 ms、echoMax 470 ms、RTT 58 ms；19:46:24.374 draw 窗 fresh 38.4 fps、maxGap 1383 ms、gaps100ms 4；两次 recovery IDR（20.971、21.105）后 19:46:29 起回到 59.4 fps。音频 19:46:28：dec=2687 drop=0 plc=16 trim=105 lat=40 ms，19:46:58 仍 drop=0/plc=16/trim=105；S1 音频全程 drop=0/plc=0/trim=0。
- SRTP 探针：32 行 [Srtp] 全程 fail=0、rtcpFail=0、resets=0、无 rtpE 输出；libRTC 无 SRTP/SRTCP 告警。9015 的 SRTP 级联拒收本次未复现（未进入 RTT 2.5 s 级拥塞），自动恢复路径未触发；探针在正常路径验证计数：高载窗 ~14.5k–15.7k ok/5 s（≈2.9–3.1k/s），rtcpOk ~370–400/5 s。
- 其余：S1 19:44:18→19:45:49（首帧 19:44:24.069，首帧耗时 3271 ms），有一次 `UI draw stall 48ms`（19:45:45.839）；S2 19:45:54→19:47:12（首帧 19:45:59.334，2239 ms）。S2 首窗 [RttPath] 19:45:58.883（media=14375、echoes=0）是 S1 尾部跨会话残留，不计入 S2 加权。
- 下一轮方向：(1) S1 高载 52.28 fps 且 pskip 86/ovf 9：可单变量 A/B 放宽 reserve 丢弃阈值（4→5）或 push 溢出保留 3，权衡 qwaitUs 当前 34–39 ms；(2) S2 的 92+38 包缺口/1.38 s gap 需在高动态复测确认是否偶发网络抖动；(3) SRTP 自动恢复仍需在 9015 同款拥塞条件复测，本轮未触发、未证实有效。9016 仍为首选，未达 5/15 分钟验收；回退 9015（9015-refactor-rtt）。

## 真机步骤

1. 只复制 LevelUp-NX-v0.4.9015.nro 到 sdmc:/switch/。按文件名启动，确认日志 BOOT 版本。无需实验 flag，9013 的 vpad-original.flag 在这里无效。先保留旧包。
2. 单手柄进此前无响应的游戏，首帧后连续按方向、确认，再试摇杆。至少停留 30 秒以便记录 Perf，记下是否恢复。再测一个正常游戏。
3. 良好网络、1020/307/1331 MHz、1080P 准原生、60 FPS、目标约 30 Mbps。可操作游戏内持续移动镜头 5 分钟，中途不切频、不进后台。卡顿时记大致时间。稳定后另测 15 分钟。
4. 正常退出后立即另存 sdmc:/switch/levelup-nx/levelup.log，重开会覆盖。若有回归可回退 9014，一次只测一个版本并单独保存日志。

## 逐轮历史与追加记录

## 2026-12-25 更正 9011–9013 手柄结论

9013 真机一局，P1 预配 4，dpad=0。Edge 二次申请返回 3，发送统计最终 changes=641、pressedPkts=165，玩家确认无响应。已证伪“再申请一次就能恢复”。保活或 API 成功均不能证明游戏接收。早前仅看 ID=1 的抓包，两个字段相等，不能据此判序。

本机 LightPlay 插件 v7.40.47.1 的 classes.dex（SHA-256 前缀 1bed5c79b3b4fb）与反编译结果交叉核对。com.light.play.binding.input.c 的实体手柄路径 1863 将预配编号写入设备 i，1496、1587–1589 将 f()、设备 i 依次传入。1678–1683 和 2428–2441 表明 f() 按设置取 1 或设备数。player.b 107–116 的日志标签有误导性，应按实参追踪。adapter.xrtc.base.datachannel.d 101–109 保序，core.controlstreamer.f 305–327 按小端写两个 short。故单柄 ID=4 时，包头后 inner 10..13 应为 01 00 04 00，双柄启用计数模式时数量为 2。屏幕虚拟手柄另有传 0 的入口，勿混用。未提交第三方源码或原始日志。

9013 视频记录共 25 窗，24 个绘制窗平均 51.22 新帧/秒，最长间隔 6416.859 ms，7 次 reference broken。1683 MHz 最后一个高码率窗 RTC 29167 kbps、RTT 70 ms，转为 1020 后三窗 RTT 125/230/463 ms、lost 增量 956/3328/2104、NACK 增量 1733/6944/7988，recv 均值 356/396/416 µs。此为窗口末频率，不能定位切频瞬间。

### 9014 · 主线对照试验（2026-12-25，已编译，待真机验证）

- v0.4.9014 / 0b29cf365be1bbf2b6a1c4ca3f3694fbd421fd29，fix/vpad-9014，基线 d02bd37。后续转重构分支，不将主线整包合入。GitHub 凭据不可用，无 PR。独立 worktree dist/rx-test/w14 与 d14/switch，重编 libjuice b89c792 (MPL-2.0)，对象与 9011 一致。
- dist/rx-test/9014-pad-order/LevelUp-NX-v0.4.9014.nro，Build ID 0419b9ff8468e305b746b582d05d93e48c236f9e，SHA-256 375c6fa25e80482d6ea8b19200e090f37c1089189f9d87aa66fd4bb8f47e15e8。同目录 symbols-v0.4.9014/LevelUp-NX-v0.4.9014.elf，SHA-256 45a55c94c99e6e435af966ba43b2f515bf89a94968a79b9988723b70f51b68ca。
- 以 9013 关闭补绑定为对照，唯一行为变量为官方字段布局。删除 9013 二次申请，保留预配和 [Draw]，从序列化包读回 count/id。默认无 flag。对照 9013 + vpad-original.flag。先红 Assertion failed: readU16LE(pkt.data() + 18) == 1，再绿 test_m4_input_rumble: ALL PASSED（普通、RX、两者 ASan），test_m3_video_rtp: ALL PASSED，test_rx_profile: ALL PASSED。ALL_9014_VERIFICATION_PASSED。ON 0.4.9014、OFF 0.4.22，nm/objdump/readelf、NACP 与头部一致，包装函数无 tpidr_el0。
- 官方字段顺序已证实，游戏是否响应未证实。后续优先 9015 精简重构版。若 count=1/id=4 且 pressedPkts 增长仍失败，查游戏对实体手柄支持和映射，勿再次盲目换号。

### 9015 · 重构分支接手（2026-12-25，已编译，待真机验证）

本轮完整指纹、基线和验证记录见 §0。下一轮只追加实测结果，不将 9013 现场数据当作本分支证据。

- 首选 dist/rx-test/9015-refactor-rtt/LevelUp-NX-v0.4.9015.nro，本地 tag v0.4.9015 / ada3387a45e541c192e63c43402992fbb933b983，Build ID 427be89b0ca5f7461d1c53c622f7f7524f51aa62，NACP 0.4.9015，8720581 字节。NRO SHA-256 c49d9daf632bb7f5dfe59ea4b2f9fad2684751c7e05ff4de732c9d512c5135e3。
- 匹配调试文件 dist/rx-test/9015-refactor-rtt/symbols-v0.4.9015/LevelUp-NX-v0.4.9015.elf，SHA-256 4a19c59c54a85ca1fa2853c758616616ae79e5539c0a712b10e08cf3638b5bb6。不拷 ELF 到 SD。
- 后续只从 refactor/rtcp-rtt-nack 开发，基线 9fce4e1（v0.4.21 精简线）→ 手柄修复 6c18a4c → 诊断 ada3387。独立工作树 dist/rx-test/refactor，依赖 d15/switch 与 d15/switch-ffmpeg-min。libjuice 基点 b89c792，MPL-2.0，沿用精简线现有 Switch 网络适配并独立重编，不带主线 RX-MMSG 补丁。其余库与 9005 核对一致，精简 FFmpeg 与原工作区一致。GitHub 凭据不可用，未发 PR、远端 tag 或 OTA。独立仓库的本地分支与原工作区同名分支分开。
- 行为改动仅保留 P1/P2 预配编号。此分支 fillGamepadPacket 已按实体手柄数量、编号顺序编码，未移入 9013 补绑定。测试版从实际 54 字节包统计 count/id 和按键变化，不记录按键内容。诊断功能仅 RX ON，记录 RttPath、Draw，RTC 状态窗口改为 5 秒。未修改网络收发和反馈策略，未超频、降码率或加队列。9014 与 9015 分支差异多，不能把两包对比当作网络单变量实验。
- 红测 Assertion failed: bridge.vpadId() == 4, file tests\test_m4_input_rumble.cpp, line 739。修后 test_m4_input_rumble: ALL PASSED（普通、RX 和各自 ASan），test_m3_video_rtp: ALL PASSED，Python Ran 3 tests / OK。旧主线脚本引用本分支没有的 test_rx_profile.cpp，已改用分支现有用例。9013 日志回放 session=1 draw_windows=24 broken=7，fresh_draw_fps=51.22 max_gap_us=6416859。
- ALL_9015_VERIFICATION_PASSED。OFF NACP 0.4.21，Build ID c23a276da80a2f4783f46a8227463ab66fb08bae，8712389 B。readelf 与 NRO 头、NACP、nm、objdump 核对通过。ON 存在 __wrap_recvfrom，无 tpidr_el0 与 POSIX recvmmsg，OFF 无该探针或新日志。两者均无二次申请实验。
- 9013 已证实 4→3 补绑定未恢复按键、接收时间占窗逼近 97%；详见 rx-stutter-complete-solution.md。9015 尚无真机日志，不能把 9013 的 RTT 或帧率算到本版。若 count=1/id=4 且 pressedPkts 增长仍不可控，优先核实目标游戏是否启用实体手柄映射。若 ID 未保留，核对 GameResource 与后续分配。视频按 RttPath 与 Draw 联合判读，暂未验收。目标为 5 分钟高动态实际呈现平均 ≥58 FPS、无连续 1 秒冻结、无持续队列饱和或反复等 IDR、音频输入无回退，另过 15 分钟热稳定。

### 9015 · 真机回写（2026-12-25，仅分析，无新构建）

- 版本/指纹沿用 §0：v0.4.9015，tag ada3387，Build ID 427be89b0ca5f7461d1c53c622f7f7524f51aa62，NRO SHA-256 c49d9daf…，匹配 ELF SHA-256 4a19c59c…；worktree dist/rx-test/refactor，依赖 d15/switch 与 d15/switch-ffmpeg-min。本轮无代码改动、无主机测试与 ON/OFF 重跑，沿用上条验证记录。
- 原始证据：E:\AICode\lianzidashi\levelup\handoff-9003\20261225-9015-defaultclock-levelup.log（138575 B，1298 行，SHA-256 3725dbafecc74d58e296a296fe2398a70d54117b2226fa19c39a16f0af91a6cf）；CSV 同目录 20261225-9015-defaultclock.csv（SHA-256 c9884cc628c8870a79242a4496e7e2eb9116ba062a2163b76728c5fd8e709596）。禁止把原始日志放进 Git/PR/Release。
- 四次连接（同一进程 16:31:31 启动，直到 16:40:25 退出）：
  - S1 16:31:34 launch o0o3cwtg（pkg=53189，P1 预配 vPad id=4，Edge 101.206.243.50，西南），首帧 16:31:43.486，16:35:58.946 停止，51 窗 256.8 s。
  - S2 16:36:03 同游戏，未出帧即于 16:37:03 停止（无 Perf/Draw）。
  - S3 16:37:04 同游戏，首帧 16:37:13.953，16:38:39.228 停止，18 窗 90.2 s。
  - S4 16:38:43 launch 3f36y8jz（pkg=48681，P1 预配 id=1，Edge 116.136.46.152，华北），首帧 16:38:48.751，16:39:59.417 停止，15 窗 76.1 s。
  - 全程 handheld profile=3，目标 1920x1080；9015 无 SD flag 机制。
- 手柄：S1 Perf pad(count=1 id=4)：16:32:11 changes=0/pressedPkts=0，16:33:11 45/28，16:33:41 59/42，16:34:11 65/48，16:34:41 65/48，16:35:11 71/54，16:35:41 89/79；S3 16:37:42 93/18、16:38:12 105/30；S4 pad(count=1 id=1) 16:39:17 与 16:39:47 均 7/31。玩家确认手柄恢复正常。
- 时钟：S1 全部 1020/307/1331 至 16:35:28 窗；窗末采样 16:35:33/38/43 为 1683，16:35:49/54 为 1581；S3 全部 1581；S4 至 16:39:24 窗末为 1581，16:39:29 起 1020。app 内只读频（rtt_probe 的 clkrstGetClockRate），无写频路径；无法从日志判断切频者/时刻（sys-clk、玩家或温控）。
- 1020 收包（按实际窗长加权；util=recvTotalUs/窗长）：
  - S1 1020 低/中载（media<8000/5s，38 窗 191.3 s）：108–562 media/s、recvAvg 259–282 µs、util 2.8–15.9%、recvMax 最高 29.1 ms、hbSendUs 最高 110.3 ms（16:33:23 窗）、echoMax 最高 345 ms、NACK 57 次/77397 µs；draw 16:31:48–16:34:54 共 38 窗 fresh 41.67 fps、draw 调用 60.01/s、maxGap 217 ms、gaps100ms 43（低载单独 43.64 fps）。
  - S1 1020 高载（≥8000/5s，7 窗 35.4 s，16:34:58–16:35:28）：2573 media/s、recvAvg(加权) 302 µs、util 77.6%（按序 74.4/72.8/69.9/81.2/91.4/79.1/74.3%）、recvMax 29.1 ms、hbSendUs 最高 16.7 ms、echoMax 最高 3972 ms、NACK 60 次/113275 µs；draw 16:34:58–16:35:34 fresh 15.62 fps、maxGap 15.85 s；16:35:08 起 fresh 0–35（16:35:19.672 一次 recovery IDR 后 16:35:23 窗 fresh=176/5 s）。
  - S4 1020（7 窗 35.2 s，16:39:29–16:39:59）：2731 media/s、recvAvg 350 µs（327/322/358/350/354/361/383）、util 95.7%（93.1/95.5/96.5/96.1/96.5/93.9/98.1%）、recvMax 最高 240 ms、hbSendUs 最高 11.2 ms、echoMax 最高 1005 ms、NACK 634 次/1303803 µs（3.70% 窗）、S4 全段 broken 29 次；draw 16:39:24–16:39:59 fresh 22.28 fps、maxGap 2.42 s。
- 1581 对照：
  - S3 全段（略去首窗残留）：17 窗 85.2 s：998 media/s、recvAvg 191 µs、util 19.0%、recvMax 15.1 ms、hbSendUs 3.6 ms、echoMax 398 ms、NACK 49 次/47518 µs；draw fresh 50.78 fps、maxGap 217 ms、broken 1（16:37:35.843 gap 1）。高载 4 窗 20.1 s（2475 media/s）：recvAvg 196 µs、util 48.4%、fresh≈49.4 fps；16:37:43 窗 kbps=29123。首窗 16:37:13.115（media=18490、echoes=0、util 77.8%）是 16:35:54 末次采样到 16:37:13 的跨会话残留（主体为 S1 末尾 1581 流量），不计入；如计入为 18 窗 90.2 s、1148/s、194 µs、util 22.3%。S4 首窗（media=479、echoes=0）也有少量残留，未剔除。
  - S4 1581 切频前高载只有 16:39:13 与 16:39:18 两窗：media 15133/13920（3027/2784 每秒）、recvAvg 186/219 µs、util 56.3/60.1%、recvMax 12.0/111.3 ms、echoMax 116/278 ms、fresh 48.44/48.25 fps；16:38:53–16:39:19 合计 51.31 fps。16:39:19–24 窗（窗末仍 1581）已出现 recvAvg 416 µs、recvMax 244 ms、util 85.6%、hbSendUs 29121 µs、echoMax 863 ms、NACK 84 次/140039 µs，并与 16:39:18.575 起的连续 broken/重等 IDR 重叠，不能当纯 1581 或纯 1020 证据。
- SRTP 拒收事件（仅 S1，新现象）：
  - 16:35:03.823 首个 reference broken：RTP seq gap 151 包（此前 [RTC] alive lost=0）。
  - 16:35:05.473–16:35:18.724 连续 13 条 `libRTC ... Number of SRTP packets received that had an unknown libSRTP failure`，843–3034/s；同段 alive rtp 72347(16:35:03)→75535→75677→80339。
  - 16:35:19.672 recovery IDR 入队；16:35:18.724 到 16:35:26.962 之间 8.2 s 无 SRTP 报告，alive rtp 16:35:18=80339→16:35:23=92985（约 2529/s），draw fresh 短暂回升 35.2→7.8 fps。
  - 16:35:24.758 再 broken（gap 74）；16:35:26.962 起 SRTP 报告恢复，2293–3850/s 持续到 16:35:56.504（共 44 条累计 105862，最高 3850/s）；16:35:35.443 起 SRTCP 同错误 18 条累计 987（最高 101/s）。全程无 `failed authentication checks` 与 `replay packets` 计数。
  - 16:35:33 起 alive rtp 每 5 s 只增 518/93/120/74/110 包（约 100/s 一次，之后 14.7–24/s），lost 每 5 s 增 12255/12829/13616/15709/12303；同期 [RttPath] media 仍 12.0k–18.1k/5 s（2.4–3.6k/s）。16:35:38 起窗末 1683/1581、recvAvg 178–196 µs、util 42–48%，仍未恢复；退出前 1.7 s 又有 3 次 broken（16:35:57.243/57.941/58.758，gap 13/7 与 FU-A dropped）；PLI+FIR 由 pli=5(16:35:03.833) 增至 pli=97(16:35:53.940)，约 0.3–0.6 s 一次。
  - libdatachannel 把 replay_fail 与 auth_fail 单独计数；这两类全程未出现，所以“unknown”是其它 libSRTP 状态。按 libsrtp2 的 srtp_unprotect() 路径，最可能是 replay_old / pkt_idx_old（入站 window_size=1024），也可能是其它非认证类状态；日志未记录 err code，机制未证实。
- 呈现/解码（新）：S1 1020 低中载干净网络下 draw 调用 60.01/s 而 fresh 41.67 fps；[Perf] 16:32:11–16:34:41：dec 58–60/s、decUs 4.4–10.2 ms、dqUs 0.2–21.6 ms、avq drop 478→3293、empty≈drop、pskip≈drop、ovf 0→304、burst 3–6、fps 57–60。S3 1581：draw 60.02/s、fresh 50.78 fps，Perf 16:37:42 decUs 6.2 ms/drop 310/empty 326/pskip 258/ovf 52，16:38:12 decUs 2.9 ms/drop 574/empty 589/pskip 466/ovf 108。S4 1020 段 draw 仍 60.00/s（UI 未卡死），fresh 22.28 fps。全程无 `UI draw stall` 日志。
- 音频：S1 16:34:41→16:35:11→16:35:41：aud dec 12458→14466→15205（30 s 解码量 3000→2000→740），drop 0→618→2550，plc 2→56→159，trim 49→56→133，lat 40→60 ms；S3 两次 Perf（16:37:42、16:38:12）drop=0、plc=1、trim 21/42、lat=40 ms；S4 16:39:17 drop=0/plc=2/trim=21/lat=20 ms，16:39:47（1020 段）drop=0/plc=83/trim=483/lat=60 ms。
- 已证实：手柄在 id=4 与 id=1 两局均可用；1020 高载 recvAvg 302–350 µs、util 77.6–98.1%，与 9013 同源的收包饱和；1581 高载 util 48–60%、仍只有 48–51 fresh fps；ll=1 零缓冲的 latest-wins 呈现独立于丢包丢帧（干净网络 1020 41.67 fps、1581 50.78 fps）；16:35 后 SRTP 级联拒收，CPU 恢复后仍不自愈；音频在 1020 高载/抖动段 drop/plc/trim 上升。
- 已证伪/新排除：“干净低码率下 1020 可达 60 fps”（41.67 fps）；“CPU 回到 1683/1581 视频即恢复”（16:35:38 后仍 fresh=0）；“SRTP 拒收伴随认证失败或 replay 计数”（两类计数未出现）。
- 未证实：unknown libSRTP 的真实 err code 与成因；扩大窗口或重建入站流能否恢复；切频时刻与原因；1581 能否达 58 fps；5 分钟与 15 分钟验收。
- 下一轮判读条件：加探针后，若 unknown 出现时 err=10/26（replay_old/pkt_idx_old）或其它固定值即可定性；若为 replay_old，优先单变量验证扩大入站 window_size 或按需重建入站流能否在 2–3 s 内恢复。呈现侧先在干净低载做 1 帧抖动储备/不丢策略的 A/B（只改 AVFrameQueue，不与网络改动叠加）。回退 9014 或 9005。

### 9016 · SRTP 状态探针与自动恢复 + 低延迟呈现 1 帧储备（2026-12-25，已编译，待真机验证）

- v0.4.9016 / d50eb57d3befc4999a89f7058abd04e51e776790，分支 refactor/rtcp-rtt-nack，基线 6bbfb40（9015 真机回写）。本地 tag v0.4.9016（未推远端，无 OTA）。独立 worktree dist/rx-test/refactor，依赖 d15/switch 与 d15/switch-ffmpeg-min（未重编库；全部 .a 哈希核验与基线一致，libjuice.a 沿用精简线重编版）。
- 产物 dist/rx-test/9016-srtp-pacing/LevelUp-NX-v0.4.9016.nro，8728773 B，NACP 0.4.9016，Build ID 9fb87a97169be1534fcd0af22c46764a95082c27，SHA-256 94b41549102a8f84a1f2021f0dc3427f62fcfe1867351412eaf0c5d2dcd6e0e1。匹配调试文件 dist/rx-test/9016-srtp-pacing/symbols-v0.4.9016/LevelUp-NX-v0.4.9016.elf，SHA-256 949d5634c765433fafaa6fa9c47f5c83dd3d36171f8554d38b58bf34ab138383，不拷 ELF 到 SD。
- 唯一改动（均 RX ON，OFF 保持原行为）：
  - `app/src/levelup/rtt_probe.hpp` + `app/src/levelup/srtp_guard.hpp` + `CMakeLists.txt`：`-Wl,--wrap=srtp_unprotect`/`--wrap=srtp_unprotect_rtcp`。包装器计 ok/fail 与每状态码计数，失败时（RTP 偏移 8，RTCP 偏移 4）读 SSRC 送 SrtpReplayGuard；同 SSRC 500 ms 内 ≥32 次 status 10(replay_old)/26(pkt_idx_old) → `srtp_remove_stream(ctx, ssrc)`，下一包走 ssrc_any_inbound 模板克隆新流（同密钥，无重协商），最小间隔 1000 ms；`rx-srtp-reset-off.flag` 关闭重置。`rtc_session.cpp` 每 5 s 在 [RttPath] 后打印 `[Srtp]` 与一次性 `[RX] srtp probe=1 autoReset=...`。
  - `app/src/streaming/AVFrameHolder.{hpp,cpp}` + `av_pacing.hpp` + `video_pipeline.cpp` + `session_orchestrator.cpp`：RX ON 的 latest-wins 默认 `llReserveOne=1`（深度≥2 才消费、深度 1 最多 hold 2 绘、深度≥4 丢到 2 后消费、push 溢出 keep 2），`rx-pace-legacy.flag` 恢复 9015 行为；`[RX] pacing llReserveOne=...` 启动自检；Perf avq 增加 `hold=`。仅 changed queue policy，未动网络/解码/频率/码率。
  - `tools/rx_field_report.py` + `tools/test_rx_field_report.py`：解析 `[Srtp]`（新列 srtp_ok/srtp_fail/srtcp_ok/srtcp_fail/srtp_resets/srtp_reset_en/srtp_errs）。
  - `tests/test_rx_9016.cpp`：SrtpReplayGuard（状态过滤、32/500 ms 阈值、1000 ms 节流、窗口过期、LRU 槽位）与 LlReservePolicy（Stale/Hold/Consume、hold 上限、丢弃计数）。
- 主机测试原文：`test_rx_9016: ALL PASSED`（普通与 ASan，首次运行暴露槽位未写回 SSRC 的用例失败，修复后通过）；`test_m3_video_rtp: ALL PASSED`；`test_m4_input_rumble: ALL PASSED`（普通、RX、RX ASan）；Python `Ran 3 tests in 0.000s / OK`。ON/OFF 构建成功；`build/verify_9016.py` → `ALL_9016_VERIFICATION_PASSED`（ON/OFF NACP、Build ID、ELF 匹配；ON 独有探针与 flag 字符串，OFF 全无；wrap 与 onSrtpFailure 无 tpidr_el0，onSrtpFailure 调 srtp_remove_stream，wrap 调真实 srtp_unprotect(_rtcp)；conn_poll_process_udp 无 recvmmsg/tpidr_el0）。OFF NACP 0.4.21，Build ID ed890974a28d1a1019ce48cfa2515c9f399fd345，8712389 B。
- 已证实（继承前轮）：手柄正常；1020 高载收包饱和；1581 仍不足 58 fps；ll=1 零缓冲在干净网络也丢帧；SRTP 拒收在 CPU 恢复后不自愈。
- 未证实（本轮待验）：unknown libSRTP 的真实状态码（探针会给出 rtpE<code> 分布）；`srtp_remove_stream` 是否能在 1–2 s 内恢复视频（日志应见 resets 增长、fail 回落、fresh 回升）；1 帧储备能否把干净低载 fresh 从 41.67 提到 ≥58 且不引入可见延迟/新卡顿。
- 下一轮判读：若干净低载 fresh 仍 <58，看 avq hold/pskip/empty/ovf 与 Perf qwaitUs；若 SRTP 再现崩溃而 resets=0，核对 rtpE<code>（若为 7/9 或其它则改恢复条件）；若 resets 增长但 fresh 不恢复，看 reference broken/IDR 节奏与 lost。回退 9015。

### 9016 · 真机回写（2026-12-25，仅分析，无新构建）

- 版本/指纹沿用 §0：v0.4.9016 / d50eb57，Build ID 9fb87a97…，NRO SHA-256 94b41549…，匹配 ELF SHA-256 949d5634…；worktree dist/rx-test/refactor，依赖 d15/switch 与 d15/switch-ffmpeg-min。本轮无代码改动、未重编、未重跑测试。
- 原始证据（禁入 Git/PR/Release）：E:/AICode/lianzidashi/levelup/handoff-9003/20261225-9016-defaultclock-levelup.log（62572 B，618 行，SHA-256 ff978dd6eb6555e914f64d5d795f3f130afb3150cd04e1b621cf57c2911b3c3f）；CSV 同目录 20261225-9016-defaultclock.csv（SHA-256 f8ef14f5787f9875382d286e86133cb84c1c3b135d425eb7577fe23a4d054f6d）。日志 BOOT version=0.4.9016 launchPath=sdmc:/switch/LevelUp-NX-v0(1).4.9016.nro；启动自检 `[RX] srtp probe=1 autoReset=1 flag=rx-srtp-reset-off.flag`、`[RX] pacing llReserveOne=1 flag=rx-pace-legacy.flag`，无其它 flag。
- 两局（同一进程 19:44:16 启动，19:47:13 退出；全程 1020/307/1331，未切频）：
  - S1 19:44:18 launch o0o3cwtg（pkg=53189，预配 P1 id=4，Edge 101.206.243.50 西南），首帧 19:44:24.069（耗时 3271 ms），19:45:49.064 停止，16 draw 窗。
  - S2 19:45:54 launch 3f36y8jz（pkg=48681，预配 P1 id=1，Edge 116.136.46.140 华北），首帧 19:45:59.334（2239 ms），19:47:12.128 停止，14 draw 窗。
- 手柄：S1 `pad(count=1 id=4)` changes=8→61、pressedPkts=6→24；S2 `pad(count=1 id=1)` changes=17→23、pressedPkts=22→28；玩家确认正常。S1 19:45:15–28 出现过 P2 路由/断开（vpad2=3），未影响 P1。双柄与震动未验收。
- 呈现（1 帧储备生效）：S1 低/中载 11 窗 55.8 s（media 278/s、recvAvg(加权) 202 µs、util 5.6%、echoMax ≤56 ms、NACK 1 次）→ fresh 59.84 fps（10 draw 窗 59.2–60.0、调用 60.04/s、maxGap 33.4 ms、gaps100 0）；9015 同条件 41.67。S1 高载 6 窗 30.2 s（media 2987/s、240 µs、util 71.7%、recvMax 最高 209.5 ms、echoMax ≤163 ms、RTT 26–41 ms、NACK 1 次/7274 µs）→ fresh 52.28 fps（49.6–54.8、maxGap 200.1 ms、gaps100 2）。S2 恢复后高载 9 窗 45.2 s（media 3040/s、215 µs、util 65.2%、recvMax ≤19.5 ms、echoMax ≤63 ms、RTT 13–38 ms、NACK 0）→ fresh 58.45 fps（9 draw 窗 56.4–60.0、maxGap 50.2 ms、gaps100 0）；含缺口窗 19:46:24 单独 5.0 s（2821/s、276 µs、77.7%、NACK 82 次）。S2 全段 56.66（含 38.4 dip）。S2 首窗 19:45:58.883（media=14375、echoes=0）为 S1 尾部跨会话残留，不计入。
- Perf 原文摘录：19:44:52.989（S1）aud dec=1804 drop=0 plc=0 trim=0 lat=30ms；vid decUs=2901 dqUs=5 depack=1739；avq(sz=3 ll=1 qwaitUs=39118 drop=4 empty=1 resync=0 ovf=0 pskip=4 hold=3 burst=3 fps=60)。19:45:22.993（S1）aud dec=4801 drop=0 plc=0 trim=0 lat=40ms；decUs=5266 dqUs=558；avq(sz=1 qwaitUs=34385 drop=95 empty=1 ovf=9 pskip=86 hold=95 burst=4 fps=57)。19:46:28.383（S2）aud dec=2687 drop=0 plc=16 trim=105 lat=40ms；vid gaps=98 oob=4 depack=1735 dec=1641 decUs=10835 dqUs=433 skip=1；avq(sz=2 qwaitUs=35493 drop=63 empty=105 ovf=15 pskip=48 hold=63 burst=6 fps=59)。19:46:58.387（S2）aud dec=5687 drop=0 plc=16 trim=105 lat=40ms；avq(sz=1 qwaitUs=35984 drop=95 empty=105 ovf=15 pskip=80 hold=95 burst=6 fps=60)。qwaitUs 34–39 ms，较 9015 的 9–15 ms 约增 1 帧。
- broken 与缺口：S1 19:45:24.351 FU-A frame dropped（IDR 19:45:24.368）、19:45:36.475 gap 2 pkts（IDR 19:45:36.652）；alive lost 0→323；有一次 `UI draw stall 48ms`（19:45:45.839）。S2 19:46:19.679 gap 92 pkts、19:46:20.988 gap 38 pkts（IDR 20.971/21.105），NACK 窗 19:46:24.686 82 次/212165 µs（4.2% 窗）、recvAvg 276 µs、recvMax 55.7 ms、hbSendUs 20.3 ms、echoMax 470 ms、RTT 58 ms；draw 窗 19:46:24.374 fresh 38.4 fps、maxGap 1383 ms、gaps100 4；19:46:29 起恢复 59.4 fps。
- SRTP：全程 32 行 `[Srtp]` fail=0、rtcpFail=0、resets=0，无 rtpE 字段；libRTC 无 SRTP/SRTCP 告警。高载窗 ok 约 14.5k–15.7k/5 s（≈2.9–3.1k/s）、rtcpOk 370–400/5 s。9015 的级联拒收本次未复现（未进入 RTT 2.5 s 级拥塞），自动恢复路径未触发；探针在正常路径有计数。
- 已证实：1 帧储备把 1020 干净低载 fresh 从 41.67 提到 59.84（S1），S2 恢复后高载 58.45 fps；1020 高载在 util 65.2–71.7%、recvAvg 215–240 µs 下未崩（RTT 13–41 ms、echoMax ≤470 ms）；音频无缺口时 drop=0/plc=0/trim=0，缺口段 plc=16/trim=105 后不再恶化。
- 未证实：SRTP 自动恢复有效性（未触发）；S1 高载仅 52.28 fps 的原因（S1 Edge 西南、RTT 37–41 ms 且 pskip 86/ovf 9、recvMax 209 ms；S2 华北 RTT 13–38 ms、NACK 0）；S2 92+38 包缺口/1.38 s gap 的成因；5 分钟与 15 分钟验收。
- 下一轮候选：单变量把 reserve 丢弃阈值 4→5（或 push 溢出 keep 3）看 S1 高载 pskip/ovf 与 fresh（注意 qwaitUs 现为 34–39 ms）；继续观察 S2 缺口是否偶发；在 9015 同款高拥塞/高抖动环境复测 SRTP 自动恢复。回退 9015。

## 2026-12-29 · 9021 局域网只读日志（PR #53）

- 基线 main 8cc881a，feat/log-http，独立工作树 Switch-log，build/deps 复制 d15 的 switch 和 switch-ffmpeg-min，switch/lib/*.a 哈希一致。代码 62fc732，本地 tag v0.4.9021。只增加日志读取，不改变输入、接收或呈现策略。
- dist/rx-test/9021-log-http/ 下 LevelUp-NX-v0.4.9021.nro SHA-256 e0778619632ca052c2ad85f90ecfef35b4c217287ea101cea6a3d36a732c0189，symbols-v0.4.9021/Moonlight.elf SHA-256 195b0cb3c7e89701bba21b8c8825aa672fb9e5844ec9bcba50c16fe67662a8cf。
- devkitPro ON NACP 0.4.9021，Build ID 8cefcc1235e1ed483eb8649e8462d3a60a16d06c。OFF NACP 0.4.25，Build ID c9a1da1cd365184658637c5d61720a58b66b8a67。两者 readelf 与 NRO 一致，objdump 检查 __wrap_* 无 TPIDR_EL0。
- MSYS2 主机临时联测原文 `client + follow + truncate PASS`、`HTTP PASS stop ms 133`。已证实缺失、畸形密钥禁用，错误认证及非指定路径拒绝，支持完整和增量下载。未产生真机日志或 CSV，无新证伪的性能假设。
- 已编译，待真机验证。运行 python tools/fetch_switch_log.py --init，将生成的 log-http.key 放到 sdmc:/switch/levelup-nx/ 并重启。仅可信局域网使用明文 HTTP。运行 python tools/fetch_switch_log.py SWITCH_IP --follow，端口 18080。删除 SD 密钥重启关闭。
- 同一包对比关闭、空闲和跟踪三种状态，验证 SD 写入中可读、内容连续、退出正常。固定默认频率及 profile=3，核对 qwaitUs、输入轮询、fresh draw、最长间隔、丢帧及音频。未经五分钟动态和十五分钟热稳定验证，不判定延迟或卡顿改善。

## 2026-12-29 · 9022 局域网升级与帧龄实验（PR #54）

- 基线 main 0490911，独立工作树 Switch-log，feat/lan-update-pacing，局域网提交 2154a1e，帧龄提交 3aab9f7，后者为本地 tag v0.4.9022。沿用隔离 build/deps/switch、switch-ffmpeg-min（d15 副本，无依赖改动）。不发 OTA。
- dist/rx-test/9022-lan-age/ 下 LevelUp-NX-v0.4.9022.nro SHA-256 60806bad01e2339c6570a1092464a96c430e630b6470e2d6a7c5a3dcb681f821，symbols-v0.4.9022/Moonlight.elf SHA-256 9ee4a4ec72cbdcc88b27f49833d11838a8c8e873b0ce563daca9bc396a2aadef。ON NACP 0.4.9022，Build ID 51045a1f003f9db8a436f5daf6985607638ae4e5。OFF NACP 0.4.25，Build ID 4fd6f3b519252f22a3ce676cbd6d081d6e28e939。readelf 与 NRO 一致，objdump 检查 ON/OFF 的 3/2 个 __wrap_* 无 TPIDR_EL0。
- 唯一呈现变量为 RX Eager 的帧龄跳过。旧深积压处理后仍至少两帧且队头等待达到 16667 µs 时额外丢一帧，计入 pskip 和 drop。低延迟开启、无旧 pacing 标志时为 eager-age。在 sdmc:/switch/levelup-nx/ 新建 rx-age-off.flag 重进串流回到 eager。主线 OFF 不开启帧龄策略或上传接口。
- 独立诊断工具在 RX 增加 PUT /update。首次手动放置 NRO 到 sdmc:/switch/ 和 log-http.key、lan-update.key 到 sdmc:/switch/levelup-nx/。电脑使用 python tools/push_switch_update.py --init 创建独立升级密钥，后续 python tools/push_switch_update.py SWITCH_IP NRO_PATH。只用可信局域网，HTTP 明文。只新增版本更高的文件，不覆盖运行文件，不自动重启。日志用 python tools/fetch_switch_log.py SWITCH_IP --follow。测试过程中不传包。
- MSYS2 临时 SD 目录与主机版本 0.4.9020 联测。原文 `test_rx_9017: ALL PASSED`、`age policy PASS`、`client + follow + truncate PASS`、`stop during signed PUT cleaned staging PASS`、`LAN PASS auth, signature, version, traversal, duplicate, bad hash, invalid NRO, real 201, conflict, byte equality`。
- 9021 直连 TCP 拒绝，无日志与 CSV。9022 已编译，待真机验证。先确认大厅 HTTP 提示及 GET，再固定 1020/307/1331、profile=3、约 30 Mbps 对比同包开关，记录 qwaitUs、fresh、pskip、drop、ovf、reference broken、最长呈现间隔及手感。未验证 5 分钟高动态和 15 分钟热稳定，未证实延迟改善。

## 2026-12-29 · 9023 HTTP 连接诊断（PR #55）

- 基线 main 935faac，分支 fix/lan-accept，独立工作树 Switch-log，沿用隔离的 build/deps/switch 与 switch-ffmpeg-min（d15 副本），不改依赖。测试包本地 tag v0.4.9023 / 3eb3e94。后续按用户要求单独排除正式版中的日志服务和升级模块，不发 OTA。
- dist/rx-test/9023-lan-accept/ 下 LevelUp-NX-v0.4.9023.nro SHA-256 21d231354156662b80bc8a4690993009dae23c6c7a076488687ec0360d217cba，symbols-v0.4.9023/Moonlight.elf SHA-256 5cbda437354ccb633f8f03303f9284a9d5abfdaf2b04f3994d57a2afb152df90。ON 0.4.9023 Build ID 19f22cc68f29b97fc7591aec4ece8f10b104cc54，OFF 0.4.25 Build ID 9d83b71b251cf4816ef156def1d8e0d5623ef576。readelf 与 NRO 一致，objdump 检查 ON/OFF 的 3/2 个 __wrap_* 无 TPIDR_EL0。
- 9022 真机从电脑连接成功后，即使未发送 HTTP 字节也立即收到重置，未获得日志或 CSV。已证伪本次重置由 HTTP 认证头错误导致，网络路径及 Switch 端具体原因未证实。
- 唯一实验变量是连接处理。接入后复核异常对端、先 poll 再读头、按次非阻塞收发，RX 在 UI 报告失败阶段。沿用 9022 的 input、eager-age、rx-age-off.flag 和双密钥，回退 9022。主机 MSYS2 原文 `client + follow + truncate PASS`、`HTTP PASS stop ms 121`、`fragmented GET 0.4 401`、`fragmented GET 1 200`、`signed upload byte equality PASS`。
- 已编译，待真机验证。只需将新版 NRO 拷到 SD /switch/ 并启动，保留原 log-http.key 与 lan-update.key。先看大厅提示，区分 peer、poll、recv、send 及无提示重置，再验证认证 GET 与增量读取。尚无画面延迟、5 分钟动态和 15 分钟热稳定结论。
- aea0674 配置隔离复测：OFF 链接清单不含两个模块，ELF 与 NRO 无服务符号及密钥路径。ON 验证用重编 Build ID bdddb578ca33e8714693f9d214c76a136c8aaa99，仅在 Switch-log/build/ON，不交付，不与上面已归档的测试包混用。

## 2026-12-29 · 9024 复用写入中的日志流（PR #56）

- 基线 main 7ccd83d，fix/lan-live-log，独立工作树 Switch-log，沿用 build/deps/switch 和 switch-ffmpeg-min（d15 独立副本，无依赖变更），本地 v0.4.9024 / 9091b87。
- dist/rx-test/9024-live-log/ 下 LevelUp-NX-v0.4.9024.nro SHA-256 533a436146f883917b385994b45cba88c03ac35314f220c68d82f0c63ea1ac8e，symbols-v0.4.9024/Moonlight.elf SHA-256 87e42270914c938eeaf540259239119bff62f3a21b949ed42b5448a5804e3584。ON 0.4.9024 Build ID 29415d15e3d304a3eca42dd0d36e3e7f8f1ba8d3，OFF 0.4.25 Build ID afae204fdf2778cc7c1b57bdf4b68ad7fa1490e1。readelf 与 NRO 一致，objdump 检查 ON/OFF 的 3/2 个 __wrap_* 无 TPIDR_EL0。OFF 无 HTTP 及局域网升级模块。
- 9023 真机已证实能接收 HTTP，匿名 401、带正确密钥 503。排除认证头错误导致 503。二次打开与 fstat 检查均可能返回 503，不能据此区分具体原因，未取得原始日志与 CSV。
- 本轮只调整日志读取。RX 复用同一读写流，记录快照长度，每次加锁读取至多 8 KiB，恢复末尾位置并解锁才发网络数据。MSYS2 主机联测原文 `Live FILE: 101000 lines, concurrent append, frozen snapshot, Range 206/416 PASS`、`SD writer byte equality PASS`。
- 保留两份密钥、eager-age 与 rx-age-off.flag，回退 9023。不改串流或手柄。9023 真机在间歇重置后恢复，匿名 GET 401，随后 PUT /update 对 8773829 字节的 9024 返回 201，已证实真机校验落盘，不自动重启。9024 已编译，待真机验证日志读取。读取成功以完整 GET 200、追加后 206 及内容连续为准。尚未验收 5 分钟动态与 15 分钟热稳定。


## 2026-12-29 · 9024 真机整局回写与 9025 帧龄储备修复

- 证据持久化（本机，不入 Git/PR/Release）：`E:\AICode\lianzidashi\levelup\handoff-9003\20261229-200748-546913-live-levelup.log`（128136 B，1062 行，SHA-256 6d503febd2667f2ed999664782eb56b3946cce406f204bbd7655dbd42c6b1e2a）；`20261229-200748-546913-live-levelup.log.csv`（46472 B，567 行，SHA-256 470992b425911fc2e4c21a6b45136c7e0870d7e1a87e146bfe9925073aaaf8ae）。BOOT `version=0.4.9024 launchPath=sdmc:/switch/LevelUp-NX-v0.4.9024.nro`；`[RX] pacing mode=eager-age`、`[RX] srtp probe=1 autoReset=1`，无旧 pacing flag 命中；全程 1020/307/1331。
- 9024 日志通道补记：大厅首次完整 GET 200（3388 B，37 行，内容止于 BOOT/大厅）、`Range: bytes=3388-` 返回 416 `bytes */3388`、随后 TCP 10054；游戏进行中（约 20:04–20:05 设备时间）多次连接被重置，未取得游戏中增量；退出串流回大厅后（约 20:06:53）完整 GET 200 取到含两局的整份日志（内容止于 20:06:31）。因此“复用活动流可读到整局日志”已证实（退出后读取）；游戏中 TCP 重置根因仍未证实。
- 两局（同一进程 19:54:18 启动，20:06:31 退出；本机 PC 时钟比设备时钟约快 55 s）：
  - S1 19:54:48 launch `3jvez657`（pkg=53224，720P profile=1，tier=0，华北 Edge 116.136.46.152），首帧 19:54:53.890（2481 ms），19:58:55.386 退出；48 draw 窗，fresh 59.12 fps，broken=0，maxGap 66.7 ms；码率约 2.4–2.6 Mbps。RTT 中位 26 ms（21–35），无 NACK/lost。输入 `poll=15992us`（静止空闲 16 ms）→ 活动时 4996 µs，最大 30003 µs。qwaitUs 6566–14927。
  - S2 19:59:15 launch `3f36y8jz`（pkg=48681，1080P 准原生 profile=3，tier=1 1.5x，同 Edge），首帧 19:59:20.024（2223 ms），20:06:30.519 退出；85 draw 窗，fresh 55.75 fps（剔除启动段后 78 窗 56.03），broken=6，maxGap 483341 µs（启动缺口）/283396 µs（中途丢包）。码率 26.3–30.0 Mbps（稳态约 29 Mbps）。
  - S2 呈现：`mode=eager-age`。Perf 13 条 qwaitUs 5.1–12.8 ms（中位 10.2），drop 145→1739、empty 192→1801、pskip 145→1739、ovf 0、hold 0、sz 0–1。pskip≈empty 且每 5 s 增约 20 帧：阈值 16667 µs 在队列深度 2 时几乎恒真，等于每次都丢掉 1 帧储备，导致下个绘制窗 underflow，fresh 掉到 56，低于 58。与 9018 capped 的 56.01 同级；9016 1 帧储备同条件为 58.45。
  - S2 网络/RTT：稳态（20:00 后，排除 20:03:40–57 丢包窗）74 个 RTC 样本中位 33 ms，p90 40 ms，max 47 ms，min 23 ms，stdev 5.4 ms；recvAvgUs 173–257（多数 176–194），util≈58–62%（2.85–3.1 s/5 s），稳态 NACK=0。两段丢包：19:59:39 gap 1+193 pkts、RTT 247 ms、NACK 186、recvMax 60.9 ms、echoMax 247 ms（draw 46.25 fps，maxGap 483 ms）；20:03:45 gap 8 与 20:03:51 gap 9、RTT 89 ms、NACK +40、recvMax 111 ms、UI draw stall 69 ms、同窗 input poll max 71433 µs（draw 53.0/54.7 fps，maxGap 283 ms）；20:04:52 FU-A frame dropped 后 IDR 恢复。SRTP 全程 fail=0/rtcpFail=0/resets=0。
  - S2 音频：aud dec 2863→41853，drop=0，plc 2→4，trim 28→42，lat=40 ms（plc/trim 仅在中途丢包窗 +2/+14）。
  - S2 手柄：pad(count=1 id=1) changes 2→182、pressedPkts 2→94；帧率与输入无回退。
  - “游戏内菜单时长/消耗显示 --”：日志确认每次 `[StreamView] consumeData failed: Couldn't connect to server`（19:59:49.777、20:06:27.410），同时 `[Dial] fetch dialpoints failed`、退出时 `stopGame failed: Couldn't connect to server (kept pending marker)` 与 `union release failed: ... Couldn't connect to server`。api_client 解析/构造与 9016 相同（本轮未改），9016 日志也有流中 Dial/Updater connect 失败，9011 有 consumeData resolve 失败；故非 9024 呈现或 UI 新改动引入，根因是串流期间 app 内 HTTPS/TCP 连接失败，具体 errno 未证实。9025 在 RX 中为 curl 失败附加 `[curl= osErrno= ip= dnsMs= connMs= totalMs=]`，不改请求行为。
- 9025 唯一行为改动：`av_pacing.hpp` `dropAged` 由 `depth >= 2` 改为 `depth >= 3`（阈值仍 16667 µs）。主机原文 `test_rx_9017: ALL PASSED`、`test_rx_9022` 退出 0（`RUN2OK`）。`python build/check_elf.py ON` 原文 `Build ID 5d620482899fe5e2ad282fb6cc67f6aa22c708de NACP b'0.4.9025'`、`LogHttp symbols OK, wrappers clean 3`；OFF `Build ID 2b592502b3f40406c7d13b9d667cfc8306a55aa2 NACP b'0.4.25'`、无 LogHttp/lan_update 符号、wrappers clean 2；与 NRO 头一致，ON 独有 osErrno/dnsMs 字符串、OFF 无。NRO 8773829 B。分支 `feat/rx-9025-age-depth3`，本地 tag v0.4.9025（e7c0b2a，基线 fbe8296），沿用 Switch-log 的 build/deps/switch 与 switch-ffmpeg-min。未推送远端 tag/OTA、未动正式版本。
- 判定：`eager-age` 的“降 qwait 且不损害 fresh”已证伪（9024 真机 56.0 vs 目标 58，qwait 5–13 ms）；`dropAged` 深度 2 消耗储备是直接机制。9025 待真机验证：期望 fresh 回到 58+，qwait 约 8–17 ms，pskip/empty 增速下降到仅深积压时；同时取得 consumeData 失败 errno 细节以定位 --。回退 9024。未达 5 分钟动态与 15 分钟热稳定，不提前宣布修复。
- 9025 包路径 `Switch/dist/rx-test/9025-age-depth3/LevelUp-NX-v0.4.9025.nro`，符号 `symbols-v0.4.9025/Moonlight.elf`。可直接 `python -B tools/push_switch_update.py 192.168.1.50 <绝对路径>`，201 后由用户从 `/switch/` 手动启动 9025；保留 9024 作为回退。


## 2026-12-29 · 9025 真机回写与 9026 套接字预算修复

- 证据（本机，不入 Git/PR/Release）：`E:\AICode\lianzidashi\levelup\handoff-9003\20261229-204229-983432-live-levelup.log`（66242 B，561 行，SHA-256 fa5973392861933212694501e327ba1525cdc5c38db8fa1d0dcfc2ee87ff91b4）；同名 `.csv`（22299 B，269 行，SHA-256 d2d750b30c2ce119a86d41ae5eb91be0797433a2160f05c57cf67c53694381b4）。BOOT `version=0.4.9025`，`[RX] pacing mode=eager-age`、srtp probe=1 autoReset=1，全程 1020/307/1331。
- 单局 20:36:19–20:41:38（约 5 分 20 秒），1080P 准原生 profile=3、tier=1、pkg=48681、华北 Edge 116.136.46.153，约 29 Mbps；62 draw 窗，broken=7，fresh 58.48（全段）/59.32（剔除 2 个丢包窗，60 窗），maxGap 1116673 µs。
- 呈现：qwaitUs 10.6–17.2 ms（早期 12.6/18.2/31.4），drop 28→227、empty 29→470、ovf 0→12、pskip 28→215、hold=0——depth≥3 后 2 帧队列不再砍储备，pskip/empty 增速远低于 9024。两个丢包窗 20:37:29 fresh 37.0 fps/maxGap 550 ms、20:39:24 fresh 35.2 fps/maxGap 667 ms；其余窗 55–60。
- 网络/RTT：稳态 RTT 中位 23 ms、p90 36 ms、min 17、max 84（63 样本）；尖峰 84 ms（20:39:05）、261 ms（20:39:25）、130 ms（20:41:01）。两段重丢包：20:37:25 gap1、20:37:26 gap1、20:37:26.883 gap 747 包（lost 0→721、NACK 62、echoMax 299 ms）；20:39:02 gap1、20:39:17 gap2、20:39:21 gap1、20:39:23.935 gap 91 包（lost→2055、NACK 1134、recvMax 35.4 ms、echoMax 868 ms）。另有 20:39:05/20:39:20 小 gap 1–2 包。接收 recvAvg 175–296 µs（多数 190–240）、util≈62–66%（3.1–3.3 s/5 s），无 UI draw stall，input poll 4.99 ms（单窗 max 20.3 ms）→ 未饱和、非 SRTP（fail=0/resets=0），本次丢包更可能在链路/Wi-Fi/边缘。
- 音频：drop=0，plc 0→15、trim 0→140、lat=40 ms；与 20:37/20:39 丢包同步上升。手柄 changes 2→?（日志显示 pkts 143→5672），输入正常。
- “菜单时长/消耗 --”仍复现：`consumeData failed: Couldn't connect to server [curl=7 osErrno=0 ip= dnsMs=1 connMs=0 totalMs=0]`（20:36:31）、`[curl=7 osErrno=0 ip= dnsMs=33 connMs=0 totalMs=33]`（20:41:36）；`Dial`、`stopGame` 同样失败。结合 libcurl 7.69 `Curl_socket` 失败路径不写 os_errno、DNS 走 sfdnsres 服务成功（dnsMs 1/33）、TCP connect 耗时 0 且无 primary IP：确认为 `socket()` 创建失败，疑串流期 bsd 套接字/缓冲预算被现有监听与串流套接字占满；具体 errno 待 9026 探针。
- 9026 行为改动：`LogHttp` 在 `startSession()` 前暂停（关闭监听并释放 fd/bsd 套接字），`exitStream()` 完全释放 RTC 后恢复监听；大厅日志读取不受影响，串流中 18080 主动关闭。RX 诊断：curl `CURLOPT_ERRORBUFFER` + 出错时创建/关闭最多 8 个 AF_INET SOCK_STREAM 探针并记录 `probeErrno/bsdErrno/bsdRes`。未改帧率策略、输入、接收或 OFF 行为。
- 9026 指纹：分支 `fix/rx-9026-socket-budget`，本地 tag v0.4.9026 / 993daf8（基线 ad25c9a），ON Build ID b29fc255a31a6e0ebb9bf8d89a5f2be754125b4e、NACP 0.4.9026、NRO 8782021 B、SHA-256 2de6dd59…、ELF 0045db71…；OFF Build ID 97e4db59fa08b68f9f1e9f520b6ccf6902c6a7c2、NACP 0.4.25、无 LogHttp/lan_update 符号、wrappers clean 2；ON 独有 probeTcpSockets/probeErrno/suspended while streaming 字符串，OFF 无；`build/check_elf.py ON` 输出 `LogHttp symbols OK, wrappers clean 3`。
- 判定：9025 的 depth≥3 修复已验证有效（干净窗 fresh 59.32 vs 9024 56.03，qwait 约 10–17 ms）；但本次链路丢包造成 7 broken 与 1.12 s 最长间隔，整体未达验收。9026 待真机验证 `--` 是否随监听释放恢复，并观察探针；若仍失败，按 probeErrno/bsdErrno 判断 newlib fd 还是 bsd 缓冲/套接字上限。回退 9025/9024。
- 包路径 `Switch/dist/rx-test/9026-socket-budget/LevelUp-NX-v0.4.9026.nro`，符号 `symbols-v0.4.9026/Moonlight.elf`。串流中用 PC 访问 18080 会连接被拒，属预期；退出串流回大厅恢复监听后再取整局日志。未验收 5 分钟动态与 15 分钟热稳定。


## 2026-12-29 · 9026 真机回写（-- 恢复）与 9027 输入固定 5 ms

- 证据（本机，不入 Git/PR/Release）：`E:\AICode\lianzidashi\levelup\handoff-9003\20261229-210748-801925-live-levelup.log`（72993 B，618 行，SHA-256 0190de29d9e891435d1ef8676291192a177f97521d7c03d8983feb320038482e）；同名 `.csv`（25236 B，305 行，SHA-256 57f623b844aacee95782fd149347c1c393c15d5ef9e49670fe4f62387ca2ad1c）。BOOT 0.4.9026，`[LOGHTTP] suspended while streaming` 21:00:42.941、`resumed after stream` 21:06:44.159；全程 `eager-age`，无 consumeData/Dial/stopGame 失败行（20:36 的失败消失），玩家确认游玩时长与消耗恢复显示。
- 单局 21:00:42–21:06:43，1080P profile=3、tier=1、约 29 Mbps；71 draw 窗，全段 fresh 58.34（加权 58.43），broken=9，maxGap 2366566 µs。默认 1020/307/1331（42 窗）：fresh 58.47（前 36 窗无丢包 59.44）、recvAvg 215 µs（加权）、util 60.1%、RTT 中位 25/p90 43/max 197 ms；21:03:48–21:04:24 出现 gap 3/92/1/1/126/853/259/222 包，NACK 36 次，audio plc 19/trim 161，4 个低窗（49.6/39.6/49.8/22.8 fps，maxGap 至 2.37 s）。21:04:23 切到 1581/307/1331（28 窗）：fresh 59.42、无低窗、recvAvg 157.5 µs、util 48.2%、RTT 中位 19/p90 28/max 42 ms；切换后仅 21:05:38 gap 1 包与 5 次 NACK，其余干净。GPU 307/EMC 1331 两段相同，仅 CPU 1020→1581，recvAvg 约按频率比下降（215→158 µs）→ 默认频率下丢包来自客户端收包吞吐余量不足（util 60–76%、recvMax 最高 46 ms），不是 SRTP（fail=0）或链路本身；与超频消除丢包一致。
- 9026 呈现：Perf qwaitUs 14.7–26.8 ms（早期 15.6/19.2/14.8/14.8/26.8/16.5/14.7/20.8/22.6/19.8/25.6），drop 16→211、empty 16→586、ovf 0、hold 0；input poll 4.99 ms（暂停菜单 29.8 ms）；手柄正常。
- 9026 探针未触发 socket 失败路径（consumeData 成功）；说明释放 1 个监听套接字已足够或串流套接字预算不再被顶满。
- 9027 唯一行为改动：`switch_input_bridge.cpp` 去掉静止 3 s 后 16 ms 分支，固定 5 ms 轮询（暂停 30 ms、100 ms 保活不变）；帧率、接收、OFF 不变。ON Build ID 6e2fc7531a31c7c94bed1bea4a79357e63c92269、NACP 0.4.9027、NRO 8782021 B、SHA-256 e689ca62…、ELF beda9134…；OFF Build ID cb1b57cf881597a7e6334f8dabd374a5a32a8fdf、NACP 0.4.25、无 LogHttp/lan_update、wrappers clean 2；`build/check_elf.py ON` 输出 `LogHttp symbols OK, wrappers clean 3`。
- 下一轮计划：先测 9027 静止后首按与连续输入；随后针对 1020 MHz 收包余量做单变量（如增大 bsd UDP recv 缓冲/隔离收包线程核），再进入 P3 低延迟 VSync/呈现测量（当前 `viGetDisplayVsyncEvent failed (0xe72)` 使低延迟 VSync 一直关闭）。回退 9026。
- 9027 包路径 `Switch/dist/rx-test/9027-input-fixed5/LevelUp-NX-v0.4.9027.nro`，符号 `symbols-v0.4.9027/Moonlight.elf`。


## 2026-12-29 · 9027 真机短局回写与 9028 输入 2 ms + 绘制耗时探针

- 证据（本机，不入 Git/PR/Release）：`E:\AICode\lianzidashi\levelup\handoff-9003\20261229-211929-749457-live-levelup.log`（30838 B，303 行，SHA-256 1f89d8807e170e45ecfcb76a2088b50bd6e970b93905aa8c5aaf9b4c06903bd9）；同名 `.csv`（5176 B，60 行，SHA-256 be92cdc7d71ff187a68680269d48c9cc2ad01549b8cf983eeebc7ab769e199ae）。BOOT 0.4.9027；`[LOGHTTP] suspended while streaming` 21:17:08.358 / `resumed after stream` 21:18:23.682；无 consumeData 失败。
- 单局 21:17:08–21:18:23（约 75 s），1080P profile=3、约 25 Mbps、Edge 华东 27.222.10.170；**全程 1581/307/1331**（非默认 1020）。14 draw 窗：fresh 59.28，13 窗 59.6–60.2 fps；21:18:19 gap 717 包 → 最后窗 269/5 s（53.8 fps，maxGap 100063 µs，broken 1）。RttPath：oob 19194/rtp 92577（约 20.7% 乱序），nackCalls 约 300/5 s，RTC alive nack 累计 6144，lost 0；RTT 21–33 ms 除末窗 76 ms；audio drop=1/plc=0/trim=0。1581 仍出现 717 包缺口，证明“超频即无丢包”不成立，链路/边缘乱序与丢包独立存在。
- 输入：`in(poll=4992us max=5005us)` 与 `in(poll=4992us max=5009us)`，空闲时不再 16 ms；changes 8→53、pressedPkts 11→54，5 ms 固定轮询已证实（静止后首按主观未量化）。qwaitUs 12.1/19.9 ms。
- 9028 行为改动：串流活跃轮询 5 ms→2 ms（500 Hz），暂停菜单 30 ms / 100 ms 保活不变；静态无线扫描 divisor 20→50、触摸扫描 3→7，保持约 100 ms / 14 ms 墙钟节奏，避免额外 HID IPC。RX 诊断：`[Draw]` 追加 `workEmaUs/workMaxUs`，测量 AVFrame 取出 + renderer draw 墙钟，用于 P3 拆分队列等待与绘制/present 剩余；不改呈现与接收。
- 9028 指纹：分支 `feat/rx-9028-input-2ms-probe`，本地 tag v0.4.9028 / ca5fdae（基线 d91aabf），ON Build ID fd158d393bf84be82ca1e25e9dabed81d11ead04、NACP 0.4.9028、NRO 8782021 B、SHA-256 05cfb531…、ELF 287ba078…；OFF Build ID 29ad513bffe98a058e7288ee6b7da0c566dcd7a2、NACP 0.4.25、无 LogHttp/lan_update、wrappers clean 2；`build/check_elf.py ON` → `LogHttp symbols OK, wrappers clean 3`；ON 含 workEmaUs 字符串。
- 下一步：9028 需在默认 1020 测试并观察 `poll≈2000us`、maxPollGapUs、send、丢包与 workEmaUs。若 2 ms 未增丢包且主观改善，保留；若 workMax 接近 16 ms 或 present 余量低，进入 P3 低延迟 VSync/呈现修复。默认频率丢包仍需单变量测试（UDP 缓冲/收包线程隔离）并区分链路乱序。
- 包路径 `Switch/dist/rx-test/9028-input-2ms/LevelUp-NX-v0.4.9028.nro`，符号 `symbols-v0.4.9028/Moonlight.elf`。


## 2026-12-29 · 9028 真机同局 1020/1581 对照与 9029 收包线程核隔离

- 证据（本机，不入 Git/PR/Release）：`E:\AICode\lianzidashi\levelup\handoff-9003\20261229-213529-048445-live-levelup.log`（71107 B，625 行，SHA-256 6efaf6cddefd74571c9f2ab9b33182e0c5e44044e1e2e8bca177c028615db6e0）；同名 `.csv`（21393 B，259 行，SHA-256 1d34670f82f14dad6e2fa5ce242a402a2cb2a5e699f067f95b609cde1906b01c）。BOOT 0.4.9028，LOGHTTP suspend/resume 正常、无 consumeData 失败；`eager-age`。
- 单局 21:29:59–21:34:39（约 4 分 40 秒），1080P profile=3、约 29 Mbps、华东 Edge 27.222.10.176；用户同局切换 sys-clk 对照：1581 21:32:39–21:33:14 共 8 窗；1020 21:30:20–21:32:04（20 窗）、21:33:20–21:34:15（10 窗）及两段风暴窗。54 draw 窗 fresh 55.40、broken 30、maxGap 1033352 µs（全含 1020 丢包风暴与切频停顿）。
- 对照结果（按 RttPath 加权）：
  - 1020 正常段：recvAvg 227 µs、util 54.3%、RTT 中位 40/max 60 ms；
  - 1020 风暴段 21:32:04–32:34 与 21:34:14–35：recvAvg 300.5/294.5 µs、**util 95.1%/89.7%**、RTT 中位 218/215 ms（max 253/259 ms）；21:33:20–34:15 段 util 也达 82.9%、RTT 中位 46/max 352；期间 30 次 broken（gap 11/62/20/162/53/370/192/423 等），draw 低窗 40/43/28/37 fps，音频 plc 62/trim 532；
  - 1581 段 21:32:39–33:14：recvAvg 163.1 µs、util 52.8%、RTT 中位 32/max 41 ms、无 broken、draw 59–60 fps。
- 输入 2 ms 生效：`in(poll=1989us ...)` 恒定；但 1020 风暴窗 `maxPollGapUs` 达 49.8 ms / 139.5 ms（1581 段 max=2008 µs），说明同核/锁竞争在 1020 会把输入线程也拖住。send EMA 0.6–8.4 ms。
- P3 探针首证：`workEmaUs` 43–78 µs、`workMaxUs` 82–250 µs（首窗初始化 6.5 ms），AVFrame 取出+renderer draw 几乎不占 16.7 ms 帧预算；余量在 qwait 与 present/VSync（低延迟 VSync 仍因 `viGetDisplayVsyncEvent 0xe72` 关闭）。
- 链路侧：本次华东 Edge 全程 oob 约 20–22%（最终 152656/681425）、nackCalls≈300/5s（NACK 累计 6144 级），1581 下也有 300 NACK/窗但 RTT 仍 32 ms；乱序/NACK 负担叠加 1020 收包饱和后引发 RTT/输入卡顿与丢包风暴。
- 9029 唯一行为改动（RX）：在媒体首包回调首次执行时把该 libdatachannel 线程 `svcSetThreadCoreMask` 固定到允许序列第 2 个核（core 1），优先级维持 0x22；core1 仅有输入 0x1F（2 ms 轮询）和 borealis 低优先任务，避开 core0 的 UI/deko3d 与 core2 的解码。日志改动为 `[RTC] media recv thread priority tuned: prio=0x22 rc=... core=1 oldPreferred=...`。OFF 不含新增分支（无 oldPreferred 字符串）。
- 9029 指纹：分支 `perf/rx-9029-pin-recv-core1`，本地 tag v0.4.9029 / a35f90b（基线 19bd84e），ON Build ID d0b5b32104efc75259f602e514aed0882b036222、NACP 0.4.9029、NRO 8786117 B、SHA-256 88463b26…、ELF b2a95fd6…；OFF Build ID c4cbb2032f17d31ea43ce1fb8660c79caaf86ee6、NACP 0.4.25、无 LogHttp/lan_update、wrappers clean 2；`build/check_elf.py ON` → `LogHttp symbols OK, wrappers clean 3`。
- 下一步验证：在默认 1020 同局跑 5 分钟，查看 `[RTC] media recv thread priority tuned ... core=` 是否显示 core=1、recv util 是否从 90–95% 降到 <80%、RTT 风暴与 maxPollGapUs 是否消失、broken/音频是否改善。若仍饱和，下一步单变量试 bsd UDP 接收缓冲扩大或进一步解耦 SCTP 锁；若改善，再进入 P3 present/VSync（workUs 已证明绘制端余量充足）。回退 9028。
- 包路径 `Switch/dist/rx-test/9029-pin-recv-core1/LevelUp-NX-v0.4.9029.nro`，符号 `symbols-v0.4.9029/Moonlight.elf`。


## 2026-12-29 · 9028 默认 1020 纯逐局回写、9029 未实际运行与 9030 双缓冲交换链

- 证据（本机，不入 Git/PR/Release）：`E:\AICode\lianzidashi\levelup\handoff-9003\20261229-215028-060178-live-levelup.log`（123279 B，1070 行，SHA-256 6776f6c4a3f7bf5cff6eef6bea828b88dca84711088bfa01218883e037ada2a6）；同名 `.csv`（37771 B，456 行，SHA-256 b2c3d0e52b7e93f5e81d03141a450681a48483079d58f48705603e2e118128f0）。
- 该日志含两局：21:29:59–21:34:38（前次 9028 跨频率对照，已记入上节）与 21:45:47–21:49:39（新局）。**BOOT 仅一条 `version=0.4.9028 launchPath=...v0.4.9028.nro`（21:29:51）**，无第二次 BOOT；两局同一进程。`[RTC] media recv thread priority tuned: prio=0x22 rc=0x0` 无 `core=/oldPreferred=` 字段，证明 9029 包的 RX 分支未运行。教训：LAN PUT 只落盘，不重启；下次须退出客户端再启动 `v0.4.9029/9030.nro` 并核对 BOOT 版本。
- 9028 新局（21:45:47–21:49:39，46 个 RttPath 窗，全程 1020/307/1331，1080P profile=3，华东 Edge 27.222.10.164）：
  - RTT 46 样本：中位 40 ms、p90 73 ms、max 302 ms、stdev 54.8 ms；正常段 26–82 ms，21:46:26–46:52 升至 82/76/53/54/47，21:47:02 缺口时 302 ms，末窗 21:49:38 再 297 ms；相对 1581 段（中位 32、max 41）波动明显。
  - 接收：recvAvg 加权 236.6 µs、util 65.6%、recvMax 最大 28.6 ms、nackCalls≈300/5 s（累计 11602），`oob` 123670 / rtp 536733（约 23%，与 NACK 重传/前端乱序一致），lost 0。broken 7：21:46:52 FU-A、21:46:57 gap1+56、21:46:58 gap264、21:47:00 gap8、21:47:02 gap9，21:49:37 gap8；21:47:02 draw 窗仅 32.0 fps、maxGap 1083314 µs，其余 59–60 fps；全段 fresh 58.34（45 窗）。
  - 呈现：Perf qwaitUs 7.3/16.9/24.5/24.0/23.4/11.5/22.9 ms；drop 7→229、empty 7→363、ovf 0→12、pskip 7→217、hold=0；workEmaUs 47–77 µs、workMaxUs 最高 10.1 ms（初始化），常规 <250 µs。**draw/render 本身不耗时，帧预算余量在 qwait 与 present/显示队列**。
  - 输入：`in(poll=1978–1991us max=2004–13183us send=789–2253us)`，maxPollGap 本局仅 2–13 ms；`--` 无失败（LOGHTTP suspend/resume 正常）。音频 drop=0、plc 13、trim 105。
  - 结论：默认 1020 下 RTT 不稳与“粘手感”同步出现，且接收线程均值 65% 已高于 1581 的 48%；本局进一步佐证 CPU/接收预算为主因之一。输入采样/本地发送本身本局未出现百毫秒级卡顿，剩余延迟重点转向显示队列/呈现（此前的 139 ms maxPollGap 出现在切频叠加的系统停顿窗）。
- 9030 唯一行为改动（RX）：`scripts/patch_borealis_swap2.py` 幂等修改 `switch_video.cpp`，RX 构建（borealis 目标加 `LEVELUP_RX_PROFILE=1`）创建 swapchain 默认 **2 张图片**，存在 `rx-swap3.flag` 时恢复3 张；启动日志 `[Swap] images=2|3`。非 RX 构建无该分支（ON 独有 `[Swap] images=`/`rx-swap3.flag` 字符串，OFF 无）。目的：当前主循环 60 Hz 且 draw work ~50 µs，三缓冲可让应用提前 2 帧排队；改 2 缓冲验证“等待缓冲释放即 vblank 同步”能否减少约 1 帧（~16 ms）呈现延迟并缓解粘手感。
- 9030 构建：分支 `perf/rx-9030-swap2`，本地 tag v0.4.9030 / 9f87b09（基线 8a3064a）；ON Build ID 3db743671ec4ea7c0b97ceb9ed72703a5e94971e、NACP 0.4.9030、NRO 8790213 B、SHA-256 5f9f3799…、ELF f28ed9ae…；OFF Build ID 02db41cf24d174f5b5fcb22e41da75f0efc65e98、NACP 0.4.25、无 LogHttp/lan_update、wrappers clean 2；`build/check_elf.py ON` → `LogHttp symbols OK, wrappers clean 3`；配置期输出 `borealis RX swap2 hook: patched`。
- 判读：9029 未上机；9030 勿与 9028 混测——必须退出旧客户端后在 `/switch/` 选 `LevelUp-NX-v0.4.9030.nro`，确认 BOOT 0.4.9030 与 `[Swap] images=2`。先默认 1020 测 5 分钟：若粘手感明显减轻、draw 维持 59–60 fps 且无明显撕裂/跳帧，则保留并再做 `rx-swap3.flag` 同包对照；若出现掉帧/撕裂或输入仍粘，则回退 `rx-swap3.flag` 或 9028，并继续做输入线程体耗时、present 等待与 NACK 重传负载诊断。
- 包路径 `Switch/dist/rx-test/9030-swap2/LevelUp-NX-v0.4.9030.nro`，符号 `symbols-v0.4.9030/Moonlight.elf`。


## 2026-12-29 · 9029 误启动实测（用户目标为 9030）与 1020/1581 同局对照

- 证据（本机，不入 Git/PR/Release）：`E:\AICode\lianzidashi\levelup\handoff-9003\20261229-221757-live-levelup.log`（85505 B，763 行，SHA-256 47c32a15ac67c67db48f592db560f2899290616f4a3ec3b63efbfcdaa6ef87aa）；同名 `.csv`（22284 B，SHA-256 a0a51dc04289489d947ca967ed36153af88823e922d1df470eae4e47a80d70cf）。
- BOOT 仅一条 `version=0.4.9029 launchPath=sdmc:/switch/LevelUp-NX-v0.4.9029.nro`（22:08:00）；**无 `[Swap] images=` 行**，但有 `[RTC] media recv thread priority tuned: prio=0x22 rc=0x0 core=1 oldPreferred=-1`（22:08:44.166），证明用户从相册启动的是 9029 且其 RX 分支已运行，而非 9030；9030 文件已在 SD（再次 `push_switch_update.py` 因文件存在被服务端 409 拒绝，客户端因未读 body 报 10053）。22:08:39 首次 launch `8u8o20li` 很快游戏结束（WebSocket code=4000 game over），22:08:54 正式局 `3f36y8jz`（1080P profile=3，约 30 Mbps）至 22:13:59；全程 `eager-age`，`[LOGHTTP] suspended while streaming` / `resumed after stream` 正常，无 consumeData/Dial/stopGame 失败。
- 同局两段（首窗 media=165 的启动残留不计入 util）：
  - **默认 1020/307/1331**（22:09:02–22:13:00，49 个有效 [RttPath] 窗）：`[RTC] alive` DataChannel 1537 心跳 RTT 48 样本中位 46 ms、p90 63、max 346、均值 60；正常段 30–57 ms，22:12:29 起出现 105/131/163/235/346 ms。recvAvg 中位 241 µs、recvMax 中位 14.2 ms（最大 67.9 ms），**recvfrom 占窗 util 中位 79.4%（稳态 76–88%，峰值 96.0%）**；nackCalls≈300/5 s、nackUs 中位 260.6 ms/5 s（约 5.2% 单核）；hbSendUs 中位 3.5 ms、p90 7.2、max 15.5 ms；echoMaxMs 中位 75.5 ms、p90 131 ms、max 346 ms。
  - **超频 1581/307/1331**（22:13:05–22:13:59，11 窗）：RTC 心跳 RTT 样本 10 个常规 31–41 ms（中位 34、p90 41），另 22:13:20 一次 317 ms（同刻 22:13:19.950 `reference broken (RTP seq gap 288 pkts)`，PLI 20→24、NACK 5 s 增量 430）；首窗 22:13:05 是切频瞬间（echoMax 616、recvMax 142.8 ms），不计入常态。recvAvg 中位 159 µs（为 1020 的 0.66 倍，与频率比 1020/1581=0.645 一致）、util 中位 52.0%（48.9–68.0%）、recvMax 中位 6.7 ms、nackCalls≈300/5 s（与 1020 相同）、nackUs 中位 197.9 ms/5 s（0.76 倍）、hbSendUs 除首窗 15.8 ms 外 0.8–2.5 ms。
  - **呈现/输入**：1020 Draw 窗（截至 22:13:03.824，50 窗）fresh 中位 59.21、min 26.71、maxGap 最大 1.63 s、gaps100ms=9；1581 段（22:13:13.858–22:13:58.941，10 窗）fresh 中位 60.00、min 50.64、maxGap 最大 0.57 s、gaps100ms=2。丢包风暴始于切频前：22:12:32.989 起连续 `reference broken`（gap 4/1/1/15/8/25/24/98 包），RTC alive NACK 5 s 增量 436/799/515/927、PLI 4→13；切 1581 后 22:13:19.950 仍出现 gap 288。即**链路/边缘丢包与乱序独立存在，超频降低放大效应但不能消除**。22:13:57 末条 Perf `in(poll=29014us max=30004us)` 对应退出前暂停菜单 30 ms 轮询（`dismissPauseOverlay` 22:13:59.545），非 2 ms 活跃轮询波动；其余 poll≈1979–1992 µs、send 1.0–4.1 ms；`[Draw] workEmaUs` 47–61 µs，workMaxUs 常规 <250 µs。
- 判读：用户对比被数据证实——默认 1020 心跳 RTT 常态 30–63 ms（偶发 105–346），1581 常态 31–41 ms（仅链路风暴一次 317）。同一局、同一链路下 1020→1581：recvAvg 241→159 µs、recv 占窗 79%→52%、hbSendUs max 15.5→2.5 ms（常规）、nackUs 降 24%。说明 1020 下 libjuice 收包线程（core1，prio 0x26）被逐包 recvfrom+解密+RTP 回调压至接近饱和，CPU 频率直接决定排队延迟（RTT 典型差值约 12 ms）与抖动；但丢包/乱序风暴主要来自链路/边缘（切频后仍 gap 288）。用户“按键灵敏一些”不是 swap2 收益——本次并没有运行 9030，9029 的 core pin 又重复既有 core1 固定；2 ms 输入自 9028 已存在。
- 下一步：退出串流回大厅后从相册选择 `LevelUp-NX-v0.4.9030.nro`，核对下次日志 BOOT `0.4.9030` 与 `[Swap] images=2`；若 9030 启动即崩溃/黑屏立即告知（`rx-swap3.flag` 可回退 3 图）。9030 数据回来后再定 9031 单变量：默认 1020 降延迟/稳 RTT 的首选方向是把视频 onMessage（parseRtp+pushRtp/depacketize）从 libjuice 收包线程卸载到独立工作线程，或把输入线程移出 core1，或 NACK 冷却调优；一次只改一项，不关 NACK、不降码率/画质、不自动超频。


## 2026-12-29 · 9030 双缓冲真机验证与 9031 默认频率超频提示

- 证据（本机，不入 Git/PR/Release）：`20261229-223312-live-levelup.log`（66509 B，566 行，SHA-256 ee492b329a95793f8ee572d8463f2560d4374979f522c0071e78a99c386e0757）；同名 `.csv`（21521 B，261 行，SHA-256 50526bb2b9e20fd9dd2e6eb1c7ecd2e4c527fc477b49743d8cadc5b902292efb）。
- BOOT `version=0.4.9030 launchPath=sdmc:/switch/LevelUp-NX-v0.4.9030.nro`（22:25:08.280）、`[Swap] images=2`（22:25:08.128）→ 9030 双缓冲首次真正上机；`[LOGHTTP] suspended while streaming` 22:25:38.933 / `resumed after stream` 22:30:36.291，无 consumeData 失败。正式局 `3f36y8jz` 1080P profile=3、约 28–30 Mbps、华北 Edge 116.136.46.152，22:25:38.962–22:30:35.327（约 4 分 56 秒），全程 1020/307/1331。
- 9030 结果（默认 1020）：
  - 整体 58 个 Draw 窗：fresh 加权 56.60 fps（rx_field_report），median 58.20、min 29.11；broken=16；maxGap 最大 1016718 µs；gaps100ms 合计 17；workEmaUs 中位 57 µs、max 76，workMax 常规 ≤252 µs（首窗初始化 10.1 ms）。两段链路风暴窗：22:28:23–29 gap 10/84 → RTT 339/154、NACK 6→1879、PLI 3→11、draw 51.4/29.1 fps、maxGap 1.017 s；22:29:59–22:30:16 连续 gap 3/1/71/17/13/1/2 → RTT 194/160/159/101/258、NACK→3469、PLI→26、draw 38.0/48.0/53.6 fps。
  - 干净窗（maxGap<50ms，33 窗）fresh 均值 58.59、中位 59.00、7/33 <58 fps；对照 9029 3 图同条件 46 窗均值 59.44、1/46 <58；9028 纯局 38 窗均值 59.35、2/38 <58 → 2 图把显示队列提前量从 2 帧压到 1 帧，用户按键跟手明显改善，但干净窗节奏约 -0.85 fps / 更易错过 vblank。
  - RTC 心跳 RTT 58 有效样本中位 36 / p90 101 / max 339 ms，48/58 ≤60 ms；非风暴段多为 22–51 ms。`[RttPath]` 58 有效窗：recvAvg 中位 228 µs（190–370）、recvfrom 占窗中位 72.5%（p90 86.1%、max 97.0%）、recvMax 中位 14.6 ms、hbSendUs 中位 2.96 ms/max 17.5 ms、echoMax 中位 62/p90 194/max 591、nackCalls 中位 0（该局链路干净，仅风暴窗 70/5s，nackUs max 83.6 ms）；`media`≈3089/s。
  - Perf：decFPS 54.56–60.06；qwaitUs 10.75–26.67 ms；drop/pskip 34–95 / 30s、empty 44–238、ovf 3；input poll≈1982–1992 µs、max 2.0–13.0 ms、send 0.65–2.36 ms；audio 非风暴 plc=trim=0，风暴窗 plc 5–17、trim 56–147。
  - 用户反馈：「打开插件控制菜单就卡的不行了，CPU 占用 7% 16% 4% 90%，按键跟手了很多！」→ 90% 单核与 recvfrom 占窗 72.5–97% 吻合；插件/控制菜单额外占用 CPU/GPU 时在默认 1020 无余量，会明显卡顿；按键跟手改善与 2 图减少一帧显示队列延迟一致。
- 9031 唯一改动（UI，非串流变量）：在设置页「画质」选择器下方新增提示标签，并在选择「1080p 准原生」确认弹窗（标题改为「1080p 准原生 · 计费与性能提示」）中追加提示：“默认 CPU 频率（1020 MHz）下，1080p 准原生可能出现按键延迟与 RTT 波动；想要极致跟手体验，建议用 sys-clk 将 CPU 超频至 1580 MHz”。串流行为与 9030 完全一致（RX 2 图默认 + `rx-swap3.flag` 回 3）。
- 9031 构建：分支 `feat/rx-9031-1080p-hint`，基线 `origin/main` cd6c2dc，代码 `5e6d3b6`，本地 tag v0.4.9031；ON Build ID dcb3bbddac4155f07633e52d628e4cf5069b4387、NACP 0.4.9031、NRO 8790213 B、SHA-256 ee959bdc…、ELF 34557b0c…，`build/check_elf.py ON` → `LogHttp symbols OK, wrappers clean 3`，NRO 内含两段新提示文字与 `[Swap] images=`；OFF Build ID 89643846d521707c0003645d44c57783c229190f、NACP 0.4.25、NRO 8741061 B、SHA-256 674a57a0…、ELF 23fc1560…，无 LogHttp/lan_update/`[Swap] images=`、wrappers clean 2，同样含新提示文字。
- 判定：默认 1020 仍无稳定 1580 体验的余量（recvfrom 占单核 72.5–97%），且 RTT 尖峰由链路/边缘 gap 触发（超频的 9029 段也在 gap 288 时 317 ms）；已按用户要求加入 1080p 准原生超频提示。9030 双缓冲在跟手上有效但干净窗 fresh 降约 0.85 fps，后续可用 `rx-swap3.flag` 同包 A/B 决定是否保留 2 图。9031 待真机验证提示显示与 2 图体验；别再混淆版本，启动后核对 BOOT 0.4.9031。
- 包路径 `Switch/dist/rx-test/9031-cpu-hint/LevelUp-NX-v0.4.9031.nro`，符号 `symbols-v0.4.9031/Moonlight.elf`；已 LAN PUT 201。


## 2026-12-29 · 9031 真机回写（720p 准原生/如龙0 CG）与 9032 续费通知 3 分钟

- 证据（本机，不入 Git/PR/Release）：`20261229-225440-live-levelup.log`（161784 B，1429 行，SHA-256 95f17a7d2fc73256bf5effe92b566c55e00e223fd0be08054b390d7feb118007）；同名 `.csv`（42391 B，518 行，SHA-256 649a84493f17e0bae0f4be6c7f7e3d383fe35c27eccf3216111d306e05d771d9）。
- BOOT `version=0.4.9031 launchPath=sdmc:/switch/LevelUp-NX-v0.4.9031.nro`（22:41:48.337）、`[Swap] images=2`（22:41:48.138），9031 真机启动确认；LOGHTTP suspend/resume 正常、无 consumeData/Dial/stopGame 失败（游玩时长/消耗显示正常）；全程华北 Edge，1080p/720p 准原生切换：
  - S1 22:42:20–22:44:34 1080P 准原生 profile=3（game `3f36y8jz`，Edge 116.136.46.150）：25 Draw 窗 fresh 58.57（min 51.63，由 22:42:55 gap 14 包 + IDR 恢复造成 716.7 ms maxGap 单窗），broken=1；RTT 中位 25/p90 36/max 196 ms；recvAvg 中位 223 µs、util 中位 70.4%/max 87.3%；qwait 12.7–18.0 ms；`in(poll=1997us max=72406us)` 启动首窗 72.4 ms，其后 5.8–6.5 ms（末条 29.99 ms 为退出暂停菜单 30 ms 模式）。
  - S2 22:44:44–22:47:20 **720P 准原生 profile=1（game `3f36y8jz`，pkg=48681）**：30 Draw 窗 fresh 59.82（中位 60.00、min 57.20），仅 22:45:42 一次 gap 1 包→IDR 恢复，单窗 22:45:43 fresh 57.20/maxGap 200.0 ms，broken=1；RTT 17–23 ms（中位 18/p90 20/max 23）；recvAvg 中位 164 µs、util 中位 23.8%/max 46.1%；码率约 11–13 Mbps；qwait 15.9–17.6 ms；audio drop=0、plc=1、trim=7、lat=40 ms；workEma 中位 50 µs。**用户反馈如龙0 CG 播放有轻微撕裂/抖动；该局流媒体侧全程 60 fps、无持续丢帧/解码/网络异常，CG 时段也无对应低窗或 broken 聚集** → 更像游戏 CG 自身帧节奏/服务端编码呈现问题（或 2 图交换链对 CG 帧节奏的呈现差异），可用 `rx-swap3.flag` 同包 A/B 排除显示队列因素。
  - S3 22:47:24–22:48:18 720P 准原生同游戏 53 s（Edge 116.136.46.149）：9 Draw 窗 fresh 59.53（首窗 56.11/maxGap 335 ms 为启动切换），broken=2（gap1），RTT 17–25 ms，recvAvg 182 µs/util 23.4%，audio 正常。
  - S4 22:48:51–22:53:41 720P 准原生另一游戏 `kkqeveus`（pkg=41684，Edge 116.136.46.151，4 分 50 秒）：57 Draw 窗 fresh 59.94（min 58.61、maxGap max 133.3 ms），broken=1（gap1，无低窗），RTT 中位 18/p90 24/max 87 ms，recvAvg 222 µs、util 中位 11.8%/max 38.6%，audio drop=0/plc=0，qwait 7.3–31.1 ms → 与用户“其他游戏没问题”一致。
- 结论：720p 准原生负载下收包余量充足（util 11.8–23.8%）、RTT 17–25 ms、fresh 59.8–59.9 fps，链路单包 gap 仅造成孤立 0.2–0.3 s IDR 恢复窗；目前没有发现应用/解码/显示队列导致 CG 撕裂抖动的证据。1080p 准原生仍有偶发链路 gap 与 util 70–87%。9031 超频提示/2 图/2 ms 输入均正常。
- 9032 唯一改动：`app/src/levelup/ui/levelup_stream_view.cpp` `showLowBalanceNotice()` 的 `visibleSeconds = std::min<int64_t>(60, remainSeconds)` 改为 `min<int64_t>(180, remainSeconds)`（低余额续费横幅最长显示 3 分钟；剩余不足 3 分钟时按剩余时间）。
- 9032 构建：分支 `fix/rx-9032-balance-notice-3min`，基线 `origin/main` 8c660ec，代码 `de90258`，本地 tag v0.4.9032；ON Build ID 63cada51cdd191e7b83250ecb87333d63d8c24b9、NACP 0.4.9032、NRO SHA-256 e2e8a1b6…、ELF b9862c25…，`build/check_elf.py ON` → `LogHttp symbols OK, wrappers clean 3`，含超频提示与 `[Swap] images=`；OFF Build ID 508366b25bba1aa18e96febecd35f1f89e9c13e0、NACP 0.4.25、NRO SHA-256 214963b0…、ELF e87ad8bc…，无 LogHttp/lan_update/`[Swap] images=`、wrappers clean 2，含超频提示。已 LAN PUT 201。
- 包路径 `Switch/dist/rx-test/9032-balance-3min/LevelUp-NX-v0.4.9032.nro`，符号 `symbols-v0.4.9032/Moonlight.elf`。待真机验证：低余额续费横幅停留 3 分钟（长按 B 可提前关闭），其余串流行为同 9031。
