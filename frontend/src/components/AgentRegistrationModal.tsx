import KeyRound from "lucide-react/dist/esm/icons/key-round";
import LoaderCircle from "lucide-react/dist/esm/icons/loader-circle";
import ShieldCheck from "lucide-react/dist/esm/icons/shield-check";
import X from "lucide-react/dist/esm/icons/x";
import { useEffect, useMemo, useRef, useState } from "react";
import { useModalTransition } from "../anim/gsap";
import type { AgentRegistrationPayload, ModelPreset } from "../types";

type Props = {
  open: boolean;
  presets: ModelPreset[];
  isSubmitting: boolean;
  onClose: () => void;
  onSubmit: (payload: AgentRegistrationPayload) => void;
};

function payloadFromPreset(preset: ModelPreset): AgentRegistrationPayload {
  const thinkingMode = preset.support_thinking
    ? preset.thinking_modes.find((mode) => mode === "off" || mode === "none") ?? preset.thinking_modes[0] ?? "off"
    : "off";
  return {
    preset_id: preset.preset_id,
    provider: preset.provider,
    display_name: preset.label,
    model_name: preset.model_name,
    version_label: preset.version_label,
    aliases: preset.aliases.join(", "),
    base_url: preset.base_url,
    api_key: "",
    is_default: false,
    support_streaming: true,
    support_thinking: preset.support_thinking,
    support_tools: false,
    support_files: Boolean(preset.support_files),
    support_vision: Boolean(preset.support_vision),
    max_context: preset.max_context,
    default_temperature: 0.7,
    default_max_output: preset.default_max_output,
    timeout_seconds: 120,
    retry_count: 1,
    thinking_mode: thinkingMode,
    thinking_modes: preset.thinking_modes,
    thinking_budget: thinkingMode === "off" || thinkingMode === "none" ? 0 : 4096,
    show_reasoning_summary: false
  };
}

