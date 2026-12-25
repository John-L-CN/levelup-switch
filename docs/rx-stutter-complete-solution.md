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
| 一次高抖动后 SRTP 入站持续拒收，CPU 恢复也不自愈 | 已观察到（9015，机制未证实）；9016/9017/9018 本次均未复现 | S1 16:35:05–18 与 16:35:27–56：unknown libSRTP failure 843–3850/s（SRTP 44 条累计 105862；SRTCP 18 条累计 987），accepted rtp 降到 14.7–24/s，lost 每 5 s 增 12.3k–15.7k；16:35:38 后窗末 1683/1581、recvAvg 178–196 µs 仍未恢复。libdatachannel 分开计 replay_fail/auth_fail，两类未出现；最可能 replay_old/pkt_idx_old（window=1024），err code 未记录 |
| 17 ms 年龄上限可把 qwaitUs 降到约 10 ms 且保住 fresh ≥58 | 已证伪（9018 真机） | S1 1080P：qwaitUs 8.0–11.9 ms，但 fresh 56.01 fps（22/29 窗 <58）；S2 720P：11.5–12.9 ms，fresh 56.83；pskip≈drop 约 3–4/s，empty 同步增长 |
| Capped 的丢弃来自正常解码突发而非网络抖动 | 已证实（9018 真机） | lost 0、NACK 0、SRTP fail=0/resets=0、recvAvg 192/181 µs、util 48.0%/16.8%、echoMax ≤80 ms；burst 3–4、decUs 11.0–11.7 ms@1020，队头年龄经常越过 17 ms，丢弃后下一绘 empty |
| 放宽上限（24/28 ms）或仅队列≥3 丢弃可同时保住 fresh ≥58 与低 qwaitUs | 未证实（9019 已编译，无真机回写） | 9018 真机 17 ms/队列≥2 时 pskip≈empty≈4/s；9019 用 SD flag 同包 A/B（cap24/cap28/q3），默认同 9018；本轮未见 9019 真机日志，不作为已验证结论 |
| 自适应 1 帧储备（稳定零储备立即消费、500 ms 内 2 次短时缺帧建储备、连续 30 次 ≤25 ms 新帧消费后自然释放、积压仅丢到剩 2 再消费 1）可同时保住 fresh ≥58 与低于 9017 的 qwaitUs | 未证实（9020 已编译，待真机验证） | 机制上避免了 9018「丢到 1 后下一绘 empty」：任何丢弃后消费前队列至少留 2 帧；释放储备不丢帧，仅靠恢复深度 1 即消费自然排空。需真机验证储备建立/释放频率（avq `adp/ab/ar`）与 qwaitUs/fresh |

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
| 9012 | 主线，保留预配编号但字段仍反 | 真机未达标 |
| 9013 | 主线，Edge 二次绑定及绘制统计 | 仍无响应，高动态末段 RTT 升至 463 ms |
| 9014 | 主线诊断，改为数量、编号，撤销重绑 | 已编译，待真机验证，仅供排查分支差异 |
| 9015 | 重构线，保留精简包，修启动重置，测收包与心跳 | 真机：手柄恢复；1020 高载 util 77.6–98.1% 未达标；1581 高载 48–51 fps 也未达标；新增 SRTP 拒收与干净低载呈现丢帧两项证据 |
| 9016 | 重构线，RX 探测 SRTP 状态并自动重建入站流（rx-srtp-reset-off.flag 关闭）；latest-wins 加 1 帧储备（rx-pace-legacy.flag 回退） | 真机（1020 全程、无 flag）：手柄正常；低载 fresh 59.84（9015 41.67）、S2 高载 58.45、S1 高载 52.28；SRTP 未复现（fail=0/resets=0）；S2 一次 92+38 包缺口 1.38 s 后恢复 |
| 9017 | 重构线，latest-wins 默认改 Eager（队列非空即消费，深度≥4 才丢到 2；rx-pace-hold.flag 回 9016 储备，rx-pace-legacy.flag 回 9015 零缓冲） | 真机（1020/1581 分段、无 flag）：稳态 59.4–60.01 fps；qwaitUs 仍 17–37 ms（均值约 30）；1581 recvAvg 104–138 µs/util 23–44% 无丢失；1020 recvAvg 185–222 µs/util 51–74%，在 util≈88% 与切频窗出现 200–450 ms 停顿（broken 9） |
| 9018 | 重构线，latest-wins 默认 Capped：Eager 加 17000 µs 年龄上限，队列≥2 且队头≥17 ms 则丢到最新再消费；rx-pace-eager.flag 回 9017 | 真机（1020 全程、无 flag）：qwaitUs 8.0–12.9 ms 达成低延迟，但 fresh 56.01（1080P 2 分 25 秒）/56.83（720P 70 s）未达 ≥58；pskip≈drop≈empty 约 3–4/s；网络/SRTP/音频干净；未发版 |
| 9019 | 重构线，Capped 上限/最小队列做成 flag：默认 17 ms/队列≥2（同 9018）；rx-pace-cap24.flag（24 ms）、rx-pace-cap28.flag（28 ms）、rx-pace-q3.flag（17 ms 仅队列≥3 丢） | 已编译，待真机验证（目标 fresh ≥58 且 qwaitUs 最低） |
| v0.4.23 | 正式版：按 9017 行为发布（release/v0.4.23，合并进 main 12a97be）；OFF 默认 Eager + SRTP 回放窗口自动恢复 | 已发布：GitHub Release + Cloudflare OTA；OFF 8716485 B、NACP 0.4.23、SHA-256 1f2e33be… |
| 9020 | `optimization`（基线 `origin/main` 12a97be）：仅 RX ON latest-wins 默认改自适应呈现储备（`AdaptivePacingPolicy`）；同包 `rx-pace-eager.flag` 回 9017 Eager，`rx-pace-hold.flag` / `rx-pace-legacy.flag` 回 9016/9015；OFF 保持 Eager 不变 | 已编译，待真机验证（ON Build ID 224475693ac9353a101022d8baf0d95b5a2f69b0，NACP 0.4.9020，8732869 B，NRO SHA-256 abc0bab71e7db8ca4a6460420871da36bafbb92744bbac0ebed90477026a7cfa；OFF NACP 0.4.23，Build ID e8c31a62e2136008bb28b4544ddefc16ed82689f） |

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


