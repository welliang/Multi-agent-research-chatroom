# MAS 上下文记忆设计

## 目标

本系统不是直接开发厂商侧 Agent，也不能写入厂商自己的长期记忆。我们唯一能控制的是每次发给模型的输入。因此记忆系统必须在本地维护协作状态，并在每次模型调用前，把必要上下文注入为系统消息。

## 方案迭代

### 方案 A：完整共同记忆

把所有用户消息、所有 Agent 回复和文件上下文都拼进后续 Agent 输入。

评价：信息保真度最高，但上下文线性膨胀，成本、延迟和截断风险都会很快失控。多模型并行时还会重复消耗同一段历史。

结论：不采用，只保留“最近原文片段”作为短期层。

### 方案 B：单一滚动摘要

每轮对话只维护一段摘要，后续 Agent 只读摘要。

评价：成本低，但摘要会丢失证据、误删反例，也无法回溯“谁说过什么”。科研场景里这会让结论不可审计。

结论：不单独采用，摘要只能作为工作记忆的一层。

### 方案 C：分层混合记忆

使用三层记忆：

1. 短期原文层：保留最近若干条消息片段，给后续 Agent 直接看到最新发言。
2. 工作摘要层：维护滚动阶段摘要，压缩跨轮进展。
3. 证据卡片层：维护关键事实、已形成决策、待解决问题，并保留消息编号。

评价：成本可控，后续 Agent 能知道“前面做过什么”，还能用消息编号回溯证据。缺点是摘要仍有损失，因此系统提示明确说明：摘要不是用户原文，若与最新输入冲突，以最新输入为准。

最终采用方案 C。

## 当前实现（2026-06-28 重建：summary-buffer + 按窗口预算 + 检索）

对齐主流厂商/框架（LangChain SummaryBufferMemory、RAG 长期记忆、按模型窗口装配）的做法，
记忆分三层，装配时按**每个模型的 `max_context`** 自适应填充，杜绝按字节硬截断中段：

1. **工作记忆（短期，逐字）**：最近若干轮以**原生 user/assistant 消息**注入（`_recent_real_turns`），
   token 受该模型预算约束。direct 模式使用；open/judge 由讨论黑板承载近期轮次。
2. **摘要记忆（中期，压缩）**：`ConversationMemory.rolling_summary` 由 **summary-buffer 压缩器**维护
   （`ConversationMemoryService.maybe_compress`）——超出 `MEMORY_BUFFER_TOKENS` 的较早轮次，用一个
   **LLM（会话默认模型）**滚动压缩成结构化摘要；`summarized_through_message_id` 记录已折叠位置；
   LLM 不可用/失败时回退到有界拼接。事实/决策/待解决卡片仍由 `memory_compactor` 启发式维护。
3. **长期检索（按需召回）**：`RetrievalService` 按当前问题召回最相关的较早轮次与文件分块。
   默认词法检索（拉丁词 + 中文字符二元组，免分词依赖）；当配置 `EMBEDDING_*` 时升级为
   embedding 向量余弦重排（`EmbeddingService`，进程内向量缓存）。

装配（`ChatOrchestrator._compose_messages` + `context_budget.pack_sections`）：
`input_budget = max_context − max_output − 余量`；系统区按优先级打包（个性化 → 摘要+卡片 → 检索片段，
≤~55% 预算），其后是工作记忆原生轮次，最后是当前 prompt；文件/联网证据另走预算裁剪。
关键：任何一段都按 token 预算裁剪，绝不让单段把问题挤出窗口。

相关配置：`MEMORY_BUFFER_TOKENS`、`MEMORY_MIN_SUMMARIZE_TOKENS`、`MEMORY_SUMMARY_MAX_TOKENS`、
`ENABLE_LLM_MEMORY_SUMMARY`、`ENABLE_RETRIEVAL_MEMORY`、`RETRIEVAL_TOP_K`、`EMBEDDING_BASE_URL/API_KEY/MODEL`。

## 后续可增强

- 人工 pin 机制：让用户把关键结论固定进长期记忆，检索时优先。
- 持久化 message embedding（独立表），避免大会话每次重嵌；当前用进程内缓存 + 候选上限。
- 真正的分词器/计费 token 计数（如 tiktoken）替换启发式估算，进一步贴合各厂商窗口。
- 长讨论中途增量压缩（目前每次 send 触发一次）。
