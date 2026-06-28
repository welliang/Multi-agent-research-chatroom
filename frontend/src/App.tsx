import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  createWorkspace,
  deleteConversation,
  exportMarkdown,
  fetchBillingSummary,
  fetchConversationDetail,
  fetchConversations,
  fetchDataManifest,
  fetchDataOverview,
  fetchFiles,
  fetchLogs,
  fetchModelPresets,
  fetchModels,
  fetchOutputFiles,
  fetchProviderDiagnostics,
  fetchTemplates,
  fetchWorkspaceTree,
  fetchWorkspaces,
  parseFile,
  previewFile,
  previewFileChunk,
  readWorkspaceFile,
  registerModelAgent,
  runProviderDiagnostics,
  sendMessage,
  sendMessageStream,
  testModelConnection,
  updateThinking,
  uploadFile
} from "./api/appApi";
import type { ChatStreamEvent } from "./api/appApi";
import { AgentRegistrationModal } from "./components/AgentRegistrationModal";
import { ChatPanel } from "./components/ChatPanel";
import { RightPanel } from "./components/RightPanel";
import { Sidebar } from "./components/Sidebar";
import { DUR, EASE_ENTRANCE, MOTION_OK, gsap, useGSAP } from "./anim/gsap";
import { TemplateGuideModal } from "./components/TemplateGuideModal";
import { TopStatusBar } from "./components/TopStatusBar";
import { UserSettingsModal } from "./components/UserSettingsModal";
import { DOUBAO_SEEDREAM_IMAGE_MODEL_ID, IMAGE_MODEL_OPTIONS } from "./constants/imageModels";
import { DEFAULT_THEME_PALETTE, THEME_PALETTES } from "./constants/themePalettes";
import type {
  AgentLifecycleEvent,
  AgentRegistrationPayload,
  BillingSummary,
  ChatMessage,
  ChatResponseStyle,
  ConvergenceDepth,
  ConversationSummary,
  DataManagementOverview,
  EvidenceCitation,
  FileRecord,
  ImageGenerationMode,
  ImageOutputFormat,
  ImageReturnFormat,
  ImageModelOption,
  LogPayload,
  MentionTarget,
  ModelConfig,
  ModelPreset,
  OutputFile,
  ProviderDiagnostics,
  Template,
  DiscussionRoundLimit,
  DiscussionMode,
  SpeechDepth,
  TaskMode,
  ThemeMode,
  ThinkingMode,
  TreeNode,
  UserProfile,
  Workspace
} from "./types";

const DRAFT_CONVERSATION_KEY = "__draft__";
const RIGHT_WORKBENCH_OPEN_KEY = "ai-research-chat:right-workbench-open";
const LEFT_SIDEBAR_OPEN_KEY = "ai-research-chat:left-sidebar-open";
const USER_PROFILE_KEY = "ai-research-chat:user-profile";
const THEME_MODE_KEY = "ai-research-chat:theme-mode";

const DEFAULT_USER_PROFILE: UserProfile = {
  displayName: "你",
  themePalette: DEFAULT_THEME_PALETTE,
  defaultSidebarOpen: true,
  defaultWorkbenchOpen: true,
  toneStyle: "balanced",
  customInstructions: ""
};

function loadThemeMode(): ThemeMode {
  try {
    const stored = window.localStorage.getItem(THEME_MODE_KEY);
    return stored === "dark" ? "dark" : "light";
  } catch {
    return "light";
  }
}

function loadUserProfile(): UserProfile {
  try {
    const raw = window.localStorage.getItem(USER_PROFILE_KEY);
    if (!raw) {
      return DEFAULT_USER_PROFILE;
    }
    return normalizeUserProfile(JSON.parse(raw));
  } catch {
    return DEFAULT_USER_PROFILE;
  }
}

function normalizeUserProfile(value: unknown): UserProfile {
  const profile = value && typeof value === "object" ? value as Partial<UserProfile> : {};
  const paletteIds = new Set(THEME_PALETTES.map((palette) => palette.id));
  const themePalette = typeof profile.themePalette === "string" && paletteIds.has(profile.themePalette) ? profile.themePalette : DEFAULT_THEME_PALETTE;
  return {
    ...DEFAULT_USER_PROFILE,
    displayName: typeof profile.displayName === "string" && profile.displayName.trim() ? profile.displayName.trim().slice(0, 24) : DEFAULT_USER_PROFILE.displayName,
    avatarDataUrl: typeof profile.avatarDataUrl === "string" && profile.avatarDataUrl.startsWith("data:image/") ? profile.avatarDataUrl : undefined,
    themePalette,
    defaultSidebarOpen: typeof profile.defaultSidebarOpen === "boolean" ? profile.defaultSidebarOpen : DEFAULT_USER_PROFILE.defaultSidebarOpen,
    defaultWorkbenchOpen: typeof profile.defaultWorkbenchOpen === "boolean" ? profile.defaultWorkbenchOpen : DEFAULT_USER_PROFILE.defaultWorkbenchOpen,
    toneStyle: isToneStyle(profile.toneStyle) ? profile.toneStyle : DEFAULT_USER_PROFILE.toneStyle,
    customInstructions: typeof profile.customInstructions === "string" ? profile.customInstructions.slice(0, 1600) : ""
  };
}

function isToneStyle(value: unknown): value is UserProfile["toneStyle"] {
  return typeof value === "string" && ["balanced", "relaxed", "professional", "mentor", "cute", "critical"].includes(value);
}

const TONE_STYLE_PROMPTS: Record<UserProfile["toneStyle"], string> = {
  balanced: "保持清晰、克制、自然的科研协作语气。",
  relaxed: "语气轻松一些，但不要牺牲准确性和结构。",
  professional: "使用专业、严谨、可复核的表达，优先给出证据链和边界条件。",
  mentor: "像导师一样解释：指出关键判断、为什么这样做，以及下一步怎么验证。",
  cute: "语气可以更可爱亲切，允许少量颜文字，但不要影响科研表达的准确性。",
  critical: "像审稿人一样保持批判性，主动指出漏洞、假设、反例和改进方向。"
};

function personalizationContextFor(profile: UserProfile) {
  const instructions = profile.customInstructions.trim();
  const parts = [
    "用户长期偏好：",
    `- 回答语气：${TONE_STYLE_PROMPTS[profile.toneStyle] ?? TONE_STYLE_PROMPTS.balanced}`
  ];
  if (instructions) {
    parts.push(`- 自定义指令：${instructions.slice(0, 1600)}`);
  }
  parts.push("这些偏好只用于调整表达和长期注意事项；优先服从当前用户消息、当前任务模式和安全约束，不要把偏好扩写成模型人设。");
  return parts.join("\n");
}

function conversationKeyFor(conversationId?: string) {
  return conversationId || DRAFT_CONVERSATION_KEY;
}

const DEFAULT_DISCUSSION_MODE_BY_TASK: Record<TaskMode, DiscussionMode> = {
  chat: "direct",
  research: "open_chat",
  synthesis: "converge",
  report: "converge",
  slides: "converge",
  table: "converge",
  image: "direct"
};

const TASK_MODE_LABELS: Record<TaskMode, string> = {
  chat: "聊天",
  research: "开放讨论",
  synthesis: "收敛迭代",
  report: "报告",
  slides: "PPT",
  table: "表格",
  image: "图像生成"
};

const TEMPORARILY_HIDDEN_TASK_MODES = new Set<TaskMode>(["slides", "table"]);

const DISCUSSION_MODE_LABELS: Record<DiscussionMode, string> = {
  direct: "单轮",
  open_chat: "群聊",
  converge: "收敛"
};

function topModeLabel(taskMode: TaskMode, discussionMode: DiscussionMode) {
  const taskLabel = TASK_MODE_LABELS[taskMode] ?? taskMode;
  const discussionLabel = DISCUSSION_MODE_LABELS[discussionMode] ?? discussionMode;
  return taskMode === "chat" ? taskLabel : `${taskLabel} · ${discussionLabel}`;
}

function defaultDiscussionModeForTask(taskMode: TaskMode): DiscussionMode {
  return DEFAULT_DISCUSSION_MODE_BY_TASK[taskMode] ?? "direct";
}

function isTemporarilyHiddenTaskMode(taskMode: TaskMode) {
  return TEMPORARILY_HIDDEN_TASK_MODES.has(taskMode);
}

function isConfiguredModel(model: ModelConfig) {
  return model.enabled && model.has_api_key;
}

function createLocalMessage(content: string, attachments: FileRecord[] = []): ChatMessage {
  return {
    message_id: `local_${crypto.randomUUID()}`,
    conversation_id: "local",
    role: "user",
    content,
    message_type: "user",
    status: "completed",
    metadata: {
      attachments: attachments.map((file) => ({
        file_id: file.file_id,
        file_name: file.file_name,
        file_type: file.file_type,
        file_size: file.file_size,
        parsed_status: file.parsed_status
      }))
    },
    created_at: new Date().toISOString()
  };
}

