import Bot from "lucide-react/dist/esm/icons/bot";
import ChevronDown from "lucide-react/dist/esm/icons/chevron-down";
import FileText from "lucide-react/dist/esm/icons/file-text";
import FlaskConical from "lucide-react/dist/esm/icons/flask-conical";
import GitMerge from "lucide-react/dist/esm/icons/git-merge";
import Image from "lucide-react/dist/esm/icons/image";
import ListEnd from "lucide-react/dist/esm/icons/list-end";
import MessageSquare from "lucide-react/dist/esm/icons/message-square";
import MessagesSquare from "lucide-react/dist/esm/icons/messages-square";
import Paperclip from "lucide-react/dist/esm/icons/paperclip";
import Presentation from "lucide-react/dist/esm/icons/presentation";
import SendHorizontal from "lucide-react/dist/esm/icons/send-horizontal";
import Square from "lucide-react/dist/esm/icons/square";
import Table2 from "lucide-react/dist/esm/icons/table-2";
import UserRound from "lucide-react/dist/esm/icons/user-round";
import X from "lucide-react/dist/esm/icons/x";
import Zap from "lucide-react/dist/esm/icons/zap";
import BrainCircuit from "lucide-react/dist/esm/icons/brain-circuit";
import { useEffect, useRef, useState, type ChangeEvent } from "react";
import { DUR, EASE_ENTRANCE, MOTION_OK, gsap, prefersReducedMotion, useGSAP } from "../anim/gsap";
import { SUPPORTED_UPLOAD_ACCEPT } from "../constants/uploads";
import type {
  ChatResponseStyle,
  ConvergenceDepth,
  DiscussionRoundLimit,
  FileRecord,
  ImageGenerationMode,
  ImageModelOption,
  ImageOutputFormat,
  ImageReturnFormat,
  MentionTarget,
  ModelConfig,
  SpeechDepth,
  TaskMode,
  Template
} from "../types";

type Props = {
  value: string;
  isSending: boolean;
  models: ModelConfig[];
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
  participantIds: string[];
  personalizationEnabled: boolean;
  onChange: (value: string) => void;
  onParticipantsChange: (ids: string[]) => void;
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
  onPersonalizationEnabledChange: (enabled: boolean) => void;
};

const TASK_MODE_OPTIONS = [
  { id: "chat", label: "聊天", detail: "单 Agent 快速答复", Icon: MessageSquare },
  { id: "research", label: "开放讨论", detail: "多 Agent 自由接话", Icon: FlaskConical },
  { id: "synthesis", label: "收敛迭代", detail: "逐轮改进方案", Icon: GitMerge },
  { id: "report", label: "报告", detail: "结构化研究稿", Icon: FileText },
  { id: "slides", label: "PPT", detail: "页面级大纲", Icon: Presentation },
  { id: "table", label: "表格", detail: "字段化分析", Icon: Table2 },
  { id: "image", label: "图像生成", detail: "Seedream 文/图生图", Icon: Image }
] satisfies Array<{ id: TaskMode; label: string; detail: string; Icon: typeof MessageSquare }>;

const TEMPORARILY_HIDDEN_TASK_MODES = new Set<TaskMode>(["slides", "table"]);
const VISIBLE_TASK_MODE_OPTIONS = TASK_MODE_OPTIONS.filter((mode) => !TEMPORARILY_HIDDEN_TASK_MODES.has(mode.id));

const SPEECH_DEPTH_OPTIONS = [
  { id: "spark", label: "点睛", detail: "300-600 字", Icon: Zap },
  { id: "deep", label: "深谈", detail: "800-1500 字", Icon: MessagesSquare },
  { id: "brainstorm", label: "头脑风暴", detail: "1800-3000 字", Icon: BrainCircuit }
] satisfies Array<{ id: SpeechDepth; label: string; detail: string; Icon: typeof MessageSquare }>;

const CHAT_RESPONSE_STYLE_OPTIONS = [
  { id: "quick", label: "速答", detail: "直接结论", Icon: Zap },
  { id: "standard", label: "标准", detail: "结论与理由", Icon: MessageSquare },
  { id: "thorough", label: "详解", detail: "展开分析", Icon: FileText }
] satisfies Array<{ id: ChatResponseStyle; label: string; detail: string; Icon: typeof MessageSquare }>;

