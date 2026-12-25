# `optimization` 长期优化分支规范（2026-12-26 起生效）

## 1. 分支定位与基线

- 创建来源：`origin/main` 的 `12a97beeac8690705528f63d5fb2d0aa2a5d7c61`（正式版 `v0.4.23`，远端 tag `v0.4.23` 指向 `ca8bbfd`，树与 9017 验证线一致，且在 `v0.4.23` 发布时把 Eager 呈现与 SRTP 回放窗口自动恢复设为 Switch 正式默认）。
- 分支职责：
  - `main`：正式发布分支，只接受充分真机验证后的有效优化与发版改动，保持稳定，不直接做实验性优化，禁止直推 `main`。
  - `optimization`：性能、延迟与稳定性实验的长期分支，已推送 `origin/optimization`。
  - 每轮实验从 `optimization` 切短期分支（如 `feat/rx-adaptive-pacing-9020`），按 GitHub Flow 提 PR。按用户当次明确指示，这类实验 PR 的目标分支是 `optimization`（而不是全局默认的 `main`），squash 合并并删除短期分支。
  - 只有经过充分真机验证、确认有效且经用户确认后，才把有效优化从 `optimization` 合入 `main`，再按正式发版纪律发版。

## 2. 测试版本编号与 tag 纪律

- 后续测试版本从 **9020** 开始编号：`v0.4.9020`、`v0.4.9021`……（9013–9019 已在旧重构线使用，不再复用）。
- 测试 tag 只打在**主 Switch 仓库**本地（例如 `Switch-optimization` 工作树），**绝不推远端 tag、不发 OTA、不动正式 GitHub Release**，也不要把 `CMakeLists.txt` 里的正式 `LEVELUP_VERSION`（当前 `0.4.23`）改成测试号。
  - `LEVELUP_RX_PROFILE=ON` 构建时，CMake 用 `git describe --tags --exact-match` 读取 HEAD 上的本地 tag，因此构建前必须先提交代码并在该提交上打本地 `v0.4.90XX` tag。
  - 离线核验要确认 OFF 构建 NACP 保持正式版本（如 `0.4.23`）、ON 构建 NACP 为对应测试版本（如 `0.4.9020`）。OFF 显示正式版本号是既有逻辑，不是错误。
  - 注意历史仓库差异：9013–9019 的本地 tag 与提交在独立 gitdir 仓库 `Switch/dist/rx-test/audit-git`（worktree `Switch/dist/rx-test/refactor`）里；`optimization` 属于主 Switch 仓库。不要把 `dist/rx-test/refactor` 当作 `optimization` 的开发目录。
- PR squash 合并后，`optimization` 上的 squash 提交哈希会与本地测试 tag 指向的功能分支提交不同；只要最终合入 `optimization` 的 `app/`、`tests/`、`CMakeLists.txt` 树与测试构建提交一致，就记录两者哈希并用 `git diff` 证明二进制源码未变。

## 3. 单变量与长期目标

- 长期目标不变：默认 CPU **1020 MHz**（1020/307/1331），**1080P**（profile=3 准原生）、**60 FPS**、约 **30 Mbps** 流畅串流；不降低画质/码率、不自动超频，并在此基础上逐步降低端到端与队列延迟。
- 每轮尽量只修改一个核心机制，优先提供同一二进制内的 SD 标志 A/B（例如 `sdmc:/switch/levelup-nx/rx-pace-eager.flag` 回到 9017 Eager），保证真机对照只变一个变量。不得改未验证功能的正式 OFF 默认行为。
- 已证伪红线继续有效（详见 `AGENTS.md` 与两份交接文档）：不用 libnx POSIX `recvmmsg` 做热路径批收；不靠单纯 RR/REMB 限频或只看 `decode`/`Perf fps` 判流畅；不盲提 poll 优先级或放大 1000 包公平上限；探针禁用原生 C++ `thread_local` / 未验证 `TPIDR_EL0`，热路径不逐包日志、不分配、不写 SD。
- 验收门槛（未全部达成前只能写「已编译，待真机验证」或未达标）：
  - 1020/307/1331、1080P profile=3、高动态约 30 Mbps 连续 **5 分钟**平均实际呈现 **≥58 FPS**（目标向 60 FPS 收敛），无连续 1 s 冻结、无持续队列饱和或反复等 IDR；
  - 同时看 `[Draw]` fresh/maxGap/gaps100ms、`[Perf]` `avq`（`qwaitUs/drop/empty/pskip/ovf/hold`）与 `reference broken` 次数；
  - 音频（`drop/plc/trim`）与手柄输入无回退；
  - 通过 **15 分钟**热稳定后才具备进入 `main` 的候选资格。

