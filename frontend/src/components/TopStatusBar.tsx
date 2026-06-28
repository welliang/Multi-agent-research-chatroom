import Activity from "lucide-react/dist/esm/icons/activity";
import Monitor from "lucide-react/dist/esm/icons/monitor";
import Moon from "lucide-react/dist/esm/icons/moon";
import Sun from "lucide-react/dist/esm/icons/sun";
import UserRound from "lucide-react/dist/esm/icons/user-round";
import type { ThemeMode, UserProfile } from "../types";

type Props = {
  userProfile: UserProfile;
  theme: ThemeMode;
  presentationMode: boolean;
  onToggleTheme: () => void;
  onTogglePresentation: () => void;
  onOpenUserSettings: () => void;
};

export function TopStatusBar({
  userProfile,
  theme,
  presentationMode,
  onToggleTheme,
  onTogglePresentation,
  onOpenUserSettings
}: Props) {
  return (
    <header className="top-status">
      <a className="skip-link" href="#chat-input">
        跳到输入框
      </a>
      <div className="brand-block">
        <div className="brand-mark" aria-hidden="true">
          <Activity size={18} />
        </div>
        <div>
          <h1>多模型AI科研聊天室</h1>
          <p>Research Console</p>
        </div>
      </div>

      <div className="top-actions">
        <button className="icon-button" type="button" aria-label="切换明暗主题" title={theme === "dark" ? "切换到白天模式" : "切换到夜晚模式"} onClick={onToggleTheme}>
          <span aria-hidden="true">{theme === "dark" ? <Sun size={18} /> : <Moon size={18} />}</span>
        </button>
        <button
          className={presentationMode ? "icon-button is-active" : "icon-button"}
          type="button"
          aria-label="切换投屏模式"
          title="投屏模式"
          onClick={onTogglePresentation}
        >
          <span aria-hidden="true">
            <Monitor size={18} />
          </span>
        </button>
        <button className="user-menu-button icon-only" type="button" aria-label="打开我的设置" title="我的" onClick={onOpenUserSettings}>
          <span className={userProfile.avatarDataUrl ? "top-user-avatar has-image" : "top-user-avatar"} aria-hidden="true">
            {userProfile.avatarDataUrl ? <img src={userProfile.avatarDataUrl} alt="" /> : <UserRound size={17} />}
          </span>
        </button>
      </div>
    </header>
  );
}
