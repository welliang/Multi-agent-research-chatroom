import Bot from "lucide-react/dist/esm/icons/bot";
import UserRound from "lucide-react/dist/esm/icons/user-round";
import type { ChatMessage, UserProfile } from "../types";

type Props = {
  message: ChatMessage;
  userProfile?: UserProfile;
  isLive?: boolean;
};

type AvatarMeta = {
  brand: string;
  label: string;
  initials: string;
  src?: string;
};

const ICON_SOURCES: Record<string, string> = {
  openai: "/avatars/openai.png",
  anthropic: "/avatars/anthropic.png",
  deepseek: "/avatars/deepseek.png",
  gemini: "/avatars/gemini.png",
  qwen: "/avatars/qwen.png",
  doubao: "/avatars/doubao.png",
  xai: "/avatars/xai.png",
  zai: "/avatars/zai.png",
  kimi: "/avatars/kimi.png",
  local: "/avatars/local.png",
  custom: "/avatars/custom.png"
};

/** Brand key for a message (e.g. "anthropic", "deepseek", "user"), so the row
 * can carry a brand accent that matches its avatar. */
export function resolveMessageBrand(message: ChatMessage): string {
  return message.message_type === "user" ? "user" : modelAvatar(message).brand;
}

export function ModelAvatar({ message, userProfile, isLive = false }: Props) {
  const isUser = message.message_type === "user";
  const avatar = isUser ? userAvatar(userProfile) : modelAvatar(message);

  return (
    <span
      className={`model-avatar avatar-${avatar.brand}${avatar.src ? " has-image" : ""}${isLive ? " is-live" : ""}`}
      role="img"
      aria-label={avatar.label}
      title={avatar.label}
    >
      {avatar.src ? (
        <img
          key={avatar.src}
          src={avatar.src}
          alt=""
          aria-hidden="true"
          onError={(event) => {
            event.currentTarget.hidden = true;
          }}
        />
      ) : null}
      <span className="model-avatar-fallback" aria-hidden="true">
        {isUser ? <UserRound size={18} /> : avatar.initials || <Bot size={18} />}
      </span>
    </span>
  );
}

function userAvatar(profile?: UserProfile): AvatarMeta {
  return {
    brand: "user",
    label: profile?.displayName || "你",
    initials: profile?.displayName?.slice(0, 2).toUpperCase() || "你",
    src: profile?.avatarDataUrl
  };
}

function modelAvatar(message: ChatMessage): AvatarMeta {
  const display = message.model_name || message.role || "AI";
  const key = `${message.model_id ?? ""} ${message.model_name ?? ""} ${message.role ?? ""}`.toLowerCase();

  if (key.includes("claude") || key.includes("anthropic")) {
    return brandAvatar("anthropic", display, "Claude");
  }
  if (key.includes("gemini") || key.includes("google")) {
    return brandAvatar("gemini", display, "Gemini");
  }
  if (key.includes("deepseek") || key.includes("深度求索")) {
    return brandAvatar("deepseek", display, "DeepSeek");
  }
  if (key.includes("glm") || key.includes("zai") || key.includes("z.ai") || key.includes("智谱")) {
    return brandAvatar("zai", display, "GLM");
  }
  if (key.includes("qwen") || key.includes("dashscope") || key.includes("通义") || key.includes("alibaba")) {
    return brandAvatar("qwen", display, "Qwen");
  }
  if (key.includes("doubao") || key.includes("豆包") || key.includes("volces") || key.includes("volcengine") || key.includes("seed-2")) {
    return brandAvatar("doubao", display, "豆包");
  }
  if (key.includes("kimi") || key.includes("moonshot")) {
    return brandAvatar("kimi", display, "Kimi");
  }
  if (key.includes("grok") || key.includes("xai") || key.includes("x.ai")) {
    return brandAvatar("xai", display, "Grok");
  }
  if (key.includes("openai") || key.includes("gpt-") || key.includes("o3") || key.includes("o4")) {
    return brandAvatar("openai", display, "OpenAI");
  }
  if (key.includes("local")) {
    return brandAvatar("local", display, "Local");
  }

  return {
    brand: "custom",
    label: display,
    initials: compactInitials(display),
    src: ICON_SOURCES.custom
  };
}

function brandAvatar(brand: string, display: string, label: string): AvatarMeta {
  return {
    brand,
    label: `${label} · ${display}`,
    initials: brand === "openai" ? "AI" : compactInitials(label),
    src: ICON_SOURCES[brand]
  };
}

function compactInitials(value: string) {
  const cleaned = value.replace(/[^a-zA-Z0-9\u4e00-\u9fa5]+/g, " ").trim();
  if (!cleaned) {
    return "AI";
  }
  const parts = cleaned.split(/\s+/).filter(Boolean);
  const latin = parts
    .map((part) => part[0])
    .join("")
    .slice(0, 3)
    .toUpperCase();
  return latin || cleaned.slice(0, 2).toUpperCase();
}
