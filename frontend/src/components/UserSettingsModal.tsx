import BarChart3 from "lucide-react/dist/esm/icons/bar-chart-3";
import Database from "lucide-react/dist/esm/icons/database";
import Download from "lucide-react/dist/esm/icons/download";
import Palette from "lucide-react/dist/esm/icons/palette";
import PanelLeft from "lucide-react/dist/esm/icons/panel-left";
import PanelRight from "lucide-react/dist/esm/icons/panel-right";
import RotateCcw from "lucide-react/dist/esm/icons/rotate-ccw";
import ShieldCheck from "lucide-react/dist/esm/icons/shield-check";
import SlidersHorizontal from "lucide-react/dist/esm/icons/sliders-horizontal";
import Sparkles from "lucide-react/dist/esm/icons/sparkles";
import UploadCloud from "lucide-react/dist/esm/icons/upload-cloud";
import UserRound from "lucide-react/dist/esm/icons/user-round";
import X from "lucide-react/dist/esm/icons/x";
import { useEffect, useRef, useState, type ChangeEvent, type FormEvent } from "react";
import { useModalTransition } from "../anim/gsap";
import type { BillingSummary, DataManagementOverview, ThemeMode, ThemePaletteId, ToneStyleId, UserProfile, Workspace } from "../types";
import type { ThemePaletteOption } from "../constants/themePalettes";

type Props = {
  open: boolean;
  profile: UserProfile;
  defaultProfile: UserProfile;
  theme: ThemeMode;
  palettes: ThemePaletteOption[];
  workspace?: Workspace;
  billingSummary?: BillingSummary;
  dataOverview?: DataManagementOverview;
  conversationCount: number;
  fileCount: number;
  outputCount: number;
  onClose: () => void;
  onSave: (profile: UserProfile, theme: ThemeMode) => void;
  onPreviewTheme: (palette: ThemePaletteId, theme: ThemeMode) => void;
  onRefreshBilling: () => void;
  onRefreshDataOverview: () => void;
  onExportSettings: (profile: UserProfile, theme: ThemeMode) => void;
  onExportDataManifest: () => void;
};

const TONE_STYLE_OPTIONS: Array<{ id: ToneStyleId; label: string; detail: string; prompt: string }> = [
  { id: "balanced", label: "均衡", detail: "清晰、自然、不过度装饰", prompt: "保持清晰、克制、自然的科研协作语气。" },
  { id: "relaxed", label: "轻松", detail: "像同事讨论，少一点硬邦邦", prompt: "语气轻松一些，但不要牺牲准确性和结构。" },
  { id: "professional", label: "专业", detail: "严谨、可复核、重证据", prompt: "使用专业、严谨、可复核的表达，优先给出证据链和边界条件。" },
  { id: "mentor", label: "导师型", detail: "解释判断，也解释下一步", prompt: "像导师一样解释：指出关键判断、为什么这样做，以及下一步怎么验证。" },
  { id: "cute", label: "可爱型", detail: "亲切，可以少量颜文字", prompt: "语气可以更可爱亲切，允许少量颜文字，但不要影响科研表达的准确性。" },
  { id: "critical", label: "审稿人型", detail: "主动找漏洞和反例", prompt: "像审稿人一样保持批判性，主动指出漏洞、假设、反例和改进方向。" }
];

