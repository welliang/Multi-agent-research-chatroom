import Activity from "lucide-react/dist/esm/icons/activity";
import Bot from "lucide-react/dist/esm/icons/bot";
import Brain from "lucide-react/dist/esm/icons/brain";
import Check from "lucide-react/dist/esm/icons/check";
import CirclePlus from "lucide-react/dist/esm/icons/circle-plus";
import Clock3 from "lucide-react/dist/esm/icons/clock-3";
import Image from "lucide-react/dist/esm/icons/image";
import MessageSquarePlus from "lucide-react/dist/esm/icons/message-square-plus";
import PanelLeftClose from "lucide-react/dist/esm/icons/panel-left-close";
import PanelLeftOpen from "lucide-react/dist/esm/icons/panel-left-open";
import PlugZap from "lucide-react/dist/esm/icons/plug-zap";
import RotateCw from "lucide-react/dist/esm/icons/rotate-cw";
import Trash2 from "lucide-react/dist/esm/icons/trash-2";
import X from "lucide-react/dist/esm/icons/x";
import { memo, useRef } from "react";
import { DUR, EASE_ENTRANCE, MOTION_OK, gsap, useGSAP } from "../anim/gsap";
import type { ConversationSummary, ImageModelOption, ModelConfig, TaskMode, Template, ThinkingMode } from "../types";
import { ModelAvatar } from "./ModelAvatar";

type Props = {
  isOpen: boolean;
  models: ModelConfig[];
  activeModel?: ModelConfig;
  taskMode: TaskMode;
  imageModel: string;
  imageModelOptions: ImageModelOption[];
  templates: Template[];
  conversations: ConversationSummary[];
  activeConversationId?: string;
  deleteConfirmConversationId?: string;
  deletingConversationId?: string;
  selectedTemplateId?: string;
  conversationsLoading: boolean;
  modelTestStatus: Record<string, string>;
  testingModelId?: string;
  onSelectModel: (model: ModelConfig) => void;
  onImageModelChange: (imageModel: string) => void;
  onThinkingChange: (model: ModelConfig, mode: ThinkingMode) => void;
  onTestModel: (model: ModelConfig) => void;
  onOpenAgentRegistration: () => void;
  onSelectTemplate: (templateId: string) => void;
  onSelectConversation: (conversationId: string) => void;
  onRefreshConversations: () => void;
  onRequestDeleteConversation: (conversationId: string) => void;
  onCancelDeleteConversation: () => void;
  onConfirmDeleteConversation: (conversationId: string) => void;
  onNewConversation: () => void;
  onToggleOpen: () => void;
};

const TEMPLATE_SHORTCUT_ORDER = [
  "代码解释",
  "图表设计",
  "实验结果分析",
  "审稿意见分析",
  "报错排查",
  "文献阅读",
  "汇报提纲",
  "论文润色"
] as const;

const TEMPLATE_SHORT_LABELS: Record<string, string> = {
  代码解释: "代码",
  图表设计: "图表",
  实验结果分析: "实验",
  审稿意见分析: "审稿",
  报错排查: "报错",
  文献阅读: "文献",
  汇报提纲: "汇报",
  论文润色: "润色"
};

