# 1080P 准原生 RTT 排查 · 重构分支

2026-12-25。当前工作基线 refactor/rtcp-rtt-nack，源自 9fce4e1，保留 v0.4.21 精简 FFmpeg 和零分配手柄发送。主线 900x 的实测只用于提出假设。重构版仍需独立实测，禁止直接比较包体大小推断性能。前序资料可查 origin/main 的 docs/rx-diagnostics-9003-9005.md 和 docs/rx-round-handoff.md。每轮结果在本分支追加。

## 9013 的实测证据

同一局，掌机 profile=3。表中时间为窗口结束时刻，频率是采样值，切频可能落在窗口内。RTC 码率是实收估计，未表示服务器降低了设定画质。

| 窗口 | CPU MHz | RTC Mbps | 心跳 RTT ms | 媒体包/s | 平均收包 µs | 收包时间占窗口约 | 达上限批次/总批次 | lost 增量 | NACK 序号增量 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 16:03:56 | 1683 | 29.167 | 70 | 3265 | 198 | 64.6% | 62/442 | 0 | 0 |
| 16:04:01 | 1020 | 20.572 | 125 | 2314 | 356 | 82.4% | 72/170 | 956 | 1733 |
| 16:04:06 | 1020 | 21.749 | 230 | 2451 | 396 | 97.0% | 98/98 | 3328 | 6944 |
| 16:04:11 | 1020 | 20.492 | 463 | 2312 | 416 | 96.2% | 93/94 | 2104 | 7988 |

16:04:06 窗内 12552 次 × 396 µs ≈ 4.971 s，窗口 5.122 s。这个比值是同步调用累计墙钟时间，包含阻塞和抢占，不能解读为 CPU 使用率或 BSD 内部独占时间。维持前一高码率窗口约 3265 包/s，平均每包总预算约 306 µs。若输入负载相同且接收串行，396–416 µs 的观察值已经超过预算。窗口统计不能证明耗时全部由 IPC、调度或网络中的任一因素造成，也不能直接与并发线程上的 RTCP 发送耗时相加。

16:04:05.531 结束的 5 秒窗口内 draw 调用 285 次，fresh=0。下一窗口跨窗最长新帧间隔 6416.859 ms。首个 reference broken 在 16:03:56.570；此前 8 个 RX-PRE 桶 nack=0，FIONREAD 样本最高 503398。后续 3 窗累计 lost 增量 6388、NACK 请求序号 16665（可重复，不能作独立丢包数）。这些信号支持先有收包压力再有反馈放大；无独立的云端发包记录，不能据此精确定位首丢环节。

## 9015 的实测证据

2026-12-25 真机日志（v0.4.9015，同一进程 4 次连接、3 次出流，掌机 1080P profile=3）。窗口为 5 s [RttPath]，util = recvTotalUs / 实际窗长；MHz 为窗口结束时的采样。原始日志与 CSV 见 handoff-9003/20261225-9015-defaultclock-*（不入 Git）。

| 阶段（session） | 窗数 / 时长 | 窗末 MHz | media/s | recvAvg（加权） | util | recvMax | hbSendUs 最大 | echoMax 最大 | NACK calls（nackUs） | fresh fps / draw 调用 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| S1 1020 低/中载 <8000/5s | 38 / 191.3 s | 1020 | 108–562 | 259–282 µs | 2.8–15.9% | 29.1 ms | 110.3 ms | 345 ms | 57（77397 µs） | 41.67 / 60.01 |
| S1 1020 高载 ≥8000/5s | 7 / 35.4 s | 1020 | 2573 | 302 µs | 77.6%（69.9–91.4%） | 29.1 ms | 16.7 ms | 3972 ms | 60（113275 µs） | 15.62 / 60.00 |
| S1 1683 高载（SRTP 已坏） | 3 / 15.1 s | 1683 | 2397 | 244 µs | 58.4% | 180 ms | 171.5 ms | 5177 ms | 23（59359 µs） | 1.94 / 60.01 |
| S1 1581 高载（SRTP 已坏） | 2 / 10.0 s | 1581 | 3206 | 226 µs | 72.5% | 174 ms | 20.4 ms | 5599 ms | 10（13453 µs） | 0.00 / 60.01 |
| S3 1581 全段（去首窗残留） | 17 / 85.2 s | 1581 | 998 | 191 µs | 19.0% | 15.1 ms | 3.6 ms | 398 ms | 49（47518 µs） | 50.78 / 60.02 |
| S3 1581 高载（去首窗残留） | 4 / 20.1 s | 1581 | 2475 | 196 µs | 48.4% | 13.9 ms | 3.6 ms | 398 ms | 11（13562 µs） | 49.4 / 60.00 |
| S4 1581 切频前高载 | 2 / 10.1 s | 1581 | 3027 / 2784 | 186 / 219 µs | 56.3 / 60.1% | 12.0 / 111.3 ms | 2.5 ms | 278 ms | 9（13494 µs） | 48.44 / 48.25 |
| S4 1020 高载 | 7 / 35.2 s | 1020 | 2731 | 350 µs | 95.7%（93.1–98.1%） | 240 ms | 11.2 ms | 1005 ms | 634（1303803 µs） | 22.28 / 60.00 |

- 低/中载与 1581 的 fresh 取自实际 draw 窗合并（16:31:48–16:34:54、16:37:18–16:38:39、16:38:53–16:39:19、16:39:24–16:39:59）；S1 1020 高载含 16:35:33 窗。S3 全段 draw 60.02 次/s、`broken` 1 次；S4 全段 `broken` 29 次。S4 的 16:39:19–24 窗（窗末仍 1581）已出现 recvAvg 416 µs、recvMax 244 ms、util 85.6%、NACK 84 次/140039 µs 与连续 broken，与切频相邻。
- S3 首窗 16:37:13.115（media=18490、echoes=0、util 77.8%）是跨会话残留（rtt 计数器在 16:35:54 末次采样到 16:37:13 之间未清零，主体是 S1 末尾 1581 MHz 的 4.9 s 流量），不计入 S3 加权；如计入则为 18 窗 90.2 s、1148/s、194 µs、util 22.3%。S4 首窗（media=479、echoes=0）同样有少量残留，量小未剔除。
- 1020 高载：S1 7 窗 util 按序 74.4/72.8/69.9/81.2/91.4/79.1/74.3%，recvAvg 289–316 µs；S4 7 窗 util 93.1/95.5/96.5/96.1/96.5/93.9/98.1%，recvAvg 322–383 µs。S4 各窗 nackCalls 39/43/101/52/113/145/141，nackUs 累计 1.30 s（占 35.2 s 窗 3.70%）。单窗 draw fresh 低至 9.17 fps，maxGap 2.42 s。
- 干净低载仍丢帧：S1 1020 16:31:48–16:34:54 共 38 窗，gaps=0、lost=0、util 2.8–15.9%，draw 调用 60.01 次/s 而 fresh 41.67 fps（低载单独 43.64）；maxGap 217 ms、gaps100ms 43。Perf（16:32:11–16:34:41）dec 58–60/s、decUs 4.4–10.2 ms、dqUs 0.2–21.6 ms、avq drop 478→3293、empty≈drop、pskip≈drop、ovf 0→304、burst 3–6、fps 57–60。S3 1581 两次 Perf decUs 6.2 ms（drop 310/empty 326/pskip 258/ovf 52）与 2.9 ms（574/589/466/108）。
- SRTP 级联：S1 16:35:03.823 首个 gap 151；16:35:05.473–16:35:18.724 每秒 unknown SRTP 失败 843–3034；16:35:19.672 一次 recovery IDR 后 16:35:19–26 无报告（alive rtp 80339→92985，约 2529/s）；16:35:24.758 gap 74 后 16:35:26.962 起恢复，2293–3850/s 直到 16:35:56.504（44 条累计 105862）；16:35:35.443 起 SRTCP 同错误 18 条累计 987。16:35:33 起 alive rtp 每 5 s 只增 93–120 包（14.7–24/s），lost 每 5 s 增 12.3k–15.7k，[RttPath] media 仍 2.4–3.6k/s。16:35:38 后窗末 1683/1581、recvAvg 178–196 µs、util 42–48% 仍未恢复，退出前 1.7 s 再 3 次 broken。libdatachannel 的未知桶不含 replay_fail/auth_fail；按 libsrtp2 srtp_unprotect() 路径最可能是 replay_old/pkt_idx_old（入站 window_size=1024），未记录 err code。
- 音频：S1 16:34:41→16:35:11→16:35:41：aud dec 12458→14466→15205，drop 0→618→2550，plc 2→56→159，trim 49→56→133，lat 40→60 ms；S3 两次 Perf drop=0、plc=1、trim 21/42；S4 1020 段 16:39:47 drop=0、plc=83、trim=483、lat=60 ms。
- 手柄：S1 pad(count=1 id=4) changes 0→89、pressedPkts 0→79；S3 93→105 / 18→30；S4 pad(count=1 id=1) pressedPkts 31；玩家确认可操作。