export function UserSettingsModal({
  open,
  profile,
  defaultProfile,
  theme,
  palettes,
  workspace,
  billingSummary,
  dataOverview,
  conversationCount,
  fileCount,
  outputCount,
  onClose,
  onSave,
  onPreviewTheme,
  onRefreshBilling,
  onRefreshDataOverview,
  onExportSettings,
  onExportDataManifest
}: Props) {
  const [form, setForm] = useState<UserProfile>(profile);
  const [themeMode, setThemeMode] = useState<ThemeMode>(theme);
  const [avatarError, setAvatarError] = useState("");
  const backdropRef = useRef<HTMLDivElement | null>(null);
  const shouldRender = useModalTransition(backdropRef, open, "large");

  useEffect(() => {
    if (open) {
      setForm(profile);
      setThemeMode(theme);
      setAvatarError("");
      onPreviewTheme(profile.themePalette, theme);
    }
  }, [open, profile, theme, onPreviewTheme]);

  if (!shouldRender) {
    return null;
  }

  const updateField = <K extends keyof UserProfile>(key: K, value: UserProfile[K]) => {
    setForm((current) => ({ ...current, [key]: value }));
  };

  const applyPalettePreview = (themePalette: ThemePaletteId) => {
    setForm((current) => ({ ...current, themePalette }));
    onPreviewTheme(themePalette, themeMode);
  };

  const applyThemeModePreview = (nextThemeMode: ThemeMode) => {
    setThemeMode(nextThemeMode);
    onPreviewTheme(form.themePalette, nextThemeMode);
  };

  const applyDefaults = () => {
    setForm(defaultProfile);
    setThemeMode("light");
    onPreviewTheme(defaultProfile.themePalette, "light");
  };

  const handleAvatarChange = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.currentTarget.files?.[0];
    event.currentTarget.value = "";
    if (!file) {
      return;
    }
    if (!file.type.startsWith("image/")) {
      setAvatarError("请选择图片文件。");
      return;
    }
    try {
      const avatarDataUrl = await fileToAvatarDataUrl(file);
      updateField("avatarDataUrl", avatarDataUrl);
      setAvatarError("");
    } catch (error) {
      setAvatarError(error instanceof Error ? error.message : "头像读取失败。");
    }
  };

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    onSave(
      {
        ...form,
        displayName: form.displayName.trim() || "你",
        customInstructions: form.customInstructions.trim().slice(0, 1600)
      },
      themeMode
    );
  };

  const activeTone = TONE_STYLE_OPTIONS.find((option) => option.id === form.toneStyle) ?? TONE_STYLE_OPTIONS[0];
  const managedCounts = dataOverview?.counts;
  const shownConversationCount = managedCounts?.conversations ?? conversationCount;
  const shownFileCount = managedCounts?.files ?? fileCount;
  const shownOutputCount = managedCounts?.outputs ?? outputCount;

  return (
    <div className="modal-backdrop" role="presentation" ref={backdropRef} onMouseDown={(event) => event.target === event.currentTarget && onClose()}>
      <section className="user-settings-modal" role="dialog" aria-modal="true" aria-labelledby="user-settings-title">
        <header className="user-settings-header">
          <div className="user-settings-title">
            <span className="user-settings-icon" aria-hidden="true">
              <UserRound size={18} />
            </span>
            <div>
              <h2 id="user-settings-title">我的</h2>
              <p>个人资料、外观、偏好、账单和本机数据。</p>
            </div>
          </div>
          <button className="icon-button small" type="button" aria-label="关闭我的设置" onClick={onClose}>
            <X size={15} aria-hidden="true" />
          </button>
        </header>

        <form className="user-settings-body" onSubmit={handleSubmit}>
          <section className="settings-section profile-settings" aria-labelledby="profile-settings-title">
            <div className="settings-section-heading">
              <UserRound size={16} aria-hidden="true" />
              <h3 id="profile-settings-title">个人资料</h3>
            </div>
            <div className="profile-settings-grid">
              <div className="profile-avatar-preview" aria-label="当前头像">
                {form.avatarDataUrl ? <img src={form.avatarDataUrl} alt="" /> : <UserRound size={34} aria-hidden="true" />}
              </div>
              <div className="profile-fields">
                <label className="agent-field">
                  <span>显示名称</span>
                  <input value={form.displayName} maxLength={24} onChange={(event) => updateField("displayName", event.target.value)} />
                </label>
                <div className="avatar-actions">
                  <label className="text-button compact avatar-upload-button">
                    <UploadCloud size={14} aria-hidden="true" />
                    上传头像
                    <input type="file" accept="image/*" onChange={handleAvatarChange} />
                  </label>
                  <button className="text-button compact" type="button" onClick={() => updateField("avatarDataUrl", undefined)}>
                    使用默认
                  </button>
                </div>
                {avatarError ? <p className="settings-error">{avatarError}</p> : <p className="settings-note">头像会压缩后保存在本机浏览器。</p>}
              </div>
            </div>
          </section>

          <section className="settings-section" aria-labelledby="palette-settings-title">
            <div className="settings-section-heading">
              <Palette size={16} aria-hidden="true" />
              <h3 id="palette-settings-title">配色风格</h3>
            </div>
            <div className="theme-mode-switch" role="group" aria-label="明暗模式">
              <button className={themeMode === "light" ? "segmented-button is-active" : "segmented-button"} type="button" onClick={() => applyThemeModePreview("light")}>
                白天
              </button>
              <button className={themeMode === "dark" ? "segmented-button is-active" : "segmented-button"} type="button" onClick={() => applyThemeModePreview("dark")}>
                夜晚
              </button>
            </div>
            <div className="palette-grid">
              {palettes.map((palette) => (
                <button
                  className={form.themePalette === palette.id ? "palette-option is-active" : "palette-option"}
                  type="button"
                  onClick={() => applyPalettePreview(palette.id)}
                  key={palette.id}
                >
                  <span className="palette-swatches" aria-hidden="true">
                    {palette.swatches.map((color) => (
                      <i style={{ backgroundColor: color }} key={color} />
                    ))}
                  </span>
                  <strong>{palette.name}</strong>
                  <small>{palette.description}</small>
                </button>
              ))}
            </div>
          </section>

          <section className="settings-section" aria-labelledby="layout-settings-title">
            <div className="settings-section-heading">
              <SlidersHorizontal size={16} aria-hidden="true" />
              <h3 id="layout-settings-title">默认布局</h3>
            </div>
            <div className="settings-form-grid">
              <label className="settings-check">
                <input type="checkbox" checked={form.defaultSidebarOpen} onChange={(event) => updateField("defaultSidebarOpen", event.target.checked)} />
                <PanelLeft size={15} aria-hidden="true" />
                默认展开左侧栏
              </label>
              <label className="settings-check">
                <input type="checkbox" checked={form.defaultWorkbenchOpen} onChange={(event) => updateField("defaultWorkbenchOpen", event.target.checked)} />
                <PanelRight size={15} aria-hidden="true" />
                默认展开右侧工作台
              </label>
            </div>
          </section>

          <section className="settings-section personalization-settings" aria-labelledby="personalization-settings-title">
            <div className="settings-section-heading">
              <Sparkles size={16} aria-hidden="true" />
              <h3 id="personalization-settings-title">个性化</h3>
            </div>
            <div className="tone-grid" role="radiogroup" aria-label="回答语气偏好">
              {TONE_STYLE_OPTIONS.map((option) => (
                <button
                  className={form.toneStyle === option.id ? "tone-option is-active" : "tone-option"}
                  type="button"
                  role="radio"
                  aria-checked={form.toneStyle === option.id}
                  onClick={() => updateField("toneStyle", option.id)}
                  key={option.id}
                >
                  <strong>{option.label}</strong>
                  <small>{option.detail}</small>
                </button>
              ))}
            </div>
            <div className="tone-preview">
              <span>将写入上下文</span>
              <p>{activeTone.prompt}</p>
            </div>
            <label className="agent-field">
              <span>自定义指令</span>
              <textarea
                className="settings-textarea"
                value={form.customInstructions}
                maxLength={1600}
                placeholder="例如：我主要做多智能体系统研究；回答里不要使用某些我不喜欢的词；默认给我可验证步骤；涉及论文时请同时指出局限和可复现风险。"
                onChange={(event) => updateField("customInstructions", event.target.value)}
              />
            </label>
          </section>

          <section className="settings-section billing-settings" aria-labelledby="billing-settings-title">
            <div className="settings-section-heading settings-heading-with-action">
              <div>
                <BarChart3 size={16} aria-hidden="true" />
                <h3 id="billing-settings-title">账单</h3>
              </div>
              <button className="text-button compact" type="button" onClick={onRefreshBilling}>
                <RotateCcw size={13} aria-hidden="true" />
                刷新
              </button>
            </div>
            <BillingCards summary={billingSummary} />
            <BillingChart summary={billingSummary} />
            <BillingModelList summary={billingSummary} />
            <BillingToolList summary={billingSummary} />
            <p className="settings-note">这里是本项目侧估算，不等同于厂商控制台账单；缺少真实 usage 的旧消息会标记为估算。</p>
          </section>

          <section className="settings-section data-settings" aria-labelledby="data-settings-title">
            <div className="settings-section-heading settings-heading-with-action">
              <div>
                <Database size={16} aria-hidden="true" />
                <h3 id="data-settings-title">数据管理</h3>
              </div>
              <button className="text-button compact" type="button" onClick={onRefreshDataOverview}>
                <RotateCcw size={13} aria-hidden="true" />
                刷新数据
              </button>
            </div>
            <div className="data-stat-grid">
              <DataStat label="会话" value={shownConversationCount} />
              <DataStat label="材料" value={shownFileCount} />
              <DataStat label="结果文件" value={shownOutputCount} />
            </div>
            <DataStorageList overview={dataOverview} />
            <div className="settings-action-row">
              <button className="text-button" type="button" onClick={() => onExportSettings(form, themeMode)}>
                <Download size={14} aria-hidden="true" />
                导出本机设置
              </button>
              <button className="text-button" type="button" onClick={onExportDataManifest}>
                <Download size={14} aria-hidden="true" />
                导出数据清单
              </button>
              <button className="text-button" type="button" onClick={applyDefaults}>
                <RotateCcw size={14} aria-hidden="true" />
                填入默认设置
              </button>
            </div>
            <p className="settings-note">会话、材料解析缓存和生成文件仍由后端本地数据库与 data 目录管理；后续可继续加入完整数据导出、归档、清理输出文件和价格表导入。</p>
          </section>

          <section className="settings-section security-settings" aria-labelledby="security-settings-title">
            <div className="settings-section-heading">
              <ShieldCheck size={16} aria-hidden="true" />
              <h3 id="security-settings-title">环境与权限</h3>
            </div>
            <div className="settings-security-grid">
              <div>
                <span>工作区</span>
                <strong>{workspace?.name ?? "未绑定"}</strong>
              </div>
              <div>
                <span>权限</span>
                <strong>{workspace?.allow_write ? "允许写入" : "文件只读"} / {workspace?.allow_execute ? "Shell 开启" : "Shell 关闭"}</strong>
              </div>
            </div>
          </section>

          <footer className="user-settings-footer">
            <button className="text-button" type="button" onClick={onClose}>
              取消
            </button>
            <button className="primary-action settings-save-button" type="submit">
              保存设置
            </button>
          </footer>
        </form>
      </section>
    </div>
  );
}