export const Sidebar = memo(function Sidebar({
  isOpen,
  models = [],
  activeModel,
  taskMode,
  imageModel,
  imageModelOptions = [],
  templates = [],
  conversations = [],
  activeConversationId,
  deleteConfirmConversationId,
  deletingConversationId,
  selectedTemplateId,
  conversationsLoading,
  modelTestStatus = {},
  testingModelId,
  onSelectModel,
  onImageModelChange,
  onThinkingChange,
  onTestModel,
  onOpenAgentRegistration,
  onSelectTemplate,
  onSelectConversation,
  onRefreshConversations,
  onRequestDeleteConversation,
  onCancelDeleteConversation,
  onConfirmDeleteConversation,
  onNewConversation,
  onToggleOpen
}: Props) {
  const isImageTask = taskMode === "image";
  const activeImageModel = imageModelOptions.find((option) => option.image_model_id === imageModel) ?? imageModelOptions[0];
  const status = activeModel ? connectionState(activeModel, modelTestStatus[activeModel.model_id]) : "unknown";
  const configuredThinkingModes = Array.isArray(activeModel?.thinking_modes) ? activeModel.thinking_modes : [];
  const thinkingOptions = activeModel
    ? uniqueModes([activeModel.thinking_mode || "off", ...(configuredThinkingModes.length ? configuredThinkingModes : ["off"])])
    : ["off"];
  const capabilities = activeModel
    ? activeModel.capabilities?.badges?.length
      ? activeModel.capabilities.badges
      : [
          activeModel.support_streaming ? "流式" : "",
          activeModel.support_thinking ? "深度思考" : "",
          activeModel.support_tools ? "工具" : "",
          activeModel.support_files ? "文件" : "",
          activeModel.support_vision ? "视觉" : ""
        ].filter(Boolean)
    : [];
  const visibleCapabilities = isImageTask && activeImageModel
    ? ["文生图", "图生图", activeImageModel.supports_batch ? "组图" : "", activeImageModel.supports_web_search ? "联网取材" : ""].filter(Boolean)
    : withSearchBadge(capabilities, activeModel);

  const contentRef = useRef<HTMLDivElement | null>(null);
  // Stagger conversation / template cards into place when the sidebar expands or
  // the conversation list finishes loading. matchMedia → no-op under reduced
  // motion; scoped + memo means it never fights MessageBubble or fires on every render.
  useGSAP(
    () => {
      const root = contentRef.current;
      if (!root) {
        return;
      }
      const mm = gsap.matchMedia();
      mm.add(MOTION_OK, () => {
        const items = root.querySelectorAll(".conversation-item, .template-chip");
        if (!items.length) {
          return;
        }
        gsap.from(items, { y: 10, autoAlpha: 0, duration: DUR.slow, stagger: 0.04, ease: EASE_ENTRANCE });
      });
    },
    { dependencies: [isOpen, conversationsLoading], scope: contentRef }
  );

  return (
    <aside className={isOpen ? "sidebar left-sidebar is-open" : "sidebar left-sidebar is-collapsed"} aria-label="模型与任务区">
      <div className="left-sidebar-header">
        <button
          className="icon-button sidebar-toggle-button"
          type="button"
          title={isOpen ? "收起左侧栏" : "展开左侧栏"}
          aria-label={isOpen ? "收起左侧栏" : "展开左侧栏"}
          aria-expanded={isOpen}
          onClick={onToggleOpen}
        >
          {isOpen ? <PanelLeftClose size={17} aria-hidden="true" /> : <PanelLeftOpen size={17} aria-hidden="true" />}
        </button>
        {isOpen ? <span>模型与会话</span> : null}
      </div>
      {!isOpen ? (
      <CollapsedSidebarRail
          isImageTask={isImageTask}
          models={models}
          activeModel={activeModel}
          imageModelOptions={imageModelOptions}
          activeImageModel={activeImageModel}
          status={status}
          thinkingOptions={thinkingOptions}
          testingModelId={testingModelId}
          templates={templates}
          selectedTemplateId={selectedTemplateId}
          conversations={conversations}
          activeConversationId={activeConversationId}
          conversationsLoading={conversationsLoading}
          onSelectModel={onSelectModel}
          onImageModelChange={onImageModelChange}
          onThinkingChange={onThinkingChange}
          onNewConversation={onNewConversation}
          onOpenAgentRegistration={onOpenAgentRegistration}
          onTestModel={onTestModel}
          onRefreshConversations={onRefreshConversations}
          onSelectTemplate={onSelectTemplate}
          onSelectConversation={onSelectConversation}
        />
      ) : null}
      {isOpen ? (
      <div className="left-sidebar-content" ref={contentRef}>
      <button className="primary-action" type="button" onClick={onNewConversation}>
        <MessageSquarePlus size={17} aria-hidden="true" />
        新建会话
      </button>

      <section className="panel-section" aria-labelledby="models-title">
        <div className="section-heading">
          <h2 id="models-title">API 模型</h2>
          <span>{isImageTask ? imageModelOptions.length : models.length} 个</span>
        </div>
        <div className="model-picker">
          <div className="model-picker-top">
            <label className="field-label" htmlFor="model-select">
              {isImageTask ? "图像模型" : "当前调用"}
            </label>
            <button className="text-button compact register-agent-button" type="button" onClick={onOpenAgentRegistration}>
              <CirclePlus size={14} aria-hidden="true" />
              注册 Agent
            </button>
          </div>
          <div className="model-select-row">
            {isImageTask ? <Image size={17} aria-hidden="true" /> : <Bot size={17} aria-hidden="true" />}
            <select
              id="model-select"
              name="model-select"
              value={isImageTask ? activeImageModel?.image_model_id ?? "" : activeModel?.model_id ?? ""}
              disabled={isImageTask ? imageModelOptions.length === 0 : models.length === 0}
              onChange={(event) => {
                if (isImageTask) {
                  onImageModelChange(event.target.value);
                  return;
                }
                const model = models.find((item) => item.model_id === event.target.value);
                if (model) {
                  onSelectModel(model);
                }
              }}
            >
              {isImageTask && imageModelOptions.length === 0 ? <option value="">未配置可用图像模型</option> : null}
              {!isImageTask && models.length === 0 ? <option value="">未配置可用模型</option> : null}
              {isImageTask
                ? imageModelOptions.map((option) => (
                <option key={option.image_model_id} value={option.image_model_id}>
                  {option.display_name}
                </option>
                  ))
                : models.map((model) => (
                <option key={model.model_id} value={model.model_id}>
                  {model.display_name} · {model.provider}
                </option>
                  ))}
            </select>
          </div>
          {activeModel ? (
            <div className="model-summary">
              <div className="connection-row">
                <span className={`status-lamp is-${status}`} aria-label={`连接状态：${statusCopy(status)}`} />
                <strong>{statusCopy(status)}</strong>
                <button
                  className="text-button compact test-connection-button"
                  type="button"
                  onClick={() => onTestModel(activeModel)}
                  disabled={testingModelId === activeModel.model_id}
                >
                  {testingModelId === activeModel.model_id ? <Activity size={14} aria-hidden="true" /> : <PlugZap size={14} aria-hidden="true" />}
                  {testingModelId === activeModel.model_id ? "测试中" : "测试"}
                </button>
              </div>
              <div>
                <span className="summary-label">模型名称</span>
                <strong>{isImageTask ? activeImageModel?.image_model_id ?? "未选择图像模型" : activeModel.model_name}</strong>
              </div>
              <div>
                <span className="summary-label">{isImageTask ? "API Key 来源" : "上下文"}</span>
                <strong>{isImageTask ? activeModel.display_name : `${activeModel.max_context.toLocaleString()} tokens`}</strong>
              </div>
              {visibleCapabilities.length > 0 ? (
                <div className="capability-row" aria-label="模型能力">
                  {visibleCapabilities.map((capability) => (
                    <span className="capability-pill" key={capability}>
                      {capability}
                    </span>
                  ))}
                </div>
              ) : null}
              {isImageTask ? (
                <p className="image-routing-note">{activeImageModel?.description ?? "仅在文生图/图生图任务中调用，不参与普通对话。"}</p>
              ) : (
              <label className="thinking-control" htmlFor="thinking-mode">
                <span>
                  <Brain size={14} aria-hidden="true" />
                  思考模式
                </span>
                <select
                  id="thinking-mode"
                  name="thinking-mode"
                  value={activeModel.thinking_mode}
                  disabled={!activeModel.support_thinking}
                  onChange={(event) => onThinkingChange(activeModel, event.target.value as ThinkingMode)}
                >
                  {thinkingOptions.map((mode) => (
                    <option key={mode} value={mode}>
                      {mode}
                    </option>
                  ))}
                </select>
              </label>
              )}
            </div>
          ) : (
            <p className="empty-copy">后端配置文件中没有可用模型。</p>
          )}
        </div>
      </section>

      <section className="panel-section" aria-labelledby="conversations-title">
        <div className="section-heading">
          <h2 id="conversations-title">最近会话</h2>
          <button className="icon-button small" type="button" aria-label="刷新会话列表" onClick={onRefreshConversations} disabled={conversationsLoading}>
            <RotateCw size={14} aria-hidden="true" />
          </button>
        </div>
        {conversationsLoading ? (
          <div className="conversation-skeleton" aria-live="polite">
            <span />
            <span />
            <span />
          </div>
        ) : conversations.length > 0 ? (
          <div className="conversation-list" role="list">
            {conversations.map((conversation) => {
              const isActive = activeConversationId === conversation.conversation_id;
              const isConfirmingDelete = deleteConfirmConversationId === conversation.conversation_id;
              const isDeleting = deletingConversationId === conversation.conversation_id;
              const title = conversationTitle(conversation);
              const preview = conversationPreview(conversation);
              return (
                <div
                  key={conversation.conversation_id}
                  className={`${isActive ? "conversation-item is-active" : "conversation-item"}${isConfirmingDelete ? " is-confirming-delete" : ""}`}
                  role="listitem"
                >
                  <button className="conversation-main" type="button" onClick={() => onSelectConversation(conversation.conversation_id)} disabled={isDeleting}>
                    <span className="conversation-item-title">{title}</span>
                    <span className="conversation-item-meta">
                      <Clock3 size={12} aria-hidden="true" />
                      {formatConversationTime(conversation.updated_at)}
                      {conversation.default_model_name ? ` · ${conversation.default_model_name}` : ""}
                      {conversation.message_count ? ` · ${conversation.message_count} 条` : ""}
                    </span>
                    {preview ? <small>{preview}</small> : null}
                  </button>
                  <div className="conversation-actions" aria-label="会话操作">
                    {isConfirmingDelete ? (
                      <>
                        <button
                          className="icon-button small is-danger"
                          type="button"
                          aria-label={`确认删除 ${title}`}
                          onClick={() => onConfirmDeleteConversation(conversation.conversation_id)}
                          disabled={isDeleting}
                        >
                          <Check size={13} aria-hidden="true" />
                        </button>
                        <button
                          className="icon-button small"
                          type="button"
                          aria-label="取消删除"
                          onClick={onCancelDeleteConversation}
                          disabled={isDeleting}
                        >
                          <X size={13} aria-hidden="true" />
                        </button>
                      </>
                    ) : (
                      <button
                        className="icon-button small conversation-delete-button"
                        type="button"
                        aria-label={`删除 ${title}`}
                        onClick={() => onRequestDeleteConversation(conversation.conversation_id)}
                        disabled={isDeleting}
                      >
                        <Trash2 size={13} aria-hidden="true" />
                      </button>
                    )}
                  </div>
                  {isConfirmingDelete ? <span className="conversation-delete-copy">确认删除该会话？</span> : null}
                </div>
              );
            })}
          </div>
        ) : (
          <p className="empty-copy">暂无历史会话。</p>
        )}
      </section>

      <section className="panel-section" aria-labelledby="templates-title">
        <div className="section-heading">
          <h2 id="templates-title">科研模板</h2>
          <span>内置</span>
        </div>
        <div className="template-list">
          {orderedTemplates(templates).map((template) => (
            <button
              key={template.template_id}
              className={selectedTemplateId === template.template_id ? "template-chip is-active" : "template-chip"}
              type="button"
              title={`查看「${template.name}」导览`}
              onClick={() => onSelectTemplate(template.template_id)}
            >
              <span>{template.name}</span>
              <small>{template.guide?.summary || template.scenario || template.prompt}</small>
            </button>
          ))}
        </div>
      </section>
      </div>
      ) : null}
    </aside>
  );
});