## 9016 长时验证（2026-12-25，4 分 22 秒，1020 默认频率，无 flag）

日志 handoff-9003/20261225-9016-long-levelup.log（单局 3f36y8jz/id=1，52 draw 窗 262.1 s，SHA-256 e93d81ba…）：fresh 58.25 fps（53.2–59.6，12 窗 <58，gaps100ms 0），maxGap 50.2 ms，draw 60.01/s；高载 48 窗 241.4 s：3142 media/s、recvAvg 212 µs、util 66.7%、recvMax 33.7 ms、echoMax ≤100 ms、RTT 14–47 ms、lost 0、NACK 1 次；avq qwaitUs 28–36 ms、empty=1、drop≈hold≈1.6/s（pskip 36→418、ovf 3→6）；broken 2 均为 FU-A frame dropped 且紧随 60 s silent IDR refresh，19 ms 后 IDR 恢复；52 行 [Srtp] 全 fail=0/resets=0；音频全程 drop=0/plc=0/trim=0。结论：9016 长时稳定，代价是 qwaitUs 比 9015 legacy（9–15 ms）多约 1 帧、平均损失约 1.75 fps。

## 9017 设计（2026-12-25，已编译，待真机验证）

- 目标：在保持 fresh ≥58 fps 的前提下尽量降低呈现延迟（用户要求）。
- 依据：9016 的 drop/hold 成对出现（各约 1.6/s），而 9015 legacy 的丢帧来自 q≥3 丢到 1 与 2-for-6 两条激进丢弃规则，不是「立即消费」本身。改为 eager-relaxed：每绘只要队列非空就消费队头（去掉 Reserve 的 1 帧 hold 等待），仅当深度≥4 时先丢到 2 再消费 1，push 溢出保留 2 帧。
- 预期：front 帧年龄回到「到达→下一绘」量级，qwaitUs 约 12–18 ms（9016 28–36 ms、9015 9–15 ms）；fresh 约 59–60；maxGap ≤50 ms。风险：真实到达抖动若大于样本，empty 与 drop 会同步上升或 fresh 跌破 58；届时同包 `rx-pace-hold.flag` 回 9016，`rx-pace-legacy.flag` 回 9015 对照（legacy 优先）。
- 未改：SRTP 探针/自动恢复、网络收发、NACK/RTCP、解码、码率、频率。OFF 构建保持原行为。