## 假设状态表

| 判断 | 状态 | 依据与限制 |
|---|---|---|
| 9023 的 503 是认证失败 | 已证伪 | 匿名 401，通过认证后才会走到日志 open 或 fstat 的 503 分支 |
| 9024 复用日志写入流可恢复真机读取 | 已证实（退出串流后整局读取） | 9024 设备退出串流后完整 GET 200 取到 128136 B 两局日志；游戏中 TCP 重置仍存在，不能归因日志锁或网络栈，根因未证实 |
| 9022 的本次 TCP 重置由 HTTP 认证头错误引起 | 已证伪 | 未发送请求时亦重置。实际断点未证实 |
| 9022 按帧龄跳过旧帧可降低 qwaitUs 且不损害流畅度 | 已证伪（9024 真机 1080P） | qwaitUs 5.1–12.8 ms（中位 10.2），但 fresh 55.75/56.03 fps、pskip=drop 1739、empty 1801；深度 2 时 16667 µs 几乎恒真，等于取消 1 帧储备。9018 同型 56.01 |
| 9025 depth≥3 帧龄修剪可保留 1 帧储备 | 已证实（9025 真机干净窗） | 干净窗 59.32 fps（9024 同条件 56.03），整体 58.48 被两段链路丢包（37.0/35.2 fps 窗）拉低；qwaitUs 10.6–17.2 ms（中位约 16），pskip 增速从 9024 的约 20/5s 降到约 4/5s |
| 9025 RTT 不稳由 SRTP/接收饱和/应用停顿导致 | 已证伪（本次） | SRTP fail=0/resets=0；recvAvg 175–296 µs、util 62–66%、无 UI draw stall、input poll 4.99 ms（单窗 max 20.3 ms）。20:37:26 gap 747 包、20:39:23 gap 91 包，7 broken、NACK 1134、RTT 84/261/130 ms；更可能是链路/Wi-Fi/边缘丢包 |
| 菜单“--”是 9025 解析或 UI 问题 | 已证伪 | 9025 诊断 `curl=7 osErrno=0 ip= dnsMs=1/33 connMs=0 totalMs=0` 符合 libcurl Curl_socket 的 socket() 失败；9026 串流暂停日志监听释放套接字后 consumeData/Dial/stopGame 全部成功，玩家确认时长/消耗恢复显示（已证实：监听套接字释放即恢复） |
| 9026 默认 1020 MHz 丢包来自链路而非客户端余量 | 已证伪（本次） | 同局 1020：recvAvg 215 µs、util 60%（瞬时窗最高约 76%）、RTT p90 43、gap 3/92/126/853/259/222、4 低窗；切 1581/307/1331 后 recvAvg 157.5 µs、util 48.2%、RTT p90 28、无低窗仅 1 包 gap。GPU/EMC 相同，仅 CPU 变化；客户端收包吞吐余量在 1020 不足 |
| 超频 1581 即可消除丢包 | 已证伪（9027 短局） | 9027 全程 1581/307/1331，华东 Edge 27.222.10.170：oob 19194/92577（20.7% 乱序）、NACK 累计 6144、21:18:19 gap 717 包→末窗 53.8 fps。乱序/丢包与边缘链路相关，非频率单一因素 |
| 9027 固定 5 ms 消除静止后 16 ms 回退 | 已证实（策略日志） | 9027 两次 Perf `poll=4992us max=5005/5009us`，空闲期间无 16 ms 样本；changes 8→53、pressedPkts 11→54；静止后首按主观收益未量化 |
| 9028 1020 MHz RTT 风暴/输入卡顿是纯网络原因 | 已证伪（同局对照） | 同局 1020 风暴段 recv util 89.7–95.1%、recvAvg 294–300 µs、RTT 中位 215–218 ms、maxPollGap 49.8/139.5 ms；1581 段 util 52.8%、recvAvg 163 µs、RTT 中位 32 ms、maxPollGap 2.0 ms。华东 Edge 乱序/NACK 负荷叠加 1020 收包饱和 |
| 9028 绘制端占满 16.7 ms 帧预算 | 已证伪（walk probe） | workEmaUs 43–78 µs、workMaxUs<250 µs（首窗初始化 6.5 ms）；帧预算余量在 qwait/present/VSync |
| 9028 输入 2 ms 轮询生效 | 已证实 | Perf `in(poll=1989us ...)` 恒定；1020 风暴窗 maxPollGap 49.8/139.5 ms 属系统拖住输入线程，非轮询间隔本身 |
| 9029 真机默认 1020 心跳 RTT 常态 30–63 ms、1581 常态 31–41 ms | 已证实（2026-12-29 同局同链路） | 9029 误启动日志：1020 48 样本中位 46/p90 63/max 346（切频前风暴起 105–346）；1581 常规 10 样本 31–41 中位 34，仅 22:13:20 链路风暴 gap 288 时 317 |
| 1020 心跳 RTT 抬升来自 libjuice 收包线程接近饱和 | 已证实（相关性，2026-12-29 同局） | 同局 1020→1581：recvAvg 241→159 µs（0.66 倍≈频率比）、recvfrom 占窗中位 79.4%→52.0%、hbSendUs max 15.5→2.5 ms（除切频首窗）、nackUs 260.6→197.9 ms/5 s；CPU 频率直接缩放逐包 recvfrom 墙钟并放大排队延迟 |
| 超频可消除链路丢包风暴 | 已证伪（9029 同局） | 切频前 22:12:32–22:13:00 连续 reference broken（gap 4/1/1/15/8/25/24/98，NACK 5 s 增量最高 927）；切 1581 后 22:13:19.950 仍 gap 288（PLI 20→24、NACK 增量 430） |
| 9030 2 图交换链改善按键跟手 | 已证实（主观 + 机制一致；代价见下） | 用户 9030 真机反馈“按键跟手了很多”；2 图把显示队列提前量从 2 帧压到 1 帧，约省一帧（~16 ms）等待；clean 窗 fresh 58.59（9029 3 图 59.44），帧节奏代价约 -0.85 fps |
| 9030 平坦默认 1020 仍有足够收包余量 | 已证伪（9030 真机全程 1020） | recvfrom 占窗中位 72.5%、p90 86.1%、max 97.0%，recvAvg 228 µs；打开插件控制菜单/叠加层时单核 90% 且严重卡顿，1020 无余量 |
| 9030 心跳 RTT 尖峰由 CPU 饱和引起 | 已证伪（本次） | 尖峰 339/154/194/160/159/101/258 ms 均与 reference broken gap（10/84/71/17/13 包）同窗，PLI/NACK 同步激增；非风暴窗 RTT 22–51 ms、nackCalls 中位 0；9029 切 1581 后 gap 288 时同样 317 ms |
| 9030 2 图造成明显整体掉帧 | 部分成立（干净窗略降，大掉帧来自链路） | 整体 fresh 56.60 主要来自两段链路风暴窗（29.1/38.0 fps）；clean 窗 33 个均值 58.59（9029 59.44、9028 59.35），7/33 <58；broken=16 由 gap 引起 |
| 720p 准原生 3 局流媒体侧稳定 | 已证实（9031 真机） | 720p 三局：fresh 59.82/59.53/59.94，RTT 17–25 ms，recvAvg 164–222 µs，util 中位 11.8–23.8%/max 46.1%，仅 3 次单包 gap 各造成 0.2–0.3 s IDR 恢复窗 |
| 如龙0 CG 撕裂/抖动由流媒体侧丢帧或收包饱和导致 | 已证伪（对应当局日志） | 720p 如龙0 30 窗 fresh 59.82（min 57.20 仅 gap1 恢复窗）、RTT 17–23 ms、util 23.8%、qwait 15.9–17.6 ms、workEma 50 µs、audio plc=1/trim=7；CG 时段无 broken 聚集/低窗，更像游戏 CG 帧节奏或 2 图呈现差异（可用 rx-swap3.flag A/B） |
| 9031 1080p 准原生一局仍受链路单次 gap 影响 | 已证实 | S1 1080P 25 窗 fresh 58.57，22:42:55 gap 14 包 → 单窗 51.63 fps/maxGap 716.7 ms，broken=1；RTT 中位 25/max 196，util 中位 70.4%/max 87.3%；其后恢复稳定 |
| 9021 在本次设备上可直接读取 | 已证伪（仅本次尝试） | 有线直连 TCP 拒绝，未获得 HTTP 响应，尚无法区分密钥、监听初始化、运行版本及网络原因 |
| 9021 取日志对串流无影响 | 未证实 | 需同包比较无密钥、启动后空闲、每两秒增量读取三种状态 |
| Switch 比安卓慢的主因是解码后排队 | 未证实 | 历史 9017 的 9 个 qwaitUs 平滑采样中位数为 31.38 ms；9024 已把 qwait 降到 5–13 ms 仍缺双端按键到上屏测量 |
| 游戏内菜单“--”由 9024 菜单/解析改动引入 | 已证伪 | 日志三次 `[StreamView] consumeData failed: Couldn't connect to server`，同时流中 Dial、stopGame、union release 均 connect 失败；api_client 与 9016 相同，9016 日志也有流中 connect 失败。根因（串流期间 app 内 HTTPS/TCP 失败）未证实 |
| 9024 1080P RTT 不稳来自 SRTP 拒收或接收饱和 | 已证伪（本次） | SRTP 全程 fail=0/rtcpFail=0/resets=0；稳态 recvAvg 173–257 µs、util 58–62%、NACK=0。稳态 RTT 中位 33/p90 40 ms；尖峰 247/89 ms 仅与两段 RTP gap（193、8+9 包）同窗；69 ms UI stall 与 71 ms input poll gap 机制未证实 |
| 9013 末段串行接收余量很小 | 已证实 | 成功收包时间接近整窗，连续打满 128 包，单窗 EAGAIN=0；单看系统 CPU 百分比无法判断 |
| CPU 整机算力是唯一瓶颈 | 未证实 | 需分离调度、系统服务和链路等待。超频也出现过高 RTT，当前无默认频率硬件极限证明 |
| 仅凭 Perf fps 或解码计数可验收 | 已证伪 | 9012 有队列丢帧，9013 有 285 次绘制零新帧。fresh 也只到 draw 返回，未测显示扫描 |
| 仅靠 250 ms RR/REMB 限频即可解决 | 已证伪 | 9006 实测仍丢包。重构分支原有 250 ms 逻辑保留，未当作新优化 |
| NACK 造成该局首次缺口 | 已证伪 | 首缺口前没有 NACK。之后发送、重传及排队形成放大仍未证实 |
| libnx POSIX recvmmsg 直接批收 | 已证伪 | 9004 严重回归。不得复用该路径或默认打开旧版直接 MMSG |
| 统一扩大轮上限能根治 | 未证实 | 9011 降为 128 有公平性收益仍卡。重构依赖原有 1000 上限，需警惕长轮持锁，禁止继续扩大 |
| 心跳 RTT 等于公网时延 | 已证伪 | 从生成时间戳到 DataChannel 回调，含本机发送前、排队和回调等待。无独立链路基准不能分解为公网 RTT |
| 上行阻塞、下行积压、Wi-Fi 抖动、云端排队 | 未证实 | 9015 同场景 1020 vs 1581 对照支持本机收包瓶颈为主；1020 高载 echoMax 最高 3972 ms、RTT 2.4–4.2 s，1581 仍偶发 398 ms；链路贡献未分离 |
| 预配手柄必须重新申请 | 已证伪（9015 已恢复） | 9013 换号无响应；9015 保留预配编号，S1/S3 id=4 changes 0→89→105、pressedPkts 0→79→30，S4 id=1 pressedPkts 31，玩家确认可操作；双柄与震动未测 |
| 9015 在 1020 MHz 高载复现收包饱和 | 已证实 | S1 1020 高载 7 窗：2573/s、recvAvg 302 µs、util 77.6%（69.9–91.4%）；S4 1020 7 窗：2731/s、350 µs、util 95.7%（93.1–98.1%）、nackUs 占窗 3.70%、broken 29 次；1581 高载 util 48–60% |
| 每包 recvfrom 墙钟随 CPU 频率近似成比例 | 已证实（相关性） | 低载 1020 259 µs vs 1581 184–187 µs（≈1.4 倍）；高载 1020 302–350 vs 1581 194–200 µs。未拆分 HOS IPC、内核与调度占比 |
| 低延迟 latest-wins 零缓冲在干净网络也丢帧 | 已证实（9015 新） | S1 1020 干净低载 gaps=0/lost=0/util 2.8% 仍 fresh 41.67/60.01 fps；S3 1581 全段 50.78/60.02；pskip≈empty、decUs 10.1 ms(1020) vs 2.9–6.2 ms(1581)、burst 3–6。独立于丢包 |
| 1 帧储备修复干净低载呈现丢帧 | 已证实（9016 真机） | S1 1020 低/中载 fresh 59.84 fps（9015 同条件 41.67）；S2 恢复后高载 58.45 fps；empty 降至 1（S1）/105（S2 仅缺口期），迟到转为 hold（S1 hold=95、pskip=86、ovf=9）；qwaitUs 34–39 ms（+1 帧延迟） |
| 9016 1020 高载仍满载但本次未崩 | 已证实（9016 真机） | S1 高载 6 窗 30.2 s：2987/s、240 µs、util 71.7% → fresh 52.28 fps、broken 2 均被 IDR 恢复、RTT 37–41 ms；S2 恢复后高载 9 窗 45.2 s：3040/s、215 µs、65.2% → 58.45 fps、NACK 0、RTT 13–38 ms |
| 干净低码率以下 1020 可稳定 60 fps | 已证伪 | S1 1020 media 108–562/s、无丢包，fresh 仅 41.67 fps（低载 43.64）；明确不达标 |
| 1581 MHz 高动态可达 ≥58 fps | 已证伪（9015） | S3 高载 4 窗 2475/s：196 µs、util 48.4%、fresh≈49.4 fps；全段 50.78；S4 切频前 51.31；仍低于 58 |
| 一次高抖动后 SRTP 入站持续拒收，CPU 恢复也不自愈 | 已观察到（9015，机制未证实）；9016 本次未复现 | S1 16:35:05–18 与 16:35:27–56：unknown libSRTP failure 843–3850/s（SRTP 44 条累计 105862；SRTCP 18 条累计 987），accepted rtp 降到 14.7–24/s，lost 每 5 s 增 12.3k–15.7k；16:35:38 后窗末 1683/1581、recvAvg 178–196 µs 仍未恢复。libdatachannel 分开计 replay_fail/auth_fail，两类未出现；最可能 replay_old/pkt_idx_old（window=1024），err code 未记录 |