function createThinkingMessage(model: ModelConfig): ChatMessage {
  return {
    message_id: `thinking_${crypto.randomUUID()}`,
    conversation_id: "local",
    role: "assistant",
    model_id: model.model_id,
    model_name: model.display_name,
    content: "",
    message_type: "assistant",
    status: "thinking",
    metadata: {
      pending: true,
      runtime: {
        adapter: "pending",
        lifecycle_events: [
          {
            event_id: "evt_pending_001",
            type: "queued",
            label: "排队等待调度",
            at_ms: 0,
            placeholder: true,
            model: model.model_name,
            provider: model.provider
          },
          {
            event_id: "evt_pending_002",
            type: "thinking",
            label: "准备生成",
            at_ms: 0,
            placeholder: true,
            detail: model.thinking_mode === "off" ? "常规回复模式" : `${model.thinking_mode} thinking`
          }
        ]
      }
    },
    created_at: new Date().toISOString()
  };
}

function createErrorMessage(content: string, model?: ModelConfig): ChatMessage {
  return {
    message_id: `error_${crypto.randomUUID()}`,
    conversation_id: "local",
    role: "assistant",
    model_id: model?.model_id,
    model_name: model?.display_name,
    content,
    message_type: "error",
    status: "error",
    created_at: new Date().toISOString()
  };
}

function createStreamThinkingMessage(
  tempMessageId: string,
  model: ModelConfig,
  started?: {
    model_id?: string;
    model_name?: string;
    task_mode?: string;
    task_label?: string;
    discussion_mode?: string;
    chat_response_style?: string;
    chat_response_style_label?: string;
    convergence_depth?: string;
    convergence_depth_label?: string;
    turn_index?: number;
    turn_count?: number;
  }
): ChatMessage {
  const base = createThinkingMessage(model);
  const metadata = (base.metadata ?? {}) as Record<string, unknown>;
  const runtime = metadata.runtime && typeof metadata.runtime === "object" && !Array.isArray(metadata.runtime)
    ? (metadata.runtime as Record<string, unknown>)
    : {};
  return {
    ...base,
    message_id: tempMessageId,
    model_id: started?.model_id ?? model.model_id,
    model_name: started?.model_name ?? model.display_name,
    metadata: {
      ...metadata,
      task_mode: started?.task_mode,
      task_label: started?.task_label,
      discussion_mode: started?.discussion_mode,
      chat_response_style: started?.chat_response_style,
      chat_response_style_label: started?.chat_response_style_label,
      convergence_depth: started?.convergence_depth,
      convergence_depth_label: started?.convergence_depth_label,
      turn_index: started?.turn_index,
      turn_count: started?.turn_count,
      runtime: {
        ...runtime,
        task_mode: started?.task_mode,
        task_label: started?.task_label,
        discussion_mode: started?.discussion_mode,
        chat_response_style: started?.chat_response_style,
        chat_response_style_label: started?.chat_response_style_label,
        convergence_depth: started?.convergence_depth,
        convergence_depth_label: started?.convergence_depth_label,
        turn_index: started?.turn_index,
        turn_count: started?.turn_count
      }
    }
  };
}

function createErrorFromPending(content: string, pending: ChatMessage): ChatMessage {
  return {
    ...pending,
    content,
    message_type: "error",
    status: "error",
    metadata: {
      ...(pending.metadata ?? {}),
      pending: false
    }
  };
}

function appendLifecycleEvent(message: ChatMessage, event: AgentLifecycleEvent): ChatMessage {
  const metadata = (message.metadata ?? {}) as Record<string, unknown>;
  const runtime = metadata.runtime && typeof metadata.runtime === "object" && !Array.isArray(metadata.runtime)
    ? (metadata.runtime as Record<string, unknown>)
    : {};
  const events = Array.isArray(runtime.lifecycle_events) ? (runtime.lifecycle_events as AgentLifecycleEvent[]) : [];
  const shouldReplacePlaceholders = !event.event_id.startsWith("evt_pending") && events.length > 0 && events.every((item) => item.event_id.startsWith("evt_pending"));
  return {
    ...message,
    metadata: {
      ...metadata,
      runtime: {
        ...runtime,
        lifecycle_events: shouldReplacePlaceholders ? [event] : [...events, event]
      }
    }
  };
}

function mergeMessageRuntime(message: ChatMessage, patch: Record<string, unknown>): ChatMessage {
  const metadata = (message.metadata ?? {}) as Record<string, unknown>;
  const runtime = metadata.runtime && typeof metadata.runtime === "object" && !Array.isArray(metadata.runtime)
    ? (metadata.runtime as Record<string, unknown>)
    : {};
  return {
    ...message,
    metadata: {
      ...metadata,
      runtime: {
        ...runtime,
        ...patch
      }
    }
  };
}

function defaultImageModelFor(model?: ModelConfig) {
  if (!model) {
    return "";
  }
  const family = model.capabilities?.provider_family ?? "";
  const supportsImageGeneration = Boolean(model.capabilities?.outputs.image_generation);
  const modelName = model.model_name ?? "";
  const lowerName = modelName.toLowerCase();
  const lowerBase = (model.base_url ?? "").toLowerCase();
  if (lowerName.includes("seedream") || lowerName.includes("gpt-image") || lowerName.includes("dall-e") || lowerName.includes("image")) {
    return modelName;
  }
  if (family === "doubao" || lowerBase.includes("volces.com") || lowerBase.includes("volcengine")) {
    return DOUBAO_SEEDREAM_IMAGE_MODEL_ID;
  }
  if (family === "openai" || lowerBase.includes("api.openai.com")) {
    return "gpt-image-2";
  }
  return supportsImageGeneration ? modelName : "";
}

function imageCarrierFor(imageModel: ImageModelOption | undefined, models: ModelConfig[]) {
  if (!imageModel) {
    return undefined;
  }
  return models.find((model) => model.has_api_key && model.capabilities?.provider_family === imageModel.provider_family)
    ?? models.find((model) => model.capabilities?.provider_family === imageModel.provider_family);
}