function CollapsedSidebarRail({
  isImageTask,
  models,
  activeModel,
  imageModelOptions,
  activeImageModel,
  status,
  thinkingOptions,
  testingModelId,
  templates,
  selectedTemplateId,
  conversations,
  activeConversationId,
  conversationsLoading,
  onSelectModel,
  onImageModelChange,
  onThinkingChange,
  onNewConversation,
  onOpenAgentRegistration,
  onTestModel,
  onRefreshConversations,
  onSelectTemplate,
  onSelectConversation
}: {
  isImageTask: boolean;
  models: ModelConfig[];
  activeModel?: ModelConfig;
  imageModelOptions: ImageModelOption[];
  activeImageModel?: ImageModelOption;
  status: string;
  thinkingOptions: ThinkingMode[];
  testingModelId?: string;
  templates: Template[];
  selectedTemplateId?: string;
  conversations: ConversationSummary[];
  activeConversationId?: string;
  conversationsLoading: boolean;
  onSelectModel: (model: ModelConfig) => void;
  onImageModelChange: (imageModel: string) => void;
  onThinkingChange: (model: ModelConfig, mode: ThinkingMode) => void;
  onNewConversation: () => void;
  onOpenAgentRegistration: () => void;
  onTestModel: (model: ModelConfig) => void;
  onRefreshConversations: () => void;
  onSelectTemplate: (templateId: string) => void;
  onSelectConversation: (conversationId: string) => void;
}) {
  return (
    <div className="left-sidebar-rail" aria-label="左侧栏快捷操作">
      <button className="left-rail-button primary" type="button" title="新建会话" aria-label="新建会话" onClick={onNewConversation}>
        <span>新</span>
      </button>
      <label className="left-rail-select-control model-select-control" title={isImageTask ? "选择图像模型" : "选择模型"} aria-label={isImageTask ? "选择图像模型" : "选择模型"}>
        {isImageTask ? (
          <Image size={17} aria-hidden="true" />
        ) : activeModel ? (
          <ModelAvatar message={modelPreviewMessage(activeModel)} />
        ) : (
          <Bot size={17} aria-hidden="true" />
        )}
        <select
          value={isImageTask ? activeImageModel?.image_model_id ?? "" : activeModel?.model_id ?? ""}
          disabled={isImageTask ? imageModelOptions.length === 0 : models.length === 0}
          onChange={(event) => {
            if (isImageTask) {
              onImageModelChange(event.target.value);
              return;
            }
            const model = models.find((item) => item.model_id === event.target.value);
            if (model) {
              onSelectModel(model);
            }
          }}
        >
          {isImageTask && imageModelOptions.length === 0 ? <option value="">未配置图像模型</option> : null}
          {!isImageTask && models.length === 0 ? <option value="">未配置模型</option> : null}
          {isImageTask
            ? imageModelOptions.map((option) => (
                <option key={option.image_model_id} value={option.image_model_id}>
                  {option.display_name}
                </option>
              ))
            : models.map((model) => (
                <option key={model.model_id} value={model.model_id}>
                  {model.display_name} · {model.provider}
                </option>
              ))}
        </select>
      </label>
      <button className="left-rail-button" type="button" title="注册 Agent" aria-label="注册 Agent" onClick={onOpenAgentRegistration}>
        <CirclePlus size={17} aria-hidden="true" />
      </button>
      <button
        className={`left-rail-button status-${status}`}
        type="button"
        title={activeModel ? `测试 ${activeModel.display_name}` : "暂无模型"}
        aria-label={activeModel ? `测试 ${activeModel.display_name}` : "暂无模型"}
        onClick={() => activeModel && onTestModel(activeModel)}
        disabled={!activeModel || testingModelId === activeModel.model_id}
      >
        {testingModelId === activeModel?.model_id ? (
          <Activity className="spin-icon" size={17} aria-hidden="true" />
        ) : (
          <PlugZap size={17} aria-hidden="true" />
        )}
      </button>
      {!isImageTask && activeModel ? (
        <label className="left-rail-select-control" title="选择思考模式" aria-label="选择思考模式">
          <Brain size={17} aria-hidden="true" />
          <select
            value={activeModel.thinking_mode}
            disabled={!activeModel.support_thinking}
            onChange={(event) => onThinkingChange(activeModel, event.target.value as ThinkingMode)}
          >
            {thinkingOptions.map((mode) => (
              <option key={mode} value={mode}>
                {mode}
              </option>
            ))}
          </select>
        </label>
      ) : null}
      <button className="left-rail-button" type="button" title="刷新会话" aria-label="刷新会话" onClick={onRefreshConversations} disabled={conversationsLoading}>
        <RotateCw className={conversationsLoading ? "spin-icon" : undefined} size={17} aria-hidden="true" />
      </button>
      {templates.length ? (
        <div className="left-rail-group" aria-label="科研模板快捷入口">
          {orderedTemplates(templates).slice(0, TEMPLATE_SHORTCUT_ORDER.length).map((template) => (
            <button
              className={selectedTemplateId === template.template_id ? "left-rail-mini is-active" : "left-rail-mini"}
              type="button"
              title={template.name}
              aria-label={`选择模板 ${template.name}`}
              onClick={() => onSelectTemplate(template.template_id)}
              key={template.template_id}
            >
              {templateShortcutLabel(template)}
            </button>
          ))}
        </div>
      ) : null}

      {conversations.length ? (
        <div className="left-rail-group recent" aria-label="最近会话快捷入口">
          {conversations.slice(0, 5).map((conversation) => {
            const title = conversationTitle(conversation);
            return (
              <button
                className={activeConversationId === conversation.conversation_id ? "left-rail-mini conversation is-active" : "left-rail-mini conversation"}
                type="button"
                title={title}
                aria-label={`打开会话 ${title}`}
                onClick={() => onSelectConversation(conversation.conversation_id)}
                key={conversation.conversation_id}
              >
                {compactLabel(title)}
              </button>
            );
          })}
        </div>
      ) : null}
    </div>
  );
}