## 4. 每轮文档与证据落盘（缺一不可）

1. `docs/rx-round-handoff.md`：更新顶部「0. 当前状态速览」（首选包、tag/commit、Build ID、真机状态、A/B flag、回退包、分支/worktree），并在「逐轮历史与追加记录」末尾追加新轮次条目（日期、基线/分支/PR、唯一主改动、主机测试原文、ON/OFF 构建核验、NRO/ELF SHA-256 与 Build ID、匹配 ELF 路径、真机实测或「待真机验证」、已证实/已证伪/未证实假设、下一轮判读条件、产物绝对路径）。
2. `docs/rx-stutter-complete-solution.md`：同步「假设状态表」「各轮实验与证据总表」和根因/机制章节；状态明确标「已证实 / 已证伪 / 未证实」，未上机推断不得写成已修复。
3. 本地交接链（不入 Git）：
   - `Switch/dist/rx-test/RX-ROUNDS.md` 追加本地轮次记录（本地绝对路径、Build ID/SHA、原始日志与 CSV 持久副本路径、一步拷包与 flag 步骤）；**只追加不删改**，更正历史结论用新「更正」条目。
   - 在上一轮目录的 README 末尾追加一条结果/后继包跳转索引（同样只追加）。
   - 交付包放 `Switch/dist/rx-test/<编号>-<主题>/LevelUp-NX-v0.4.90XX.nro` 与 `symbols-v0.4.90XX/`（含匹配 ELF 与 `verification.json`），附本包 README（测试步骤、flag 表、期望指标、回退包）。绝不覆盖旧包，ELF 不拷 SD。
4. 用户给新 `levelup.log` 时先复制到 `E:\AICode\lianzidashi\levelup\handoff-9003\` 再分析，用当前分支的 `python tools/rx_field_report.py LOG --csv OUT.csv` 出 CSV。原始日志含 UID/IP，**严禁提交 Git/PR/Release**。
5. 当前 slim `main` 树已移除旧版 `docs/rx-diagnostics-9003-9005.md`、`tools/rx_report.py` 与 `tools/rx_mmsg_report.py`（历史版本可从旧提交或 9005 工作区读取），本分支统一使用 `tools/rx_field_report.py` 并在文档写明缺列不代表旧探针为 0。

## 5. 构建与开发目录约定

- 推荐独立 worktree：`E:\AICode\lianzidashi\levelup\Switch-optimization`（分支 `optimization` 或当轮短期分支）。主目录 `E:\AICode\lianzidashi\levelup\Switch` 处于 detached `2623505` 且有用户未提交改动，**不 reset、不覆盖、不清理、不在其中切换分支或编译提交**。
- 子模块必须 `git submodule update --init --recursive`（含 borealis 嵌套 SDL3/glfw 与 moonlight-common-c 的 enet/nanors）。borealis 补丁由 `extern/CMakeLists.txt` 配置期自动幂等打入，工作树子模块出现对应 5 个本地改动文件属正常，不提交子模块指针变化。
- 交叉编译使用本机 `C:\devkitPro\msys2\usr\bin\bash.exe`，依赖前缀沿用精简线已核验的 `Switch/dist/rx-test/d15/switch` 与 `switch-ffmpeg-min`（非 `libjuice.a` 静态库与 `Switch-9005-deps` 哈希一致，`libjuice` 基点 `b89c792`、MPL-2.0，沿用精简线 Switch 适配重编版）；包收集用 `python scripts/ci/collect_release.py v0.4.90XX build/ON <输出目录>`（位置参数）。
- 每次构建核对 NRO 头 Build ID 与 `readelf -n` 一致、NACP 版本、`__wrap_*` 反汇编无 `tpidr_el0` / `recvmmsg`，并保留每包匹配 ELF 与 `verification.json`。