## 重构分支的判读顺序

1. 每个 [RttPath] 与紧邻 [RTC] alive 对齐，首窗略过。echoes=0 或 echoAgeMs 持续增长时，面板可能沿用上次有效 RTT。超过 10 秒的回包仍进 echoMaxMs，原面板会过滤。hbPreMs 为循环取时间至调用发送前的最大等待，含监测开销。hbSendUs 为 sendControl 调用墙钟时间，不等于上网时间。各最大值来自不同样本，禁止直接相减。
2. media 为 recvfrom 返回且首两位符合 RTP/RTCP 的数据报近似计数，包含音频和控制报告。recvTotalUs 除以相邻实际窗口时长，判断收包有无余量。探针不统计失败调用。若接近整窗且 hbSendUs 低，下一轮优先拆分收包等待与线程调度。若 hbSendUs 或 hbPreMs 先尖峰，先对齐发送锁和后台任务。
3. 若 nackCalls 和 nackUs 在缺口后才升高，评估反馈放大。当前重构固有间隔 15 ms、同序号冷却 40 ms、每批最多 32。不得关 NACK、盲提优先级、扩大队列或自动超频。若接收余量充足而 RTT 仍抬升，需独立链路对照，再判断无线或服务端贡献。
4. 若 RTT 平稳且 fresh 偏低，交叉看 avq 的 drop、pskip、ovf、reference broken、音频 PLC 与按键反馈。不能直接用整局平均替代高动态窗口。9015 起要特别区分：avq 的 empty 与 pskip 同步增长、pskip≈empty、无 RTP gap 时属于呈现节奏丢失，不是网络丢包。
5. 继续使用 tools/rx_field_report.py LOG --csv 新文件.csv。旧 9013 的 [RX] 与 [RX2–4] 用 w14/tools/rx_report.py 和 rx_mmsg_report.py；精简版未移植这些完整探针，不能把缺列解读成零。
6. 抓 libRTC 的 LogCounter 警告（每小时/每秒汇总）：`unknown libSRTP failure` 不等于 auth_fail 或 replay_fail，要看 alive 的 rtp 增量与 [RttPath] media 是否背离、lost 是否随 5 s 窗增长。两者背离时优先怀疑入站 SRTP 拒收，而不是继续调接收线程。
7. 首个 [RttPath] 窗（echoes=0）可能混入上一局或停流后的残留计数，不纳入分组加权。
8. 频率只在窗末采样；同一窗内可能跨切频。app 内无写频路径，日志不能证明切频时刻和原因。

