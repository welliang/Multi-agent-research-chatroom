import ArrowDownToLine from "lucide-react/dist/esm/icons/arrow-down-to-line";
import Download from "lucide-react/dist/esm/icons/download";
import FileUp from "lucide-react/dist/esm/icons/file-up";
import RotateCcw from "lucide-react/dist/esm/icons/rotate-ccw";
import { useCallback, useEffect, useRef, useState, type DragEvent } from "react";
import { DUR, EASE_ENTRANCE, MOTION_OK, SplitText, gsap, useGSAP } from "../anim/gsap";
import { SUPPORTED_UPLOAD_LABEL } from "../constants/uploads";
import type {
  ChatMessage,
  ChatResponseStyle,
  ConvergenceDepth,
  DiscussionRoundLimit,
  EvidenceCitation,
  FileRecord,
  ImageGenerationMode,
  ImageModelOption,
  ImageOutputFormat,
  ImageReturnFormat,
  MentionTarget,
  ModelConfig,
  SpeechDepth,
  TaskMode,
  Template,
  UserProfile
} from "../types";
import { ChatInput } from "./ChatInput";
import { MessageBubble } from "./MessageBubble";
import { ThinkingIndicator } from "./ThinkingIndicator";

type Props = {
  messages: ChatMessage[];
  input: string;
  isSending: boolean;
  models: ModelConfig[];
  activeModel?: ModelConfig;
  modeLabel: string;
  mentions: MentionTarget[];
  selectedFiles: FileRecord[];
  selectedTemplate?: Template;
  taskMode: TaskMode;
  imageModel: string;
  imageModelOptions: ImageModelOption[];
  imageGenerationMode: ImageGenerationMode;
  imageSize: string;
  imageCount: number;
  imageOutputFormat: ImageOutputFormat;
  imageReturnFormat: ImageReturnFormat;
  imageWatermark: boolean;
  imageWebSearch: boolean;
  chatResponseStyle: ChatResponseStyle;
  convergenceDepth: ConvergenceDepth;
  speechDepth: SpeechDepth;
  discussionRoundLimit: DiscussionRoundLimit;
  personalizationEnabled: boolean;
  thinkingLabel: string;
  exportEnabled: boolean;
  userProfile: UserProfile;
  onInputChange: (value: string) => void;
  onMentionPick: (target: MentionTarget) => void;
  onMentionRemove: (targetId: string) => void;
  onSubmit: () => void;
  onStop: () => void;
  onClearTemplate: () => void;
  onDetachFile: (fileId: string) => void;
  onUploadFiles: (files: File[]) => void;
  onTaskModeChange: (mode: TaskMode) => void;
  onImageModelChange: (model: string) => void;
  onImageGenerationModeChange: (mode: ImageGenerationMode) => void;
  onImageSizeChange: (size: string) => void;
  onImageCountChange: (count: number) => void;
  onImageOutputFormatChange: (format: ImageOutputFormat) => void;
  onImageReturnFormatChange: (format: ImageReturnFormat) => void;
  onImageWatermarkChange: (enabled: boolean) => void;
  onImageWebSearchChange: (enabled: boolean) => void;
  onChatResponseStyleChange: (style: ChatResponseStyle) => void;
  onConvergenceDepthChange: (depth: ConvergenceDepth) => void;
  onSpeechDepthChange: (depth: SpeechDepth) => void;
  onDiscussionRoundLimitChange: (limit: DiscussionRoundLimit) => void;
  participantIds: string[];
  onParticipantsChange: (ids: string[]) => void;
  onPersonalizationEnabledChange: (enabled: boolean) => void;
  onCopy: (text: string) => void;
  onExport: () => void;
  onSoftRefresh: () => void;
  onPreviewCitation: (citation: EvidenceCitation) => void;
};

const AUTO_SCROLL_THRESHOLD_PX = 96;

