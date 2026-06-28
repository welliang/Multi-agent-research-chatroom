import { memo, useRef } from "react";
import Clipboard from "lucide-react/dist/esm/icons/clipboard";
import Download from "lucide-react/dist/esm/icons/download";
import FileImage from "lucide-react/dist/esm/icons/file-image";
import FileText from "lucide-react/dist/esm/icons/file-text";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { apiUrl } from "../api/httpClient";
import type { AgentLifecycleEvent, ChatMessage, EvidenceCitation, FileDeliveryPlan, UserProfile } from "../types";
import { DUR, EASE_ENTRANCE, MOTION_OK, gsap, useGSAP } from "../anim/gsap";
import { AgentLifecycleTimeline } from "./AgentLifecycleTimeline";
import { ModelAvatar, resolveMessageBrand } from "./ModelAvatar";

type Props = {
  message: ChatMessage;
  userProfile: UserProfile;
  onCopy: (text: string) => void;
  onPreviewCitation?: (citation: EvidenceCitation) => void;
};

const MARKDOWN_PLUGINS = [remarkGfm];

type CollaborationMeta = {
  taskMode?: string;
  taskLabel?: string;
  discussionMode?: string;
  chatResponseStyle?: string;
  chatResponseStyleLabel?: string;
  convergenceDepth?: string;
  convergenceDepthLabel?: string;
  speechDepth?: string;
  speechDepthLabel?: string;
  discussionAction?: string;
  turnIndex?: number;
  turnCount?: number;
};

const TASK_LABELS: Record<string, string> = {
  chat: "普通对话",
  research: "开放讨论",
  synthesis: "收敛迭代",
  report: "研究报告",
  slides: "PPT 大纲",
  table: "表格分析",
  image: "图像生成"
};

const DISCUSSION_LABELS: Record<string, string> = {
  direct: "单轮",
  open_chat: "开放协作",
  converge: "收敛协作"
};

const SPEECH_DEPTH_LABELS: Record<string, string> = {
  spark: "点睛",
  deep: "深谈",
  brainstorm: "头脑风暴"
};

const CHAT_RESPONSE_STYLE_LABELS: Record<string, string> = {
  quick: "速答",
  standard: "标准",
  thorough: "详解"
};

const CONVERGENCE_DEPTH_LABELS: Record<string, string> = {
  calibrate: "校准",
  refine: "深修",
  rebuild: "重构"
};

export const MessageBubble = memo(function MessageBubble({ message, userProfile, onCopy, onPreviewCitation }: Props) {
  const rowRef = useRef<HTMLElement | null>(null);
  // Animate each bubble in once on mount (new message appearing). Memoization
  // keeps this from re-firing on streaming deltas / sibling re-renders.
  // matchMedia makes reduced-motion a clean no-op (auto-reverted by useGSAP).
  useGSAP(
    () => {
      const root = rowRef.current;
      if (!root) {
        return;
      }
      const mm = gsap.matchMedia();
      mm.add(MOTION_OK, () => {
        gsap.from(root.children, {
          y: 16,
          autoAlpha: 0,
          duration: DUR.slow,
          ease: EASE_ENTRANCE,
          stagger: 0.05
        });
      });
    },
    { scope: rowRef }
  );
  const isUser = message.message_type === "user";
  const isThinking = message.status === "thinking";
  const isStreaming = message.status === "streaming";
  const isLive = isThinking || isStreaming;
  const title = isUser ? userProfile.displayName || "你" : message.model_name || message.role;
  const brand = resolveMessageBrand(message);
  const rowClassName = `message-row ${isUser ? "from-user" : "from-model"} brand-${brand} type-${message.message_type}${isLive ? " is-live" : ""}`;
  const bubbleClassName = `message-bubble ${message.message_type}${isLive ? " is-thinking" : ""}${isStreaming ? " is-streaming" : ""}`;
  const lifecycleEvents = getLifecycleEvents(message);
  const fileDeliveryPlan = getFileDeliveryPlan(message);
  const evidenceCitations = getEvidenceCitations(message);
  const collaborationMeta = !isUser ? getCollaborationMeta(message) : undefined;
  const userAttachments = isUser ? getMessageAttachments(message) : [];
  const outputArtifacts = !isUser ? getOutputArtifacts(message) : [];

  return (
    <article className={rowClassName} ref={rowRef}>
      {!isUser ? <ModelAvatar message={message} isLive={isLive} /> : null}
      <div className="message-stack">
        <header className="message-header">
          <div className="message-title-block">
            <h3>{title}</h3>
            <span>{formatStatus(message.status, message.message_type)}</span>
          </div>
          {isThinking ? null : (
            <button className="icon-button small copy-message-button" type="button" aria-label={`复制 ${title} 的消息`} onClick={() => onCopy(message.content)}>
              <Clipboard size={15} aria-hidden="true" />
            </button>
          )}
        </header>
        <div className={bubbleClassName}>
          {message.reasoning_summary ? <p className="reasoning-summary">{message.reasoning_summary}</p> : null}
          {collaborationMeta ? <CollaborationStrip meta={collaborationMeta} /> : null}
          {!isUser ? <AgentLifecycleTimeline events={lifecycleEvents} active={isLive} /> : null}
          {isUser && userAttachments.length ? <RichUserAttachmentStrip attachments={userAttachments} /> : null}
          {fileDeliveryPlan ? <FileDeliveryStrip plan={fileDeliveryPlan} /> : null}
          {!isUser && evidenceCitations.length ? <EvidenceCitationStrip citations={evidenceCitations} onPreviewCitation={onPreviewCitation} /> : null}
          {!isUser && outputArtifacts.length ? <OutputArtifactStrip artifacts={outputArtifacts} /> : null}
          {isThinking && !message.content ? (
            <div className="thinking-bubble-body" aria-live="polite">
              <span>模型正在思考</span>
              <span className="typing-dots" aria-hidden="true">
                <i />
                <i />
                <i />
              </span>
            </div>
          ) : isUser || message.message_type === "error" ? (
            <div className="message-content">{message.content}</div>
          ) : (
            <div className="message-content markdown-body">
              <ReactMarkdown remarkPlugins={MARKDOWN_PLUGINS}>{message.content}</ReactMarkdown>
            </div>
          )}
        </div>
      </div>
      {isUser ? <ModelAvatar message={message} userProfile={userProfile} isLive={isLive} /> : null}
    </article>
  );
});

