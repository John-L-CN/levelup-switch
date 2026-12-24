# LevelUp-NX Switch 1 1080P 卡顿完整解决文档

记录范围：从正式版 `v0.4.22`（提交 `2623505`，回滚至 v0.4.19 核心）在掌机 1080P 高码率下卡顿开始，到 `v0.4.9007`（零分配直调 `bsdRecvMMsg` 批收）为止的全链路排查、实验、根因收敛与工程方法。
日期：2026-12-24 ｜ 平台：Nintendo Switch 1（Horizon OS 17.0.6 / Atmosphère / libnx，devkitA64）｜ 仓库：`John-L-CN/levelup-switch`

> **阅读顺序**：先读本文建立全局因果图；接手下一轮代码/测试时读滚动交接 `docs/rx-round-handoff.md`（含当前首选包、A/B 标志与强制文档更新规矩）；9003–9005 原始探针口径见 `docs/rx-diagnostics-9003-9005.md`。
> **目标未提前宣布达成**：9007 在本轮交付时已完成编译、主机单测（含 ASan 模糊测试）与 ON/OFF 静态核验，**真机效果须用户按验收门槛实测确认**。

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

### 3.1 假设状态（截至 9007 交付，每轮有新证据必须更新）

| 假设 | 状态 | 关键证据 |
|---|---|---|
| 客户端 CPU 频率影响 1080p 吞吐（1020 卡、1581 顺） | **已证实相关，非根因本身** | 9002 同场景 1020 段 25.54 Mbps / ~47.5 fps / 重复 NACK 高，1581 段 27.63 Mbps / 60 fps / lost 0；回落 1020 又恶化。说明 1020 下某环节时间预算卡在临界。 |
| SRTP 解密、`m_rtpMu` 锁竞争、RTP 排序或组帧本身吃满预算 | **已排除为初始瓶颈** | 9003/9005/9006 各轮 `srtp` p99 ≤32 µs，`lockWait` 最大 0–6 µs，`depack` 均值 8–9 µs，`trackCb` 均值 13–15 µs，`agentRecv` 均值 10 µs。 |
| 逐包 `recvfrom`（底层 `bsdRecvFrom` 同步 IPC 往返）排空吞吐不足 | **当前最强证据支持的主瓶颈（9007 正在验证的修复假设）** | 9006-250ms：每包 `recv` 均值 270–308 µs，但 `pollCpu` 只占 5% 左右（线程 ~95% 时间在阻塞/等待而非计算）；每 1 秒有 ~96.5% 墙钟花在 `recv` 里却只排走 ~2900 包；FIONREAD 原始值曾达 335 KB/759 KB，EAGAIN 近 0，大量 1000 包批顶满。吞吐天花板 ~3000–3200 pkt/s 正好卡在 30 Mbps 需求（~3300 pkt/s）附近。 |
| `recv` 慢主要是和 RR/REMB/`sendto` 并发争抢 socket/BSD | **已证伪为主因（9006-250ms）** | RR 实发从 9005 的 ~75/s 降到 B/250ms 的 **3.76–3.96/s**，`recvSolo` 仍占成功读取的 **97–99%**（`recvWithTx` 仅 ~2%），`recvUs` 均值仍 ~280 µs，仍在首高码率 ~30 s 后首丢包。 |
| NACK 风暴是首次卡顿的初始原因 | **已证伪（是放大器）** | 9003/9005/9006-250ms 首丢包前 NACK=0 或极早窗口无 NACK，RTT 先从 14–46 ms 升到 71–283 ms、排空占空比已接近 100%，随后出现 1 包到 19 包 RTP 缺口，NACK 才激增（重复率 ~80%）。 |
| libnx POSIX `recvmmsg` 能降低每包成本 | **已证伪（9004 明确回归）** | 9004 实测 1.9 fps、RTT 峰值 5.4 s、`recvUs` 均值 361–514 µs/包。根因是 libnx `recvmmsg()` 封装每次批调用做页对齐堆分配 + 全页 `memset` + 序列化/反序列化拷贝 + 释放，8 包批耗时约 2.9 ms。 |
| 9005 把 poll 线程 prio 提到 38、绑 core 1 就能解决 | **已证伪为“充分条件”（但是有益保留项）** | 9005 真机确认 `prio=38 core=1 mask=0x2` 生效，排空墙钟结构未变，仍会丢包卡顿；保留该调度配置不再盲目升优。 |
| 9001 式探针原生 `thread_local` 或 `SWITCH-DTLS-DEMUX-UNLOCKED` 可直接用 | **已证伪（崩溃/无画面回归）** | 9001 原生 TLS 首包 Data Abort；此前 `GEMINI_TASK.md` 记录的 DTLS `mSslMutex` 解锁旁路补丁 + 另一组 juice 绑核补丁导致 720p 有声音无画面、1080p 闪退，已全部撤回（其中的 RR 250ms 节流后来又以独立可切换实验验证，结论见上）。 |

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
| `v0.4.9007` | `a31d62e`（本地 tag `v0.4.9007`），分支 `perf/rx-zerocopy-mmsg-9007`，[PR #28](https://github.com/John-L-CN/levelup-switch/pull/28) | **零分配直调 `bsdRecvMMsg` 最多 32 包/IPC**（同二进制 `rx-single.flag` A/B），基线回 `origin/main` `f149835` 不带未合并的 250 ms 门控 | **待真机验证** | 验证假设：将单次同步 IPC 摊销到最多 32 包，把排空能力从 ~3000 pkt/s 提升一个数量级以上，消除首丢包前队列累积 |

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

## 7. 如果 9007 真机仍未达标：下一轮决策树（按证据选，不乱叠加）

拿到新日志后先跑两个离线脚本，并按下表定位（详细 A/B 方法见 `docs/rx-round-handoff.md`）：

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

---

## 8. 产物、证据与隐私位置索引（本机）

- Git 内权威文档：
  - `docs/rx-stutter-complete-solution.md`（本文）
  - `docs/rx-round-handoff.md`（滚动交接与铁律）
  - `docs/rx-diagnostics-9003-9005.md`（9003–9005 原始交接记录）
- 本地测试与真机证据（不入 Git，勿外传）：
  - `Switch/dist/rx-test/`：9001–9007 各轮 `.nro`（注意同名 9006）、`9006-250ms/` 目录（含 250 ms 包、说明与逐轮记录）、`9007-mmsg32/`（本轮包、符号 ELF 与核验 json）、`RX-ROUNDS.md`（本地逐轮追加记录）。
  - `E:\AICode\lianzidashi\levelup\handoff-9003\`：
    - 原始任务书与历史 CSV/ELF/PR 草稿；
    - `9006-250ms-run1.log`（本轮用户提供的 9006 B/250ms 原始日志持久副本，83,413 B，2026-12-24 23:28:53–23:32:01）；
    - `9006-250ms-mmsg-windows.csv`、`9006-250ms-rx.csv`（本轮离线分析输出）；
    - `9003-run1.log`、`9004-run1.log`、`9005-log9-rx.csv` 等既往真机证据。
  - 独立构建与依赖目录（本机）：
    - 9005 依赖源：`E:\AICode\lianzidashi\levelup\Switch-9005-deps`（9005 已打补丁 libjuice 源码与静态库）
    - 9007 独立依赖：`E:\AICode\lianzidashi\levelup\Switch-9007-deps`（重编了含 MMSG32 的 `libjuice.a`）
    - 9007 独立 worktree：`E:\AICode\lianzidashi\levelup\Switch-9007-work`（分支 `perf/rx-zerocopy-mmsg-9007`，本地 tag `v0.4.9007`；PR 合并后 worktree 可按 GitHub Flow 清理，文档已入库不会丢）

## 9. 开源来源与许可证说明

- `libjuice`（收包循环所在依赖）：`https://github.com/paullouisageneau/libjuice`，基点 commit `b89c792e3612faf2f12cf35bcc56857313a06be3`，许可证 **MPL-2.0**（各源文件保留原 MPL-2.0 头与链接）。本项目通过 `scripts/switch1/patch_webrtc_deps.py` 在构建源码阶段应用幂等补丁，保留所有原版权与许可证声明。
- `libdatachannel`：`https://github.com/paullouisageneau/libdatachannel`，基点 `2afeedc70878043bcd59d2d726e1476824f687c3`，许可证 MPL-2.0（本轮未改）。
- `libnx`：`https://github.com/switchbrew/libnx`（服务接口 `bsdRecvMMsg`、BSD 错误码语义、`_socketGetFd`/`bsd` 行为参照；不同文件采用 libnx ISC 或 newlib BSD-3-Clause 声明，详见各上游文件头），`devkitPro libsysbase`（devoptab 句柄表符号）。`rx_mmsg_wire.h` 为按观测到的线格式独立实现的纯 C 编解码器，未复制上游函数体代码，并在文件头注明参考来源与格式规格。
- Borealis：`https://github.com/XITRIX/borealis`（Apache-2.0，`switch_wrapper.c` 的 socket 配置读取仅作事实核对，未修改子模块）。
