# Agent 矩阵系统 (Agent Matrix System)

> 一个人 + 一群 AI Agent 的协作总系统：一个 **总管** 负责拆解、派活、跟踪、验收；一群专职 Agent 负责执行；底下用消息通道、任务台账、记忆库、进化巡检把它们串成一套自运行的体系。

> **状态：v0.2（持续建设中）**。v0.2 新增「多节点对比·分歧雷达」（`zg-divergence-radar.py`）与调度者心跳（`zg-heartbeat.py`）；通信矩阵、记忆融合、进化巡检、工作台/大屏持续完善中。
> **边界声明**：本仓库**只包含 Agent 矩阵系统本身的通用设计、制度模板与原创脚本**；不包含任何私人配置、密钥、账号、内网地址、真实台账，也不包含任何第三方私有/产品代码（含 PE 产品等）。

> **v0.2 亮点 · 多节点对比·分歧雷达**：同一问题让 2–3 个 Agent/模型各自作答 → 自动切出「**共识 / 分歧 / 单节点独有**」并算一致度，用来给复核闸门报警。**只报一致/不一致，不判断谁对**；纯 Python 标准库、可离线运行（`python3 scripts/zgsys/zg-divergence-radar.py --selftest`；详见 `docs/divergence-radar.md`）。

## 这是什么

把自己每天用的「AI 搭子们」从散装脚本升级成一套**有组织、有记忆、会进化**的本地系统：

| 层 | 做什么 | 对应组件 |
|---|---|---|
| 总管 | 唯一调度中心：读看板 → 拆任务 → 派活 → 跟踪 → 复核验收 → 落账 | 总管会话（Claude Code 等）+ 制度 |
| 专职 Agent | 各干各的专长：研发/运维/资料/代码/对话… | 小灵、财神、老马、豆包…（名字可自定义） |
| 通信矩阵 | 用户↔Agent、总管↔Agent 的对话与派活/回报统一落盘 | `zg-chan.py`、`channels/`、`mirror/`、`zg-watch-channels.py` |
| 任务台账 | 一项目一台账 + 全局看板；状态公开可见 | `docs/` 模板（ledger + 看板） |
| 记忆融合 | 各 Agent 独立记忆 → 公共「总记忆」去重、留痕、快照 | `zg-memory-fuse.py`、`brain/` |
| 多节点对比 | 同一问题多 Agent 作答 → 分歧雷达（共识/分歧/独有/一致度）→ 复核闸门 | `zg-divergence-radar.py`、`docs/divergence-radar.md` |
| 进化巡检 | 每天抓 AI/Agent 新动态 → 分类打分 → 候选 → 采纳/放弃 | `zg-evo-crawl.py`、`EVO` 台账 |
| 工作台/大屏 | 只读大屏 + 可操作工作台（Agent 状态、任务、成本、事件流） | `zg-screen-collect.py`、`screen.html`、`zg-gh-issues.py`、`zg-gh-sync.py` |
| 成本护栏 | 上下文缓存命中意识、错峰用算力、预算分级 | `docs/PRINCIPLES.md` |

## 仓库内容

```
scripts/zgsys/
  zg-chan.py              # 通信矩阵：往 channel 追加一条消息（append-only jsonl）
  zg-watch-channels.py    # 盯 channels/ mirror/，有新行就打印退出（事件驱动 watcher）
  zg-mirror-xiaoling.py   # 把 DSH 类 Agent 的会话 transcript 镜像进 channels/mirror
  zg-evo-crawl.py         # 进化巡检抓取：8 个公开源，去重存 items-<date>.json
  zg-memory-fuse.py       # 记忆融合初版：收集候选 → brain/_staging + CHANGELOG + 快照
  zg-screen-collect.py    # AI 大屏 collector：bus.db + 成本台账 + EVO → dashboard/screen.json
  zg-divergence-radar.py  # 多节点对比·分歧雷达：共识/分歧/独有/一致度（纯标准库，可离线）
  zg-heartbeat.py         # 调度者(总管)心跳：定期 POST /v1/agents/heartbeat，保持 bus last_seen 新鲜
  zg-bus.py               # Agent Bus 客户端：派活 / 查任务 / 看 agent 状态（HTTP + token）
  zg-bus-hawkes.py        # 调度 Hawkes 自激分析：events → CV / 分支比 n / 特征时间 / 回测（纯标准库）
  screen.html             # AI 大屏总览页 v1（粒子网络背景 + KPI + 30 天曲线 + 事件流，自适应分辨率）
  zg-gh-issues.py         # 每日巡检：读 GitHub issues/评论 → gh-feedback.json（供 EVO）
  zg-gh-sync.py           # 每日巡检：本地脱敏副本 ↔ GitHub 仓库 diff，有变化自动 commit/push
docs/
  architecture.md         # 总系统分层架构与数据流
  PRINCIPLES.md           # 运作原则：台账、收工检查、错峰用算力、上下文/缓存策略、催促机制
  divergence-radar.md     # 多节点对比·分歧雷达（共识/分歧/独有/一致度/复核闸门）
  THIRD_PARTY_NOTICES.md  # 第三方依赖/参考说明
LICENSE                   # Apache-2.0
```