function BillingCards({ summary }: { summary?: BillingSummary }) {
  const ranges = summary?.ranges;
  return (
    <div className="billing-card-grid">
      <BillingCard label="今日" item={ranges?.day} />
      <BillingCard label="本周" item={ranges?.week} />
      <BillingCard label="本月" item={ranges?.month} />
    </div>
  );
}

function BillingCard({ label, item }: { label: string; item?: BillingSummary["ranges"]["day"] }) {
  const toolCost = item?.tool_cost_usd ?? 0;
  return (
    <div className="billing-card">
      <span>{label}</span>
      <strong>{formatUsd(item?.total_cost_usd ?? 0)}</strong>
      <small>
        {formatTokens(item?.total_tokens ?? 0)} tokens{toolCost > 0 ? ` · 工具 ${formatUsd(toolCost)}` : ""}{item?.estimated ? " · 估算" : ""}
      </small>
    </div>
  );
}

function BillingChart({ summary }: { summary?: BillingSummary }) {
  const points = summary?.series ?? [];
  if (!points.length) {
    return <div className="billing-chart is-empty">暂无可绘制的调用记录</div>;
  }
  const maxCost = Math.max(...points.map((point) => point.total_cost_usd), 0.000001);
  const width = 540;
  const height = 118;
  const path = points
    .map((point, index) => {
      const x = points.length === 1 ? width / 2 : (index / (points.length - 1)) * width;
      const y = height - (point.total_cost_usd / maxCost) * (height - 18) - 9;
      return `${index === 0 ? "M" : "L"} ${x.toFixed(2)} ${y.toFixed(2)}`;
    })
    .join(" ");
  return (
    <div className="billing-chart">
      <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label="近 30 天费用趋势">
        <path className="billing-chart-area" d={`${path} L ${width} ${height} L 0 ${height} Z`} />
        <path className="billing-chart-line" d={path} />
      </svg>
      <div className="billing-chart-meta">
        <span>{points[0]?.date}</span>
        <strong>{formatUsd(summary?.ranges.month.total_cost_usd ?? 0)} / 本月</strong>
        <span>{points[points.length - 1]?.date}</span>
      </div>
    </div>
  );
}