export function ChatPanel({
  messages,
  input,
  isSending,
  models,
  activeModel,
  modeLabel,
  mentions,
  selectedFiles,
  selectedTemplate,
  taskMode,
  imageModel,
  imageModelOptions,
  imageGenerationMode,
  imageSize,
  imageCount,
  imageOutputFormat,
  imageReturnFormat,
  imageWatermark,
  imageWebSearch,
  chatResponseStyle,
  convergenceDepth,
  speechDepth,
  discussionRoundLimit,
  participantIds,
  personalizationEnabled,
  thinkingLabel,
  exportEnabled,
  userProfile,
  onInputChange,
  onParticipantsChange,
  onSoftRefresh,
  onMentionPick,
  onMentionRemove,
  onSubmit,
  onStop,
  onClearTemplate,
  onDetachFile,
  onUploadFiles,
  onTaskModeChange,
  onImageModelChange,
  onImageGenerationModeChange,
  onImageSizeChange,
  onImageCountChange,
  onImageOutputFormatChange,
  onImageReturnFormatChange,
  onImageWatermarkChange,
  onImageWebSearchChange,
  onChatResponseStyleChange,
  onConvergenceDepthChange,
  onSpeechDepthChange,
  onDiscussionRoundLimitChange,
  onPersonalizationEnabledChange,
  onCopy,
  onExport,
  onPreviewCitation
}: Props) {
  const messageListRef = useRef<HTMLElement | null>(null);
  const heroRef = useRef<HTMLDivElement | null>(null);
  const stickToBottomRef = useRef(true);
  const previousMessageCountRef = useRef(messages.length);
  const previousSendingRef = useRef(isSending);
  const dragDepthRef = useRef(0);
  const [isScrollDetached, setIsScrollDetached] = useState(false);
  const [isDraggingFiles, setIsDraggingFiles] = useState(false);
  const isEmpty = messages.length === 0;

  // Editorial reveal for the empty-state hero: kicker fades, the headline rises
  // line-by-line from behind a mask, then the supporting copy. Static text only
  // (never streaming content), so SplitText is safe here. matchMedia → no-op
  // under reduced-motion; useGSAP reverts the split on cleanup.
  useGSAP(
    () => {
      const root = heroRef.current;
      if (!root) {
        return;
      }
      const mm = gsap.matchMedia();
      mm.add(MOTION_OK, () => {
        const heading = root.querySelector("h2");
        const tl = gsap.timeline();
        tl.from(root.querySelector(".empty-kicker"), { y: 8, autoAlpha: 0, duration: DUR.base });
        if (heading) {
          const split = SplitText.create(heading, { type: "lines", mask: "lines" });
          tl.from(split.lines, { yPercent: 110, autoAlpha: 0, duration: DUR.slow, stagger: 0.08, ease: EASE_ENTRANCE }, "-=0.08");
        }
        tl.from(root.querySelector("p"), { y: 10, autoAlpha: 0, duration: DUR.base }, "-=0.2");
      });
    },
    { dependencies: [isEmpty], scope: heroRef }
  );

  const scrollToBottom = useCallback(() => {
    const list = messageListRef.current;
    if (!list) {
      return;
    }
    list.scrollTop = list.scrollHeight;
    stickToBottomRef.current = true;
    setIsScrollDetached(false);
  }, []);

  const handleMessageListScroll = useCallback(() => {
    const list = messageListRef.current;
    if (!list) {
      return;
    }
    const distanceToBottom = list.scrollHeight - list.scrollTop - list.clientHeight;
    const isNearBottom = distanceToBottom <= AUTO_SCROLL_THRESHOLD_PX;
    stickToBottomRef.current = isNearBottom;
    setIsScrollDetached((current) => {
      const next = messages.length > 0 && !isNearBottom;
      return current === next ? current : next;
    });
  }, [messages.length]);

  const uploadFileList = useCallback(
    (fileList: FileList | null | undefined) => {
      if (!fileList?.length) {
        return;
      }
      onUploadFiles(Array.from(fileList));
    },
    [onUploadFiles]
  );

  const handleDragEnter = useCallback((event: DragEvent<HTMLElement>) => {
    if (!isFileDrag(event)) {
      return;
    }
    event.preventDefault();
    dragDepthRef.current += 1;
    setIsDraggingFiles(true);
  }, []);

  const handleDragOver = useCallback((event: DragEvent<HTMLElement>) => {
    if (!isFileDrag(event)) {
      return;
    }
    event.preventDefault();
    event.dataTransfer.dropEffect = "copy";
    setIsDraggingFiles(true);
  }, []);

  const handleDragLeave = useCallback((event: DragEvent<HTMLElement>) => {
    if (!isFileDrag(event)) {
      return;
    }
    event.preventDefault();
    dragDepthRef.current = Math.max(0, dragDepthRef.current - 1);
    if (dragDepthRef.current === 0) {
      setIsDraggingFiles(false);
    }
  }, []);

  const handleDrop = useCallback(
    (event: DragEvent<HTMLElement>) => {
      if (!isFileDrag(event)) {
        return;
      }
      event.preventDefault();
      dragDepthRef.current = 0;
      setIsDraggingFiles(false);
      uploadFileList(event.dataTransfer.files);
    },
    [uploadFileList]
  );

  useEffect(() => {
    const list = messageListRef.current;
    if (!list) {
      return;
    }
    let animationFrame = 0;

    const sendingStarted = isSending && !previousSendingRef.current;
    const messageCountChanged = previousMessageCountRef.current !== messages.length;
    if (sendingStarted || (!isSending && messageCountChanged)) {
      stickToBottomRef.current = true;
    }

    if (stickToBottomRef.current) {
      list.scrollTop = list.scrollHeight;
      animationFrame = window.requestAnimationFrame(() => {
        list.scrollTop = list.scrollHeight;
      });
      setIsScrollDetached(false);
    }

    previousMessageCountRef.current = messages.length;
    previousSendingRef.current = isSending;

    return () => {
      if (animationFrame) {
        window.cancelAnimationFrame(animationFrame);
      }
    };
  }, [messages, isSending]);

  return (
    <main
      className={isDraggingFiles ? "chat-panel is-file-dragging" : "chat-panel"}
      aria-label="对话区"
      onDragEnter={handleDragEnter}
      onDragOver={handleDragOver}
      onDragLeave={handleDragLeave}
      onDrop={handleDrop}
    >
      {isDraggingFiles ? (
        <div className="chat-upload-overlay" aria-live="polite">
          <div className="chat-upload-card">
            <span className="chat-upload-icon">
              <FileUp size={22} aria-hidden="true" />
            </span>
            <strong>释放以上传材料</strong>
            <span>{SUPPORTED_UPLOAD_LABEL}</span>
          </div>
        </div>
      ) : null}
      <div className="chat-toolbar">
        <ThinkingIndicator active={isSending} label={thinkingLabel} />
        <div className="toolbar-context" aria-label="当前调用状态">
          <ToolbarStatusChip label="模型" value={activeModel?.display_name ?? "未选择"} />
          <ToolbarStatusChip label="模式" value={modeLabel} />
        </div>
        <div className="toolbar-actions">
          <button className="text-button compact" type="button" onClick={onExport} disabled={!exportEnabled}>
            <Download size={14} aria-hidden="true" />
            导出
          </button>
          <button
            className="text-button compact"
            type="button"
            onClick={onSoftRefresh}
            title="刷新会话、输出与日志（不会清空当前对话）"
          >
            <RotateCcw size={14} aria-hidden="true" />
            刷新
          </button>
        </div>
      </div>
      <section
        className={isScrollDetached ? "message-list is-detached" : "message-list"}
        aria-label="消息列表"
        ref={messageListRef}
        onScroll={handleMessageListScroll}
      >
        {messages.length > 0 ? (
          messages.map((message) => <MessageBubble key={message.message_id} message={message} userProfile={userProfile} onCopy={onCopy} onPreviewCitation={onPreviewCitation} />)
        ) : (
          <div className="empty-conversation" ref={heroRef}>
            <span className="empty-kicker">科研会话</span>
            <h2>把问题交给一组模型</h2>
            <p>选择左侧 API 模型，加入材料或工作区上下文后，直接发起科研问答、文档分析和结果对比。</p>
          </div>
        )}
        {isScrollDetached ? (
          <button className="scroll-bottom-button" type="button" onClick={scrollToBottom} aria-label="回到最新消息">
            <ArrowDownToLine size={14} aria-hidden="true" />
            回到底部
          </button>
        ) : null}
      </section>
      <ChatInput
        value={input}
        isSending={isSending}
        models={models}
        mentions={mentions}
        selectedFiles={selectedFiles}
        selectedTemplate={selectedTemplate}
        taskMode={taskMode}
        imageModel={imageModel}
        imageModelOptions={imageModelOptions}
        imageGenerationMode={imageGenerationMode}
        imageSize={imageSize}
        imageCount={imageCount}
        imageOutputFormat={imageOutputFormat}
        imageReturnFormat={imageReturnFormat}
        imageWatermark={imageWatermark}
        imageWebSearch={imageWebSearch}
        chatResponseStyle={chatResponseStyle}
        convergenceDepth={convergenceDepth}
        speechDepth={speechDepth}
          discussionRoundLimit={discussionRoundLimit}
          participantIds={participantIds}
          personalizationEnabled={personalizationEnabled}
          onChange={onInputChange}
        onParticipantsChange={onParticipantsChange}
        onMentionPick={onMentionPick}
        onMentionRemove={onMentionRemove}
        onSubmit={onSubmit}
        onStop={onStop}
        onClearTemplate={onClearTemplate}
        onDetachFile={onDetachFile}
        onUploadFiles={onUploadFiles}
        onTaskModeChange={onTaskModeChange}
        onImageModelChange={onImageModelChange}
        onImageGenerationModeChange={onImageGenerationModeChange}
        onImageSizeChange={onImageSizeChange}
        onImageCountChange={onImageCountChange}
        onImageOutputFormatChange={onImageOutputFormatChange}
        onImageReturnFormatChange={onImageReturnFormatChange}
        onImageWatermarkChange={onImageWatermarkChange}
        onImageWebSearchChange={onImageWebSearchChange}
        onChatResponseStyleChange={onChatResponseStyleChange}
        onConvergenceDepthChange={onConvergenceDepthChange}
          onSpeechDepthChange={onSpeechDepthChange}
          onDiscussionRoundLimitChange={onDiscussionRoundLimitChange}
          onPersonalizationEnabledChange={onPersonalizationEnabledChange}
        />
    </main>
  );
}

function ToolbarStatusChip({ label, value }: { label: string; value: string }) {
  return (
    <span className="toolbar-status-chip">
      <small>{label}</small>
      <strong>{value}</strong>
    </span>
  );
}

function isFileDrag(event: DragEvent<HTMLElement>) {
  return Array.from(event.dataTransfer.types).includes("Files");
}
