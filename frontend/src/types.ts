export type ApiEnvelope<T> = {
  success: boolean;
  code: string;
  message: string;
  data: T;
  request_id: string;
};

export type ThemeMode = "light" | "dark";

export type ThemePaletteId =
  | "graphite-slate"
  | "sage-editorial"
  | "indigo-focus"
  | "warm-sand"
  | "vercel-mono"
  | "ocean-teal"
  | "plum-dusk"
  | "apple-graphite"
  | "forest-slate"
  | "amber-studio";

export type ToneStyleId = "balanced" | "relaxed" | "professional" | "mentor" | "cute" | "critical";

export type UserProfile = {
  displayName: string;
  avatarDataUrl?: string;
  themePalette: ThemePaletteId;
  defaultSidebarOpen: boolean;
  defaultWorkbenchOpen: boolean;
  toneStyle: ToneStyleId;
  customInstructions: string;
};

export type ModelConfig = {
  model_id: string;
  provider: string;
  display_name: string;
  model_name: string;
  version_label: string;
  aliases: string[];
  base_url: string;
  has_api_key: boolean;
  enabled: boolean;
  is_default: boolean;
  support_streaming: boolean;
  support_thinking: boolean;
  support_tools: boolean;
  support_files: boolean;
  support_vision: boolean;
  max_context: number;
  default_temperature: number;
  default_max_output: number;
  timeout_seconds: number;
  retry_count: number;
  online_status: string;
  thinking_mode: ThinkingMode;
  thinking_modes?: ThinkingMode[];
  preset_id?: string;
  capabilities?: ModelCapabilities;
  thinking_budget: number;
  show_reasoning_summary: boolean;
};

export type ThinkingMode = string;

export type DiscussionMode = "direct" | "open_chat" | "converge";

export type TaskMode = "chat" | "research" | "synthesis" | "report" | "slides" | "table" | "image";

export type SpeechDepth = "spark" | "deep" | "brainstorm";

export type DiscussionRoundLimit = 6 | 12 | 24 | 40;

export type ChatResponseStyle = "quick" | "standard" | "thorough";

export type ConvergenceDepth = "calibrate" | "refine" | "rebuild";

export type ModelCapabilities = {
  provider_family: string;
  input: {
    local_context: boolean;
    local_modalities: string[];
    local_extensions: string[];
    native_file_api: boolean;
    native_file_strategy: string;
    direct_modalities: string[];
    direct_extensions: string[];
  };
  outputs: {
    text: boolean;
    markdown: boolean;
    local_download: boolean;
    web_search?: boolean;
    image_generation: boolean;
    code_execution_files: boolean;
    document_generation: boolean;
    presentation_generation: boolean;
    spreadsheet_generation: boolean;
  };
  badges: string[];
  notes: string[];
  source_refs: string[];
};

export type ModelPreset = {
  preset_id: string;
  label: string;
  provider: string;
  base_url: string;
  model_name: string;
  version_label: string;
  aliases: string[];
  support_thinking: boolean;
  support_files?: boolean;
  support_vision?: boolean;
  thinking_modes: ThinkingMode[];
  max_context: number;
  default_max_output: number;
};

export type AgentRegistrationPayload = {
  preset_id: string;
  provider: string;
  display_name: string;
  model_name: string;
  version_label: string;
  aliases: string;
  base_url: string;
  api_key: string;
  is_default: boolean;
  support_streaming: boolean;
  support_thinking: boolean;
  support_tools: boolean;
  support_files: boolean;
  support_vision: boolean;
  max_context: number;
  default_temperature: number;
  default_max_output: number;
  timeout_seconds: number;
  retry_count: number;
  thinking_mode: ThinkingMode;
  thinking_modes: ThinkingMode[];
  thinking_budget: number;
  show_reasoning_summary: boolean;
};

export type ModelConnectionResult = {
  status: string;
  duration_ms: number;
  detail: string;
};

export type DiagnosticStatus = "passed" | "ready" | "skipped" | "failed";

export type ProviderDiagnosticCheck = {
  key: string;
  label: string;
  status: DiagnosticStatus;
  detail: string;
  duration_ms?: number;
};