function CollaborationStrip({ meta }: { meta: CollaborationMeta }) {
  const taskLabel = meta.taskLabel || TASK_LABELS[meta.taskMode || ""] || meta.taskMode || "任务";
  const discussionLabel = DISCUSSION_LABELS[meta.discussionMode || ""] || meta.discussionMode || "协作";
  const chatStyleLabel = meta.chatResponseStyleLabel || CHAT_RESPONSE_STYLE_LABELS[meta.chatResponseStyle || ""] || meta.chatResponseStyle;
  const convergenceLabel = meta.convergenceDepthLabel || CONVERGENCE_DEPTH_LABELS[meta.convergenceDepth || ""] || meta.convergenceDepth;
  const speechLabel = meta.speechDepthLabel || SPEECH_DEPTH_LABELS[meta.speechDepth || ""] || meta.speechDepth;
  const showTurn = Boolean(meta.turnIndex && meta.turnCount && meta.turnCount > 1);
  return (
    <div className="collaboration-strip" aria-label="协作信息">
      <span>{taskLabel}</span>
      <span>{discussionLabel}</span>
      {chatStyleLabel && meta.discussionMode === "direct" ? <span>{chatStyleLabel}</span> : null}
      {convergenceLabel && meta.discussionMode === "converge" ? <span>{convergenceLabel}</span> : null}
      {speechLabel && meta.discussionMode === "open_chat" ? <span>{speechLabel}</span> : null}
      {meta.discussionAction && meta.discussionMode === "open_chat" ? <span>{meta.discussionAction}</span> : null}
      {showTurn ? <strong>第 {meta.turnIndex}/{meta.turnCount} 位</strong> : null}
    </div>
  );
}

function EvidenceCitationStrip({ citations, onPreviewCitation }: { citations: EvidenceCitation[]; onPreviewCitation?: (citation: EvidenceCitation) => void }) {
  return (
    <div className="evidence-citation-strip" aria-label="引用材料">
      <div className="evidence-citation-head">
        <span>引用材料</span>
        <strong>{citations.length} 段</strong>
      </div>
      <div className="evidence-citation-list">
        {citations.slice(0, 5).map((citation) => (
          <button
            className="evidence-citation-chip"
            type="button"
            title={citation.snippet}
            onClick={() => onPreviewCitation?.(citation)}
            key={`${citation.citation_id}-${citation.chunk_id}`}
          >
            <span>{citation.citation_id}</span>
            <strong>{citation.file_name}</strong>
            <small>{citation.location_label}</small>
          </button>
        ))}
      </div>
    </div>
  );
}