## 各轮实验与证据总表

| 版本 | 分支及实验 | 状态 |
|---|---|---|
| 9029 | RX：首包时把 libdatachannel 媒体线程固定 core1（prio 0x22）；日志 core/oldPreferred | 2026-12-29 22:08 用户误启动 9029 实测：`core=1 oldPreferred=-1` 确认 RX 分支运行；默认 1020 RTT 中位 46/p90 63/max 346、recvAvg 241 µs、util 79.4%；同局 1581 RTT 常规 31–41、recvAvg 159 µs、util 52%；链路风暴切频后仍 gap 288。该 pin 与 libjuice 既有 core1 固定重复，基本无新行为 |
| 9032 | 低余额续费通知横幅显示 1 分钟→3 分钟；其余同 9031 | 已编译并落盘 SD（PUT 201），待真机验证横幅时长；回退 9031/9030 |
| 9031 | UI：设置页画质下方 + 1080p 准原生确认弹窗提示默认 1020 建议 CPU 超频 1580 MHz；串流同 9030 | 真机（22:41–22:53）：BOOT 0.4.9031 + `[Swap] images=2`；4 局：1080p准原生 fresh 58.57（1 次 gap14 单窗 51.63），720p 三局 59.82/59.53/59.94、RTT 17–25 ms、util 11.8–23.8%，用户满意；CG 撕裂在流媒体侧无对应异常 |
| 9030 | RX：Deko3D swapchain 默认 2 图（rx-swap3.flag 回3）；日志 [Swap] images | 真机（22:25–22:30，全程 1020，华北 Edge）：`[Swap] images=2` 生效；用户按键跟手明显改善；clean 窗 fresh 58.59、整体 56.60（含风暴窗）、broken 16；recvfrom 占窗中位 72.5%/max 97%；RTT 中位 36/p90 101/max 339（尖峰与 gap 同窗），nackCalls 中位 0（链路干净） |
| 9029 | RX：首包时把 libdatachannel 媒体线程固定 core1（prio 0x22）；日志 core/oldPreferred | 已合并 PR #61；用户新局仍在 9028 进程（BOOT 0.4.9028），未取得真机数据；libjuice 已由 SWITCH-RX-SCHED 固定 core1，该 pin 重复 |
| 9028 | 串流活跃输入 2 ms；RX [Draw] 追加 workEmaUs/workMaxUs | 真机同局：poll 1989 µs 生效；1581 段 util 52.8%/RTT 32；1020 风暴 util 89.7–95.1%/RTT 215–259/maxPollGap 139.5/30 broken；workEmaUs 43–78 µs |
| 9027 | 串流输入固定 5 ms（取消静止 3 s 后 16 ms） | 真机短局：poll 4992us/max 5009us 证实策略；1581+华东 Edge 仍 gap 717 包、oob 20.7%，超频不等于无丢包 |
| 9026 | 串流暂停 LAN 日志监听释放套接字；RX curl errorbuffer 与 TCP socket 探针 | 真机：-- 恢复显示，监听 suspend/resume 生效；默认 1020 仍有收包余量丢包，1581 干净；探针未触发 |
| 9025 | Eager 帧龄跳过仅 depth ≥3；RX curl 失败细节 | 真机：干净窗 fresh 59.32、qwait 10.6–17.2 ms，帧龄修复有效；整体 58.48，两段链路丢包 747/91 包 7 broken；consumeData 仍 curl=7（socket() 失败），待 9026 |
| 9024 | 复用活动日志流，分块读取后恢复写入位置；真机 1080P 两局 | 日志读取（退出后）证实；1080P 30 Mbps fresh 55.75/56.03、qwait 5–13 ms，eager-age 不达 58；RTT 中位 33/p90 40，两段丢包尖峰；consumeData 等流中 curl connect 失败 |
| 9023 | 连接接收及阶段提示，不改呈现 | 主机联测通过，待真机验证 |
| 9022 | RX 独立密钥升级与 Eager 帧龄实验 | 主机联测通过，待真机验证。对照时不传包 |
| 9021 | main 8cc881a 上增加只读 HTTP 日志服务，未引入 optimization 的自适应策略 | 主机联测通过，待真机验证 |
| 9012 | 主线，保留预配编号但字段仍反 | 真机未达标 |
| 9013 | 主线，Edge 二次绑定及绘制统计 | 仍无响应，高动态末段 RTT 升至 463 ms |
| 9014 | 主线诊断，改为数量、编号，撤销重绑 | 已编译，待真机验证，仅供排查分支差异 |
| 9015 | 重构线，保留精简包，修启动重置，测收包与心跳 | 真机：手柄恢复；1020 高载 util 77.6–98.1% 未达标；1581 高载 48–51 fps 也未达标；新增 SRTP 拒收与干净低载呈现丢帧两项证据 |
| 9016 | 重构线，RX 探测 SRTP 状态并自动重建入站流（rx-srtp-reset-off.flag 关闭）；latest-wins 加 1 帧储备（rx-pace-legacy.flag 回退） | 真机（1020 全程、无 flag）：手柄正常；低载 fresh 59.84（9015 41.67）、S2 高载 58.45、S1 高载 52.28；SRTP 未复现（fail=0/resets=0）；S2 一次 92+38 包缺口 1.38 s 后恢复 |

