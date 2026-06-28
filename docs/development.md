# 开发说明

## 后端结构

- `app/api`：Flask 路由层，只负责参数接收和统一响应。
- `app/services`：业务服务层，处理模型配置、会话、文件、工作区、模板和日志。
- `app/core`：艾特解析、权限校验、thinking 策略和聊天编排。
- `app/adapters`：模型适配层。第一版包含 mock 与 OpenAI 兼容调用路径。
- `app/models`：SQLAlchemy 数据模型。

## 前端结构

- `src/api`：接口封装。
- `src/components`：三栏工作台组件。
- `src/styles`：CSS 变量主题、响应式与投屏样式。
- `src/App.tsx`：状态编排与 API 调用。

## 设计原则

- 前端状态尽量直接派生，避免 effect 同步派生状态。
- 可点击元素使用 `button`，图标按钮提供 `aria-label`。
- 动画只使用 `transform` 与 `opacity`，并支持 `prefers-reduced-motion`。
- 长文本容器使用 `min-width: 0`、`overflow-wrap`、`text-overflow` 等防溢出处理。