type MessageAttachment = {
  file_id: string;
  file_name: string;
  file_type: string;
  file_size?: number;
  parsed_status?: string;
};

const IMAGE_ATTACHMENT_TYPES = new Set(["png", "jpg", "jpeg", "webp", "gif", "bmp", "tif", "tiff", "svg"]);

function RichUserAttachmentStrip({ attachments }: { attachments: MessageAttachment[] }) {
  const visibleAttachments = attachments.slice(0, 6);
  const imageAttachments = visibleAttachments.filter(isImageAttachment);
  const fileAttachments = visibleAttachments.filter((attachment) => !isImageAttachment(attachment));

  return (
    <div className="user-attachment-strip rich" aria-label="本轮附件">
      {imageAttachments.length ? (
        <div className="user-image-attachment-grid">
          {imageAttachments.map((attachment) => (
            <a
              className="user-image-attachment"
              href={fileRawUrl(attachment.file_id)}
              target="_blank"
              rel="noreferrer"
              title={attachment.file_name}
              key={attachment.file_id}
            >
              <img src={fileRawUrl(attachment.file_id)} alt={attachment.file_name} loading="lazy" />
              <span>
                <FileImage size={13} aria-hidden="true" />
                <strong>{attachment.file_name}</strong>
              </span>
            </a>
          ))}
        </div>
      ) : null}
      {fileAttachments.length ? (
        <div className="user-file-attachment-list">
          {fileAttachments.map((attachment) => (
            <a
              className="user-file-attachment-card"
              href={fileRawUrl(attachment.file_id)}
              target="_blank"
              rel="noreferrer"
              title={attachment.file_name}
              key={attachment.file_id}
            >
              <span className="user-file-attachment-icon">
                <FileText size={17} aria-hidden="true" />
              </span>
              <span className="user-file-attachment-copy">
                <strong>{attachment.file_name}</strong>
                <small>{attachment.file_type.toUpperCase()}{attachment.file_size ? ` · ${formatFileSize(attachment.file_size)}` : ""}</small>
              </span>
            </a>
          ))}
        </div>
      ) : null}
    </div>
  );
}

function FileDeliveryStrip({ plan }: { plan: FileDeliveryPlan }) {
  const attached = plan.summary.native_attached ?? 0;
  const local = plan.summary.local_context ?? 0;
  const manifest = plan.summary.manifest_context ?? 0;
  return (
    <div className="file-delivery-strip">
      <div className="file-delivery-summary">
        <span>材料投递</span>
        {attached ? <strong className="delivery-native">{attached} 原生</strong> : null}
        {local ? <strong>{local} 本地解析</strong> : null}
        {manifest ? <strong>{manifest} 清单兜底</strong> : null}
      </div>
      <div className="file-delivery-items">
        {plan.items.slice(0, 3).map((item) => (
          <span className={`file-delivery-item ${item.strategy}`} title={item.reason} key={item.file_id}>
            {item.file_name} · {deliveryStrategyLabel(item.strategy)}
          </span>
        ))}
      </div>
    </div>
  );
}

type OutputArtifact = {
  output_id?: string;
  file_name: string;
  relative_path: string;
  file_type: string;
  file_size?: number;
};

function OutputArtifactStrip({ artifacts }: { artifacts: OutputArtifact[] }) {
  return (
    <div className="output-artifact-strip" aria-label="生成文件">
      <div className="output-artifact-head">
        <span>生成文件</span>
        <strong>{artifacts.length}</strong>
      </div>
      <div className="output-artifact-list">
        {artifacts.slice(0, 5).map((artifact) => {
          const href = outputArtifactUrl(artifact.relative_path);
          const isImage = IMAGE_ATTACHMENT_TYPES.has((artifact.file_type || "").toLowerCase());
          return (
            <a className="output-artifact-card" href={href} download key={artifact.output_id || artifact.relative_path}>
              <span className={isImage ? "output-artifact-icon has-preview" : "output-artifact-icon"}>
                {isImage ? <img src={href} alt="" loading="lazy" /> : <Download size={15} aria-hidden="true" />}
              </span>
              <span className="output-artifact-copy">
                <strong>{artifact.file_name}</strong>
                <small>{artifact.file_type.toUpperCase()}{artifact.file_size ? ` · ${formatFileSize(artifact.file_size)}` : ""}</small>
              </span>
            </a>
          );
        })}
      </div>
    </div>
  );
}