## 9017 真机回看（2026-12-25，1020/1581 分段，4 分 50 秒）

日志 handoff-9003/20261225-9017-oc-default-levelup.log（单局 3f36y8jz/id=1，57 draw 窗，SHA-256 dfe0ee6d…）：overall fresh 59.06、broken 9、maxGap 450 ms；稳态窗 59.4–60.01 fps。1581 段（约 46 s）：recvAvg 104–138 µs、util 23–44%、无丢失；1020 段：recvAvg 185–222 µs、util 51–74%，停顿在 20:15:18–23（gap 454/49/14/9、rmax 228.8 ms，跨 1020→1581 切频窗）、20:16:10–11（gap 423/183，跨 1581→1020 切频窗、rmax 206 ms/hbs 168 ms）、20:17:05–09（gap 28、util 85.9→88%、rmax 197.7 ms、nack 5）、20:17:19（gap 4）。Eager 的 qwaitUs 17.1–36.7 ms（均值约 30 ms，与 9016 相近）；drop 4→111、empty 仅 broken 段跳增、hold=0。结论：超频更流畅来自 1020 util 接近 88% 时的停顿；1020 稳态本身已达 60 fps；延迟端最大可控项是 frame queue 的 ~30 ms 等待（另有 decode 11 ms@1020、输入 5 ms+send、RTT 14–43 ms、显示 ~1 vsync）。

## 9018 设计（2026-12-25，已编译，待真机验证）

- 目标：用户明确更需要低延迟（Switch 比安卓“粘手”），在保持 fresh ≥58 的前提下压低队列等待。
- 机制：Capped = Eager + 年龄上限 17000 µs（约 1 帧）。当队列≥2 且队头等待≥17 ms 时先丢队头直到只剩最新帧，再消费；队列只有 1 帧时不丢（保持 60 帧流畅），深度≥4 的深度丢弃规则保留。
- 预期：稳态队头到达→绘制的等待从约 30 ms 降到约 10–18 ms；仅在 backlog 滞留超过 1 帧时丢帧，fresh 预计 ≥58–59。回退开关 rx-pace-eager.flag（9017 无上限）、rx-pace-hold.flag（9016）、rx-pace-legacy.flag（9015），优先级 legacy>hold>eager>capped。
- 未改：SRTP 探针/恢复、输入轮询、解码线程、网络收发、频率；OFF 构建不变。

## 9018 的实测证据（2026-12-25，1020 全程，无 flag）

日志 handoff-9003/20261225-9018-capped-levelup.log（SHA-256 0807d99a…），CSV 同目录 20261225-9018-capped.csv（SHA-256 99d84fd3…）。同一进程两局，全程 1020/307/1331，无 flag；S1 1920x1080 profile=3、S2 1280x720 profile=1。

| 阶段 | 窗数/时长 | media/s | recvAvg（加权） | util | recvMax | echoMax | NACK | fresh fps | qwaitUs | pskip/drop | empty |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| S1 1080P 3f36y8jz | 29 / 145.2 s | 2503 | 192 µs | 48.0% | 32.3 ms | 80 ms | 0 | 56.01（49.6–59.4，22/29 <58） | 8.0–11.9 ms | 84→597（约 4/s） | 86→598 |
| S2 720P 3f36y8jz | 14 / 70.1 s | 930 | 181 µs | 16.8% | 13.0 ms | 37 ms | 0 | 56.83（53.4–59.8，9/14 <58） | 11.5–12.9 ms | 133→217（约 3.7/s） | 132→218 |

