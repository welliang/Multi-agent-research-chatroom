import type { ThemePaletteId } from "../types";

export type ThemePaletteOption = {
  id: ThemePaletteId;
  name: string;
  description: string;
  swatches: [string, string, string];
};

export const THEME_PALETTES: ThemePaletteOption[] = [
  {
    id: "graphite-slate",
    name: "石墨岩灰",
    description: "近中性的暖灰底色配冷调蓝色主操作色,克制而专业,适合长时间阅读的研究界面。低饱和中性色让蓝色强调更突出,深色模式以近黑石墨为底。",
    swatches: ["#3a5bd9", "#0d9488", "#fbfbfa"]
  },
  {
    id: "sage-editorial",
    name: "鼠尾草",
    description: "带极淡绿调的纸白底色,搭配沉静的森林绿主色,呼应自然书写氛围。中性色偏暖绿,适合知识整理与笔记类产品,长时间观看不刺眼。",
    swatches: ["#3f7d54", "#c2703d", "#fafbf7"]
  },
  {
    id: "indigo-focus",
    name: "靛蓝聚焦",
    description: "灵感来自 Linear 的冷调蓝灰底与紫罗兰主色,科技感强又克制。极淡冷灰背景配高对比文本,紫色主操作色营造专注的产品感。",
    swatches: ["#5b4ad1", "#3a7bd5", "#fcfcfd"]
  },
  {
    id: "warm-sand",
    name: "暖砂赭",
    description: "灵感取自 Notion 的米白纸感底色与赭橙强调,温暖亲和。低饱和暖中性让界面像纸张一样耐看,赭橙主色用于行动按钮显得有人情味。",
    swatches: ["#b3541e", "#3f7d6e", "#fcfbf8"]
  },
  {
    id: "vercel-mono",
    name: "极简单色",
    description: "Vercel/Geist 风格的纯黑白极简体系,中性色阶克制,仅以一抹蓝色作为唯一强调。背景为纯白/纯黑,文本对比极高,适合工程感强的工具。",
    swatches: ["#0060df", "#7c3aed", "#ffffff"]
  },
  {
    id: "ocean-teal",
    name: "海洋青",
    description: "清冷的青灰底色配深青主操作色,带来清爽专注的氛围。背景近中性微冷,文本高对比,青色既现代又不喧宾夺主,适合数据与研究类面板。",
    swatches: ["#0d7d8c", "#c2603d", "#f7fafa"]
  },
  {
    id: "plum-dusk",
    name: "暮色梅紫",
    description: "极淡紫调的中性底色搭配饱满的梅紫主色,优雅而有创意气质。中性色带一丝紫味形成统一色温,深色模式以近黑紫为底,强调色亮而不刺。",
    swatches: ["#9333a8", "#3a7bd5", "#fdfbfd"]
  },
  {
    id: "apple-graphite",
    name: "苹果石墨",
    description: "遵循 Apple HIG 的中性灰体系与系统蓝,干净通透。极淡冷白背景与近纯黑深色模式,系统蓝作为主操作色,呈现克制的高级桌面观感。",
    swatches: ["#0071e3", "#34c759", "#fbfbfd"]
  },
  {
    id: "forest-slate",
    name: "林间石板",
    description: "取自 GitHub Primer 的中性灰与成功绿,沉稳可靠。纯白/深炭背景配高对比文本,绿色主色传达确定与进展,适合代码与研究协作工具。",
    swatches: ["#1a7f37", "#0969da", "#ffffff"]
  },
  {
    id: "amber-studio",
    name: "琥珀工作室",
    description: "Raycast 风格的暖中性底配琥珀主色,深色模式尤为出彩。低饱和暖灰让界面安静,琥珀金作为行动色温暖醒目,营造专注的创作工坊氛围。",
    swatches: ["#a85f0c", "#2f7d6e", "#fdfcf9"]
  }
];

export const DEFAULT_THEME_PALETTE: ThemePaletteId = "graphite-slate";