function getLifecycleEvents(message: ChatMessage): AgentLifecycleEvent[] {
  const metadata = message.metadata;
  if (!metadata || typeof metadata !== "object") {
    return [];
  }
  const runtime = metadata.runtime;
  const directEvents = metadata.lifecycle_events;
  const runtimeEvents = runtime && typeof runtime === "object" && "lifecycle_events" in runtime ? (runtime as Record<string, unknown>).lifecycle_events : undefined;
  const rawEvents = Array.isArray(runtimeEvents) ? runtimeEvents : Array.isArray(directEvents) ? directEvents : [];
  return rawEvents.filter(isLifecycleEvent);
}

function getCollaborationMeta(message: ChatMessage): CollaborationMeta | undefined {
  const metadata = message.metadata;
  if (!metadata || typeof metadata !== "object") {
    return undefined;
  }
  const runtime = metadata.runtime && typeof metadata.runtime === "object" && !Array.isArray(metadata.runtime)
    ? (metadata.runtime as Record<string, unknown>)
    : {};
  const taskMode = readString(runtime.task_mode) || readString(metadata.task_mode);
  const taskLabel = readString(runtime.task_label) || readString(metadata.task_label);
  const discussionMode = readString(runtime.discussion_mode) || readString(metadata.discussion_mode);
  const chatResponseStyle = readString(runtime.chat_response_style) || readString(metadata.chat_response_style);
  const chatResponseStyleLabel = readString(runtime.chat_response_style_label) || readString(metadata.chat_response_style_label);
  const convergenceDepth = readString(runtime.convergence_depth) || readString(metadata.convergence_depth);
  const convergenceDepthLabel = readString(runtime.convergence_depth_label) || readString(metadata.convergence_depth_label);
  const speechDepth = readString(runtime.speech_depth) || readString(metadata.speech_depth);
  const speechDepthLabel = readString(runtime.speech_depth_label) || readString(metadata.speech_depth_label);
  const discussionAction = readString(runtime.discussion_action) || readString(metadata.discussion_action);
  const turnIndex = readNumber(runtime.turn_index) ?? readNumber(metadata.turn_index);
  const turnCount = readNumber(runtime.turn_count) ?? readNumber(metadata.turn_count);
  if (!taskMode && !discussionMode && !chatResponseStyle && !convergenceDepth && !speechDepth && !discussionAction && !turnIndex) {
    return undefined;
  }
  if ((taskMode === "chat" || !taskMode) && (discussionMode === "direct" || !discussionMode) && !chatResponseStyle && (!turnCount || turnCount <= 1)) {
    return undefined;
  }
  return { taskMode, taskLabel, discussionMode, chatResponseStyle, chatResponseStyleLabel, convergenceDepth, convergenceDepthLabel, speechDepth, speechDepthLabel, discussionAction, turnIndex, turnCount };
}

function getFileDeliveryPlan(message: ChatMessage): FileDeliveryPlan | undefined {
  const metadata = message.metadata;
  if (!metadata || typeof metadata !== "object") {
    return undefined;
  }
  const runtime = metadata.runtime;
  const plan = runtime && typeof runtime === "object" && "file_delivery_plan" in runtime
    ? (runtime as Record<string, unknown>).file_delivery_plan
    : undefined;
  if (!plan || typeof plan !== "object") {
    return undefined;
  }
  const candidate = plan as Partial<FileDeliveryPlan>;
  return Array.isArray(candidate.items) && candidate.summary && typeof candidate.summary === "object" ? candidate as FileDeliveryPlan : undefined;
}

function getEvidenceCitations(message: ChatMessage): EvidenceCitation[] {
  const metadata = message.metadata;
  if (!metadata || typeof metadata !== "object") {
    return [];
  }
  const runtime = metadata.runtime;
  const runtimeCitations = runtime && typeof runtime === "object" && "evidence_citations" in runtime
    ? (runtime as Record<string, unknown>).evidence_citations
    : undefined;
  const rawCitations = Array.isArray(metadata.evidence_citations)
    ? metadata.evidence_citations
    : Array.isArray(runtimeCitations)
      ? runtimeCitations
      : [];
  return rawCitations.filter(isEvidenceCitation);
}

function getOutputArtifacts(message: ChatMessage): OutputArtifact[] {
  const metadata = message.metadata;
  if (!metadata || typeof metadata !== "object") {
    return [];
  }
  const runtime = metadata.runtime;
  const runtimeArtifacts = runtime && typeof runtime === "object" && "output_artifacts" in runtime
    ? (runtime as Record<string, unknown>).output_artifacts
    : undefined;
  const rawArtifacts = Array.isArray(metadata.output_artifacts)
    ? metadata.output_artifacts
    : Array.isArray(runtimeArtifacts)
      ? runtimeArtifacts
      : [];
  return rawArtifacts.filter(isOutputArtifact);
}