- 延迟：qwaitUs 从 9017 的 17–37 ms（均值约 30 ms）降到 8.0–12.9 ms，hold=0、ovf=0、burst 3–4、sz=1。目标达成。
- 流畅度：S1 draw 60.01/s、maxGap 83.3 ms、gaps100ms=0、broken 1（20:37:15.198，紧随 60 s watchdog silent IDR refresh，14 ms 后 IDR 恢复）；S2 draw 60.03/s、maxGap 66.6 ms、gaps100ms=0、broken 0。fresh 均低于 58。
- 机制：Capped 在队列≥2 且队头≥17 ms 时丢弃队头直到只剩最新帧再消费。正常解码突发（burst 3–4、decUs 11.0–11.7 ms@1020）让队头年龄经常越过 17 ms；被丢帧本可在下一绘呈现，丢弃后下一绘队列为空（empty++），因此 fresh ≈ 60 − 丢弃率（约 4/s → 56 fps）。
- 其他：lost 0、NACK 0、SRTP fail=0/resets=0；音频六次 Perf 全 drop=0/plc=0/trim=0/lat=40 ms；输入 poll 5.0–30.0 ms、send 0.9–1.5 ms；pad(count=1 id=1) changes 0→287、pressedPkts 0→130（S1）/27→55、9→29（S2）。
- 结论：9018 未达 ≥58 验收，未合并 main、未打远端 tag、未发 OTA；且 S1 1080P 只跑 2 分 25 秒、S2 为 720P，5 分钟与 15 分钟均未做。下一轮候选：年龄上限放宽到约 24–26 ms，或仅队列≥3 时丢弃（丢弃后仍留 2 帧，不制造 empty）。

## 9019 调参包（2026-12-25，已编译，待真机验证）

- 目标：在同一二进制内用 SD flag A/B 年龄上限，找到 fresh ≥58 且 qwaitUs 最低的平衡点。
- 机制：Capped 消费路径不变，`LlPolicy{mode,maxAgeUs,minQueue}` 由 flag 选择——默认 17000 µs/队列≥2（同 9018）；`rx-pace-cap24.flag` 24000/2；`rx-pace-cap28.flag` 28000/2；`rx-pace-q3.flag` 17000/3（仅队列≥3 时丢，丢后仍留 2 帧，不再制造 empty）；`rx-pace-eager.flag`/`rx-pace-hold.flag`/`rx-pace-legacy.flag` 回 9017/9016/9015。优先级 legacy>hold>eager>cap28>cap24>q3>capped。自检 `[RX] pacing mode=capped capUs=17000 minQueue=2 flag=...`。
- 预期：cap24/cap28 减少丢帧、fresh 升向 58–59、qwaitUs 约 12–22 ms；q3 fresh 约 59–60、qwaitUs 约 20–28 ms；eager 为 9017 基线。一次只建一个 flag，日志分开存。
- 未改：SRTP 探针/恢复、网络收发、解码、NACK/RTCP、频率；OFF 构建不变。

## v0.4.23 发布（2026-12-25，按 9017 行为）

- 9018 真机 fresh 56.0/56.8 未达 ≥58，用户选定 9017（稳态 59.4–60.01 fps、qwaitUs 约 30 ms）发正式版。
- 发布构建（OFF）把 9017 行为落进标准包：非 RX 默认 `LlMode::Eager`；`LEVELUP_SRTP_RECOVERY` 使 `--wrap=srtp_unprotect(_rtcp)` 与 `recoverSrtp` 常驻（RX 探针/日志/flag 仍仅 RX）；vpad 预配 ID 修复随 9017 自带。
- 指纹：OFF 8716485 B、NACP 0.4.23、Build ID 219cdf69…、NRO SHA-256 1f2e33be7128cf8cff664e5b0cb33b5058ec05be0d9ba7f090e144f82a730707；ON（tag 处）8728773 B、Build ID df04649f…。
- 发布验证：GitHub Release 仅 nro + nro.zst（3212135 B）；Cloudflare OTA update.json 返回 0.4.23 且 CDN zst 解压后 sha256 一致。main 合并提交 12a97be（树 = release/v0.4.23 ca8bbfd），tag v0.4.23。

## `optimization` 分支建立与 9020 自适应呈现储备（2026-12-26，已编译，待真机验证）

### 基线与分支策略（用户 2026-12-26 指令）