export function AgentRegistrationModal({ open, presets, isSubmitting, onClose, onSubmit }: Props) {
  const fallbackPreset = presets[0];
  const [form, setForm] = useState<AgentRegistrationPayload | undefined>(() => (fallbackPreset ? payloadFromPreset(fallbackPreset) : undefined));
  const selectedPreset = useMemo(() => presets.find((preset) => preset.preset_id === form?.preset_id) ?? fallbackPreset, [fallbackPreset, form?.preset_id, presets]);
  const thinkingModes = form?.thinking_modes?.length ? form.thinking_modes : selectedPreset?.thinking_modes ?? ["off"];
  const backdropRef = useRef<HTMLDivElement | null>(null);
  const shouldRender = useModalTransition(backdropRef, open, "large");

  useEffect(() => {
    if (open && !form && fallbackPreset) {
      setForm(payloadFromPreset(fallbackPreset));
    }
  }, [fallbackPreset, form, open]);

  if (!shouldRender || !form) {
    return null;
  }

  const setField = <K extends keyof AgentRegistrationPayload>(key: K, value: AgentRegistrationPayload[K]) => {
    setForm((current) => (current ? { ...current, [key]: value } : current));
  };

  const applyPreset = (presetId: string) => {
    const preset = presets.find((item) => item.preset_id === presetId);
    if (preset) {
      setForm(payloadFromPreset(preset));
    }
  };

  return (
    <div className="modal-backdrop" role="presentation" ref={backdropRef} onMouseDown={(event) => event.target === event.currentTarget && onClose()}>
      <section className="agent-modal" role="dialog" aria-modal="true" aria-labelledby="agent-modal-title">
        <header className="agent-modal-header">
          <div className="agent-modal-title">
            <span className="agent-modal-icon" aria-hidden="true">
              <KeyRound size={17} />
            </span>
            <div>
              <h2 id="agent-modal-title">注册 Agent</h2>
              <p>选择官方预设，测试通过后写入后端 JSON 配置。</p>
            </div>
          </div>
          <button className="icon-button small" type="button" aria-label="关闭注册 Agent" onClick={onClose}>
            <X size={15} aria-hidden="true" />
          </button>
        </header>

        <form
          className="agent-form"
          onSubmit={(event) => {
            event.preventDefault();
            onSubmit(form);
          }}
        >
          <label className="agent-field span-2">
            <span>服务预设</span>
            <select value={form.preset_id} onChange={(event) => applyPreset(event.target.value)}>
              {presets.map((preset) => (
                <option key={preset.preset_id} value={preset.preset_id}>
                  {preset.label} · {preset.model_name}
                </option>
              ))}
            </select>
          </label>

          <label className="agent-field">
            <span>显示名称</span>
            <input value={form.display_name} onChange={(event) => setField("display_name", event.target.value)} />
          </label>
          <label className="agent-field">
            <span>Provider</span>
            <select value={form.provider} onChange={(event) => setField("provider", event.target.value)}>
              <option value="openai_responses">openai_responses</option>
              <option value="deepseek">deepseek</option>
              <option value="qwen">qwen</option>
              <option value="anthropic">anthropic</option>
              <option value="gemini">gemini</option>
              <option value="openai_compatible">openai_compatible</option>
            </select>
          </label>

          <label className="agent-field">
            <span>模型名</span>
            <input value={form.model_name} onChange={(event) => setField("model_name", event.target.value)} />
          </label>
          <label className="agent-field">
            <span>版本标签</span>
            <input value={form.version_label} onChange={(event) => setField("version_label", event.target.value)} />
          </label>

          <label className="agent-field span-2">
            <span>Base URL</span>
            <input value={form.base_url} onChange={(event) => setField("base_url", event.target.value)} />
          </label>

          <label className="agent-field span-2">
            <span>API Key</span>
            <input
              type="password"
              value={form.api_key}
              placeholder="只用于后端连接测试和加密写入"
              autoComplete="off"
              onChange={(event) => setField("api_key", event.target.value)}
            />
          </label>

          <label className="agent-field span-2">
            <span>别名</span>
            <input value={form.aliases} onChange={(event) => setField("aliases", event.target.value)} />
          </label>

          <div className="agent-field">
            <span>思考模式</span>
            <select value={form.thinking_mode} disabled={!form.support_thinking} onChange={(event) => setField("thinking_mode", event.target.value)}>
              {thinkingModes.map((mode) => (
                <option key={mode} value={mode}>
                  {mode}
                </option>
              ))}
            </select>
          </div>
          <label className="agent-field">
            <span>上下文 tokens</span>
            <input type="number" min={1024} value={form.max_context} onChange={(event) => setField("max_context", Number(event.target.value))} />
          </label>

          <label className="agent-field">
            <span>最大输出</span>
            <input type="number" min={1} value={form.default_max_output} onChange={(event) => setField("default_max_output", Number(event.target.value))} />
          </label>
          <label className="agent-field">
            <span>超时秒数</span>
            <input type="number" min={10} value={form.timeout_seconds} onChange={(event) => setField("timeout_seconds", Number(event.target.value))} />
          </label>

          <div className="agent-toggle-grid span-2">
            <label>
              <input type="checkbox" checked={form.is_default} onChange={(event) => setField("is_default", event.target.checked)} />
              设为默认
            </label>
            <label>
              <input type="checkbox" checked={form.support_thinking} onChange={(event) => setField("support_thinking", event.target.checked)} />
              支持思考
            </label>
            <label>
              <input type="checkbox" checked={form.support_streaming} onChange={(event) => setField("support_streaming", event.target.checked)} />
              支持流式
            </label>
            <label>
              <input type="checkbox" checked={form.support_vision} onChange={(event) => setField("support_vision", event.target.checked)} />
              支持视觉
            </label>
            <label>
              <input type="checkbox" checked={form.support_files} onChange={(event) => setField("support_files", event.target.checked)} />
              支持文件
            </label>
          </div>

          <footer className="agent-form-footer span-2">
            <p>
              <ShieldCheck size={14} aria-hidden="true" />
              测试成功后才会保存；失败时 JSON 不会变更。
            </p>
            <div>
              <button className="text-button" type="button" onClick={onClose} disabled={isSubmitting}>
                取消
              </button>
              <button className="primary-action agent-submit-button" type="submit" disabled={isSubmitting || !form.api_key.trim()}>
                {isSubmitting ? <LoaderCircle className="spin-icon" size={16} aria-hidden="true" /> : <ShieldCheck size={16} aria-hidden="true" />}
                {isSubmitting ? "测试中" : "测试并注册"}
              </button>
            </div>
          </footer>
        </form>
      </section>
    </div>
  );
}
