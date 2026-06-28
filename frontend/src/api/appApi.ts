import { apiUrl, getJson, postJson, uploadForm } from "./httpClient";
import type {
  AgentLifecycleEvent,
  AgentRegistrationPayload,
  ApiEnvelope,
  BillingSummary,
  ChatMessage,
  ChatResponseStyle,
  ConvergenceDepth,
  ConversationDetail,
  ConversationSummary,
  DataManagementOverview,
  FileChunkPreview,
  FileRecord,
  ImageGenerationPayload,
  ImageGenerationResult,
  LogPayload,
  ModelConfig,
  ModelConnectionResult,
  ModelPreset,
  OutputFile,
  ProviderDiagnostics,
  Template,
  DiscussionRoundLimit,
  SpeechDepth,
  TaskMode,
  TreeNode,
  Workspace
} from "../types";

export type ChatStreamEvent =
  | { event: "conversation"; data: { conversation_id: string } }
  | { event: "user_message"; data: ChatMessage }
  | { event: "assistant_started"; data: { temp_message_id: string; model_id?: string; model_name?: string; task_mode?: string; task_label?: string; discussion_mode?: string; chat_response_style?: string; chat_response_style_label?: string; convergence_depth?: string; convergence_depth_label?: string; turn_index?: number; turn_count?: number } }
  | { event: "assistant_metadata"; data: { temp_message_id: string; thinking?: Record<string, unknown>; task_mode?: string; task_label?: string; discussion_mode?: string; chat_response_style?: string; chat_response_style_label?: string; convergence_depth?: string; convergence_depth_label?: string; turn_index?: number; turn_count?: number } }
  | { event: "lifecycle"; data: { temp_message_id: string; event: AgentLifecycleEvent } }
  | { event: "delta"; data: { temp_message_id: string; text?: string } }
  | { event: "assistant_completed"; data: { temp_message_id?: string; message: ChatMessage } }
  | { event: "runtime_event"; data: { temp_message_id: string; event: string; data: unknown } }
  | { event: "error"; data: { message?: string } }
  | { event: "done"; data: { conversation_id?: string; error?: boolean } };

export function fetchModels() {
  return getJson<{ models: ModelConfig[] }>("/api/v1/models/list");
}

export function fetchModelPresets() {
  return getJson<{ presets: ModelPreset[] }>("/api/v1/models/presets");
}

export function fetchModelCapabilities() {
  return getJson<{ capabilities: Record<string, ModelConfig["capabilities"]> }>("/api/v1/models/capabilities");
}

export function testModelConnection(model_id: string) {
  return postJson<ModelConnectionResult>("/api/v1/models/test_connection", { model_id });
}

export function testAgentConfig(payload: AgentRegistrationPayload) {
  return postJson<ModelConnectionResult>("/api/v1/models/test_agent", payload);
}

export function registerModelAgent(payload: AgentRegistrationPayload) {
  return postJson<{ connection: ModelConnectionResult; model_id: string; model: ModelConfig }>("/api/v1/models/register_agent", payload);
}

export function fetchProviderDiagnostics() {
  return getJson<ProviderDiagnostics>("/api/v1/diagnostics/provider_checks");
}

export function runProviderDiagnostics(model_id?: string) {
  return postJson<ProviderDiagnostics>("/api/v1/diagnostics/provider_checks", {
    model_id,
    run_live_checks: true
  });
}

export function updateThinking(model_id: string, thinking_mode: string) {
  return postJson<{ model: ModelConfig }>("/api/v1/models/update_thinking", {
    model_id,
    thinking_mode,
    show_reasoning_summary: thinking_mode !== "off"
  });
}

export function fetchTemplates() {
  return getJson<{ templates: Template[] }>("/api/v1/templates/list");
}

export function fetchConversations() {
  return getJson<{ conversations: ConversationSummary[] }>("/api/v1/conversations/list");
}

export function fetchConversationDetail(conversation_id: string) {
  return getJson<ConversationDetail>(`/api/v1/conversations/detail?conversation_id=${encodeURIComponent(conversation_id)}`);
}

export function deleteConversation(conversation_id: string) {
  return postJson<{ conversation_id: string; deleted: boolean }>("/api/v1/conversations/delete", { conversation_id });
}

export function sendMessage(payload: {
  conversation_id?: string;
  model_id?: string;
  raw_text: string;
  file_ids: string[];
  template_id?: string;
  thinking_override: string;
  auto_comment_mode: string;
  task_mode?: TaskMode;
  speech_depth?: SpeechDepth;
  discussion_round_limit?: DiscussionRoundLimit;
  chat_response_style?: ChatResponseStyle;
  convergence_depth?: ConvergenceDepth;
  discussion_mode?: string;
  image_model?: string;
  size?: string;
  max_images?: number;
  output_format?: string;
  response_format?: string;
  watermark?: boolean;
  web_search?: boolean;
  sequential_image_generation?: string;
  target_model_ids?: string[];
  personalization_context?: string;
}) {
  return postJson<{
    conversation_id: string;
    user_message: ChatMessage;
    model_responses: ChatMessage[];
    parse: Record<string, unknown>;
  }>("/api/v1/chat/send", payload);
}