function modelPreviewMessage(model: ModelConfig) {
  return {
    message_id: `rail_${model.model_id}`,
    conversation_id: "rail",
    role: "assistant",
    model_id: model.model_id,
    model_name: model.display_name,
    content: "",
    message_type: "assistant" as const,
    status: "completed",
    created_at: ""
  };
}

function uniqueModes(modes: ThinkingMode[]) {
  return Array.from(new Set(modes.filter(Boolean)));
}

function withSearchBadge(capabilities: string[], model?: ModelConfig) {
  const badges = [...capabilities];
  if (model?.capabilities?.outputs?.web_search && !badges.some((badge) => badge.includes("联网"))) {
    badges.push("联网");
  }
  return badges;
}

function formatConversationTime(value: string) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return "刚刚";
  }
  const today = new Date();
  const sameDay = date.toDateString() === today.toDateString();
  return sameDay
    ? date.toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit" })
    : date.toLocaleDateString("zh-CN", { month: "2-digit", day: "2-digit" });
}

function conversationPreview(conversation: ConversationSummary) {
  const raw = conversation.preview_summary || conversation.summary || "";
  const normalized = normalizeConversationText(raw);
  return truncateText(normalized, 112);
}

function conversationTitle(conversation: ConversationSummary) {
  const explicit = (conversation.display_title || "").trim();
  if (explicit) {
    return truncateText(explicit, 32);
  }
  const title = (conversation.title || "").trim();
  if (title && title !== "新的科研会话") {
    return truncateText(title, 32);
  }
  const firstSummaryLine = (conversation.summary || "").split(/\r?\n/).find((line) => line.trim().length > 0) || "";
  const fallback = normalizeConversationText(firstSummaryLine);
  return fallback ? truncateText(fallback, 32) : "未命名会话";
}

