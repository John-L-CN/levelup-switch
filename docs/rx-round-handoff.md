# 重构分支逐轮交接

## 0. 当前状态速览

- 首选 dist/rx-test/9016-srtp-pacing/LevelUp-NX-v0.4.9016.nro，本地 tag v0.4.9016 / d50eb57d3befc4999a89f7058abd04e51e776790，Build ID 9fb87a97169be1534fcd0af22c46764a95082c27，NACP 0.4.9016，8728773 字节。NRO SHA-256 94b41549102a8f84a1f2021f0dc3427f62fcfe1867351412eaf0c5d2dcd6e0e1。已编译，待真机验证。
- 匹配调试文件 dist/rx-test/9016-srtp-pacing/symbols-v0.4.9016/LevelUp-NX-v0.4.9016.elf，SHA-256 949d5634c765433fafaa6fa9c47f5c83dd3d36171f8554d38b58bf34ab138383。不拷 ELF 到 SD。
- 后续只从 refactor/rtcp-rtt-nack 开发，基线 9fce4e1（v0.4.21 精简线）→ 手柄修复 6c18a4c → 诊断 ada3387 → 9015 文档 c52af31 → 9015 真机回写 6bbfb40 → 9016 改动 d50eb57。独立工作树 dist/rx-test/refactor，依赖 d15/switch 与 d15/switch-ffmpeg-min；本轮未重编任何依赖库（除 libjuice.a 沿用精简线重编外，其余 .a 与 Switch-9005-deps 哈希一致）。有 ghx 凭据，未向 main 合入本分支线，未推远端 tag/OTA。
- 9016 只有两个实验，均只在 RX ON 构建生效（OFF 保持 0.4.21 行为、无新日志字符串）：① SRTP 探针与自动恢复：链接 `--wrap=srtp_unprotect` 与 `--wrap=srtp_unprotect_rtcp`，按 libsrtp 状态码计数，每 5 s 输出 `[Srtp] ok= fail= rtcpOk= rtcpFail= resets= resetEn= rtpE<code>=...`（bucket 31 收纳 1..30 之外）；同 SSRC 在 500 ms 内累计 ≥32 次 replay_old(10)/pkt_idx_old(26) 时调用 `srtp_remove_stream`，下一包由入站模板重新克隆新流（同密钥、不重协商），节流 1000 ms；`rx-srtp-reset-off.flag` 关闭自动重置（探针保留）。② 低延迟呈现 1 帧储备：`AVFrameQueue` 的 latest-wins 在 RX ON 下默认 llReserveOne=1（队列 ≥2 才消费最新队列头、深度 1 最多 hold 2 次绘制、深度 ≥4 才丢到 2、push 溢出保留 2 帧、自启动起即保持 1 帧储备）；`rx-pace-legacy.flag` 回到 9015 的零缓冲 latest-wins。Perf avq 新增 `hold=`（scheduledHoldStat）；启动日志 `[RX] srtp probe=1 autoReset=1 flag=rx-srtp-reset-off.flag`、`[RX] pacing llReserveOne=1 flag=rx-pace-legacy.flag`。未改接收仍逐包、NACK/RTCP 策略、优先级、解码与频率。
- 9016 验证：`test_rx_9016: ALL PASSED`（普通 + ASan，SrtpReplayGuard 与 LlReservePolicy 纯逻辑）；`test_m3_video_rtp: ALL PASSED`；`test_m4_input_rumble: ALL PASSED`（普通、RX、RX ASan）；`python -m unittest test_rx_field_report` Ran 3 tests OK。ON/OFF 构建成功；ALL_9016_VERIFICATION_PASSED：ON NACP 0.4.9016 / Build ID 9fb87a97…，OFF NACP 0.4.21 / Build ID ed890974a28d1a1019ce48cfa2515c9f399fd345 / 8712389 B；ON 独有 `[Srtp]`、两个 flag 字符串、`[RX] pacing llReserveOne=`、`[RX] srtp probe=1`、`__wrap_srtp_unprotect(_rtcp)`；OFF 全无；`__wrap_*` 与 onSrtpFailure 无 tpidr_el0；onSrtpFailure 调用 srtp_remove_stream，wrap 调用真实 srtp_unprotect(_rtcp)；conn_poll_process_udp 无 recvmmsg/tpidr_el0。
- 9015 真机结论（保留）：手柄 id=4/id=1 两局均正常（玩家确认；S1 changes 0→89、pressedPkts 0→79；S3 93→105/18→30；S4 id=1 pressedPkts 31）；1020 高载收包 util 77.6–98.1%（S1 2573/s/302 µs/77.6%，S4 2731/s/350 µs/95.7%、broken 29），1581 高载仅 48–51 fresh fps；16:35:05–56 SRTP unknown libSRTP failure 843–3850/s（44 条累计 105862，SRTCP 987），CPU 回 1683/1581 后仍不自愈；干净低载 1020 fresh 41.67 fps、1581 50.78 fps（ll=1 零缓冲丢帧）。证据见文末 9015 条与 rx-stutter-complete-solution.md「9015 的实测证据」。
- 9016 真机步骤（默认不建 flag）：只拷 LevelUp-NX-v0.4.9016.nro 到 sdmc:/switch/，确认 `BOOT version=0.4.9016` 与两条 `[RX]` 自检（srtp probe=1 autoReset=1；pacing llReserveOne=1）。固定 1020/307/1331、1080P profile=3；先进 o0o3cwtg 确认手柄；高动态约 30 Mbps 连续 5 分钟。预期观察：`[Draw]` fresh 由 41.67 升向 ~58+（代价约多 1 帧 ~16 ms 延迟，Perf qwaitUs 会相应变大）；若再现 SRTP 拒收，看是否出现 `[Srtp] reset rtp ssrc=... err=...` 且 1–2 s 内 fresh 恢复、`resets` 增长而 fail 回落。可选 A/B：建 `rx-pace-legacy.flag`（只回退呈现，验证储备策略收益）或 `rx-srtp-reset-off.flag`（只关自动恢复，看真实错误码分布与是否仍不自愈）。正常退出后保存 sdmc:/switch/levelup-nx/levelup.log（含 [Srtp] 与 hold=，tools/rx_field_report.py 已支持解析）。
- 验收目标不变：1020/307/1331 MHz、1080P profile=3、高动态约 30 Mbps 连续 5 分钟平均实际呈现 ≥58 FPS、无连续 1 s 冻结、无持续队列饱和或反复等 IDR、音频输入无回退、15 分钟热稳定。9016 未上机，暂不宣布修复；回退 9015（dist/rx-test/9015-refactor-rtt/LevelUp-NX-v0.4.9015.nro）。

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