function BillingModelList({ summary }: { summary?: BillingSummary }) {
  const models = summary?.by_model ?? [];
  if (!models.length) {
    return <p className="settings-note">还没有模型调用账单记录。</p>;
  }
  return (
    <div className="billing-model-list" aria-label="按模型拆分的费用">
      {models.slice(0, 6).map((item) => (
        <div className="billing-model-row" key={item.model_id}>
          <div>
            <strong>{item.display_name}</strong>
            <small>{item.provider} · {formatTokens(item.total_tokens)} tokens{item.estimated || item.price.estimated ? " · 估算" : ""}</small>
          </div>
          <span>{formatUsd(item.total_cost_usd)}</span>
        </div>
      ))}
    </div>
  );
}

function BillingToolList({ summary }: { summary?: BillingSummary }) {
  const tools = summary?.by_tool ?? [];
  if (!tools.length) {
    return null;
  }
  return (
    <div className="billing-tool-list" aria-label="按工具拆分的费用">
      {tools.slice(0, 6).map((item) => (
        <div className="billing-tool-row" key={item.kind}>
          <div>
            <strong>{item.label}</strong>
            <small>{item.calls.toLocaleString("zh-CN")} 次 · {item.units.toLocaleString("zh-CN")} 单位{item.estimated ? " · 估算" : ""}</small>
            <em>{item.note}</em>
          </div>
          <span>{formatUsd(item.total_cost_usd)}</span>
        </div>
      ))}
    </div>
  );
}