- 以 9017 正式版所在的 `main` 为稳定基线：`origin/main` = `12a97beeac8690705528f63d5fb2d0aa2a5d7c61`（正式 tag `v0.4.23`，树 = `ca8bbfd`）。9018（17 ms 年龄上限）已真机证明不能兼顾流畅与延迟（fresh 56.01/56.83 <58）；9019 只有调参包构建、未收到真机回写。因此不合并 9018/9019 的 Capped 代码，直接从 9017 正式线做自适应呈现队列。
- 长期分支 `optimization` 已从 `12a97be` 建立并推送远端；后续每轮短期分支 PR 目标为 `optimization`（用户明确指定），只有充分真机验证有效后才合并回 `main`。测试包从 **9020** 起编号；每轮一个核心机制；原因/改动/测试/失败经验/下一步全部落盘。完整规则见 `docs/optimization-branch.md`。
- 开发仓库切换说明：`optimization` 属于主 Switch 仓库（worktree `E:\AICode\lianzidashi\levelup\Switch-optimization`），不再沿用 9013–9019 所在的独立 gitdir 仓库（`dist/rx-test/audit-git`，worktree `dist/rx-test/refactor`）。主目录 `Switch/` 保持 detached `2623505` 与用户未提交改动不动。本分支文档从 `b191c0f` 补齐了 `origin/main` 发布树未包含的 9016 长时、9017/9018 实测、9019 构建与 v0.4.23 发布记录（历史记录照录，不代表这些 Capped 代码在 `optimization` 上）。

### 9020 机制（仅 RX ON 默认；OFF 保持 9017 Eager 不变）

- 策略纯状态机 `levelup::av::AdaptivePacingPolicy`（`app/src/streaming/av_pacing.hpp`）：
  1. **零储备立即消费**：初始 `active=false`，队列有 1 帧即消费（与 9017 Eager 相同），无启动 hold。
  2. **连续短时缺帧建 1 帧储备**：`pop` 时队列为空且已有上一帧可复用记一次短时缺帧（Stall/underrun，`empty` 计数）；500 ms 内达到 2 次则进入 `active=true`，500 ms 滑窗外的孤立缺帧不触发，也不把无缓冲帧的首帧前空队列算作缺帧。储备态深度 1 最多 hold 2 次绘制（复用 9016 的 `kMaxHoldPops=2` 上限，避免源帧率低于绘制率时无限 hold），深度 ≥2 立即消费。
  3. **稳定后逐步释放储备**：每次实际消费新帧记录消费间隔，间隔 ≤25 ms 则 `cleanConsumes+1`，>25 ms 或发生空队列缺帧则清零/重置。当 `cleanConsumes ≥30`（约 0.5 s 干净节奏）且进入储备满 500 ms 时退出储备回 Eager——**不丢帧、不连弹多帧**，只是不再在深度 1 hold，后续逐绘消费自然把多出的 1 帧储备排空。单次 hold 本身不清零 `cleanConsumes`（正常 60 Hz 下深度在 1/2 间摆动不应阻止释放）。
  4. **积压限龄追赶**：深度 ≥4 丢到 2 再消费 1（同 Eager 的 `kDropThreshold=4`）；或深度 ≥3 且队头入队年龄 ≥33000 µs（约 2 帧，明显积压）时丢最旧的 `queueSize-2` 帧再消费 1。队列 ≤2 永不因年龄丢弃；任何丢弃消费后队列至少剩 1 帧（深度 ≥2 时丢弃后至少留 2 再弹 1），从机制上杜绝 9018「丢完只剩最新、下一绘 empty」造成的自造掉帧。push 溢出仍保留 2 帧（`llKeepFramesLocked` 非 Legacy 均为 2，limit=4）。
- A/B 与诊断：优先级 `legacy > hold > eager > adaptive`；同包 `rx-pace-eager.flag` 恢复 9017 Eager 用于单二进制对照。启动自检 `[RX] pacing mode=adaptive flag=rx-pace-legacy.flag,flag=rx-pace-hold.flag,flag=rx-pace-eager.flag`。`[Perf]` `avq` 在 RX ON 下新增 `adp=`（当前是否储备态 0/1）、`ab=`（建储备累计次数）、`ar=`（释放储备累计次数），OFF 的 Perf 字符串不变。网络收发、SRTP 恢复、解码、NACK/RTCP、码率与频率全部未改。
- 真机判读分支：
  - 若稳态 `adp=0`、`ab/ar` 很少增长、`qwaitUs` 接近 9018 的低位（<20 ms）且 fresh ≥58 → 说明自适应成功只在需要时付 1 帧延迟。
  - 若 `qwaitUs` 仍接近 9017（约 30 ms）且 `ab=0` → 储备未建立但到达突发本身让队头滞留，需对照 `rx-pace-eager.flag` 并检查到达突发间隔而非继续加储备。
  - 若 `ab`/`ar` 高频抖动（如每分钟几十次）或 `hold` 大、`qwaitUs` 高 → 说明 500 ms/2 次或 30 次/25 ms 阈值对该网络过敏，下一轮只调阈值单变量，或收紧建储备条件（如要求连续两次缺帧中间无新帧消费）。
  - 若 `empty` 与 `pskip` 同步大幅上升且伴随 `reference broken`/RTP gap → 优先排查 1020 收包余量（util、recvAvg、recvMax、RTT），不要把网络停顿误判为呈现策略丢帧。