export async function sendMessageStream(
  payload: {
    conversation_id?: string;
    model_id?: string;
    raw_text: string;
    file_ids: string[];
    template_id?: string;
    thinking_override: string;
    auto_comment_mode: string;
    task_mode?: TaskMode;
    speech_depth?: SpeechDepth;
    discussion_round_limit?: DiscussionRoundLimit;
    chat_response_style?: ChatResponseStyle;
    convergence_depth?: ConvergenceDepth;
    discussion_mode?: string;
    image_model?: string;
    size?: string;
    max_images?: number;
    output_format?: string;
    response_format?: string;
    watermark?: boolean;
    web_search?: boolean;
    sequential_image_generation?: string;
    target_model_ids?: string[];
    personalization_context?: string;
  },
  onEvent: (event: ChatStreamEvent) => void,
  signal?: AbortSignal
) {
  const response = await fetch(apiUrl("/api/v1/chat/send_stream"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
    signal
  });

  if (!response.ok || !response.body) {
    const envelope = (await response.json().catch(() => undefined)) as ApiEnvelope<unknown> | undefined;
    throw new Error(envelope?.message || envelope?.code || "Streaming request failed");
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) {
      break;
    }
    buffer += decoder.decode(value, { stream: true });
    buffer = flushSseBuffer(buffer, onEvent);
  }

  buffer += decoder.decode();
  flushSseBuffer(`${buffer}\n\n`, onEvent);
}

function flushSseBuffer(buffer: string, onEvent: (event: ChatStreamEvent) => void) {
  let cursor = buffer.search(/\r?\n\r?\n/);
  while (cursor >= 0) {
    const block = buffer.slice(0, cursor);
    buffer = buffer.slice(buffer[cursor] === "\r" ? cursor + 4 : cursor + 2);
    const parsed = parseSseBlock(block);
    if (parsed) {
      onEvent(parsed as ChatStreamEvent);
    }
    cursor = buffer.search(/\r?\n\r?\n/);
  }
  return buffer;
}

function parseSseBlock(block: string) {
  const lines = block.split(/\r?\n/);
  let event = "message";
  const dataLines: string[] = [];
  for (const line of lines) {
    if (line.startsWith("event:")) {
      event = line.slice(6).trim();
    } else if (line.startsWith("data:")) {
      dataLines.push(line.slice(5).trimStart());
    }
  }
  if (!dataLines.length) {
    return undefined;
  }
  const rawData = dataLines.join("\n");
  return { event, data: JSON.parse(rawData) };
}

export function fetchFiles(conversation_id?: string) {
  const query = conversation_id ? `?conversation_id=${encodeURIComponent(conversation_id)}` : "";
  return getJson<{ files: FileRecord[] }>(`/api/v1/files/list${query}`);
}

export function uploadFile(file: File, conversation_id?: string) {
  const formData = new FormData();
  formData.append("file", file);
  if (conversation_id) {
    formData.append("conversation_id", conversation_id);
  }
  return uploadForm<FileRecord>("/api/v1/files/upload", formData);
}

export function parseFile(file_id: string) {
  return postJson<FileRecord>("/api/v1/files/parse", { file_id });
}

export function previewFile(file_id: string) {
  return getJson<{ file: FileRecord; content: string; total_lines: number }>(
    `/api/v1/files/preview?file_id=${encodeURIComponent(file_id)}&start_line=1&end_line=120`
  );
}

export function previewFileChunk(chunk_id: string) {
  return getJson<FileChunkPreview>(`/api/v1/files/chunk?chunk_id=${encodeURIComponent(chunk_id)}`);
}

export function createWorkspace(root_path: string, name?: string) {
  return postJson<{ workspace_id: string; workspace: Workspace }>("/api/v1/workspaces/create", {
    root_path,
    name,
    permission_level: "file_read",
    allow_write: false,
    allow_execute: false
  });
}

export function fetchWorkspaces() {
  return getJson<{ workspaces: Workspace[] }>("/api/v1/workspaces/list");
}

export function fetchWorkspaceTree(workspace_id: string) {
  return getJson<{ tree: TreeNode }>(`/api/v1/workspaces/file_tree?workspace_id=${encodeURIComponent(workspace_id)}`);
}

export function readWorkspaceFile(workspace_id: string, relative_path: string) {
  return postJson<{ content: string; size: number; relative_path: string }>("/api/v1/workspaces/read_file", {
    workspace_id,
    relative_path
  });
}

export function fetchLogs() {
  return getJson<LogPayload>("/api/v1/logs/list");
}

export function exportMarkdown(conversation_id: string) {
  return postJson<{ content: string; output_file?: OutputFile }>("/api/v1/tools/export_markdown", { conversation_id });
}

export function fetchOutputFiles() {
  return getJson<{ outputs: OutputFile[] }>("/api/v1/tools/outputs");
}

export function generateImage(payload: ImageGenerationPayload) {
  return postJson<ImageGenerationResult>("/api/v1/tools/generate_image", payload);
}

export function fetchBillingSummary() {
  return getJson<BillingSummary>("/api/v1/billing/summary");
}

export function fetchDataOverview() {
  return getJson<DataManagementOverview>("/api/v1/data/overview");
}

export function fetchDataManifest(includeMessages = false) {
  return getJson<unknown>(`/api/v1/data/export_manifest?include_messages=${includeMessages ? "true" : "false"}`);
}

export function outputDownloadUrl(relativePath: string) {
  return apiUrl(`/api/v1/tools/outputs/download?path=${encodeURIComponent(relativePath)}`);
}