const CONVERGENCE_DEPTH_OPTIONS = [
  { id: "calibrate", label: "校准", detail: "轻量修订", Icon: GitMerge },
  { id: "refine", label: "深修", detail: "系统整合", Icon: MessagesSquare },
  { id: "rebuild", label: "重构", detail: "重做方案", Icon: BrainCircuit }
] satisfies Array<{ id: ConvergenceDepth; label: string; detail: string; Icon: typeof MessageSquare }>;

const ROUND_LIMIT_OPTIONS = [6, 12, 24, 40] satisfies DiscussionRoundLimit[];

const IMAGE_FILE_TYPES = new Set(["png", "jpg", "jpeg", "webp", "gif", "bmp", "tif", "tiff"]);

const IMAGE_GROUP_COUNTS = [2, 4, 6, 9, 12, 15];

export function ChatInput({
  value,
  isSending,
  models,
  mentions = [],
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
  onChange,
  onParticipantsChange,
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
  onPersonalizationEnabledChange
}: Props) {
  const inputRef = useRef<HTMLTextAreaElement | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const participantSelectRef = useRef<HTMLDivElement | null>(null);
  const participantMenuRef = useRef<HTMLDivElement | null>(null);
  const sendButtonRef = useRef<HTMLButtonElement | null>(null);
  const taskPanelRef = useRef<HTMLDivElement | null>(null);
  const [participantsOpen, setParticipantsOpen] = useState(false);
  const visibleTaskMode = TEMPORARILY_HIDDEN_TASK_MODES.has(taskMode) ? "chat" : taskMode;
  const showMentions = models.length > 0 && hasMentionCue(value);
  const activeTaskMode = TASK_MODE_OPTIONS.find((mode) => mode.id === visibleTaskMode) ?? TASK_MODE_OPTIONS[0];
  const activeChatResponseStyle = CHAT_RESPONSE_STYLE_OPTIONS.find((option) => option.id === chatResponseStyle) ?? CHAT_RESPONSE_STYLE_OPTIONS[1];
  const activeConvergenceDepth = CONVERGENCE_DEPTH_OPTIONS.find((option) => option.id === convergenceDepth) ?? CONVERGENCE_DEPTH_OPTIONS[1];
  const activeSpeechDepth = SPEECH_DEPTH_OPTIONS.find((option) => option.id === speechDepth) ?? SPEECH_DEPTH_OPTIONS[1];
  const activeImageModel = imageModelOptions.find((option) => option.image_model_id === imageModel) ?? imageModelOptions[0];
  const referenceImageCount = selectedFiles.filter((file) => IMAGE_FILE_TYPES.has((file.file_type || "").toLowerCase())).length;
  const imageSizes = activeImageModel?.sizes?.length ? activeImageModel.sizes : ["2048x2048", "2304x1728", "1728x2304", "2K", "3K", "4K"];
  const imageOutputFormats = activeImageModel?.output_formats?.length ? activeImageModel.output_formats : ["png", "jpeg"];
  const imageReturnFormats = activeImageModel?.response_formats?.length ? activeImageModel.response_formats : ["b64_json", "url"];
  const maxImageCount = activeImageModel?.max_images ?? 1;
  const groupCountOptions = IMAGE_GROUP_COUNTS.filter((count) => count <= maxImageCount);
  const selectedGroupCount = groupCountOptions.includes(imageCount) ? imageCount : groupCountOptions[0] ?? maxImageCount;
  const showChatTuning = visibleTaskMode === "chat";
  const showConvergenceTuning = visibleTaskMode === "synthesis";
  const showDiscussionTuning = visibleTaskMode === "research";
  const showImageTuning = visibleTaskMode === "image";
  const showParticipants = visibleTaskMode === "research" || visibleTaskMode === "synthesis" || visibleTaskMode === "report";
  const allParticipantsSelected = models.length > 0 && participantIds.length >= models.length;
  const participantSelectedCount = participantIds.length || models.length;
  const hasModeTuning = showChatTuning || showConvergenceTuning || showDiscussionTuning || showParticipants;

  useEffect(() => {
    if (!showParticipants) {
      setParticipantsOpen(false);
    }
  }, [showParticipants]);

  useGSAP(
    () => {
      if (!participantsOpen || prefersReducedMotion() || !participantMenuRef.current) {
        return;
      }
      const tl = gsap.timeline();
      tl.from(participantMenuRef.current, { y: 8, autoAlpha: 0, duration: 0.22, ease: "power3.out" });
      const options = participantMenuRef.current.querySelectorAll(".participant-option");
      if (options.length) {
        tl.from(options, { y: 6, autoAlpha: 0, duration: 0.2, stagger: 0.025, ease: "power2.out" }, "-=0.1");
      }
    },
    { dependencies: [participantsOpen], scope: participantSelectRef }
  );

  // Crossfade the tuning controls when the task mode changes (instead of a hard
  // DOM swap). matchMedia-gated; fires once per mode switch.
  useGSAP(
    () => {
      const root = taskPanelRef.current;
      if (!root) {
        return;
      }
      const mm = gsap.matchMedia();
      mm.add(MOTION_OK, () => {
        const panel = root.querySelector(".mode-tuning, .discussion-tuning");
        if (panel) {
          gsap.from(panel, { autoAlpha: 0, y: 6, duration: DUR.base, ease: EASE_ENTRANCE });
        }
      });
    },
    { dependencies: [visibleTaskMode], scope: taskPanelRef }
  );

  // A restrained "send-off": the icon nudges up-right and the button presses in
  // and rebounds, giving the dispatch a tactile beat. Reduced-motion → no-op.
  const handleSend = () => {
    const btn = sendButtonRef.current;
    if (btn && !isSending && value.trim().length > 0 && !prefersReducedMotion()) {
      const icon = btn.querySelector("svg");
      const targets = [btn, icon].filter(Boolean) as Element[];
      const tl = gsap.timeline({ onComplete: () => gsap.set(targets, { clearProps: "transform" }) });
      tl.to(btn, { scale: 0.96, duration: DUR.micro, ease: "power2.out" })
        .to(btn, { scale: 1, duration: DUR.fast, ease: "back.out(2)" });
      if (icon) {
        tl.to(icon, { x: 3, y: -3, duration: DUR.micro, ease: "power3.out" }, 0).to(icon, { x: 0, y: 0, duration: DUR.fast }, ">");
      }
    }
    onSubmit();
  };

  useEffect(() => {
    if (!participantsOpen) {
      return;
    }
    const onPointerDown = (event: MouseEvent) => {
      if (participantSelectRef.current && !participantSelectRef.current.contains(event.target as Node)) {
        setParticipantsOpen(false);
      }
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setParticipantsOpen(false);
      }
    };
    document.addEventListener("mousedown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [participantsOpen]);
  const taskSummary = showChatTuning
    ? `${activeTaskMode.detail} · ${activeChatResponseStyle.label}`
    : showConvergenceTuning
      ? `${activeTaskMode.detail} · ${activeConvergenceDepth.label}`
      : showDiscussionTuning
        ? `${activeTaskMode.detail} · ${activeSpeechDepth.label} · ${discussionRoundLimit} 轮`
        : showImageTuning
          ? imageModeSummary(referenceImageCount, imageGenerationMode)
        : activeTaskMode.detail;
  const handleMentionPick = (target: MentionTarget) => {
    onMentionPick(target);
    onChange(removeMentionCue(value));
  };
  const handleFileChange = (event: ChangeEvent<HTMLInputElement>) => {
    const fileList = event.currentTarget.files;
    if (fileList?.length) {
      onUploadFiles(Array.from(fileList));
    }
    event.currentTarget.value = "";
  };

  return (
    <section className="chat-input-shell" aria-label="聊天输入区">
      {showMentions ? <MentionSelector models={models} mentions={mentions} onPick={handleMentionPick} /> : null}
      {selectedTemplate ? (
        <div className="template-context" aria-live="polite">
          <div>
            <span>已应用模板</span>
            <strong>{selectedTemplate.name}</strong>
            <p>{selectedTemplate.scenario || selectedTemplate.prompt}</p>
          </div>
          <button className="icon-button small" type="button" aria-label="取消当前模板" onClick={onClearTemplate}>
            <X size={14} aria-hidden="true" />
          </button>
        </div>
      ) : null}
      {selectedFiles.length > 0 ? (
        <div className="attachment-context" aria-live="polite">
          <span className="attachment-kicker">本轮附件</span>
          <div className="attachment-list">
            {selectedFiles.map((file) => (
              <span className="attachment-chip" key={file.file_id}>
                <FileText size={13} aria-hidden="true" />
                <strong>{file.file_name}</strong>
                <small>{statusLabel(file.parsed_status)}</small>
                <button className="icon-button small" type="button" aria-label={`移除附件 ${file.file_name}`} onClick={() => onDetachFile(file.file_id)}>
                  <X size={12} aria-hidden="true" />
                </button>
              </span>
            ))}
          </div>
        </div>
      ) : null}
      <div className={hasModeTuning ? "task-mode-panel has-mode-tuning" : "task-mode-panel"} aria-label="任务与协作模式" ref={taskPanelRef}>
        <div className="task-mode-summary">
          <span>当前任务</span>
          <strong>{activeTaskMode.label}</strong>
          <small>{taskSummary}</small>
        </div>
        <div className="task-mode-grid" aria-label="任务模式">
          {VISIBLE_TASK_MODE_OPTIONS.map((mode) => {
            const Icon = mode.Icon;
            return (
              <button
                key={mode.id}
                className={visibleTaskMode === mode.id ? "task-mode-button is-active" : "task-mode-button"}
                type="button"
                aria-pressed={visibleTaskMode === mode.id}
                onClick={() => onTaskModeChange(mode.id)}
                title={mode.detail}
              >
                <Icon size={16} aria-hidden="true" />
                <span>{mode.label}</span>
              </button>
            );
          })}
        </div>
        {showChatTuning ? (
          <div className="mode-tuning" aria-label="聊天参数">
            <div className="mode-tuning-control" aria-label="回复详略">
              {CHAT_RESPONSE_STYLE_OPTIONS.map((option) => {
                const Icon = option.Icon;
                return (
                  <button
                    key={option.id}
                    className={chatResponseStyle === option.id ? "mode-tuning-button is-active" : "mode-tuning-button"}
                    type="button"
                    aria-pressed={chatResponseStyle === option.id}
                    onClick={() => onChatResponseStyleChange(option.id)}
                    title={option.detail}
                  >
                    <Icon size={14} aria-hidden="true" />
                    <span>{option.label}</span>
                  </button>
                );
              })}
            </div>
          </div>
        ) : null}
        {showConvergenceTuning ? (
          <div className="mode-tuning" aria-label="收敛迭代参数">
            <div className="mode-tuning-control" aria-label="迭代力度">
              {CONVERGENCE_DEPTH_OPTIONS.map((option) => {
                const Icon = option.Icon;
                return (
                  <button
                    key={option.id}
                    className={convergenceDepth === option.id ? "mode-tuning-button is-active" : "mode-tuning-button"}
                    type="button"
                    aria-pressed={convergenceDepth === option.id}
                    onClick={() => onConvergenceDepthChange(option.id)}
                    title={option.detail}
                  >
                    <Icon size={14} aria-hidden="true" />
                    <span>{option.label}</span>
                  </button>
                );
              })}
            </div>
          </div>
        ) : null}
        {showDiscussionTuning ? (
          <div className="discussion-tuning" aria-label="开放讨论参数">
            <div className="speech-depth-control" aria-label="发言强度">
              {SPEECH_DEPTH_OPTIONS.map((option) => {
                const Icon = option.Icon;
                return (
                  <button
                    key={option.id}
                    className={speechDepth === option.id ? "speech-depth-button is-active" : "speech-depth-button"}
                    type="button"
                    aria-pressed={speechDepth === option.id}
                    onClick={() => onSpeechDepthChange(option.id)}
                    title={option.detail}
                  >
                    <Icon size={14} aria-hidden="true" />
                    <span>{option.label}</span>
                  </button>
                );
              })}
            </div>
            <div className="round-limit-control" aria-label="轮次上限">
              <ListEnd size={14} aria-hidden="true" />
              {ROUND_LIMIT_OPTIONS.map((limit) => (
                <button
                  key={limit}
                  className={discussionRoundLimit === limit ? "round-limit-button is-active" : "round-limit-button"}
                  type="button"
                  aria-pressed={discussionRoundLimit === limit}
                  onClick={() => onDiscussionRoundLimitChange(limit)}
                  title={`${limit} 轮上限`}
                >
                  {limit}
                </button>
              ))}
            </div>
          </div>
        ) : null}
        {showParticipants ? (
          <div className="participant-select" aria-label="参与模型" ref={participantSelectRef}>
            <button
              type="button"
              className={participantsOpen ? "participant-trigger is-open" : "participant-trigger"}
              aria-haspopup="listbox"
              aria-expanded={participantsOpen}
              onClick={() => setParticipantsOpen((open) => !open)}
            >
              <Bot size={13} aria-hidden="true" />
              <span>参与模型</span>
              <strong>{allParticipantsSelected ? "全部" : `${participantSelectedCount} 个`}</strong>
              <ChevronDown size={13} aria-hidden="true" />
            </button>
            {participantsOpen ? (
              <div className="participant-menu" role="listbox" aria-label="选择参与讨论的模型" ref={participantMenuRef}>
                <div className="participant-menu-head">
                  <small>{participantSelectedCount}/{models.length}（留空=全部 · 最多取前 4 个）</small>
                  <button
                    type="button"
                    className="participant-all"
                    onClick={() => onParticipantsChange(allParticipantsSelected ? [] : models.map((model) => model.model_id))}
                  >
                    {allParticipantsSelected ? "清空" : "全选"}
                  </button>
                </div>
                <div className="participant-menu-list">
                  {models.length === 0 ? <span className="participant-empty">暂无可用模型</span> : null}
                  {models.map((model) => {
                    const active = participantIds.includes(model.model_id);
                    return (
                      <button
                        key={model.model_id}
                        type="button"
                        role="option"
                        aria-selected={active}
                        className={active ? "participant-option is-active" : "participant-option"}
                        onClick={() =>
                          onParticipantsChange(
                            active ? participantIds.filter((id) => id !== model.model_id) : [...participantIds, model.model_id]
                          )
                        }
                        title={model.model_name}
                      >
                        <span className="participant-check" aria-hidden="true">{active ? "✓" : ""}</span>
                        <span className="participant-option-name">{model.display_name}</span>
                        <small>{model.version_label}</small>
                      </button>
                    );
                  })}
                </div>
              </div>
            ) : null}
          </div>
        ) : null}
      </div>
      {showImageTuning ? (
        <div className="image-generation-config" aria-label="图像生成参数">
          <div className="image-config-head">
            <div>
              <span>Seedream 参数</span>
              <strong>{imageModeSummary(referenceImageCount, imageGenerationMode)}</strong>
            </div>
            <small>{referenceImageCount > 14 ? "将只发送前 14 张参考图" : referenceImageCount > 0 ? `${referenceImageCount} 张参考图随本轮发送` : "无参考图时按文生图执行"}</small>
          </div>
          <div className="image-config-grid">
            <label className="input-label" htmlFor="composer-image-model">
              图像模型
              <select
                id="composer-image-model"
                name="composer-image-model"
                value={activeImageModel?.image_model_id ?? ""}
                disabled={imageModelOptions.length === 0}
                onChange={(event) => onImageModelChange(event.target.value)}
              >
                {imageModelOptions.length === 0 ? <option value="">未配置可用图像模型</option> : null}
                {imageModelOptions.map((option) => (
                  <option key={option.image_model_id} value={option.image_model_id}>
                    {option.display_name}
                  </option>
                ))}
              </select>
            </label>
            <label className="input-label" htmlFor="composer-image-mode">
              生成方式
              <select
                id="composer-image-mode"
                name="composer-image-mode"
                value={imageGenerationMode}
                onChange={(event) => {
                  const nextMode = event.target.value as ImageGenerationMode;
                  onImageGenerationModeChange(nextMode);
                  if (nextMode === "sequence" && imageCount < 2) {
                    onImageCountChange(groupCountOptions[0] ?? 2);
                  }
                }}
              >
                <option value="single">生成单张图</option>
                <option value="sequence" disabled={!activeImageModel?.supports_batch}>生成一组图</option>
              </select>
            </label>
            <label className="input-label" htmlFor="composer-image-size">
              尺寸
              <select id="composer-image-size" name="composer-image-size" value={imageSize} onChange={(event) => onImageSizeChange(event.target.value)}>
                {imageSizes.map((size) => (
                  <option key={size} value={size}>
                    {sizeLabel(size)}
                  </option>
                ))}
              </select>
            </label>
            {imageGenerationMode === "sequence" ? (
              <label className="input-label" htmlFor="composer-image-count">
                组图上限
                <select id="composer-image-count" name="composer-image-count" value={selectedGroupCount} onChange={(event) => onImageCountChange(Number(event.target.value))}>
                  {groupCountOptions.map((count) => (
                    <option key={count} value={count}>
                      最多 {count} 张
                    </option>
                  ))}
                </select>
              </label>
            ) : null}
            <label className="input-label" htmlFor="composer-image-format">
              文件格式
              <select
                id="composer-image-format"
                name="composer-image-format"
                value={imageOutputFormat}
                onChange={(event) => onImageOutputFormatChange(event.target.value as ImageOutputFormat)}
              >
                {imageOutputFormats.map((format) => (
                  <option key={format} value={format}>
                    {format.toUpperCase()}
                  </option>
                ))}
              </select>
            </label>
            <label className="input-label" htmlFor="composer-image-return">
              返回方式
              <select
                id="composer-image-return"
                name="composer-image-return"
                value={imageReturnFormat}
                onChange={(event) => onImageReturnFormatChange(event.target.value as ImageReturnFormat)}
              >
                {imageReturnFormats.map((format) => (
                  <option key={format} value={format}>
                    {format === "b64_json" ? "本地保存" : "链接转存"}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <div className="image-config-toggles">
            <label className={activeImageModel?.supports_web_search ? "image-toggle" : "image-toggle is-disabled"}>
              <input
                type="checkbox"
                checked={Boolean(imageWebSearch && activeImageModel?.supports_web_search)}
                disabled={!activeImageModel?.supports_web_search}
                onChange={(event) => onImageWebSearchChange(event.target.checked)}
              />
              <span>
                <strong>联网取材</strong>
                <small>官方 web_search 工具</small>
              </span>
            </label>
            <label className={activeImageModel?.supports_watermark ? "image-toggle" : "image-toggle is-disabled"}>
              <input
                type="checkbox"
                checked={Boolean(imageWatermark && activeImageModel?.supports_watermark)}
                disabled={!activeImageModel?.supports_watermark}
                onChange={(event) => onImageWatermarkChange(event.target.checked)}
              />
              <span>
                <strong>保留水印</strong>
                <small>关闭时请求无水印输出</small>
              </span>
            </label>
          </div>
        </div>
      ) : null}
      <div className="input-row">
        <div className={mentions.length > 0 ? "input-composer has-mentions" : "input-composer"} onClick={() => inputRef.current?.focus()}>
          <button
            className="composer-upload-button"
            type="button"
            aria-label="上传材料"
            title="上传材料"
            onClick={(event) => {
              event.stopPropagation();
              fileInputRef.current?.click();
            }}
          >
            <Paperclip size={15} aria-hidden="true" />
          </button>
          <input
            ref={fileInputRef}
            className="composer-file-input"
            name="chat-research-file"
            type="file"
            multiple
            accept={SUPPORTED_UPLOAD_ACCEPT}
            onChange={handleFileChange}
          />
          {mentions.length > 0 ? (
            <div className="mention-chip-list in-composer" aria-live="polite">
              {mentions.map((mention) => (
                <span className={`mention-chip mention-${mention.kind}`} key={mention.id}>
                  <strong>{mention.label}</strong>
                  <button className="icon-button small" type="button" aria-label={`移除 ${mention.label}`} onClick={() => onMentionRemove(mention.id)}>
                    <X size={12} aria-hidden="true" />
                  </button>
                </span>
              ))}
            </div>
          ) : null}
          <textarea
            ref={inputRef}
            id="chat-input"
            name="chat-input"
            value={value}
            placeholder={mentions.length > 0 ? "继续输入问题..." : "粘贴问题、材料片段或分析目标..."}
            rows={4}
            autoComplete="off"
            onChange={(event) => onChange(event.target.value)}
            onKeyDown={(event) => {
              if (event.key !== "Enter" || event.nativeEvent.isComposing) {
                return;
              }
              if (event.ctrlKey || event.metaKey || event.shiftKey) {
                return;
              }
              event.preventDefault();
              onSubmit();
            }}
          />
        </div>
        <div className="send-stack">
          <label className={personalizationEnabled ? "composer-personalization-toggle is-active" : "composer-personalization-toggle"} title="将“我的”里的语气偏好和自定义指令写入本轮上下文">
            <input
              type="checkbox"
              checked={personalizationEnabled}
              onChange={(event) => onPersonalizationEnabledChange(event.target.checked)}
            />
            <UserRound size={13} aria-hidden="true" />
            <span>个性化</span>
          </label>
          <button className="primary-action send-button" type="button" ref={sendButtonRef} onClick={handleSend} disabled={isSending || value.trim().length === 0}>
            <SendHorizontal size={17} aria-hidden="true" />
            发送
          </button>
          {isSending ? (
            <button className="text-button stop-button" type="button" onClick={onStop}>
              <Square size={13} aria-hidden="true" />
              停止
            </button>
          ) : null}
        </div>
      </div>
    </section>
  );
}

function statusLabel(status: string) {
  if (status === "done") {
    return "已解析";
  }
  if (status === "failed") {
    return "解析失败";
  }
  if (status === "parsing") {
    return "解析中";
  }
  return "待解析";
}

function imageModeSummary(referenceImageCount: number, mode: ImageGenerationMode) {
  const source = referenceImageCount === 0 ? "文生图" : referenceImageCount === 1 ? "单图参考" : "多图参考";
  return `${source} · ${mode === "sequence" ? "组图" : "单张"}`;
}

function sizeLabel(size: string) {
  if (/^\d+x\d+$/i.test(size)) {
    return size.replace("x", " × ");
  }
  return size;
}

function MentionSelector({ models, mentions, onPick }: { models: ModelConfig[]; mentions: MentionTarget[]; onPick: (target: MentionTarget) => void }) {
  const selectedIds = new Set(mentions.map((mention) => mention.id));
  return (
    <div className="mention-selector" role="listbox" aria-label="可艾特模型">
      <button
        className={selectedIds.has("__all__") ? "mention-option is-selected" : "mention-option"}
        type="button"
        onClick={() => onPick({ id: "__all__", label: "全部可用模型", alias: "全部模型", kind: "all" })}
      >
        全部可用模型
      </button>
      {models.map((model) => (
        <button
          key={model.model_id}
          className={selectedIds.has(model.model_id) ? "mention-option is-selected" : "mention-option"}
          type="button"
          onClick={() =>
            onPick({
              id: model.model_id,
              label: model.display_name,
              alias: model.aliases[0] ?? model.display_name,
              kind: "model"
            })
          }
        >
          <span>{model.display_name}</span>
          <small>{model.version_label}</small>
        </button>
      ))}
    </div>
  );
}

function hasMentionCue(value: string) {
  return /(?:@|＠|艾特)\s*[\w.\-\u4e00-\u9fff]*$/i.test(value);
}

function removeMentionCue(value: string) {
  return value.replace(/(?:@|＠|艾特)\s*[\w.\-\u4e00-\u9fff]*$/i, "").trimEnd();
}