## 2026-12-25 更正 9011–9013 手柄结论

9013 真机一局，P1 预配 4，dpad=0。Edge 二次申请返回 3，发送统计最终 changes=641、pressedPkts=165，玩家确认无响应。已证伪“再申请一次就能恢复”。保活或 API 成功均不能证明游戏接收。早前仅看 ID=1 的抓包，两个字段相等，不能据此判序。

本机 LightPlay 插件 v7.40.47.1 的 classes.dex（SHA-256 前缀 1bed5c79b3b4fb）与反编译结果交叉核对。com.light.play.binding.input.c 的实体手柄路径 1863 将预配编号写入设备 i，1496、1587–1589 将 f()、设备 i 依次传入。1678–1683 和 2428–2441 表明 f() 按设置取 1 或设备数。player.b 107–116 的日志标签有误导性，应按实参追踪。adapter.xrtc.base.datachannel.d 101–109 保序，core.controlstreamer.f 305–327 按小端写两个 short。故单柄 ID=4 时，包头后 inner 10..13 应为 01 00 04 00，双柄启用计数模式时数量为 2。屏幕虚拟手柄另有传 0 的入口，勿混用。未提交第三方源码或原始日志。

9013 视频记录共 25 窗，24 个绘制窗平均 51.22 新帧/秒，最长间隔 6416.859 ms，7 次 reference broken。1683 MHz 最后一个高码率窗 RTC 29167 kbps、RTT 70 ms，转为 1020 后三窗 RTT 125/230/463 ms、lost 增量 956/3328/2104、NACK 增量 1733/6944/7988，recv 均值 356/396/416 µs。此为窗口末频率，不能定位切频瞬间。


## 9016 实验设计（2026-12-25，已编译，待真机验证）

- SRTP 探针：`--wrap=srtp_unprotect(_rtcp)` 在原函数返回后按状态码计数（bucket 31 收纳越界码）；每 5 s 输出 `[Srtp] ok= fail= rtcpOk= rtcpFail= resets= resetEn= rtpE<code>=...`。libdatachannel 自身只把 replay_fail(9)/auth_fail(7) 单列，其余（含 replay_old=10、pkt_idx_old=26）进入它的 unknown 计数；本探针直接区分状态码，不新增逐包日志。
- 自动恢复：同 SSRC 在 500 ms 内出现 ≥32 次 10/26 时调用 `srtp_remove_stream(ctx, ssrc)`；libdatachannel 入站策略为 `ssrc_any_inbound`（模板流保留密钥），下一包经模板重新克隆新流，回放库索引从该包重起，无需 DTLS 重协商。最小重置间隔 1000 ms，4 槽位 LRU 覆盖多 SSRC。任何非 10/26 状态都不触发重置。
- 呈现 1 帧储备：`AVFrameQueue` latest-wins 默认改 `llReserveOne=1`（RX ON）：队列≥2 才消费队头；深度为 1 且有已显示帧时最多 hold 2 次绘制（计数进 Perf `hold=`，不计入 pskip）；深度≥4 时先丢到 2 再消费 1（pskip），push 溢出保留最新 2 帧（ovf）；代价约多 1 帧（~16 ms）延迟，Perf `qwaitUs` 会相应上升。`rx-pace-legacy.flag` 回到 9015 的零缓冲 latest-wins，便于同包 A/B。
- 判读：若 `[Srtp]` 出现 rtpE10 高值且 resets 增长后 fail 回落、fresh 恢复，说明 replay 窗口被高抖动/重排击穿且重建入站流可自愈；若未知码不是 10/26，需按实际码调整恢复条件。若干净低载 fresh 未提升，检查 hold/pskip/empty/ovf 与 decUs/dqUs，而非归因网络。


## 9016 的实测证据（2026-12-25，1020 默认频率，无 flag）

原始日志 handoff-9003/20261225-9016-defaultclock-levelup.log（618 行，SHA-256 ff978dd6…），CSV 同目录 20261225-9016-defaultclock.csv。两局全程 1020/307/1331；自检 `[RX] pacing llReserveOne=1`、`[RX] srtp probe=1 autoReset=1`。

| 阶段 | 窗数/时长 | media/s | recvAvg（加权） | util | recvMax | echoMax | NACK calls(nackUs) | draw fresh fps | 备注 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| S1 1020 低/中载 <8000/5s | 11 / 55.8 s | 278 | 202 µs | 5.6% | 11.2 ms | 56 ms | 1（1230 µs） | 59.84（10 窗 59.2–60.0，maxGap 33 ms） | 9015 同条件 41.67 |
| S1 1020 高载 ≥8000/5s | 6 / 30.2 s | 2987 | 240 µs | 71.7% | 209.5 ms | 163 ms | 1（7274 µs） | 52.28（49.6–54.8，maxGap 200 ms，gaps100 2） | broken 2 均 IDR 恢复 |
| S2 1020 恢复后高载 | 9 / 45.2 s | 3040 | 215 µs | 65.2% | 19.5 ms | 63 ms | 0 | 58.45（56.4–60.0，maxGap 50 ms） | RTT 13–38 ms |
| S2 缺口窗 19:46:24 | 1 / 5.0 s | 2821 | 276 µs | 77.7% | 55.7 ms | 470 ms | 82（212165 µs） | 38.4（maxGap 1383 ms，gaps100 4） | gap 92+38，两次 IDR 后 59.4 |