### 9020 构建与验证指纹

- 分支 `feat/rx-adaptive-pacing-9020`，基线 `12a97be`；代码提交（本地 tag `v0.4.9020`，未推远端）`cbd17fce604891c301ff3782aa38b82630beb052`，构建时工作树在该提交上（仅 docs 后续追加，不进二进制）。worktree `E:\AICode\lianzidashi\levelup\Switch-optimization`；依赖 `Switch/dist/rx-test/d15/switch` 与 `switch-ffmpeg-min`（库未重编；非 libjuice `.a` 与 `Switch-9005-deps` 哈希一致，ffmpeg-min 与主 Switch `build/deps` 一致；borealis 三个配置期补丁自动打入）。
- 产物：`E:\AICode\lianzidashi\levelup\Switch\dist\rx-test\9020-adaptive-pacing\LevelUp-NX-v0.4.9020.nro`（NACP 0.4.9020，8732869 B，Build ID `224475693ac9353a101022d8baf0d95b5a2f69b0`，NRO SHA-256 `abc0bab71e7db8ca4a6460420871da36bafbb92744bbac0ebed90477026a7cfa`）。匹配 ELF `symbols-v0.4.9020\LevelUp-NX-v0.4.9020.elf`（SHA-256 `937c1e66637195359847af76e2457ac6df22db3c1977b2243ff22f2ec2e29aad`，不拷 SD）。
- OFF 对照构建：NACP `0.4.23`（正式版本号，预期行为，非错误）、Build ID `e8c31a62e2136008bb28b4544ddefc16ed82689f`、8716485 B、NRO SHA-256 `3ee38cd2e7bcbd99d2c834961027931c73b732f9151b3764d2bc7abd08ace60b`、ELF SHA-256 `4956800a4dfd239b6e1c6534aab5761594f9b06778a77197d9c53b6ee4130f2e`；OFF 默认 `LlMode::Eager`（源码与主机 `avq_off` 集成测试共同确认），无 `rx-pace-eager.flag`、` adp=`、`[RX] pacing mode=` 与 `__wrap_recvfrom`，含 SRTP 恢复 wrap（与 v0.4.23 正式版一致）。
- 主机测试：红测在实现前编译失败（`AdaptivePacingPolicy` 不是 `levelup::av` 成员、`selectLlMode` 不接受 3 个参数，MSVC 错误 C2039/C2660/C2838，日志 `Switch-optimization/build/red_9020.log`）；实现后 `test_rx_9020: ALL PASSED`（普通+ASan；中途两次失败均为测试自身书写问题：漏 `using LlReservePolicy`、gap 后 cleanConsumes 已重置为 1 导致第 29 帧而非第 30 帧达到释放阈值，修正测试预期后通过）、`test_rx_9017` / `test_rx_9016`（普通+ASan）ALL PASSED；直接链接真实 `AVFrameHolder.cpp`（主机最小 avcodec 桩）的队列集成测试 `test_av_queue_9020 (RX adaptive): ALL PASSED` 与 `(OFF eager): ALL PASSED`；`test_m3_video_rtp: ALL PASSED`；`test_m4_input_rumble` 普通/RX/RX ASan 全 PASSED；Python `test_rx_field_report` 3 tests OK；`ALL_9020_VERIFICATION_PASSED`（`build\verify_9020.py` → `ALL_9020_VERIFICATION_PASSED`）。
- 状态：**已编译，待真机验证**；未达 5 分钟 ≥58 fresh 与 15 分钟热稳定验收前不合并 `main`。
