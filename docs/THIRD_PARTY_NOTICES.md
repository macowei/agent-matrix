# 第三方依赖与来源说明（THIRD_PARTY_NOTICES）

本仓库**不包含任何第三方源代码或二进制文件**。以下仅列出我们在日常运行/设计中「调用、依赖或参考」的项目，按其各自许可证归属原作者：

## 运行时依赖（脚本本身只用 Python 标准库）
| 组件 | 用途 | 许可证 | 来源 |
|---|---|---|---|
| Python 3（stdlib） | 本仓库所有脚本的运行环境 | PSF License | https://www.python.org/ |
| Node.js | 部分本地工具/Agent 运行时（不在本仓库内） | MIT | https://nodejs.org/ |

## 外部服务 / 协议（非开源代码，仅调用 API）
| 组件 | 用途 | 说明 |
|---|---|---|
| DeepSeek API | LLM 调用（flash / pro） | 商业 API，受 DeepSeek 服务条款约束 |
| 智谱 GLM API（bigmodel） | 另一 Agent 使用的模型 | 商业 API |
| 微信 iLink Bot API | 消息通道 | 第三方私有协议，相关客户端脚本不入库 |
| 各公开资讯源（Hacker News RSS、OpenAI/Anthropic/DeepSeek 文档、GitHub、dev.to、arXiv、HF 镜像等） | EVO 抓取 | 仅按其公开 RSS/API 抓取标题与链接，遵守其使用条款 |

## 曾经参考/提过但**未包含**的项目（若未来引入代码，将保留原 LICENSE 并注明改动）
| 项目 | 许可证 | 说明 |
|---|---|---|
| LiteLLM | MIT | LLM 适配层（不在本仓库内） |
| Playwright | Apache-2.0 | 本地抓取/自动化工具（不在本仓库内） |
| FFmpeg | LGPL/GPL | 外部命令行工具（不在本仓库内） |
| Vue / ECharts | MIT / Apache-2.0 | 未来大屏前端可能使用 |

## 声明
- 本仓库原创代码与文档：Apache-2.0（见 `LICENSE`）。
- 如果你认为本仓库内容侵犯了你的版权，请提 issue，我们会移除/更正。
- 若贡献包含基于第三方开源项目的重构代码，请在 PR 中注明来源、原许可证，并在本文件登记。
