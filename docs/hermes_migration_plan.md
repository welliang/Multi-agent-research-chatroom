# Hermes 架构迁移计划

## 源码与许可

- 官方仓库：[NousResearch/hermes-agent](https://github.com/NousResearch/hermes-agent)
- 本机源码：`F:\codexpro\_external\hermes-agent`
- 许可证：MIT
- 参考文档：
  - Architecture: https://hermes-agent.nousresearch.com/docs/developer-guide/architecture
  - Agent loop: https://hermes-agent.nousresearch.com/docs/developer-guide/agent-loop
  - Context compression and caching: https://hermes-agent.nousresearch.com/docs/developer-guide/context-compression-and-caching
  - Delegation: https://hermes-agent.nousresearch.com/docs/user-guide/features/delegation
  - Memory: https://hermes-agent.nousresearch.com/docs/user-guide/features/memory

## 目标架构

现有项目不再继续扩写简化版 agent 后端，而是逐步变成 Hermes 之上的科研聊天室产品层：

1. 我们的 React 前端继续负责科研聊天室 UI、模型选择、模板、文件入口、会话展示。
2. 我们的 Flask 后端暂时作为 BFF 兼容层，保留现有 `/api/chat/send`、模型配置、文件上传等接口。
3. Hermes 负责 agent runtime：模型 provider 路由、tool loop、memory manager、delegation、context compression、session persistence。
4. 后续把旧的 `ModelScheduler`、`BaseModelAdapter`、`ConversationMemoryService` 逐步替换为 Hermes 原生能力。

## 第 1 轮已落地

- 安装 Hermes 独立运行环境：
  - Python 3.13.5
  - `uv`
  - Hermes editable install + `aiohttp`
- 新增脚本：
  - `scripts/setup_hermes_runtime.ps1`
  - `scripts/start_hermes_api.ps1`
  - `scripts/start_backend_with_hermes.ps1`
  - `scripts/sync_hermes_config_from_models.ps1`
- 新增 Flask 适配层：
  - `backend/app/adapters/hermes_adapter.py`
  - 优先调用远端 Hermes API server。
  - 没有远端 server 时尝试源码内嵌 `AIAgent`。
  - 内嵌失败时可回退旧适配器，避免现有功能直接中断。
- `ModelScheduler` 已改为优先走 Hermes runtime。
- 新增状态接口：
  - `GET /api/models/hermes_status`

## 第 1.1 轮补强

- `start_hermes_api.ps1` 默认启动前执行模型同步。
- `sync_hermes_config_from_models.ps1` 从 `backend/config/model_configs.json` 选择第一个启用且有真实 key 的正式模型，生成：
  - `backend/data/hermes_home/config.yaml`
  - `backend/data/hermes_home/.env`
  - `backend/data/hermes_home/SOUL.md`
- 主流 provider 的密钥写入 Hermes `.env` 标准变量：
  - DeepSeek: `DEEPSEEK_API_KEY`
  - GLM/Z.AI: `GLM_API_KEY`
  - Qwen/DashScope: `DASHSCOPE_API_KEY`
  - OpenAI: `OPENAI_API_KEY`
  - Anthropic: `ANTHROPIC_API_KEY`
- 未识别的 OpenAI-compatible 自定义端点暂时写入 `config.yaml` 的 `model.api_key`，这是 Hermes 现有自定义 provider 的兼容路径。
- Hermes 默认 `SOUL.md` 会注入 “Hermes Agent / Nous Research” 身份。为避免 MAS 场景的人设污染，同步脚本会写入中性的科研 MAS runtime `SOUL.md`。
- `backend/data/hermes_home/` 已加入 `.gitignore`，因为里面包含密钥、状态库、日志和 Hermes 缓存。

## 第 2 轮：MAS Sidecar

官方 Hermes API server 是单实例配置模型，适合“一个 Hermes agent 对外服务”，但不适合我们的科研 MAS：我们需要每次调用都按前端选择的 `model_config` 创建对应 agent。

因此新增轻量 sidecar：

- 文件：`backend/hermes_sidecar/server.py`
- 启动脚本：`scripts/start_hermes_sidecar.ps1`
- 默认地址：`http://127.0.0.1:8643`
- 接口：
  - `GET /health`
  - `POST /v1/mas/chat`
- 运行环境：Hermes `.venv` 的 Python 3.13，不占用 Flask 当前 Python。
- Flask 通过 `HERMES_SIDECAR_URL` 和 `HERMES_SIDECAR_API_KEY` 调用 sidecar。
- sidecar 每次请求接收 Flask 传来的单次模型配置：
  - `model_name`
  - `provider`
  - `version_label`
  - `base_url`
  - 已解密的 `api_key`
  - thinking / max tokens / toolsets / session 信息
- sidecar 在 Hermes venv 内创建 Hermes `AIAgent`，直接复用 Hermes 的 agent loop、session、context compression、toolset 和 provider runtime。
- Flask 适配优先级已改为：
  1. `hermes_mas_sidecar`
  2. 官方 `hermes_remote_api`
  3. 源码内嵌 `hermes_in_process`
  4. 旧 `BaseModelAdapter` fallback

## 本地验证

- Hermes API server: `GET http://127.0.0.1:8642/health` 返回 `ok`。
- Hermes MAS sidecar: `GET http://127.0.0.1:8643/health` 返回 `ok`。
- Flask BFF: `GET http://127.0.0.1:5000/api/v1/health` 返回 `ok`。
- Flask Hermes 状态：`GET http://127.0.0.1:5000/api/v1/models/hermes_status` 显示 `mode=mas_sidecar`。
- Hermes 直连极短聊天测试返回 `OK`。
- Flask `/api/v1/chat/send` 经 DeepSeek V4 Flash 返回，消息 metadata 显示 `adapter=hermes_mas_sidecar`。
- Flask `/api/v1/chat/send` 经 GLM-5.1 返回，metadata 显示 `provider=zai`、`api_mode=chat_completions`。
- 回归：
  - `python -m compileall app hermes_sidecar`
  - `python -m pytest app\tests -q`
  - `npm.cmd run build`

## 当前边界

Hermes 官方 API server 是一个“server-side Hermes agent”，主要通过 Hermes 自己的 config/env 决定 provider 和模型；它并不是天然的“每次请求根据我们的数据库 model_config 创建不同 agent”。

sidecar 已经解决“按请求模型配置创建 Hermes agent”的问题，但还没有完整暴露 Hermes 的 streaming/tool progress/delegation tree。当前 Flask 仍使用非流式响应。

## 下一轮清单

1. 把 sidecar 改成 SSE/流式响应，透出 Hermes 的 delta、tool started/completed、thinking/progress。
2. 把当前多模型 fan-out 改为 Hermes child agent/subagent 结构，复用 `delegate_task`。
3. 用 Hermes session DB 和压缩摘要替换当前简化 `ConversationMemory`。
4. 前端显示真实 agent lifecycle：thinking、tool started/completed、delegation tree、context compression。
5. 移除旧 `BaseModelAdapter` 作为主路径，只保留为紧急 fallback。