## 快速开始（脚本都是 Python 3.8+ 标准库，零三方依赖）

```bash
# 1) 通信矩阵 channel
python3 scripts/zgsys/zg-chan.py --bus-dir ./agent-bus \
  --channel user-xiaoling --from user --to xiaoling --kind chat --text "你好"

# 2) 抓今天的 AI 动态（只抓取，不用模型）
python3 scripts/zgsys/zg-evo-crawl.py --out-dir ./docs/data/evo

# 3) 记忆融合（把 docs 里的公共候选收进 brain/_staging）
python3 scripts/zgsys/zg-memory-fuse.py --brain-dir ./brain --src ./docs

# 4) 多节点对比·分歧雷达（纯标准库，可离线）
python3 scripts/zgsys/zg-divergence-radar.py --selftest
```

> 所有路径都可参数化；请勿把真实账号、密钥、个人路径写进仓库。

## 设计原则（摘要）

1. **文件为真相，append-only**：消息/事件落 jsonl，去重按 hash；任何展示层可换，底层不动。
2. **总管唯一调度**：一个中心读台账、派活、复核；子 Agent 报告「完成」必须独立验收才落账。
3. **凡事有结果**：每个任务有终态（✅完成 / ❌不做 / 🟡待拍板 / ⏸暂缓），禁止无声消失。
4. **人只在该出现时出现**：能自动化的自动化；只把「要拍板/外部动作/主观验收」留给用户，并低门槛催促。
5. **有记忆才会进化**：子记忆 → 总记忆融合 + 每日资讯巡检（EVO）→ 采纳/放弃，留 CHANGELOG。
6. **成本意识**：理解上下文缓存命中价差（命中远便宜于未命中）、保持前缀稳定、错峰用算力、用完关机器。
7. **安全边界**：密钥/凭据/真实台账/内网信息永远不进仓库；开源内容全部脱敏。

## 版权与来源

- 本仓库原创代码与文档采用 **Apache License 2.0**（见 `LICENSE`）。
- 我们使用/参考的第三方项目均在 `docs/THIRD_PARTY_NOTICES.md` 中注明；仓库**不包含**其源码或二进制。
- 如某段代码「基于某开源项目重构」，会保留其原始 LICENSE/版权声明并注明来源与改动。

## Roadmap

- [x] 通信矩阵脚本（channel / watcher / mirror）
- [x] EVO 资讯抓取脚本（8 源）
- [x] 记忆融合初版（staging + CHANGELOG + snapshot）
- [ ] 任务看板结构化（JSON 侧车）
- [x] 大屏 v1（collector + 总览页：粒子网络/KPI/30 天成本曲线/事件流）
- [x] 多节点对比·分歧雷达（`zg-divergence-radar.py`：共识/分歧/独有/一致度）
- [x] 调度 Hawkes 自激分析（`zg-bus-hawkes.py`：CV / 分支比 / 特征时间 / 回测）
- [ ] 工作台（可操作）+ 大屏模块页 v2
- [ ] 「等你做」清单 + 每日计划 + 提醒
- [ ] 更多 Agent 适配与插件示例