function DataStorageList({ overview }: { overview?: DataManagementOverview }) {
  if (!overview?.storage) {
    return <p className="settings-note">数据概览会在后端启动后自动加载。</p>;
  }
  const rows = [
    ["database", "数据库"],
    ["uploads", "上传材料"],
    ["outputs", "生成结果"],
    ["logs", "运行日志"]
  ] as const;
  return (
    <div className="data-storage-list" aria-label="本地数据目录占用">
      {rows.map(([key, label]) => {
        const item = overview.storage[key];
        return (
          <div className="data-storage-row" key={key}>
            <div>
              <strong>{label}</strong>
              <small>{item?.files ?? 0} 个文件</small>
            </div>
            <span>{formatMb(item?.mb ?? 0)}</span>
          </div>
        );
      })}
    </div>
  );
}

function DataStat({ label, value }: { label: string; value: number | string }) {
  return (
    <div className="data-stat">
      <span>{label}</span>
      <strong>{typeof value === "number" ? value.toLocaleString("zh-CN") : value}</strong>
    </div>
  );
}

function formatUsd(value: number) {
  return value < 0.01 && value > 0 ? "< $0.01" : `$${value.toFixed(2)}`;
}

function formatTokens(value: number) {
  if (value >= 1_000_000) {
    return `${(value / 1_000_000).toFixed(2)}M`;
  }
  if (value >= 1_000) {
    return `${(value / 1_000).toFixed(1)}K`;
  }
  return value.toLocaleString("zh-CN");
}

function formatMb(value: number) {
  return `${Number(value || 0).toLocaleString("zh-CN", { maximumFractionDigits: 2 })} MB`;
}

async function fileToAvatarDataUrl(file: File) {
  const imageUrl = URL.createObjectURL(file);
  try {
    const image = await loadImage(imageUrl);
    const size = 256;
    const canvas = document.createElement("canvas");
    canvas.width = size;
    canvas.height = size;
    const context = canvas.getContext("2d");
    if (!context) {
      throw new Error("当前浏览器无法处理头像。");
    }
    const sourceSize = Math.min(image.naturalWidth, image.naturalHeight);
    const sx = Math.max(0, (image.naturalWidth - sourceSize) / 2);
    const sy = Math.max(0, (image.naturalHeight - sourceSize) / 2);
    context.clearRect(0, 0, size, size);
    context.drawImage(image, sx, sy, sourceSize, sourceSize, 0, 0, size, size);
    return canvas.toDataURL("image/webp", 0.84);
  } finally {
    URL.revokeObjectURL(imageUrl);
  }
}

function loadImage(src: string) {
  return new Promise<HTMLImageElement>((resolve, reject) => {
    const image = new Image();
    image.onload = () => resolve(image);
    image.onerror = () => reject(new Error("头像图片无法读取。"));
    image.src = src;
  });
}