- S1 高载 52.28 fps 与 S2 高载 58.45 fps 同频率差在网络/边缘：S1 西南 101.206.243.50（RTT 37–41 ms、recvMax 单次 209 ms、pskip 86/ovf 9），S2 华北 116.136.46.140（RTT 13–38 ms、无 NACK）。Perf 19:45:22（S1）hold=95、pskip=86、ovf=9、empty=1、qwaitUs 34385–39118 µs、decUs 5266 µs。
- S2 缺口：19:46:19.679 gap 92 pkts、19:46:20.988 gap 38 pkts，IDR 20.971/21.105；alive lost 累计 2292；音频 19:46:28/19:46:58 均 drop=0/plc=16/trim=105/lat=40 ms；S1 音频全程 drop=0/plc=0/trim=0。
- SRTP 探针 32 行全为 fail=0/rtcpFail=0/resets=0；高载 ok≈2.9–3.1k/s；libRTC 无告警。9015 的级联拒收未复现，自动恢复未触发（有效性待拥塞环境复测）。
- 结论：1 帧储备把干净低载从 41.67 提到 59.84、S2 高载 58.45，玩家反馈不卡；S1 高载 52.28 仍有 pskip/ovf，可作下一轮单变量（丢弃阈值 4→5 / push keep 3）的观察点。5 分钟与 15 分钟验收、热稳定与双柄/震动未验收。

## 9021 的延迟判读（2026-12-29）

已证实主线低延迟 Eager 在队列深度 2 或 3 时取队头，HUD 解码时间未包含 qwaitUs。安卓反编译 EglRenderer 在 Java 待渲染槽覆盖旧帧，实际机型的解码输出路径、系统合成和上屏时间尚未测量。两端差值及其主因未证实。9021 只提供取证通道，须先排除取日志自身对串流的干扰。

## 9022 的根因判读（2026-12-29）

已证实主机策略在仅剩一帧时不会因帧龄跳过，升级服务能拒绝错误签名和损坏文件。9021 实机 TCP 被拒绝，未进入认证，不能据此断定密钥有误。9022 增加监听状态提示。解码后的等待是否导致主观延迟仍未证实，若 qwaitUs 降低但重复画面增加或实际呈现下降，应回退并核对画面间隔。

## 9023 的连接重置判读（2026-12-29）

已证实 9022 从电脑连接后不发送请求也可复现 TCP 重置。不能仅凭客户端的重置证明 Switch 已执行 accept。9023 主机端延迟分段发送已验证，无认证返回 401，正确认证返回 200。若真机仍重置，核对 UI 的失败阶段及是否确有请求抵达，暂不变更串流策略。正式配置已排除两个诊断服务模块。

## 9024 的日志读取判读（2026-12-29）

已证实 9023 在一次真实升级中返回 201，说明上传、版本校验和落盘链路可用。此前也有 TCP 重置，未证实其根因。GET 503 与传输层重置需分开判断。9024 复用活动日志流只针对日志打开及状态检查问题，未对输入或渲染做优化。尚未获得本局 qwaitUs 数据。


## 9024 的整局真机判读（2026-12-29）

- 证据：handoff-9003/20261229-200748-546913-live-levelup.log（1062 行）与同名 .csv；两局全程 1020/307/1331，无旧 pacing flag。
- S1 720P profile=1：48 窗 fresh 59.12 fps，broken 0，RTT 21–35 ms，干净。S2 1080P 准原生 profile=3（tier=1，约 29 Mbps）：85 窗 fresh 55.75 fps（剔除启动段 78 窗 56.03），broken 6，qwaitUs 5.1–12.8 ms，drop=1739、pskip=1739、empty=1801、ovf=0、hold=0。
- 根因：`dropAged` 的条件 `depth >= 2 && waitUs >= 16667` 在队列恰有 2 帧时几乎恒真（队头已至少等待一个帧间隔），每次丢 1 帧后再消费 1 帧，消耗掉 1 帧储备并让下个绘制窗 underflow；因此 eager-age 实质退化为零缓冲。与 9018 capped 的 56.01 同级，不如 9016 储备的 58.45。
- RTT/网络：稳态 74 样本中位 33 ms、p90 40 ms、max 47 ms、stdev 5.4 ms；接收 util≈58–62%、NACK=0。两段丢包伴随 RTT 尖峰：启动 19:59:39 gap 1+193 包（RTT 247 ms、NACK 186、maxGap 483 ms）；20:03:45/51 gap 8+9 包（RTT 89 ms、NACK +40、recvMax 111 ms、UI draw stall 69 ms、同窗 input poll max 71.4 ms）。20:04:52 FU-A 丢帧后 IDR 恢复。SRTP fail=0、resets=0。主观“RTT 不稳”至少包含这两段丢包及 69/71 ms 系统停顿，不能归因 SRTP 或接收饱和；停顿本身机制未证实。
- “菜单时长/消耗 --”：`consumeData failed: Couldn't connect to server`，非解析问题；api_client 自 9016 未改，流中 Dial/stopGame/union release 同样失败；9016 和 9011 有同类失败先例。待 9025 的 OS errno/耗时细节定位。

## 9025 的判定与下一轮（2026-12-29，已编译，待真机验证）

- 唯一行为改动：`dropAged` 需 `depth >= 3` 且 `waitUs >= 16667`，保留 2 帧队列的 1 帧储备，只在第 3 帧到达时裁掉过旧队头。
- 预期（待验证）：fresh 回到 58+，qwaitUs 约 8–17 ms，pskip/empty 只在深积压时增长；不再以 56 fps 换 10 ms。
- 若 fresh 仍低于 58 且 pskip 高：按交接表单独测试更宽阈值或跳帧冷却，勿同时改多项。若 qwait 升高而 fresh 达标：进入 P2 固定 5 ms 输入轮询（当前静止 3 s 后仍 16 ms）。若输入 poll max 仍出现 70 ms 级停顿：优先查 UI stall 的系统因素。
- 保持回退 9024；9025 未经验证不宣布修复。


## 9025 的真机判读与 9026（2026-12-29）

- 9025 真机一局 1080P 30 Mbps（约 5 分 20 秒）：干净窗 60 窗 fresh 59.32 fps、全段 58.48；qwaitUs 10.6–17.2 ms（中位约 16），drop 28→227、empty 29→470、ovf 0→12、pskip 28→215。depth≥3 修复有效，2 帧队列不再消耗储备。
- 本次链路质量显著变差：20:37:26 gap 747 包、20:39:23 gap 91 包，7 次 reference broken，NACK 1134，RTT 84/261/130 ms，lost 0→2055；两个 5 s 窗 fresh 37.0/35.2 fps，maxGap 550/667 ms。接收 util 62–66%、recvAvg 175–296 µs、无 UI draw stall、input poll max 20.3 ms，SRTP fail=0/resets=0；排除接收饱和与应用停顿，更可能链路/Wi-Fi/边缘丢包。
- `--` 诊断：`curl=7 osErrno=0 ip= dnsMs=1/33 connMs=0 totalMs=0`；DNS 由 sfdnsres 服务完成，libcurl Curl_socket 失败返回 CURLE_COULDNT_CONNECT 且不设 os_errno、无 IP、0 连接时间，判断为 socket() 创建失败。9026 在串流前暂停日志监听（释放监听 fd/套接字），退出回大厅恢复；同时探针记录 `probeTcpSockets/probeErrno/bsdErrno/bsdRes`。串流中 18080 不可用是预期，日志在回大厅后取。
- 9026 待真机：若菜单时 consumeData 成功且日志无失败，则 `--` 由套接字预算解决；若仍失败，按 probeErrno（EMFILE/ENFILE/ENOMEM 等）及 bsdErrno/bsdRes 定位是 newlib fd 表还是 bsd 服务缓冲/套接字上限。回退 9025/9024。