function normalizeConversationText(value: string) {
  return value
    .replace(/-\s*\[msg_[^\]]+\]\s*/g, "")
    .replace(/\b(user|assistant):\s*/gi, "")
    .replace(/用户:\s*/g, "")
    .replace(/\s+/g, " ")
    .trim();
}

function truncateText(value: string, maxLength: number) {
  const normalized = value.trim();
  if (normalized.length <= maxLength) {
    return normalized;
  }
  return `${normalized.slice(0, maxLength).replace(/[.。…\s]+$/u, "")}...`;
}

function orderedTemplates(templates: Template[]) {
  const rank = new Map<string, number>(TEMPLATE_SHORTCUT_ORDER.map((name, index) => [name, index]));
  return [...templates].sort((left, right) => {
    const leftRank = rank.get(left.name) ?? Number.MAX_SAFE_INTEGER;
    const rightRank = rank.get(right.name) ?? Number.MAX_SAFE_INTEGER;
    if (leftRank !== rightRank) {
      return leftRank - rightRank;
    }
    return left.name.localeCompare(right.name, "zh-CN");
  });
}

function templateShortcutLabel(template: Template) {
  return TEMPLATE_SHORT_LABELS[template.name] ?? compactLabel(template.name);
}

function compactLabel(value: string) {
  const normalized = normalizeConversationText(value);
  if (!normalized) {
    return "新";
  }
  const cjk = normalized.match(/[\u4e00-\u9fa5]/gu);
  if (cjk?.length) {
    return cjk.slice(0, 2).join("");
  }
  return normalized.replace(/[^a-zA-Z0-9]+/g, "").slice(0, 2).toUpperCase() || "AI";
}

function connectionState(model: ModelConfig, explicit?: string) {
  if (explicit === "connected" || explicit === "failed" || explicit === "testing") {
    return explicit;
  }
  if (model.online_status === "connected") {
    return "connected";
  }
  if (model.online_status === "failed" || model.online_status === "missing_key" || model.online_status === "disabled") {
    return "failed";
  }
  return "unknown";
}

function statusCopy(status: string) {
  if (status === "connected") {
    return "连接正常";
  }
  if (status === "failed") {
    return "连接失败";
  }
  if (status === "testing") {
    return "正在测试";
  }
  return "等待验证";
}
