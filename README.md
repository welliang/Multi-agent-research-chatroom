# 多模型 AI 科研聊天室 (Multi-agent Research Chatroom)

一个**本地运行**的多模型科研协作工作台：把多个大模型 Agent 组织在同一个研究会话里，支持普通聊天、开放讨论、收敛迭代、报告生成、材料上传、图片理解、图像生成、联网搜索、长期记忆检索、会话管理、工作区绑定和本地输出文件下载。

- **前端**：React 19 + Vite 7 + TypeScript（GSAP 动效层）
- **后端**：Flask + SQLite + SQLAlchemy
- **多 Agent 运行时**：Hermes Agent + 本项目的 MAS sidecar
- **模型/密钥配置**：`backend/config/`（本地明文，已 gitignore）
- **本地数据**：`backend/data/`

> 所有命令默认在 **Windows + PowerShell** 下执行（Hermes 辅助脚本是 `.ps1`）。前端与 Flask 后端本身跨平台；本文路径均使用**相对路径**，请先 `cd` 到项目根目录再执行。

---

## 目录

1. [功能一览](#1-功能一览)
2. [快速部署（让它跑起来）](#2-快速部署让它跑起来)
3. [首次使用检查清单](#3-首次使用检查清单)
4. [默认端口](#4-默认端口)
5. [架构与实现细节](#5-架构与实现细节)
6. [目录结构](#6-目录结构)
7. [配置详解](#7-配置详解)
8. [常见问题](#8-常见问题)
9. [测试](#9-测试)
10. [数据与清理 / 安全边界](#10-数据与清理--安全边界)

---

## 1. 功能一览

| 能力 | 说明 |
| --- | --- |
| 普通聊天 | 单模型问答，可选回答风格（速答/标准/详解） |
| 开放讨论 | 多个 Agent 轮流发言，适合选题、方法、观点碰撞 |
| 收敛迭代 | 把多个观点整合成更稳定的方案，可调迭代力度 |
| 研究报告 | 生成结构化报告文本 |
| 图像生成 | 接入豆包 Seedream：文生图 / 图生图 / 多参考图 / 组图 |
| 材料上传 | PDF/Word/PPT/Excel/Markdown/代码/图片等，本地解析后投喂模型 |
| 长期记忆 | 三层记忆：摘要压缩 + 按模型上下文窗口预算 + 向量/词法检索 |
| 多厂商接入 | OpenAI / Anthropic / DeepSeek / Qwen / GLM / Kimi / 豆包 / Gemini / MiniMax / 小米 MiMo / OpenRouter |
| 一键导览模板 | 科研模板弹出导览，填空式脚手架，自动切换任务模式 |
| 工作区 / 输出 | 绑定本地工作区（默认只读）、生成文件落地 `backend/data/outputs/` 并提供下载 |

> 前端暂时隐藏了 `PPT` 和 `表格` 两个任务入口；后端保留兼容链路，接入真正能产出 PPTX/XLSX 的 Agent 后可恢复。

---

## 2. 快速部署（让它跑起来）

### 2.0 前置环境

| 工具 | 版本建议 | 检查命令 |
| --- | --- | --- |
| Windows | 10 / 11 | — |
| Python | 3.11 / 3.12 / 3.13 | `python --version` |
| Node.js | 20 LTS 或更高 | `node --version` |
| Git | 任意较新版本 | `git --version` |
| Tesseract OCR（可选） | 含中文语言包 | 仅在需要解析扫描版 PDF/图片文字时安装 |

下载地址：[Python](https://www.python.org/downloads/)（安装勾选 *Add python.exe to PATH*）、[Node.js](https://nodejs.org/)、[Git](https://git-scm.com/download/win)。

### 2.1 获取源码

```powershell
# 任选一个工作目录，例如 D:\code，然后克隆本项目
git clone <本仓库地址> ai_research_chat
cd ai_research_chat
```

本项目复用了 [Hermes Agent](https://github.com/NousResearch/hermes-agent)。启动脚本默认在**项目同级目录**的 `..\_external\hermes-agent` 寻找它：

```powershell
# 在项目根目录执行：把 Hermes 克隆到 ../_external/hermes-agent
New-Item -ItemType Directory -Force ..\_external | Out-Null
git clone https://github.com/NousResearch/hermes-agent.git ..\_external\hermes-agent
Test-Path ..\_external\hermes-agent    # 返回 True 即可
```

> 如果把 Hermes 放在别处，后续所有 `scripts\*.ps1` 都可加 `-HermesRoot "你的路径"`。

### 2.2 安装后端依赖

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1          # 若提示脚本被禁止，先运行下一行再重试
# Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
python -m pip install --upgrade pip
pip install -r requirements.txt
cd ..
```

### 2.3 安装前端依赖

```powershell
cd frontend
npm.cmd install                        # Windows 用 npm.cmd 避免 npm.ps1 被禁
cd ..
```

### 2.4 安装 Hermes 运行环境

```powershell
# 在项目根目录执行
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup_hermes_runtime.ps1
```

脚本会检查/安装 `uv`，在 `..\_external\hermes-agent\.venv` 建专用虚拟环境并装好依赖。可选参数：`-Python "C:\path\python.exe"`、`-HermesRoot "你的路径"`。

### 2.5 配置 API Key（集中一个文件）

推荐把**所有厂商的 Key 集中**写在一个文件里，`model_configs.json` 里就不用逐条填：

```powershell
cd backend
Copy-Item .\config\api_keys.example.json .\config\api_keys.json
notepad .\config\api_keys.json
cd ..
```

`api_keys.json` 结构（已 gitignore，本地明文即可）：

```json
{
  "providers": {
    "openai": "", "anthropic": "", "deepseek": "sk-...", "qwen": "",
    "zai": "...", "doubao": "ark-...", "moonshot": "", "gemini": "",
    "minimax": "", "xiaomi": "", "openrouter": ""
  },
  "embedding": { "enabled": true, "base_url": "https://api.z.ai/api/paas/v4", "model": "embedding-3", "api_key": "..." },
  "api_auth_token": "",
  "hermes_sidecar_key": ""
}
```

- `providers` 的键按模型的 `version_label` 匹配（GLM=`zai`、豆包=`doubao`、Kimi=`moonshot`、MiMo=`xiaomi`…）。
- 再复制模型定义文件（只描述模型，`api_key` 留空即自动从 `api_keys.json` 取）：

```powershell
cd backend
Copy-Item .\config\model_configs.example.json .\config\model_configs.json
cd ..
```

> 只有 `enabled: true` 且填了真实（非占位）Key 的模型才会出现在前端。

### 2.6 启动（开 4 个 PowerShell 窗口，都在项目根目录）

```powershell
# 窗口 1 — Hermes API server (:8642)
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start_hermes_api.ps1

# 窗口 2 — Hermes MAS sidecar (:8643)
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start_hermes_sidecar.ps1

# 窗口 3 — Flask 后端 (:5000)
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start_backend_with_hermes.ps1

# 窗口 4 — 前端 (:5173)
cd frontend
npm.cmd run dev
```

健康检查：

```powershell
Invoke-RestMethod http://127.0.0.1:8642/health        # Hermes API
Invoke-RestMethod http://127.0.0.1:8643/health        # Hermes sidecar
Invoke-RestMethod http://127.0.0.1:5000/api/v1/health # Flask 后端
```

最后浏览器打开 **http://127.0.0.1:5173** 。

> 开发模式下 Vite 自动把 `/api` 代理到 `http://127.0.0.1:5000`，无需额外配置。

---

## 3. 首次使用检查清单

1. 左侧模型列表是否出现你配置的模型。
2. 选择一个模型，点击「测试」。
3. 右侧工作台查看「模型能力检测」。
4. 输入一句简单问题，例如：`你好，介绍一下你能做什么`。
5. 上传一个 PDF 或图片，确认聊天框出现附件。
6. 切到「图像生成」，确认 Seedream 选项与参数存在（若已配置豆包图像 Key）。

---

## 4. 默认端口

| 服务 | 端口 | 启动脚本 |
| --- | --- | --- |
| 前端 Vite | 5173 | `frontend` 下 `npm.cmd run dev` |
| Flask 后端 | 5000 | `scripts\start_backend_with_hermes.ps1 [-BackendPort N]` |
| Hermes API server | 8642 | `scripts\start_hermes_api.ps1` |
| Hermes MAS sidecar | 8643 | `scripts\start_hermes_sidecar.ps1` |

后端改端口后，前端开发代理需同步改 `frontend/vite.config.ts`。

---

## 5. 架构与实现细节

### 5.1 总体数据流

```text
浏览器 (React/Vite :5173)
   │  /api  →  Vite 代理
   ▼
Flask 后端 (:5000)
   ├─ app/api          REST 路由（聊天/文件/模型/会话/输出/诊断/计费…）
   ├─ app/core         编排：chat_orchestrator · open_discussion_controller · model_scheduler
   ├─ app/services     业务：model / conversation / file / embedding / retrieval / output …
   ├─ app/adapters     模型接入：base_adapter（OpenAI 兼容）· hermes_adapter
   ├─ app/models       SQLAlchemy 表（SQLite: backend/data/app.db）
   └─ app/utils        ApiKeyStore（集中密钥解析）
   │
   ├─ 多 Agent → Hermes MAS sidecar (:8643) → Hermes API server (:8642)
   └─ 单模型/兜底 → 各厂商 /chat/completions（OpenAI 兼容）
```

### 5.2 前端

- React 19 + Vite 7 + TypeScript；组件：`ChatPanel`、`MessageBubble`、`Sidebar`、`RightPanel`、`ChatInput`、`ModelAvatar`、`AgentLifecycleTimeline`、三个弹窗等。
- **GSAP 动效层**（`src/anim/gsap.ts`）：统一签名缓动（CustomEase）、`useGSAP` 自动清理、`gsap.matchMedia` 在「减少动效」时关闭重型动画；首屏编排、消息入场、弹窗 enter/exit、流式光标、空态 SplitText 揭示、背景 aurora、时间线生长等。
- 主题：`src/styles/theme.css` 设计令牌（字阶/间距/分层阴影/缓动）+ 10 套配色 × light/dark，全部用 CSS 变量 + `color-mix`。

### 5.3 后端分层

- **api**：薄路由层，校验入参后转交 service/core。
- **services**：`model_service`（模型注册/解析/能力）、`conversation_service`、`conversation_memory_service`（摘要压缩）、`file_service` + `file_quality_service`（上传/解析/质量）、`embedding_service` + `retrieval_service`（向量/词法检索）、`output_service`、`image_generation_service`、`web_search_service`、`pricing_service` + `billing_service`、`diagnostics_service`、`model_capability_service`、`workspace_service`、`data_management_service`、`log_service`。
- **core**：`chat_orchestrator`（主编排）、`open_discussion_controller`（多 Agent 轮次）、`model_scheduler`、`context_budget`（按模型上下文窗口分配预算）、`memory_compactor`、`mention_parser`、`thinking_policy`、`permission_guard`。
- **adapters**：`base_adapter`（OpenAI 兼容 `/chat/completions`，含 provider_family 分类）、`hermes_adapter`（接 sidecar）、`provider_asset_adapter`。

### 5.4 三层记忆（针对各模型上下文窗口设计）

1. **摘要-缓冲**：`conversation_memory_service` + `memory_compactor` 用 LLM 压缩历史，避免硬截断。
2. **按模型 token 预算**：`context_budget` 按目标模型的上下文窗口动态分配「系统提示 / 历史 / 检索 / 输入」额度。
3. **向量 + 词法检索**：`embedding_service`（持久化 `EmbeddingStore`）+ `retrieval_service` 召回长期相关片段。

### 5.5 多厂商接入

绝大多数厂商都暴露 OpenAI 兼容 `/chat/completions`，因此统一走 `base_adapter` + `provider_family`：`openai_responses` / `deepseek` / `qwen` / `anthropic` / `gemini` / `minimax` / `xiaomi` / 豆包(ark) / GLM(zai) / Kimi(moonshot) / `openrouter` / `openai_compatible`。

### 5.6 Hermes 多 Agent 运行时

- **Hermes API server (:8642)**：本地跑 Hermes Agent 推理网关。
- **MAS sidecar (:8643)**：本项目封装的多 Agent 编排进程，后端通过它调度多 Agent；当 Hermes 不可用时回退到后端内置编排（`HERMES_FALLBACK_TO_LEGACY=true`）。

### 5.7 集中式密钥

`backend/config/api_keys.json` 是单一密钥来源，按 `version_label → provider` 解析；`ApiKeyStore` 透明加密（Fernet+scrypt）。`model_configs.json` 只描述模型，`api_key` 留空即自动取。**测试环境不读取真实密钥文件**（隔离）。

---

## 6. 目录结构

```text
ai_research_chat/
├─ backend/
│  ├─ app/
│  │  ├─ api/            # REST 路由
│  │  ├─ core/           # 编排：chat_orchestrator / open_discussion_controller / context_budget …
│  │  ├─ services/       # 业务服务（模型/会话/记忆/文件/检索/输出/计费…）
│  │  ├─ adapters/       # base_adapter（OpenAI 兼容）/ hermes_adapter
│  │  ├─ models/         # SQLAlchemy 表
│  │  ├─ utils/          # ApiKeyStore 等
│  │  ├─ tests/          # pytest
│  │  └─ config.py
│  ├─ config/
│  │  ├─ api_keys.example.json       # 模板（已提交）
│  │  ├─ api_keys.json               # 你的密钥（gitignore，勿提交）
│  │  ├─ model_configs.example.json  # 模板（已提交）
│  │  └─ model_configs.json          # 你的模型定义（gitignore）
│  ├─ data/             # SQLite / 上传 / 输出 / 日志 / Hermes 状态（gitignore）
│  ├─ hermes_sidecar/   # MAS sidecar
│  ├─ requirements.txt
│  └─ run.py            # 后端入口
├─ frontend/            # React + Vite 前端
├─ scripts/             # Windows PowerShell 启动脚本
├─ docs/                # 设计/变更记录
└─ README.md

../_external/hermes-agent/   # Hermes Agent 官方源码（项目同级目录）
```

---

## 7. 配置详解

### 7.1 模型定义（`model_configs.json`）

```json
{
  "provider": "openai_responses",
  "display_name": "豆包-Seed-2.0-Pro",
  "model_name": "doubao-seed-2-0-pro-260215",
  "version_label": "doubao",
  "base_url": "https://ark.cn-beijing.volces.com/api/v3",
  "api_key": "",
  "enabled": true,
  "is_default": false,
  "support_vision": true,
  "thinking_mode": "none"
}
```

| 字段 | 含义 |
| --- | --- |
| `display_name` / `model_name` | 前端显示名 / 厂商官方模型 ID |
| `version_label` | 用于从 `api_keys.json` 匹配密钥 |
| `base_url` | API 地址 |
| `api_key` | 留空则从 `api_keys.json` 取；写了则内联优先 |
| `enabled` / `is_default` | 是否启用 / 是否默认 |
| `support_vision` / `thinking_mode` | 是否支持图片输入 / 默认思考模式 |

### 7.2 生产部署

```powershell
# 监听局域网/服务器地址（非本机地址必须设 API_AUTH_TOKEN，否则拒绝启动）
$env:BACKEND_HOST="0.0.0.0"; $env:BACKEND_PORT="5000"; $env:API_AUTH_TOKEN="<强随机串>"
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start_backend_with_hermes.ps1

# 前端构建（跨域时指定后端地址）
cd frontend
$env:VITE_API_BASE="http://你的服务器IP:5000"
npm.cmd run build      # 产物在 frontend/dist/，用 Nginx/IIS 托管并把 /api 反代到后端
```

---

## 8. 常见问题

| 现象 | 处理 |
| --- | --- |
| `npm.ps1 cannot be loaded` | 用 `npm.cmd install` / `npm.cmd run dev` |
| `Activate.ps1 cannot be loaded` | 当前窗口先 `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` |
| 模型列表为空 | 未复制配置 / `api_key` 仍是占位 / `enabled` 非 true / 后端没起 |
| 发消息无回复 | 依次检查 8642、8643、5000 健康接口；Hermes 没起就重开窗口 1、2 |
| PDF 解析很少 | 扫描版 PDF，需安装 Tesseract OCR + 中文语言包 |
| 端口被占用 | 关闭占用程序，或用 `-BackendPort` 改端口（前端代理同步改） |

---

## 9. 测试

```powershell
# 后端
cd backend
.\.venv\Scripts\Activate.ps1
pytest

# 前端构建校验
cd frontend
npm.cmd run build
```

---

## 10. 数据与清理 / 安全边界

本地数据默认在 `backend/data/`：`app.db`（SQLite）、`uploads/`（上传）、`outputs/`（生成文件）、`logs/`（日志）、`hermes_home/`（Hermes 状态/缓存/密钥）。清空前请关闭所有服务并备份 `uploads/`、`outputs/`。

- API Key 只保存在本地配置与数据库，不向前端显示完整明文。
- 工作区绑定默认只读；Shell 执行默认关闭；Python 执行接口默认禁用。
- 监听非本机地址时，未设 `API_AUTH_TOKEN` 会拒绝启动。
- `backend/config/api_keys.json`、`backend/config/model_configs.json`、`backend/data/` 等均已在 `.gitignore`，**切勿把真实 Key 提交到公开仓库**。
