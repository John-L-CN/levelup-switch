# 重构分支逐轮交接

## 0. 当前状态速览

- 首选 dist/rx-test/9015-refactor-rtt/LevelUp-NX-v0.4.9015.nro，本地 tag v0.4.9015 / ada3387a45e541c192e63c43402992fbb933b983，Build ID 427be89b0ca5f7461d1c53c622f7f7524f51aa62，NACP 0.4.9015，8720581 字节。NRO SHA-256 c49d9daf632bb7f5dfe59ea4b2f9fad2684751c7e05ff4de732c9d512c5135e3。
- 匹配调试文件 dist/rx-test/9015-refactor-rtt/symbols-v0.4.9015/LevelUp-NX-v0.4.9015.elf，SHA-256 4a19c59c54a85ca1fa2853c758616616ae79e5539c0a712b10e08cf3638b5bb6。不拷 ELF 到 SD。
- 后续只从 refactor/rtcp-rtt-nack 开发，基线 9fce4e1（v0.4.21 精简线）→ 手柄修复 6c18a4c → 诊断 ada3387。独立工作树 dist/rx-test/refactor，依赖 d15/switch 与 d15/switch-ffmpeg-min。libjuice 基点 b89c792，MPL-2.0，沿用精简线现有 Switch 网络适配并独立重编，不带主线 RX-MMSG 补丁。其余库与 9005 核对一致，精简 FFmpeg 与原工作区一致。GitHub 凭据不可用，未发 PR、远端 tag 或 OTA。独立仓库的本地分支与原工作区同名分支分开。
- 行为改动仅保留 P1/P2 预配编号。此分支 fillGamepadPacket 已按实体手柄数量、编号顺序编码，未移入 9013 补绑定。测试版从实际 54 字节包统计 count/id 和按键变化，不记录按键内容。诊断功能仅 RX ON，记录 RttPath、Draw，RTC 状态窗口改为 5 秒。未修改网络收发和反馈策略，未超频、降码率或加队列。9014 与 9015 分支差异多，不能把两包对比当作网络单变量实验。
- 红测 Assertion failed: bridge.vpadId() == 4, file tests\test_m4_input_rumble.cpp, line 739。修后 test_m4_input_rumble: ALL PASSED（普通、RX 和各自 ASan），test_m3_video_rtp: ALL PASSED，Python Ran 3 tests / OK。旧主线脚本引用本分支没有的 test_rx_profile.cpp，已改用分支现有用例。9013 日志回放 session=1 draw_windows=24 broken=7，fresh_draw_fps=51.22 max_gap_us=6416859。
- ALL_9015_VERIFICATION_PASSED。OFF NACP 0.4.21，Build ID c23a276da80a2f4783f46a8227463ab66fb08bae，8712389 B。readelf 与 NRO 头、NACP、nm、objdump 核对通过。ON 存在 __wrap_recvfrom，无 tpidr_el0 与 POSIX recvmmsg，OFF 无该探针或新日志。两者均无二次申请实验。
- 9013 已证实 4→3 补绑定未恢复按键、接收时间占窗逼近 97%；详见 rx-stutter-complete-solution.md。9015 尚无真机日志，不能把 9013 的 RTT 或帧率算到本版。若 count=1/id=4 且 pressedPkts 增长仍不可控，优先核实目标游戏是否启用实体手柄映射。若 ID 未保留，核对 GameResource 与后续分配。视频按 RttPath 与 Draw 联合判读，暂未验收。目标为 5 分钟高动态实际呈现平均 ≥58 FPS、无连续 1 秒冻结、无持续队列饱和或反复等 IDR、音频输入无回退，另过 15 分钟热稳定。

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