## 9026 的真机判读（2026-12-29，-- 已恢复）

- 9026 真机 `[LOGHTTP] suspended while streaming` / `resumed after stream`，无 consumeData/Dial/stopGame 失败；玩家确认游玩时长与消耗恢复显示。释放监听套接字解决 `--` 的假设已证实（至少 1 个套接字余量足够）。
- 同局 1080P profile=3 约 29 Mbps 共 71 draw 窗，全段 fresh 58.34（加权 58.43），broken=9，maxGap 2366566 µs；qwait 14.7–26.8 ms，drop 16→211、empty 16→586、ovf 0。
- 默认 1020/307/1331（前 42 窗）：fresh 58.47（无丢包前 36 窗 59.44）、recvAvg 加权 215 µs、util 60.1%、RTT 中位 25/p90 43/max 197 ms；21:03:48–21:04:24 gap 3/92/1/1/126/853/259/222，4 低窗（49.6/39.6/49.8/22.8 fps，maxGap 2.37 s），audio plc 19/trim 161。
- 切到 1581/307/1331（后 28 窗，GPU 307/EMC 1331 不变）：fresh 59.42、无低窗、recvAvg 157.5 µs（按频率比下降）、util 48.2%、RTT 中位 19/p90 28/max 42；仅 1 包 gap。默认频率丢包来自客户端收包余量不足（本地 recvfrom 成本随 CPU），超频消除丢包与玩家观察一致。
- 下一轮方向：9027 输入固定 5 ms（P2 第一轮）；之后针对 1020 收包余量做接收缓冲/线程隔离单变量，再进入 P3 低延迟 VSync 失败（0xe72）与呈现延迟测量。


## 9027 的真机判读与 9028（2026-12-29）

- 9027 短局 75 s，1080P profile=3 约 25 Mbps，全程 1581/307/1331，华东 Edge 27.222.10.170：14 窗 fresh 59.28；末窗 21:18:19 gap 717 包 → 269/5s（53.8 fps，maxGap 100 ms）。oob 19194/92577（20.7%）、NACK 累计 6144、lost 0、RTT 21–33/末窗 76 ms。说明高乱序/丢包可在超频下发生，“超频就无丢包”只对当次链路成立，后续判读需同时看边缘/乱序率。
- 输入策略已证实：两次 Perf `in(poll=4992us max=5005/5009us)`，空闲无 16 ms；changes 8→53、pressedPkts 11→54。静止后首按主观延迟未用相机量化。
- 9028 单变量行为：活跃轮询 5→2 ms（500 Hz），无线扫描/触摸扫描 divisor 同步调整保持 100 ms / 14 ms 墙钟节奏，避免 HID IPC 过载。RX `[Draw]` 追加 `workEmaUs/workMaxUs`（AVFrame get + renderer draw 墙钟），与 16.7 ms 帧周期/`qwaitUs` 对照用于 P3 拆解 present 与绘制余量。
- 下一步：9028 优先在默认 1020 下实测 `poll≈2000us`、maxPollGapUs 与丢包是否回退；若 workMax 接近或超过 16 ms，先查 renderer draw/present；默认频率丢包另做单一变量（UDP 接收缓冲/收包线程核隔离），不改画质/码率/NACK。


## 9028 的真机判读与 9029（2026-12-29）

- 9028 单局同场切换 sys-clk：1020 正常段 util 54.3%、RTT 中位 40；风暴段（21:32:04–34、21:34:14+）recvAvg 295–300 µs、util 89.7–95.1%、RTT 中位 215–218/max 253–259 ms，30 broken、draw 28–43 fps、maxPollGap 49.8/139.5 ms。1581 段 util 52.8%、recvAvg 163 µs、RTT 中位 32/max 41、draw 59–60、maxPollGap 2 ms。华东 Edge 乱序 oob≈20–22%、NACK≈300 calls/5s 持续两段；乱序/NACK 开销叠加 1020 收包饱和是风暴触发链。
- `workEmaUs` 43–78 µs、`workMaxUs` 82–250 µs（首窗初始化 6.5 ms）→ renderer draw + AVFrame get 几乎不占帧预算；剩余延迟在 qwait 与 present/VSync，低延迟 VSync 因 0xe72 仍关闭。
- 9029 单变量：RX 在媒体首包回调线程 `svcSetThreadCoreMask` 固定 core1（允许序列第 2 核）、prio 0x22 不变，避开 core0 UI/deko3d 与 core2 解码；仅输入 0x1F 在其上短暂抢占。目标是降低 recvAvg 被抢占膨胀、压掉 90–95% util 风暴与输入 139 ms 卡顿。
- 判读：若 1020 下 `[RTC] ... core=1` 且 util/<80%、RTT 稳定、maxPollGap<5 ms、broken 减少，则隔离有效；若 util 仍 >85%，下一单变量为 bsd UDP recv 缓冲或 bsdRecvMMsg 批收（9007 直接接口不同 POSIX 禁路），不改码率/画质/NACK。OFF 不含该 RX 分支。


## 9028 默认频率回写、9029 未运行与 9030（2026-12-29）

- 最新日志仍 BOOT `0.4.9028`（单进程两局）；9029 的 `core=/oldPreferred=` 日志未出现，证明 LAN 更新未重启客户端，9029 未上机。9029 新增 pin 与 libjuice `SWITCH-RX-SCHED` core1 重复。
- 9028 新局全程 1020：RTT median 40 / p90 73 / max 302 ms；recvAvg 236.6 µs、util 65.6%、NACK≈300/5 s、oob 23%、broken 7、21:47:02 窗 32 fps（gap264）；qwait 7.3–24.5 ms；workEma 47–77 µs；input poll≈1.99 ms、maxPollGap 2–13 ms、send 0.8–2.3 ms。输入采样本地未见百毫秒卡顿，粘手感指向网络 RTT/重传与显示队列。
- 9030 单变量（RX）：swapchain 3→2 张图片（`rx-swap3.flag` 同包回3，非 RX 保持3），检验低延迟呈现队列能否省约一帧（~16 ms）；启动日志 `[Swap] images=N`。需先退出旧进程，确认 BOOT 0.4.9030 后再测。


## 9029 误启动的判读与 9030 待验（2026-12-29）