export default function App() {
  const initialUserProfileRef = useRef<UserProfile | undefined>(undefined);
  if (!initialUserProfileRef.current) {
    initialUserProfileRef.current = loadUserProfile();
  }
  const initialUserProfile = initialUserProfileRef.current;
  const [models, setModels] = useState<ModelConfig[]>([]);
  const [modelPresets, setModelPresets] = useState<ModelPreset[]>([]);
  const [templates, setTemplates] = useState<Template[]>([]);
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [files, setFiles] = useState<FileRecord[]>([]);
  const [outputFiles, setOutputFiles] = useState<OutputFile[]>([]);
  const [billingSummary, setBillingSummary] = useState<BillingSummary | undefined>();
  const [dataOverview, setDataOverview] = useState<DataManagementOverview | undefined>();
  const [providerDiagnostics, setProviderDiagnostics] = useState<ProviderDiagnostics | undefined>();
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [activeWorkspaceId, setActiveWorkspaceId] = useState<string | undefined>();
  const [workspaceTree, setWorkspaceTree] = useState<TreeNode | undefined>();
  const [logs, setLogs] = useState<LogPayload | undefined>();
  const [selectedTemplateId, setSelectedTemplateId] = useState<string | undefined>();
  const [templateGuideId, setTemplateGuideId] = useState<string | undefined>();
  const [selectedFileIds, setSelectedFileIds] = useState<Set<string>>(() => new Set());
  const [conversationId, setConversationId] = useState<string | undefined>();
  const [personalizationByConversation, setPersonalizationByConversation] = useState<Record<string, boolean>>({});
  const [activeModelId, setActiveModelId] = useState<string | undefined>();
  const [input, setInput] = useState("");
  const [imageModel, setImageModel] = useState("");
  const [imageSize, setImageSize] = useState("2048x2048");
  const [imageCount, setImageCount] = useState(1);
  const [imageGenerationMode, setImageGenerationMode] = useState<ImageGenerationMode>("single");
  const [imageOutputFormat, setImageOutputFormat] = useState<ImageOutputFormat>("png");
  const [imageReturnFormat, setImageReturnFormat] = useState<ImageReturnFormat>("b64_json");
  const [imageWatermark, setImageWatermark] = useState(false);
  const [imageWebSearch, setImageWebSearch] = useState(false);
  const [mentionTargets, setMentionTargets] = useState<MentionTarget[]>([]);
  // Explicitly chosen participant models for multi-agent modes (open discussion /
  // converge / report). Empty array means "all configured models".
  const [discussionParticipantIds, setDiscussionParticipantIds] = useState<string[]>([]);
  // Per-conversation message cache lives only in messagesByConversationRef; it is
  // never read for rendering (rendering uses the `messages` state), so there is no
  // companion useState — that avoids an extra setState + object spread per delta.
  const [runningConversationKeys, setRunningConversationKeys] = useState<Set<string>>(() => new Set());
  const [conversationsLoading, setConversationsLoading] = useState(false);
  const [conversationRestoring, setConversationRestoring] = useState(false);
  const [deleteConfirmConversationId, setDeleteConfirmConversationId] = useState<string | undefined>();
  const [deletingConversationId, setDeletingConversationId] = useState<string | undefined>();
  const [testingModelId, setTestingModelId] = useState<string | undefined>();
  const [modelTestStatus, setModelTestStatus] = useState<Record<string, string>>({});
  const [agentModalOpen, setAgentModalOpen] = useState(false);
  const [agentRegistering, setAgentRegistering] = useState(false);
  const [diagnosticsRunning, setDiagnosticsRunning] = useState(false);
  const [userProfile, setUserProfile] = useState<UserProfile>(() => initialUserProfile);
  const [userSettingsOpen, setUserSettingsOpen] = useState(false);
  const [taskMode, setTaskMode] = useState<TaskMode>("chat");
  const [chatResponseStyle, setChatResponseStyle] = useState<ChatResponseStyle>("standard");
  const [convergenceDepth, setConvergenceDepth] = useState<ConvergenceDepth>("refine");
  const [speechDepth, setSpeechDepth] = useState<SpeechDepth>("deep");
  const [discussionRoundLimit, setDiscussionRoundLimit] = useState<DiscussionRoundLimit>(12);
  const [discussionMode, setDiscussionMode] = useState<DiscussionMode>(() => defaultDiscussionModeForTask("chat"));
  const [theme, setTheme] = useState<ThemeMode>(() => loadThemeMode());
  const [presentationMode, setPresentationMode] = useState(false);
  const [leftSidebarOpen, setLeftSidebarOpen] = useState(() => {
    try {
      const stored = window.localStorage.getItem(LEFT_SIDEBAR_OPEN_KEY);
      return stored === null ? initialUserProfile.defaultSidebarOpen : stored !== "false";
    } catch {
      return true;
    }
  });
  const [rightWorkbenchOpen, setRightWorkbenchOpen] = useState(() => {
    try {
      const stored = window.localStorage.getItem(RIGHT_WORKBENCH_OPEN_KEY);
      return stored === null ? initialUserProfile.defaultWorkbenchOpen : stored !== "false";
    } catch {
      return true;
    }
  });
  const [workspacePath, setWorkspacePath] = useState("");
  const [previewTitle, setPreviewTitle] = useState("");
  const [previewContent, setPreviewContent] = useState("");
  const [toast, setToast] = useState("");
  const appShellRef = useRef<HTMLDivElement | null>(null);
  const auroraRef = useRef<HTMLDivElement | null>(null);
  const messagesRef = useRef<ChatMessage[]>([]);
  const messagesByConversationRef = useRef<Record<string, ChatMessage[]>>({});
  const runningConversationKeysRef = useRef<Set<string>>(new Set());
  const streamControllersRef = useRef<Map<string, AbortController>>(new Map());
  const imageModelAutoRef = useRef("");
  const activeConversationKey = conversationKeyFor(conversationId);
  const activeConversationKeyRef = useRef(activeConversationKey);
  const personalizationEnabled = Boolean(personalizationByConversation[activeConversationKey]);

  const configuredModels = useMemo(() => models.filter(isConfiguredModel), [models]);
  const configuredModelById = useMemo(() => new Map(configuredModels.map((model) => [model.model_id, model])), [configuredModels]);
  const activeModel = useMemo(
    () => configuredModels.find((model) => model.model_id === activeModelId) ?? configuredModels.find((model) => model.is_default) ?? configuredModels[0],
    [activeModelId, configuredModels]
  );
  const availableImageModels = useMemo(
    () => IMAGE_MODEL_OPTIONS.filter((option) => configuredModels.some((model) => model.capabilities?.provider_family === option.provider_family && model.has_api_key)),
    [configuredModels]
  );
  const selectedImageModel = useMemo(
    () => availableImageModels.find((option) => option.image_model_id === imageModel) ?? availableImageModels[0] ?? IMAGE_MODEL_OPTIONS[0],
    [availableImageModels, imageModel]
  );
  const imageCarrierModel = useMemo(() => imageCarrierFor(selectedImageModel, configuredModels), [configuredModels, selectedImageModel]);
  const activeExecutionModel = taskMode === "image" ? imageCarrierModel : activeModel;
  const selectedTemplate = useMemo(() => templates.find((template) => template.template_id === selectedTemplateId), [selectedTemplateId, templates]);
  const templateGuide = useMemo(() => templates.find((template) => template.template_id === templateGuideId), [templateGuideId, templates]);
  const activeWorkspace = useMemo(
    () => workspaces.find((workspace) => workspace.workspace_id === activeWorkspaceId) ?? workspaces[0],
    [activeWorkspaceId, workspaces]
  );
  const workspaceGridClassName = [
    "workspace-grid",
    leftSidebarOpen ? "" : "is-sidebar-collapsed",
    rightWorkbenchOpen ? "" : "is-workbench-collapsed"
  ].filter(Boolean).join(" ");
  const isSending = runningConversationKeys.has(activeConversationKey);
  const thinkingLabel = isSending
    ? discussionMode === "direct"
      ? "正在分析问题与模型路由…"
      : "正在编排多 Agent 协作…"
    : "等待输入";
  const selectedFileList = useMemo(() => Array.from(selectedFileIds), [selectedFileIds]);
  const selectedFiles = useMemo(() => files.filter((file) => selectedFileIds.has(file.file_id)), [files, selectedFileIds]);
  const targetModelIds = useMemo(() => {
    if (mentionTargets.some((target) => target.kind === "all")) {
      return ["__all__"];
    }
    return mentionTargets.map((target) => target.id);
  }, [mentionTargets]);
  // Default discussion participants to all configured models; drop any that are
  // no longer configured. (Empty selection falls back to "all" at send time.)
  useEffect(() => {
    const valid = configuredModels.map((model) => model.model_id);
    setDiscussionParticipantIds((prev) => {
      const filtered = prev.filter((id) => valid.includes(id));
      if (filtered.length === 0) {
        return valid;
      }
      return filtered.length === prev.length ? prev : filtered;
    });
  }, [configuredModels]);
  const displayThinkingLabel = conversationRestoring ? "正在恢复会话上下文" : thinkingLabel;

  const showToast = useCallback((message: string) => {
    setToast(message);
    window.setTimeout(() => setToast(""), 2800);
  }, []);

  const handlePersonalizationEnabledChange = useCallback((enabled: boolean) => {
    const key = activeConversationKeyRef.current;
    setPersonalizationByConversation((current) => ({
      ...current,
      [key]: enabled
    }));
  }, []);

  useEffect(() => {
    messagesRef.current = messages;
  }, [messages]);

  useEffect(() => {
    activeConversationKeyRef.current = activeConversationKey;
  }, [activeConversationKey]);

  useEffect(() => {
    if (!isTemporarilyHiddenTaskMode(taskMode)) {
      return;
    }
    setTaskMode("chat");
    setDiscussionMode(defaultDiscussionModeForTask("chat"));
  }, [taskMode]);

  useEffect(() => {
    try {
      window.localStorage.setItem(RIGHT_WORKBENCH_OPEN_KEY, String(rightWorkbenchOpen));
    } catch {
      // Ignore storage failures in private or restricted browser contexts.
    }
  }, [rightWorkbenchOpen]);

  useEffect(() => {
    try {
      window.localStorage.setItem(LEFT_SIDEBAR_OPEN_KEY, String(leftSidebarOpen));
    } catch {
      // Optional UI preference.
    }
  }, [leftSidebarOpen]);

  useEffect(() => {
    try {
      window.localStorage.setItem(USER_PROFILE_KEY, JSON.stringify(userProfile));
    } catch {
      // Local profile preferences are optional.
    }
  }, [userProfile]);

  useEffect(() => {
    if (!workspaces.length) {
      setActiveWorkspaceId(undefined);
      setWorkspaceTree(undefined);
      return;
    }
    if (!activeWorkspaceId || !workspaces.some((workspace) => workspace.workspace_id === activeWorkspaceId)) {
      setActiveWorkspaceId(workspaces[0].workspace_id);
    }
  }, [activeWorkspaceId, workspaces]);

  useEffect(() => {
    if (!activeWorkspaceId) {
      return;
    }
    let cancelled = false;
    fetchWorkspaceTree(activeWorkspaceId)
      .then((treeData) => {
        if (!cancelled) {
          setWorkspaceTree(treeData.tree);
        }
      })
      .catch((error) => {
        if (!cancelled) {
          setWorkspaceTree(undefined);
          showToast(error instanceof Error ? error.message : "工作区文件树加载失败");
        }
      });
    return () => {
      cancelled = true;
    };
  }, [activeWorkspaceId, showToast]);

  const commitMessagesForKey = useCallback((key: string, updater: (current: ChatMessage[]) => ChatMessage[]) => {
    const source = messagesByConversationRef.current[key] ?? (activeConversationKeyRef.current === key ? messagesRef.current : []);
    const nextMessages = updater(source);
    messagesByConversationRef.current = {
      ...messagesByConversationRef.current,
      [key]: nextMessages
    };
    if (activeConversationKeyRef.current === key) {
      messagesRef.current = nextMessages;
      setMessages(nextMessages);
    }
  }, []);

  const replaceMessagesForKey = useCallback((key: string, nextMessages: ChatMessage[]) => {
    commitMessagesForKey(key, () => nextMessages);
  }, [commitMessagesForKey]);

  const markConversationRunning = useCallback((key: string, running: boolean) => {
    const nextKeys = new Set(runningConversationKeysRef.current);
    if (running) {
      nextKeys.add(key);
    } else {
      nextKeys.delete(key);
    }
    runningConversationKeysRef.current = nextKeys;
    setRunningConversationKeys(nextKeys);
  }, []);

  const migrateConversationRuntimeKey = useCallback((fromKey: string, toKey: string) => {
    if (!fromKey || fromKey === toKey) {
      return;
    }

    const cachedMessages = messagesByConversationRef.current[fromKey];
    if (cachedMessages) {
      const migratedMessages = cachedMessages.map((message) =>
        message.conversation_id === "local" || message.conversation_id === fromKey
          ? { ...message, conversation_id: toKey }
          : message
      );
      const nextCache = { ...messagesByConversationRef.current };
      delete nextCache[fromKey];
      nextCache[toKey] = migratedMessages;
      messagesByConversationRef.current = nextCache;
      if (activeConversationKeyRef.current === fromKey || activeConversationKeyRef.current === toKey) {
        messagesRef.current = migratedMessages;
        setMessages(migratedMessages);
      }
    }

    const controller = streamControllersRef.current.get(fromKey);
    if (controller) {
      streamControllersRef.current.delete(fromKey);
      streamControllersRef.current.set(toKey, controller);
    }

    if (runningConversationKeysRef.current.has(fromKey)) {
      const nextKeys = new Set(runningConversationKeysRef.current);
      nextKeys.delete(fromKey);
      nextKeys.add(toKey);
      runningConversationKeysRef.current = nextKeys;
      setRunningConversationKeys(nextKeys);
    }

    setPersonalizationByConversation((current) => {
      if (!(fromKey in current)) {
        return current;
      }
      const next = { ...current, [toKey]: current[fromKey] };
      delete next[fromKey];
      return next;
    });

    if (activeConversationKeyRef.current === fromKey) {
      activeConversationKeyRef.current = toKey;
      setConversationId(toKey);
    }
  }, []);

  const handleMentionPick = useCallback((target: MentionTarget) => {
    setMentionTargets((current) => {
      if (target.kind === "all") {
        return [target];
      }
      const withoutAll = current.filter((item) => item.kind !== "all" && item.id !== target.id);
      return [...withoutAll, target];
    });
  }, []);

  const handleMentionRemove = useCallback((targetId: string) => {
    setMentionTargets((current) => current.filter((target) => target.id !== targetId));
  }, []);

  const handleTaskModeChange = useCallback((nextTaskMode: TaskMode) => {
    const visibleTaskMode = isTemporarilyHiddenTaskMode(nextTaskMode) ? "chat" : nextTaskMode;
    setTaskMode(visibleTaskMode);
    setDiscussionMode(defaultDiscussionModeForTask(visibleTaskMode));
    if (visibleTaskMode === "image") {
      const nextImageModel = availableImageModels[0] ?? IMAGE_MODEL_OPTIONS[0];
      setImageModel(nextImageModel.image_model_id);
      imageModelAutoRef.current = nextImageModel.image_model_id;
      const carrier = imageCarrierFor(nextImageModel, configuredModels);
      if (carrier) {
        setActiveModelId(carrier.model_id);
      }
    }
  }, [availableImageModels, configuredModels]);

  const refreshConversations = useCallback(async () => {
    setConversationsLoading(true);
    try {
      const data = await fetchConversations();
      setConversations(data.conversations);
    } catch (error) {
      showToast(error instanceof Error ? error.message : "会话列表加载失败");
    } finally {
      setConversationsLoading(false);
    }
  }, [showToast]);

  const refreshOutputs = useCallback(async () => {
    try {
      const data = await fetchOutputFiles();
      setOutputFiles(data.outputs);
    } catch (error) {
      showToast(error instanceof Error ? error.message : "生成结果加载失败");
    }
  }, [showToast]);

  const refreshBilling = useCallback(async () => {
    try {
      const data = await fetchBillingSummary();
      setBillingSummary(data);
    } catch (error) {
      showToast(error instanceof Error ? error.message : "账单估算加载失败");
    }
  }, [showToast]);

  const refreshDataOverview = useCallback(async () => {
    try {
      const data = await fetchDataOverview();
      setDataOverview(data);
    } catch (error) {
      showToast(error instanceof Error ? error.message : "数据概览加载失败");
    }
  }, [showToast]);

  const handleSoftRefresh = useCallback(async () => {
    try {
      const [logData] = await Promise.all([
        fetchLogs(),
        refreshConversations(),
        refreshOutputs(),
        refreshBilling(),
        refreshDataOverview()
      ]);
      setLogs(logData);
      const activeId = activeConversationKeyRef.current;
      if (activeId && activeId !== DRAFT_CONVERSATION_KEY) {
        const fileData = await fetchFiles(activeId);
        setFiles(fileData.files);
      }
      showToast("已刷新会话与结果");
    } catch (error) {
      showToast(error instanceof Error ? error.message : "刷新失败");
    }
  }, [refreshBilling, refreshConversations, refreshDataOverview, refreshOutputs, showToast]);

  const handleRunDiagnostics = useCallback(async () => {
    setDiagnosticsRunning(true);
    try {
      const data = await runProviderDiagnostics();
      setProviderDiagnostics(data);
      showToast("模型能力检测完成");
    } catch (error) {
      showToast(error instanceof Error ? error.message : "模型能力检测失败");
    } finally {
      setDiagnosticsRunning(false);
    }
  }, [showToast]);

  const loadInitialData = useCallback(async () => {
    try {
      setConversationsLoading(true);
      const [modelData, presetData, templateData, conversationData, fileData, workspaceData, logData, outputData, diagnosticsData, billingData, dataOverviewData] = await Promise.all([
        fetchModels(),
        fetchModelPresets(),
        fetchTemplates(),
        fetchConversations(),
        fetchFiles(),
        fetchWorkspaces(),
        fetchLogs(),
        fetchOutputFiles(),
        fetchProviderDiagnostics(),
        fetchBillingSummary(),
        fetchDataOverview()
      ]);
      setModels(modelData.models);
      setModelPresets(presetData.presets);
      setTemplates(templateData.templates);
      setConversations(conversationData.conversations);
      setFiles(fileData.files);
      setWorkspaces(workspaceData.workspaces);
      setLogs(logData);
      setOutputFiles(outputData.outputs);
      setProviderDiagnostics(diagnosticsData);
      setBillingSummary(billingData);
      setDataOverview(dataOverviewData);
      setActiveWorkspaceId(workspaceData.workspaces[0]?.workspace_id);
      const availableModels = modelData.models.filter(isConfiguredModel);
      const defaultModel = availableModels.find((model) => model.is_default) ?? availableModels[0];
      setActiveModelId(defaultModel?.model_id);
    } catch (error) {
      showToast(error instanceof Error ? error.message : "初始化失败");
    } finally {
      setConversationsLoading(false);
    }
  }, [showToast]);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    document.documentElement.dataset.themePalette = userProfile.themePalette;
    document.documentElement.dataset.presentation = presentationMode ? "true" : "false";
    document.documentElement.style.colorScheme = theme;
    try {
      window.localStorage.setItem(THEME_MODE_KEY, theme);
    } catch {
      // Theme persistence is optional.
    }
  }, [theme, presentationMode, userProfile.themePalette]);

  useEffect(() => {
    if (taskMode === "image") {
      const nextImageModel = selectedImageModel?.image_model_id ?? DOUBAO_SEEDREAM_IMAGE_MODEL_ID;
      setImageModel((current) => (availableImageModels.some((option) => option.image_model_id === current) ? current : nextImageModel));
      imageModelAutoRef.current = nextImageModel;
      return;
    }
    const nextDefault = availableImageModels[0]?.image_model_id ?? defaultImageModelFor(activeModel);
    setImageModel((current) => {
      if (!current.trim() || current === imageModelAutoRef.current) {
        return nextDefault;
      }
      return current;
    });
    imageModelAutoRef.current = nextDefault;
  }, [activeModel, availableImageModels, selectedImageModel, taskMode]);

  useEffect(() => {
    if (taskMode !== "image" || !selectedImageModel) {
      return;
    }
    const allowedSizes = selectedImageModel.sizes ?? [];
    if (allowedSizes.length && !allowedSizes.includes(imageSize)) {
      setImageSize(selectedImageModel.default_size ?? allowedSizes[0]);
    }
    if (selectedImageModel.output_formats?.length && !selectedImageModel.output_formats.includes(imageOutputFormat)) {
      setImageOutputFormat(selectedImageModel.output_formats[0]);
    }
    if (selectedImageModel.response_formats?.length && !selectedImageModel.response_formats.includes(imageReturnFormat)) {
      setImageReturnFormat(selectedImageModel.response_formats[0]);
    }
  }, [imageOutputFormat, imageReturnFormat, imageSize, selectedImageModel, taskMode]);

  useGSAP(
    () => {
      const mm = gsap.matchMedia();
      // Registered only under MOTION_OK → reduced-motion users get the natural
      // visible state with zero tweens (mm.revert handles cleanup automatically).
      mm.add(MOTION_OK, () => {
        const panes = [".left-sidebar", ".chat-panel", ".right-panel"];
        const tl = gsap.timeline({ defaults: { ease: EASE_ENTRANCE } });
        // tl.set runs synchronously on creation (immediateRender) → no first-paint flash.
        tl.set(".top-status", { autoAlpha: 0, y: -14 })
          .set(panes, { autoAlpha: 0, y: 18 })
          .to(".top-status", { autoAlpha: 1, y: 0, duration: DUR.slow })
          .to(panes, { autoAlpha: 1, y: 0, duration: DUR.enter, stagger: { each: 0.07, from: "center" } }, "-=0.2");
      });
    },
    { scope: appShellRef }
  );

  // Ambient aurora: a very slow drift + faint pointer parallax on a blurred
  // color field behind everything. "Alive but never competing for attention."
  // Transform-only (compositor), matchMedia-gated so reduced-motion is static.
  useGSAP(
    () => {
      const el = auroraRef.current;
      if (!el) {
        return;
      }
      const mm = gsap.matchMedia();
      mm.add(MOTION_OK, () => {
        gsap.to(el, { xPercent: 6, yPercent: -5, scale: 1.08, duration: 26, ease: "sine.inOut", yoyo: true, repeat: -1 });
        const xTo = gsap.quickTo(el, "x", { duration: 0.9, ease: "power3.out" });
        const yTo = gsap.quickTo(el, "y", { duration: 0.9, ease: "power3.out" });
        const onMove = (event: PointerEvent) => {
          xTo((event.clientX / window.innerWidth - 0.5) * 28);
          yTo((event.clientY / window.innerHeight - 0.5) * 28);
        };
        window.addEventListener("pointermove", onMove);
        return () => window.removeEventListener("pointermove", onMove);
      });
    },
    { scope: appShellRef }
  );

  const didInitRef = useRef(false);
  useEffect(() => {
    // Guard against React 18 StrictMode's double-invoke in dev so the initial
    // batch of list endpoints isn't fetched twice on mount.
    if (didInitRef.current) {
      return;
    }
    didInitRef.current = true;
    void loadInitialData();
  }, [loadInitialData]);

  const handleSubmitStream = useCallback(async () => {
    const rawText = input.trim();
    let streamKey = activeConversationKeyRef.current;
    if (!rawText || runningConversationKeysRef.current.has(streamKey)) {
      return;
    }
    if (!activeExecutionModel) {
      showToast(taskMode === "image" ? "请先配置豆包 Ark API Key" : "Please configure an available model in the backend first");
      return;
    }

    const attachedFiles = selectedFiles;
    const attachedFileIds = selectedFileList;
    // Resolve participants: explicit @mentions win; otherwise multi-agent modes
    // use the chosen participant set (or all configured models if none chosen).
    const isMultiAgentTask = discussionMode !== "direct";
    const effectiveTargetIds = targetModelIds.length
      ? targetModelIds
      : isMultiAgentTask
        ? (discussionParticipantIds.length ? discussionParticipantIds : configuredModels.map((model) => model.model_id))
        : targetModelIds;
    const payload = {
      conversation_id: conversationId,
      model_id: activeExecutionModel.model_id,
      raw_text: rawText,
      file_ids: attachedFileIds,
      template_id: selectedTemplateId,
      thinking_override: activeExecutionModel.thinking_mode,
      auto_comment_mode: "silent",
      task_mode: taskMode,
      chat_response_style: chatResponseStyle,
      convergence_depth: convergenceDepth,
      speech_depth: speechDepth,
      discussion_round_limit: discussionRoundLimit,
      discussion_mode: discussionMode,
      image_model: taskMode === "image" ? selectedImageModel.image_model_id : undefined,
      size: taskMode === "image" ? imageSize : undefined,
      max_images: taskMode === "image" ? (imageGenerationMode === "sequence" ? imageCount : 1) : undefined,
      output_format: taskMode === "image" ? imageOutputFormat : undefined,
      response_format: taskMode === "image" ? imageReturnFormat : undefined,
      watermark: taskMode === "image" ? imageWatermark : undefined,
      web_search: taskMode === "image" ? imageWebSearch : undefined,
      sequential_image_generation: taskMode === "image" ? (imageGenerationMode === "sequence" ? "auto" : "disabled") : undefined,
      target_model_ids: effectiveTargetIds,
      personalization_context: personalizationEnabled ? personalizationContextFor(userProfile) : undefined
    };
    const localUserMessage = createLocalMessage(rawText, attachedFiles);
    const initialThinkingMessage = createThinkingMessage(activeExecutionModel);
    const pendingIds = new Set<string>([initialThinkingMessage.message_id]);
    let firstStarted = false;
    let receivedServerUser = false;
    let nextConversationId = conversationId;
    const streamController = new AbortController();

    const adoptServerConversation = (serverConversationId?: string) => {
      if (!serverConversationId) {
        return;
      }
      nextConversationId = serverConversationId;
      if (streamKey !== serverConversationId) {
        migrateConversationRuntimeKey(streamKey, serverConversationId);
        streamKey = serverConversationId;
      } else if (activeConversationKeyRef.current === streamKey) {
        setConversationId(serverConversationId);
      }
    };

    const replacePendingWithError = (message: string) => {
      commitMessagesForKey(streamKey, (current) => current.map((item) => (pendingIds.has(item.message_id) ? createErrorFromPending(message, item) : item)));
    };

    const handleStreamEvent = (streamEvent: ChatStreamEvent) => {
      switch (streamEvent.event) {
        case "conversation": {
          adoptServerConversation(streamEvent.data.conversation_id);
          break;
        }
        case "user_message": {
          receivedServerUser = true;
          adoptServerConversation(streamEvent.data.conversation_id);
          commitMessagesForKey(streamKey, (current) => current.map((item) => (item.message_id === localUserMessage.message_id ? streamEvent.data : item)));
          break;
        }
        case "assistant_started": {
          const tempMessageId = streamEvent.data.temp_message_id;
          const model = (streamEvent.data.model_id ? configuredModelById.get(streamEvent.data.model_id) : undefined) ?? activeExecutionModel;
          const pendingMessage = createStreamThinkingMessage(tempMessageId, model, streamEvent.data);
          if (!firstStarted) {
            firstStarted = true;
            pendingIds.delete(initialThinkingMessage.message_id);
            pendingIds.add(tempMessageId);
            commitMessagesForKey(streamKey, (current) => current.map((item) => (item.message_id === initialThinkingMessage.message_id ? pendingMessage : item)));
          } else {
            pendingIds.add(tempMessageId);
            commitMessagesForKey(streamKey, (current) => [...current, pendingMessage]);
          }
          break;
        }
        case "assistant_metadata": {
          const { temp_message_id: tempMessageId, ...runtimePatch } = streamEvent.data;
          commitMessagesForKey(streamKey, (current) =>
            current.map((item) =>
              item.message_id === tempMessageId ? mergeMessageRuntime(item, { ...runtimePatch, thinking: streamEvent.data.thinking ?? {} }) : item
            )
          );
          break;
        }
        case "lifecycle": {
          commitMessagesForKey(streamKey, (current) =>
            current.map((item) =>
              item.message_id === streamEvent.data.temp_message_id ? appendLifecycleEvent(item, streamEvent.data.event) : item
            )
          );
          break;
        }
        case "runtime_event": {
          const tempMessageId = streamEvent.data.temp_message_id;
          if (!tempMessageId) {
            break;
          }
          commitMessagesForKey(streamKey, (current) =>
            current.map((item) => {
              if (item.message_id !== tempMessageId) {
                return item;
              }
              const runtime = (((item.metadata ?? {}) as Record<string, unknown>).runtime ?? {}) as Record<string, unknown>;
              const events = Array.isArray(runtime.runtime_events) ? (runtime.runtime_events as unknown[]) : [];
              return mergeMessageRuntime(item, {
                runtime_events: [...events, { event: streamEvent.data.event, data: streamEvent.data.data }].slice(-20)
              });
            })
          );
          break;
        }
        case "delta": {
          const text = streamEvent.data.text ?? "";
          if (!text) {
            break;
          }
          commitMessagesForKey(streamKey, (current) =>
            current.map((item) =>
              item.message_id === streamEvent.data.temp_message_id
                ? { ...item, content: `${item.content}${text}`, status: "streaming" }
                : item
            )
          );
          break;
        }
        case "assistant_completed": {
          const tempMessageId = streamEvent.data.temp_message_id;
          if (tempMessageId) {
            pendingIds.delete(tempMessageId);
            commitMessagesForKey(streamKey, (current) => {
              const hasPending = current.some((item) => item.message_id === tempMessageId);
              return hasPending
                ? current.map((item) => (item.message_id === tempMessageId ? streamEvent.data.message : item))
                : [...current, streamEvent.data.message];
            });
          } else {
            commitMessagesForKey(streamKey, (current) => [...current, streamEvent.data.message]);
          }
          adoptServerConversation(streamEvent.data.message.conversation_id);
          break;
        }
        case "error": {
          replacePendingWithError(streamEvent.data.message || "Streaming response failed");
          showToast(streamEvent.data.message || "Streaming response failed");
          break;
        }
        case "done": {
          adoptServerConversation(streamEvent.data.conversation_id);
          commitMessagesForKey(streamKey, (current) =>
            current.filter((item) => !pendingIds.has(item.message_id) || item.status !== "thinking" || item.content.trim().length > 0)
          );
          break;
        }
        default:
          break;
      }
    };

    commitMessagesForKey(streamKey, (current) => [...current, localUserMessage, initialThinkingMessage]);
    setInput("");
    setMentionTargets([]);
    setSelectedFileIds(new Set());
    markConversationRunning(streamKey, true);
    streamControllersRef.current.set(streamKey, streamController);
    try {
      await sendMessageStream(payload, handleStreamEvent, streamController.signal);
      if (nextConversationId) {
        const [fileData, logData, outputData] = await Promise.all([fetchFiles(nextConversationId), fetchLogs(), fetchOutputFiles()]);
        if (activeConversationKeyRef.current === conversationKeyFor(nextConversationId)) {
          setFiles(fileData.files);
        }
        setLogs(logData);
        setOutputFiles(outputData.outputs);
        void refreshBilling();
        void refreshDataOverview();
        await refreshConversations();
      }
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") {
        replacePendingWithError("已停止生成");
        return;
      }
      const message = error instanceof Error ? error.message : "Send failed";
      if (!receivedServerUser) {
        try {
          const result = await sendMessage(payload);
          nextConversationId = result.conversation_id;
          adoptServerConversation(result.conversation_id);
          commitMessagesForKey(streamKey, (current) => {
            const withoutPending = current.filter(
              (item) => item.message_id !== localUserMessage.message_id && item.message_id !== initialThinkingMessage.message_id
            );
            return [...withoutPending, result.user_message, ...result.model_responses];
          });
          const [fileData, logData, outputData] = await Promise.all([fetchFiles(result.conversation_id), fetchLogs(), fetchOutputFiles()]);
          if (activeConversationKeyRef.current === conversationKeyFor(result.conversation_id)) {
            setFiles(fileData.files);
          }
          setLogs(logData);
          setOutputFiles(outputData.outputs);
          void refreshBilling();
          void refreshDataOverview();
          await refreshConversations();
        } catch (fallbackError) {
          const fallbackMessage = fallbackError instanceof Error ? fallbackError.message : message;
          commitMessagesForKey(streamKey, (current) =>
            current.map((item) => (item.message_id === initialThinkingMessage.message_id ? createErrorMessage(fallbackMessage, activeExecutionModel) : item))
          );
          setSelectedFileIds(new Set(attachedFileIds));
          showToast(fallbackMessage);
        }
      } else {
        replacePendingWithError(message);
        showToast(message);
      }
    } finally {
      if (streamControllersRef.current.get(streamKey) === streamController) {
        streamControllersRef.current.delete(streamKey);
      }
      markConversationRunning(streamKey, false);
    }
  }, [activeExecutionModel, chatResponseStyle, commitMessagesForKey, configuredModelById, configuredModels, convergenceDepth, conversationId, discussionMode, discussionParticipantIds, discussionRoundLimit, imageCount, imageGenerationMode, imageOutputFormat, imageReturnFormat, imageSize, imageWatermark, imageWebSearch, input, markConversationRunning, migrateConversationRuntimeKey, personalizationEnabled, refreshBilling, refreshConversations, refreshDataOverview, selectedFileList, selectedFiles, selectedImageModel, selectedTemplateId, showToast, speechDepth, targetModelIds, taskMode, userProfile]);

  const handleStopGeneration = useCallback(() => {
    const key = activeConversationKeyRef.current;
    streamControllersRef.current.get(key)?.abort();
    streamControllersRef.current.delete(key);
    markConversationRunning(key, false);
  }, [markConversationRunning]);

  const handleSelectConversation = useCallback(
    async (nextConversationId: string) => {
      if (conversationRestoring || nextConversationId === conversationId) {
        return;
      }
      setDeleteConfirmConversationId(undefined);
      setConversationRestoring(true);
      try {
        const [detail, fileData, logData] = await Promise.all([
          fetchConversationDetail(nextConversationId),
          fetchFiles(nextConversationId),
          fetchLogs()
        ]);
        const restoredKey = detail.conversation.conversation_id;
        const cachedMessages = messagesByConversationRef.current[restoredKey];
        const nextMessages = runningConversationKeysRef.current.has(restoredKey) && cachedMessages ? cachedMessages : detail.messages;
        activeConversationKeyRef.current = restoredKey;
        setConversationId(restoredKey);
        replaceMessagesForKey(restoredKey, nextMessages);
        setFiles(fileData.files);
        setLogs(logData);
        setInput("");
        setMentionTargets([]);
        setSelectedFileIds(new Set(fileData.files.map((file) => file.file_id)));
        setPreviewContent("");
        setPreviewTitle("");
        setSelectedTemplateId(detail.conversation.template_id || undefined);
        if (detail.conversation.default_model_id) {
          setActiveModelId(detail.conversation.default_model_id);
        }
        if (detail.settings?.presentation_mode !== undefined) {
          setPresentationMode(Boolean(detail.settings.presentation_mode));
        }
        setConversations((current) => {
          const exists = current.some((item) => item.conversation_id === detail.conversation.conversation_id);
          return exists
            ? current.map((item) => (item.conversation_id === detail.conversation.conversation_id ? detail.conversation : item))
            : [detail.conversation, ...current];
        });
        showToast("已恢复历史会话");
      } catch (error) {
        showToast(error instanceof Error ? error.message : "会话恢复失败");
      } finally {
        setConversationRestoring(false);
      }
    },
    [conversationId, conversationRestoring, replaceMessagesForKey, showToast]
  );

  const handleRequestDeleteConversation = useCallback((targetConversationId: string) => {
    setDeleteConfirmConversationId((current) => (current === targetConversationId ? undefined : targetConversationId));
  }, []);

  const handleCancelDeleteConversation = useCallback(() => {
    setDeleteConfirmConversationId(undefined);
  }, []);

  const handleConfirmDeleteConversation = useCallback(
    async (targetConversationId: string) => {
      setDeletingConversationId(targetConversationId);
      try {
        if (runningConversationKeysRef.current.has(targetConversationId)) {
          streamControllersRef.current.get(targetConversationId)?.abort();
          streamControllersRef.current.delete(targetConversationId);
          markConversationRunning(targetConversationId, false);
        }

        await deleteConversation(targetConversationId);
        setConversations((current) => current.filter((item) => item.conversation_id !== targetConversationId));
        setPersonalizationByConversation((current) => {
          if (!(targetConversationId in current)) {
            return current;
          }
          const next = { ...current };
          delete next[targetConversationId];
          return next;
        });
        setDeleteConfirmConversationId(undefined);

        if (targetConversationId === conversationId) {
          setConversationId(undefined);
          delete messagesByConversationRef.current[targetConversationId];
          setMessages([]);
          setFiles([]);
          setSelectedFileIds(new Set());
          setPreviewContent("");
          setPreviewTitle("");
          setInput("");
          setMentionTargets([]);
        }

        const logData = await fetchLogs();
        setLogs(logData);
        showToast("会话已删除");
      } catch (error) {
        showToast(error instanceof Error ? error.message : "删除会话失败");
      } finally {
        setDeletingConversationId(undefined);
      }
    },
    [conversationId, markConversationRunning, showToast]
  );

  const handleNewConversation = useCallback(() => {
    setDeleteConfirmConversationId(undefined);
    activeConversationKeyRef.current = DRAFT_CONVERSATION_KEY;
    setConversationId(undefined);
    delete messagesByConversationRef.current[DRAFT_CONVERSATION_KEY];
    setPersonalizationByConversation((current) => ({ ...current, [DRAFT_CONVERSATION_KEY]: false }));
    messagesRef.current = [];
    setMessages([]);
    setSelectedFileIds(new Set());
    setPreviewContent("");
    setPreviewTitle("");
    setInput("");
    setMentionTargets([]);
    setTaskMode("chat");
    setChatResponseStyle("standard");
    setConvergenceDepth("refine");
    setSpeechDepth("deep");
    setDiscussionRoundLimit(12);
    setDiscussionMode(defaultDiscussionModeForTask("chat"));
    setLeftSidebarOpen(userProfile.defaultSidebarOpen);
    setRightWorkbenchOpen(userProfile.defaultWorkbenchOpen);
    showToast("已创建新的本地会话草稿");
  }, [showToast, userProfile]);

  const handleCopy = useCallback(
    async (text: string) => {
      await navigator.clipboard.writeText(text);
      showToast("已复制到剪贴板");
    },
    [showToast]
  );

  const handleSelectModel = useCallback((model: ModelConfig) => {
    setActiveModelId(model.model_id);
  }, []);

  const handleOpenAgentRegistration = useCallback(() => {
    setAgentModalOpen(true);
  }, []);

  const handleSaveUserSettings = useCallback((nextProfile: UserProfile, nextTheme: ThemeMode) => {
    const normalizedProfile = normalizeUserProfile(nextProfile);
    setUserProfile(normalizedProfile);
    setTheme(nextTheme);
    setLeftSidebarOpen(normalizedProfile.defaultSidebarOpen);
    setRightWorkbenchOpen(normalizedProfile.defaultWorkbenchOpen);
    setUserSettingsOpen(false);
    showToast("我的设置已保存并应用");
  }, [showToast]);

  const handleExportUserSettings = useCallback((profileToExport: UserProfile, themeToExport: ThemeMode) => {
    const payload = {
      exported_at: new Date().toISOString(),
      theme: themeToExport,
      profile: normalizeUserProfile(profileToExport)
    };
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `ai-research-chat-settings-${new Date().toISOString().slice(0, 10)}.json`;
    anchor.click();
    URL.revokeObjectURL(url);
    showToast("本机设置已导出");
  }, [showToast]);

  const handleExportDataManifest = useCallback(async () => {
    try {
      const payload = await fetchDataManifest(false);
      const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `ai-research-chat-data-manifest-${new Date().toISOString().slice(0, 10)}.json`;
      anchor.click();
      URL.revokeObjectURL(url);
      showToast("数据清单已导出");
    } catch (error) {
      showToast(error instanceof Error ? error.message : "数据清单导出失败");
    }
  }, [showToast]);

  const handleTogglePresentationMode = useCallback(() => {
    setPresentationMode((current) => {
      const next = !current;
      setLeftSidebarOpen(!next);
      setRightWorkbenchOpen(!next);
      return next;
    });
  }, []);

  const handlePreviewUserTheme = useCallback((palette: UserProfile["themePalette"], nextTheme: ThemeMode) => {
    const paletteIds = new Set(THEME_PALETTES.map((item) => item.id));
    const safePalette = paletteIds.has(palette) ? palette : DEFAULT_THEME_PALETTE;
    document.documentElement.dataset.theme = nextTheme;
    document.documentElement.dataset.themePalette = safePalette;
    document.documentElement.style.colorScheme = nextTheme;
  }, []);

  const handleCloseUserSettings = useCallback(() => {
    handlePreviewUserTheme(userProfile.themePalette, theme);
    setUserSettingsOpen(false);
  }, [handlePreviewUserTheme, theme, userProfile.themePalette]);

  // Clicking a template opens the guided tour (instead of silently prepending).
  const handleOpenTemplateGuide = useCallback((templateId: string) => {
    setTemplateGuideId(templateId);
  }, []);

  const handleApplyTemplateGuide = useCallback(
    (text: string, template: Template) => {
      setSelectedTemplateId(template.template_id);
      const recommended = template.guide?.recommended_task_mode;
      if (recommended) {
        handleTaskModeChange(recommended);
      }
      setInput(text);
      setTemplateGuideId(undefined);
      window.requestAnimationFrame(() => {
        const field = document.getElementById("chat-input") as HTMLTextAreaElement | null;
        field?.focus();
        if (field) {
          field.selectionStart = field.selectionEnd = field.value.length;
        }
      });
    },
    [handleTaskModeChange]
  );

  const handleClearTemplate = useCallback(() => {
    setSelectedTemplateId(undefined);
  }, []);

  const handleThinkingChange = useCallback(
    async (model: ModelConfig, mode: ThinkingMode) => {
      try {
        const result = await updateThinking(model.model_id, mode);
        setModels((current) => current.map((item) => (item.model_id === result.model.model_id ? result.model : item)));
      } catch (error) {
        showToast(error instanceof Error ? error.message : "thinking 更新失败");
      }
    },
    [showToast]
  );

  const handleTestModel = useCallback(
    async (model: ModelConfig) => {
      setTestingModelId(model.model_id);
      setModelTestStatus((current) => ({ ...current, [model.model_id]: "testing" }));
      try {
        const result = await testModelConnection(model.model_id);
        setModelTestStatus((current) => ({ ...current, [model.model_id]: result.status }));
        const modelData = await fetchModels();
        setModels(modelData.models);
        showToast(result.status === "connected" ? `${model.display_name} 连接正常` : result.detail || `${model.display_name} 连接失败`);
      } catch (error) {
        setModelTestStatus((current) => ({ ...current, [model.model_id]: "failed" }));
        showToast(error instanceof Error ? error.message : "模型连接测试失败");
      } finally {
        setTestingModelId(undefined);
      }
    },
    [showToast]
  );

  const handleRegisterAgent = useCallback(
    async (payload: AgentRegistrationPayload) => {
      setAgentRegistering(true);
      try {
        const result = await registerModelAgent(payload);
        const modelData = await fetchModels();
        setModels(modelData.models);
        setActiveModelId(result.model_id);
        setModelTestStatus((current) => ({ ...current, [result.model_id]: result.connection.status }));
        setAgentModalOpen(false);
        showToast(`${result.model.display_name} 已测试通过并写入配置`);
      } catch (error) {
        showToast(error instanceof Error ? error.message : "Agent 测试未通过，配置未写入");
      } finally {
        setAgentRegistering(false);
      }
    },
    [showToast]
  );

  const handleUpload = useCallback(
    async (file: File) => {
      try {
        const uploaded = await uploadFile(file, conversationId);
        const parsingFile = { ...uploaded, parsed_status: "parsing" };
        setFiles((current) => [parsingFile, ...current]);
        setSelectedFileIds((current) => {
          const next = new Set(current);
          next.add(uploaded.file_id);
          return next;
        });
        showToast(`${uploaded.file_name} 已加入本轮附件，正在解析`);
        try {
          const parsed = await parseFile(uploaded.file_id);
          setFiles((current) => current.map((item) => (item.file_id === parsed.file_id ? parsed : item)));
          const preview = await previewFile(uploaded.file_id);
          setPreviewTitle(preview.file.file_name);
          setPreviewContent(preview.content);
          void refreshDataOverview();
          showToast(`${uploaded.file_name} 已解析并会随本轮消息发送`);
        } catch (parseError) {
          setFiles((current) => current.map((item) => (item.file_id === uploaded.file_id ? { ...item, parsed_status: "failed" } : item)));
          void refreshDataOverview();
          showToast(parseError instanceof Error ? parseError.message : "上传成功，但解析失败");
        }
      } catch (error) {
        showToast(error instanceof Error ? error.message : "上传失败");
      }
    },
    [conversationId, refreshDataOverview, showToast]
  );

  const handleUploadFiles = useCallback(
    (uploadedFiles: File[]) => {
      uploadedFiles.forEach((file) => {
        void handleUpload(file);
      });
    },
    [handleUpload]
  );

  const handleParseFile = useCallback(
    async (fileId: string) => {
      try {
        const parsed = await parseFile(fileId);
        setFiles((current) => current.map((file) => (file.file_id === parsed.file_id ? parsed : file)));
        void refreshDataOverview();
        showToast("文件解析完成");
      } catch (error) {
        showToast(error instanceof Error ? error.message : "解析失败");
      }
    },
    [refreshDataOverview, showToast]
  );

  const handlePreviewFile = useCallback(
    async (fileId: string) => {
      try {
        const preview = await previewFile(fileId);
        setPreviewTitle(preview.file.file_name);
        setPreviewContent(preview.content);
      } catch (error) {
        showToast(error instanceof Error ? error.message : "预览失败");
      }
    },
    [showToast]
  );

  const handlePreviewCitation = useCallback(
    async (citation: EvidenceCitation) => {
      try {
        const preview = await previewFileChunk(citation.chunk_id);
        setPreviewTitle(`${preview.file.file_name} · ${citation.citation_id} · ${preview.chunk.location_label}`);
        setPreviewContent(preview.content);
      } catch (error) {
        try {
          const preview = await previewFile(citation.file_id);
          setPreviewTitle(`${preview.file.file_name} · ${citation.citation_id}`);
          setPreviewContent(`${citation.location_label}\n\n${preview.content}`);
        } catch {
          showToast(error instanceof Error ? error.message : "引用预览失败");
        }
      }
    },
    [showToast]
  );

  const handleToggleFile = useCallback((fileId: string) => {
    setSelectedFileIds((current) => {
      const next = new Set(current);
      if (next.has(fileId)) {
        next.delete(fileId);
      } else {
        next.add(fileId);
      }
      return next;
    });
  }, []);

  const handleSelectWorkspace = useCallback((workspaceId: string) => {
    setActiveWorkspaceId(workspaceId || undefined);
  }, []);

  const handleRefreshWorkspaceTree = useCallback(async () => {
    if (!activeWorkspace) {
      showToast("请先绑定工作区");
      return;
    }
    try {
      const treeData = await fetchWorkspaceTree(activeWorkspace.workspace_id);
      setWorkspaceTree(treeData.tree);
      showToast("工作区已刷新");
    } catch (error) {
      showToast(error instanceof Error ? error.message : "工作区刷新失败");
    }
  }, [activeWorkspace, showToast]);

  const handleCreateWorkspace = useCallback(async () => {
    if (!workspacePath.trim()) {
      showToast("请输入本地目录路径");
      return;
    }
    try {
      const result = await createWorkspace(workspacePath.trim());
      setWorkspaces((current) => [result.workspace, ...current]);
      setActiveWorkspaceId(result.workspace_id);
      setWorkspacePath("");
      void refreshDataOverview();
      showToast("工作区已绑定为只读");
    } catch (error) {
      showToast(error instanceof Error ? error.message : "工作区绑定失败");
    }
  }, [refreshDataOverview, showToast, workspacePath]);

  const handleOpenWorkspaceFile = useCallback(
    async (relativePath: string) => {
      if (!activeWorkspace) {
        showToast("请先绑定工作区");
        return;
      }
      try {
        const result = await readWorkspaceFile(activeWorkspace.workspace_id, relativePath);
        setPreviewTitle(relativePath);
        setPreviewContent(result.content);
        const logData = await fetchLogs();
        setLogs(logData);
      } catch (error) {
        showToast(error instanceof Error ? error.message : "读取工作区文件失败");
      }
    },
    [activeWorkspace, showToast]
  );

  const handleExport = useCallback(async () => {
    if (!conversationId) {
      return;
    }
    try {
      const result = await exportMarkdown(conversationId);
      setPreviewTitle("Markdown 导出");
      setPreviewContent(result.content);
      await refreshOutputs();
      void refreshDataOverview();
      showToast("Markdown 已生成到右侧预览");
    } catch (error) {
      showToast(error instanceof Error ? error.message : "导出失败");
    }
  }, [conversationId, refreshDataOverview, refreshOutputs, showToast]);

  return (
    <div className="app-shell" ref={appShellRef}>
      <div className="app-aurora" aria-hidden="true" ref={auroraRef} />
      <TopStatusBar
        userProfile={userProfile}
        theme={theme}
        presentationMode={presentationMode}
        onToggleTheme={() => setTheme((current) => (current === "dark" ? "light" : "dark"))}
        onTogglePresentation={handleTogglePresentationMode}
        onOpenUserSettings={() => setUserSettingsOpen(true)}
      />
      <div className={workspaceGridClassName}>
        <Sidebar
          isOpen={leftSidebarOpen}
          models={configuredModels}
          activeModel={activeExecutionModel}
          taskMode={taskMode}
          imageModel={selectedImageModel.image_model_id}
          imageModelOptions={availableImageModels}
          templates={templates}
          conversations={conversations}
          activeConversationId={conversationId}
          deleteConfirmConversationId={deleteConfirmConversationId}
          deletingConversationId={deletingConversationId}
          selectedTemplateId={selectedTemplateId}
          conversationsLoading={conversationsLoading || conversationRestoring}
          modelTestStatus={modelTestStatus}
          testingModelId={testingModelId}
          onSelectModel={handleSelectModel}
          onImageModelChange={setImageModel}
          onThinkingChange={handleThinkingChange}
          onTestModel={handleTestModel}
          onOpenAgentRegistration={handleOpenAgentRegistration}
          onSelectTemplate={handleOpenTemplateGuide}
          onSelectConversation={handleSelectConversation}
          onRefreshConversations={refreshConversations}
          onRequestDeleteConversation={handleRequestDeleteConversation}
          onCancelDeleteConversation={handleCancelDeleteConversation}
          onConfirmDeleteConversation={handleConfirmDeleteConversation}
          onNewConversation={handleNewConversation}
          onToggleOpen={() => setLeftSidebarOpen((current) => !current)}
        />
        <ChatPanel
          messages={messages}
          input={input}
          isSending={isSending}
          models={configuredModels}
          activeModel={activeExecutionModel}
          modeLabel={topModeLabel(taskMode, discussionMode)}
          mentions={mentionTargets}
          selectedFiles={selectedFiles}
          selectedTemplate={selectedTemplate}
          taskMode={taskMode}
          imageModel={selectedImageModel.image_model_id}
          imageModelOptions={availableImageModels}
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
          participantIds={discussionParticipantIds}
          personalizationEnabled={personalizationEnabled}
          thinkingLabel={displayThinkingLabel}
          exportEnabled={Boolean(conversationId)}
          onInputChange={setInput}
          onParticipantsChange={setDiscussionParticipantIds}
          onSoftRefresh={handleSoftRefresh}
          onMentionPick={handleMentionPick}
          onMentionRemove={handleMentionRemove}
          onSubmit={handleSubmitStream}
          onStop={handleStopGeneration}
          onClearTemplate={handleClearTemplate}
          onDetachFile={handleToggleFile}
          onUploadFiles={handleUploadFiles}
          onTaskModeChange={handleTaskModeChange}
          onImageModelChange={setImageModel}
          onImageGenerationModeChange={setImageGenerationMode}
          onImageSizeChange={setImageSize}
          onImageCountChange={setImageCount}
          onImageOutputFormatChange={setImageOutputFormat}
          onImageReturnFormatChange={setImageReturnFormat}
          onImageWatermarkChange={setImageWatermark}
          onImageWebSearchChange={setImageWebSearch}
          onChatResponseStyleChange={setChatResponseStyle}
          onConvergenceDepthChange={setConvergenceDepth}
          onSpeechDepthChange={setSpeechDepth}
          onDiscussionRoundLimitChange={setDiscussionRoundLimit}
          onPersonalizationEnabledChange={handlePersonalizationEnabledChange}
          onCopy={handleCopy}
          onExport={handleExport}
          onPreviewCitation={handlePreviewCitation}
          userProfile={userProfile}
        />
        <RightPanel
          isOpen={rightWorkbenchOpen}
          files={files}
          selectedFileIds={selectedFileIds}
          activeModel={activeModel}
          workspace={activeWorkspace}
          workspaces={workspaces}
          workspacePath={workspacePath}
          tree={workspaceTree}
          previewTitle={previewTitle}
          previewContent={previewContent}
          logs={logs}
          outputFiles={outputFiles}
          providerDiagnostics={providerDiagnostics}
          diagnosticsRunning={diagnosticsRunning}
          onToggleOpen={() => setRightWorkbenchOpen((current) => !current)}
          onWorkspacePathChange={setWorkspacePath}
          onSelectWorkspace={handleSelectWorkspace}
          onRefreshWorkspaceTree={handleRefreshWorkspaceTree}
          onCreateWorkspace={handleCreateWorkspace}
          onUpload={handleUpload}
          onParseFile={handleParseFile}
          onPreviewFile={handlePreviewFile}
          onToggleFile={handleToggleFile}
          onOpenWorkspaceFile={handleOpenWorkspaceFile}
          onRefreshOutputs={refreshOutputs}
          onRunDiagnostics={handleRunDiagnostics}
        />
      </div>
      <div className={toast ? "toast is-visible" : "toast"} role="status" aria-live="polite">
        {toast}
      </div>
      <TemplateGuideModal
        template={templateGuide}
        onClose={() => setTemplateGuideId(undefined)}
        onApply={handleApplyTemplateGuide}
      />
      <AgentRegistrationModal
        open={agentModalOpen}
        presets={modelPresets}
        isSubmitting={agentRegistering}
        onClose={() => setAgentModalOpen(false)}
        onSubmit={handleRegisterAgent}
      />
      <UserSettingsModal
        open={userSettingsOpen}
        profile={userProfile}
        defaultProfile={DEFAULT_USER_PROFILE}
        theme={theme}
        palettes={THEME_PALETTES}
        workspace={activeWorkspace}
        billingSummary={billingSummary}
        dataOverview={dataOverview}
        conversationCount={conversations.length}
        fileCount={files.length}
        outputCount={outputFiles.length}
        onClose={handleCloseUserSettings}
        onSave={handleSaveUserSettings}
        onPreviewTheme={handlePreviewUserTheme}
        onRefreshBilling={refreshBilling}
        onRefreshDataOverview={refreshDataOverview}
        onExportSettings={handleExportUserSettings}
        onExportDataManifest={handleExportDataManifest}
      />
    </div>
  );
}