export type ProviderDiagnosticResult = {
  model_id: string;
  display_name: string;
  provider: string;
  model_name: string;
  version_label: string;
  overall_status: DiagnosticStatus;
  capability_badges: string[];
  checks: ProviderDiagnosticCheck[];
};

export type ProviderDiagnostics = {
  generated_at: string;
  live_checks: boolean;
  summary: {
    passed: number;
    ready: number;
    skipped: number;
    failed: number;
    total: number;
  };
  results: ProviderDiagnosticResult[];
};

export type FileQuality = {
  file_id: string;
  file_name: string;
  file_type: string;
  parsed_status: string;
  parser: string;
  quality_level: "good" | "partial" | "poor" | "pending" | "failed" | string;
  chunk_count: number;
  character_count: number;
  token_estimate: number;
  page_count?: number | null;
  has_page_labels: boolean;
  ocr_used: boolean;
  ocr_available?: boolean;
  needs_ocr?: boolean;
  likely_scanned: boolean;
  preview_chars: number;
  warnings: string[];
};

export type EvidenceCitation = {
  citation_id: string;
  file_id: string;
  file_name: string;
  file_type: string;
  chunk_id: string;
  chunk_index: number;
  page_start?: number | null;
  page_end?: number | null;
  location_label: string;
  source_label: string;
  score: number;
  snippet: string;
};

export type FileChunkPreview = {
  file: FileRecord;
  chunk: {
    chunk_id: string;
    file_id: string;
    conversation_id?: string | null;
    chunk_index: number;
    page_start?: number | null;
    page_end?: number | null;
    content: string;
    token_estimate: number;
    source_label: string;
    location_label: string;
    metadata?: Record<string, unknown>;
    created_at: string;
  };
  content: string;
  total_lines: number;
  title: string;
};

export type ChatMessage = {
  message_id: string;
  conversation_id: string;
  role: string;
  model_id?: string;
  model_name?: string;
  content: string;
  reasoning_summary?: string;
  message_type: "user" | "assistant" | "model_comment" | "tool_call" | "system" | "error";
  parent_message_id?: string;
  status: string;
  metadata?: Record<string, unknown>;
  created_at: string;
};

export type FileDeliveryPlanItem = {
  file_id: string;
  file_name: string;
  file_type: string;
  file_size: number;
  strategy: "native_candidate" | "native_attached" | "local_context" | "manifest_context" | string;
  reason: string;
  native_block_type?: string;
};

export type FileDeliveryPlan = {
  provider_family: string;
  native_file_api: boolean;
  native_file_strategy?: string;
  items: FileDeliveryPlanItem[];
  summary: Record<string, number>;
};

export type MentionTarget = {
  id: string;
  label: string;
  alias: string;
  kind: "model" | "all";
};

export type ConversationSummary = {
  conversation_id: string;
  title: string;
  display_title?: string;
  preview_summary?: string;
  message_count?: number;
  default_model_id?: string;
  default_model_name?: string;
  chat_mode: string;
  workspace_id?: string;
  template_id?: string;
  permission_level: string;
  summary: string;
  status: string;
  created_at: string;
  updated_at: string;
};

export type ConversationDetail = {
  conversation: ConversationSummary;
  messages: ChatMessage[];
  memory?: Record<string, unknown>;
  settings?: {
    thinking_mode: string;
    auto_comment_mode: string;
    presentation_mode: boolean;
  };
};

export type AgentLifecycleEvent = {
  event_id: string;
  type: "queued" | "thinking" | "reasoning" | "tool_started" | "tool_completed" | "completed" | "failed" | "truncated" | string;
  label: string;
  at_ms: number;
  detail?: string;
  tool_call_id?: string;
  tool_name?: string;
  provider?: string;
  api_mode?: string;
  model?: string;
  api_calls?: number;
  session_id?: string;
};

export type TemplateGuide = {
  summary?: string;
  recommended_task_mode?: TaskMode;
  steps?: string[];
  inputs?: string[];
  input_template?: string;
  tips?: string[];
};

export type Template = {
  template_id: string;
  name: string;
  scenario: string;
  prompt: string;
  output_format: string;
  allow_tools: boolean;
  allow_file_read: boolean;
  allow_file_write: boolean;
  example_input?: string;
  example_output?: string;
  guide?: TemplateGuide;
};