function getMessageAttachments(message: ChatMessage): MessageAttachment[] {
  const metadata = message.metadata;
  if (!metadata || typeof metadata !== "object") {
    return [];
  }
  const rawAttachments = Array.isArray(metadata.attachments) ? metadata.attachments : [];
  if (rawAttachments.length) {
    return rawAttachments.filter(isMessageAttachment);
  }
  const qualityRows = Array.isArray(metadata.file_quality) ? metadata.file_quality : [];
  const attachments: MessageAttachment[] = [];
  for (const item of qualityRows) {
    if (!item || typeof item !== "object") {
      continue;
    }
    const row = item as Record<string, unknown>;
    if (typeof row.file_id !== "string" || typeof row.file_name !== "string" || typeof row.file_type !== "string") {
      continue;
    }
    attachments.push(
      {
        file_id: row.file_id,
        file_name: row.file_name,
        file_type: row.file_type,
        parsed_status: typeof row.parsed_status === "string" ? row.parsed_status : undefined,
      }
    );
  }
  return attachments;
}

function deliveryStrategyLabel(strategy: string) {
  if (strategy === "native_attached") {
    return "原生直传";
  }
  if (strategy === "local_context") {
    return "本地解析";
  }
  if (strategy === "manifest_context") {
    return "清单兜底";
  }
  if (strategy === "native_candidate") {
    return "原生候选";
  }
  return strategy;
}

function isLifecycleEvent(value: unknown): value is AgentLifecycleEvent {
  if (!value || typeof value !== "object") {
    return false;
  }
  const event = value as Record<string, unknown>;
  return typeof event.event_id === "string" && typeof event.type === "string" && typeof event.label === "string" && typeof event.at_ms === "number";
}

function isEvidenceCitation(value: unknown): value is EvidenceCitation {
  if (!value || typeof value !== "object") {
    return false;
  }
  const citation = value as Record<string, unknown>;
  return typeof citation.citation_id === "string"
    && typeof citation.file_id === "string"
    && typeof citation.file_name === "string"
    && typeof citation.chunk_id === "string"
    && typeof citation.location_label === "string";
}

function isMessageAttachment(value: unknown): value is MessageAttachment {
  if (!value || typeof value !== "object") {
    return false;
  }
  const attachment = value as Record<string, unknown>;
  return typeof attachment.file_id === "string"
    && typeof attachment.file_name === "string"
    && typeof attachment.file_type === "string";
}

function isOutputArtifact(value: unknown): value is OutputArtifact {
  if (!value || typeof value !== "object") {
    return false;
  }
  const artifact = value as Record<string, unknown>;
  return typeof artifact.file_name === "string"
    && typeof artifact.relative_path === "string"
    && typeof artifact.file_type === "string";
}

function isImageAttachment(attachment: MessageAttachment) {
  const extension = attachment.file_type || attachment.file_name.split(".").pop() || "";
  return IMAGE_ATTACHMENT_TYPES.has(extension.toLowerCase());
}

function fileRawUrl(fileId: string) {
  return apiUrl(`/api/v1/files/raw?file_id=${encodeURIComponent(fileId)}`);
}

function outputArtifactUrl(relativePath: string) {
  return apiUrl(`/api/v1/tools/outputs/download?path=${encodeURIComponent(relativePath)}`);
}

function readString(value: unknown) {
  return typeof value === "string" && value.trim() ? value : undefined;
}

function readNumber(value: unknown) {
  return typeof value === "number" && Number.isFinite(value) ? value : undefined;
}

function formatFileSize(size: number) {
  if (!Number.isFinite(size) || size <= 0) {
    return "";
  }
  if (size < 1024) {
    return `${size} B`;
  }
  if (size < 1024 * 1024) {
    return `${(size / 1024).toFixed(size < 10 * 1024 ? 1 : 0)} KB`;
  }
  return `${(size / (1024 * 1024)).toFixed(size < 10 * 1024 * 1024 ? 1 : 0)} MB`;
}

function formatStatus(status: string, messageType: string) {
  if (status === "streaming") {
    return "正在生成";
  }
  if (messageType === "model_comment") {
    return "插话短评";
  }
  if (messageType === "error") {
    return "需要处理";
  }
  if (status === "thinking") {
    return "正在思考";
  }
  return status === "completed" ? "已完成" : status;
}
