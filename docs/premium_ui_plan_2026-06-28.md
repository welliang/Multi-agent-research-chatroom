# 前端「高级感」全量升级计划 — 2026-06-28

基于已安装的 GSAP skills（`.claude/skills/`，全部插件免费）+ 多智能体审计（catalog + 7 区域 audit + synthesis）产出。
用户决定：**全量 Phase 0–3**。

## 核心判断
高级感的 80% 来自 ① 统一设计令牌（字阶/间距/景深阴影/圆角）+ ② 一条项目专属签名缓动曲线（CustomEase）。
插件（SplitText/Flip/DrawSVG）是点睛。**先夯地基 → 再做静态质感 → 最后上编排。**

## 设计原则
1. 克制即奢华：每个效果只服务「内容/层级/状态」之一；位移 ≤16px、入场 0.4–0.6s、收尾沉稳。
2. 令牌先行：所有质感先在 theme.css 收敛为语义令牌，组件只引用变量。
3. 签名缓动统一：CustomEase 注册 entrance/exit，gsap.defaults 与 CSS cubic-bezier 镜像同曲线。
4. 有色分层景深：阴影 = ambient（大扩散低透明）+ contact（小方向），掺极少主色，light/dark 各调。
5. 性能红线：只动 transform/opacity/CSS 变量，绝不动 width/height/box-shadow(长列表)/top。
6. 可访问性内建：gsap.matchMedia({reduceMotion}) 让重型效果在减动时根本不注册。
7. 严守 memo 与流式契约：MessageBubble 入场只挂载一次；增量动效按 id/长度只对新增触发。
8. 主题/配色无关：双主题 + 10 配色全用 CSS 变量 + color-mix；stroke/glow 用 currentColor。

## Phase 0 — 令牌地基与缓动统一
- theme.css：模块化字阶 `--text-*` + `--tracking-*` + `--leading-*`；4px 间距 `--space-*`；圆角体系 `--radius-sm/lg/pill/modal`；**4–5 级双层带色温阴影** `--shadow-xs/sm/md/lg/xl` + `--shadow-card/raised`（light/dark 各调）；缓动镜像 `--ease-entrance/--ease-exit` + `--speed-micro/slow`。
- gsap.ts：registerPlugin(CustomEase)；EASE_ENTRANCE/EASE_EXIT；gsap.defaults({ease,duration:0.6})；导出 DUR；matchMedia 封装。
- App.tsx：首屏进场前 gsap.set(autoAlpha:0) 初态守卫。
- 修硬编码颜色（user-attachment 绿、#2f8f6b 兜底）+ 删冗余 graphite-slate 块 + 中性灰色温。

## Phase 1 — 静态质感与材质层级（纯 CSS）
气泡景深分层 + 去尖角 tail · 多 agent 身份线索（品牌色带入气泡左缘） · 统一选中态（描边+低透明面+左 accent，去模板纯色满灌） · 卡片 vs 控件材质分层 + 右栏第二层景深 · 参与下拉令牌化+玻璃化 · 弹窗背板暗角+双层阴影 · 排版层级 · 聚焦光晕+发送质感+长滚动 mask 渐隐 · 珠点/连线材质升级。

## Phase 2 — 核心动效统一 + 流式活体反馈
消除入场双跑 · streaming 光标 + 思考态扫光 · 流式逐词揭示（非 memo 内层子组件/仅 completed 一次） · 弹窗 useModalExit 出场 + 差异化入场 · send-off 反馈 + avatar is-live 降躁 · 列表/弹窗内容 stagger。

## Phase 3 — 高级编排与点睛
首屏 timeline 分层 + 背景 aurora/指针视差 · 栏目折叠/列表 Flip 连续 · Agent 时间线 DrawSVG 生长 · FileTree 成树（chevron 旋转+引导线） · 任务模式滑动指示器 + tuning crossfade · 计数 tween + 指针 sheen。

## 新插件（按阶段注册）
CustomEase(P0) → SplitText(P2) → Flip / DrawSVG(P3)，可选 ScrollTrigger / Observer / MorphSVG。

## 护栏
流式不放 MessageBubble 顶层；性能只走合成层；matchMedia 让重型效果减动时不注册；零硬编码颜色、新阴影 light/dark 各调；克制优先，否决炫技；Flip 在减动直接落末态；令牌大重构分批 + 双主题逐区目检。