- 日志 20261229-221757-live-levelup.log（85505 B，763 行，SHA-256 47c32a15…；CSV 22284 B，SHA-256 a0a51dc0…）BOOT 为 `0.4.9029`，无 `[Swap] images=`；`[RTC] media recv thread priority tuned: prio=0x22 rc=0x0 core=1 oldPreferred=-1` 证实 9029 RX 分支运行。因此本轮数据归 9029，9030 双缓冲仍待真机。
- 同局 1020/307/1331（49 窗）：RTC DataChannel 1537 心跳 RTT 中位 46/p90 63/max 346 ms；recvAvg 中位 241 µs、recvfrom 占窗中位 79.4%（稳态 76–88%，峰值 96.0%）、recvMax 中位 14.2 ms、nackCalls≈300/5 s、nackUs 中位 260.6 ms/5 s、hbSendUs 中位 3.5/max 15.5 ms。Draw fresh 中位 59.21、min 26.71、maxGap 1.63 s、gaps100ms=9。22:12:32–22:13:00 链路风暴：连续 reference broken（gap 4/1/1/15/8/25/24/98 包）、NACK 增量最高 927/5 s、PLI 4→13。
- 同局 1581/307/1331（切频时刻 22:13:05，11 窗）：RTC 心跳 RTT 10 个常规样本 31–41 ms（中位 34/p90 41），仅 22:13:20 应激 317 ms（同刻 gap 288 包）；recvAvg 中位 159 µs（0.66 倍≈1020/1581）、util 中位 52.0%、recvMax 中位 6.7 ms、nackCalls 仍≈300/5 s、nackUs 中位 197.9 ms/5 s（0.76 倍）。Draw fresh 中位 60.00、min 50.64（gap288 窗）、maxGap 0.57 s。
- 结论：默认 1020 下 libjuice 收包线程约 80% 墙钟耗在 `recvfrom`，加上解密/RTP 回调后接近饱和；CPU 超频 1.55 倍把 recvAvg 与 RTT 常态按比例降下来（RTT 典型差值 ~12 ms，抖动 30–63→31–41）。链路风暴来自边缘/Wi-Fi，超频只能降低放大不能消除。用户主观“按键灵敏一些”非 swap2 收益（本轮未跑 9030）。
- 9030 尚未验证：需退出旧客户端，从相册选 `LevelUp-NX-v0.4.9030.nro`（SD 已有，重复 PUT 返回 409），核对 BOOT 0.4.9030 与 `[Swap] images=2`；若启动崩溃/黑屏，用 `rx-swap3.flag` 回退 3 图。9030 后再做 9031 单变量（首选把 parseRtp+pushRtp/depacketize 从 libjuice 线程卸载到独立工作线程；备选输入线程移出 core1 或 NACK 冷却调优）。


## 9030 双缓冲真机结果与 9031 超频提示（2026-12-29）

- 日志 20261229-223312-live-levelup.log（66509 B，566 行，SHA-256 ee492b32…；CSV 21521 B，SHA-256 50526bb2…）BOOT `0.4.9030`、`[Swap] images=2`（22:25:08）；单局约 4 分 56 秒全程 1020/307/1331（华北 Edge 116.136.46.152），无 consumeData 失败。
- 呈现：58 个 Draw 窗整体 fresh 56.60；clean 窗（maxGap<50ms，33 窗）均值 58.59、中位 59.00、7/33 <58，对比 9029 3 图 clean 46 窗 59.44、9028 纯局 38 窗 59.35 → 2 图干净窗节奏约 -0.85 fps。两段链路风暴：22:28:23–29 gap 10/84（RTT 339/154、PLI 3→11、draw 29.1 fps/maxGap 1.017 s）；22:29:59–22:30:16 gap 3/1/71/17/13/1/2（RTT 194/160/159/101/258、PLI→26、draw 38.0/48.0/53.6 fps）。broken=16，gaps100ms=17。workEma 57 µs（workMax 常规 ≤252 µs，首窗 10.1 ms 初始化）。
- 收包/RTT：recvAvg 228 µs、util 中位 72.5%/p90 86.1%/max 97.0%、recvMax 中位 14.6 ms、hbSendUs 中位 2.96/max 17.5 ms；RTC 心跳 RTT 中位 36/p90 101/max 339（非风暴 22–51 ms、48/58 ≤60 ms）；nackCalls 中位 0（仅风暴窗 70/5s，总 NACK 3469）。尖峰均由 gap/reference broken 触发，非 CPU 饱和；issue“超频=无丢包”仍不成立。
- 用户观察：打开插件控制菜单严重卡顿、CPU 7/16/4/90%（某核 90% 与 recvfrom 72.5–97% 吻合）；按键跟手明显改善（2 图省一帧显示队列延迟）。
- 9031：仅 UI 改动，设置页画质下方与 1080p 准原生确认弹窗加入提示「默认 1020 MHz 可能出现按键延迟/RTT 波动，极致跟手建议 sys-clk CPU 1580 MHz」；串流同 9030（RX 2 图 + rx-swap3.flag）。ON Build ID dcb3bbdd…、NACP 0.4.9031、NRO SHA-256 ee959bdc…、wrappers clean 3；OFF Build ID 89643846…、NACP 0.4.25、NRO SHA-256 674a57a0…、无 LogHttp/lan_update/[Swap] 字符串、wrappers clean 2；两边均含提示文字。已 LAN PUT 201，包 dist/rx-test/9031-cpu-hint。


## 9031 真机回写与 9032 续费通知时长（2026-12-29）

- 日志 20261229-225440-live-levelup.log（161784 B，1429 行，SHA-256 95f17a7d…；CSV 42391 B，SHA-256 649a8449…）BOOT `0.4.9031`、`[Swap] images=2`（22:41:48）；无 consumeData/Dial/stopGame 失败。
- 四局：S1 1080P准原生（`3f36y8jz`，2m14s）25 窗 fresh 58.57、broken1（22:42:55 gap14→单窗 51.63/maxGap 716.7 ms）、RTT 中位 25/max 196、util 70.4%/max 87.3%；S2 720P准原生（`3f36y8jz`，2m36s）30 窗 fresh 59.82（min 57.20 单 gap1 恢复）、RTT 17–23、recvAvg 164、util 23.8%、audio plc1/trim7；S3 720P同游戏 53 s 9 窗 fresh 59.53（首窗启动 56.11/335 ms）、broken2；S4 720P 另一游戏 `kkqeveus` 4m50s 57 窗 fresh 59.94（min 58.61）、RTT 中位 18/p90 24/max 87、util 11.8%、audio drop0/plc0。720p 负载收包余量充足；链路单包 gap 仅造成孤立 0.2–0.3 s IDR 恢复窗。
- 如龙0 CG 撕裂：S2 流媒体侧全程 60 fps（每 5 s 300–301 新帧），CG 时段无 broken 聚集/解码异常/网络低窗，用户其他游戏 720p 59.94 fps 正常 → 更像游戏 CG 自身帧节奏/服务端编码呈现，若持续可在 9032 上用 `rx-swap3.flag` 同包回 3 图排除显示队列因素。
- 9032：`showLowBalanceNotice()` `visibleSeconds` 由 `min(60, remainSeconds)` 改 `min(180, remainSeconds)`（低余额续费横幅最长 3 分钟，剩余不足 3 分钟按实际时间）。ON Build ID 63cada51…、NACP 0.4.9032、NRO SHA-256 e2e8a1b6…、ELF b9862c25…、wrappers clean 3；OFF Build ID 508366b2…、NACP 0.4.25、NRO SHA-256 214963b0…、wrappers clean 2；已 LAN PUT 201，包 dist/rx-test/9032-balance-3min。