export type FileRecord = {
  file_id: string;
  conversation_id?: string;
  workspace_id?: string;
  file_name: string;
  file_type: string;
  file_size: number;
  parsed_status: string;
  summary: string;
  quality?: FileQuality | null;
  created_at: string;
};

export type OutputFile = {
  output_id: string;
  file_name: string;
  relative_path: string;
  file_type: string;
  file_size: number;
  created_at: string;
};

export type ImageGenerationMode = "single" | "sequence";

export type ImageOutputFormat = "png" | "jpeg";

export type ImageReturnFormat = "b64_json" | "url";

export type ImageModelOption = {
  image_model_id: string;
  display_name: string;
  provider_family: string;
  description: string;
  supports_reference_images: boolean;
  supports_batch: boolean;
  max_images: number;
  default_size?: string;
  sizes?: string[];
  output_formats?: ImageOutputFormat[];
  response_formats?: ImageReturnFormat[];
  supports_web_search?: boolean;
  supports_watermark?: boolean;
};

export type ImageGenerationPayload = {
  model_id: string;
  prompt: string;
  image_model?: string;
  size?: string;
  max_images?: number;
  output_format?: ImageOutputFormat | string;
  response_format?: ImageReturnFormat | string;
  watermark?: boolean;
  web_search?: boolean;
  sequential_image_generation?: "disabled" | "auto" | string;
  file_ids?: string[];
};

export type ImageGenerationResult = {
  model_id: string;
  provider_family: string;
  endpoint: string;
  image_model: string;
  size: string;
  max_images?: number;
  output_format?: string;
  response_format?: string;
  watermark?: boolean;
  web_search?: boolean;
  reference_image_count?: number;
  sequential_image_generation?: string;
  outputs: OutputFile[];
  duration_ms: number;
};

export type Workspace = {
  workspace_id: string;
  name: string;
  root_path: string;
  permission_level: string;
  allow_write: boolean;
  allow_execute: boolean;
  ignore_rules: string[];
  status: string;
};

export type TreeNode = {
  name: string;
  relative_path: string;
  type: "file" | "dir";
  children?: TreeNode[];
};

export type LogPayload = {
  system_logs: Array<{
    log_id: string;
    level: string;
    event_type: string;
    message: string;
    created_at: string;
  }>;
  tool_calls: Array<{
    tool_call_id: string;
    tool_name: string;
    output_summary: string;
    status: string;
    duration_ms: number;
    created_at: string;
  }>;
};

export type BillingRangeSummary = {
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
  token_cost_usd: number;
  tool_cost_usd: number;
  total_cost_usd: number;
  estimated: boolean;
};

export type BillingSeriesPoint = BillingRangeSummary & {
  date: string;
};

export type BillingModelSummary = BillingRangeSummary & {
  model_id: string;
  display_name: string;
  provider: string;
  model_name: string;
  price: {
    input_per_million_usd: number;
    output_per_million_usd: number;
    currency: string;
    source: string;
    estimated: boolean;
  };
};

export type BillingToolSummary = {
  kind: string;
  label: string;
  calls: number;
  units: number;
  total_cost_usd: number;
  estimated: boolean;
  source: string;
  note: string;
};

export type BillingSummary = {
  generated_at: string;
  currency: "USD";
  ranges: {
    day: BillingRangeSummary;
    week: BillingRangeSummary;
    month: BillingRangeSummary;
    all: BillingRangeSummary;
  };
  by_model: BillingModelSummary[];
  by_tool: BillingToolSummary[];
  series: BillingSeriesPoint[];
  totals: BillingRangeSummary;
  notes: string[];
};

export type DataStorageSummary = {
  path: string;
  exists: boolean;
  files: number;
  bytes: number;
  mb: number;
};

export type DataManagementOverview = {
  generated_at: string;
  counts: Record<string, number>;
  storage: Record<string, DataStorageSummary>;
  file_status: Record<string, number>;
  file_types: Record<string, number>;
  output_types: Record<string, number>;
  latest_outputs: OutputFile[];
  workspaces: Workspace[];
};
