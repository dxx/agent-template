# AGENTS.md

面向 AI 编程助手的项目指南。修改本仓库代码前请先读这里。

## 项目概述

AI Agent 服务模板，基于 **LangChain 1.3 + LangGraph + FastAPI**。提供多子代理协作、路由代理编排、人工审批（HITL）、Skills 技能系统、MCP 工具接入、流式对话与消息管理。

- Python 3.12+，包管理用 `uv`
- 源码根目录是 `src/`，包内导入写 `from agent.xxx` / `from web.xxx`（不是 `from src.agent.xxx`）
- 详细设计文档在 `docs/`，改动架构前先看对应文档

## 常用命令

```bash
uv sync                                  # 安装依赖
uv run src/main.py                       # 启动服务（dev 环境自动热重载）
uv run python -m compileall -q src       # 语法自检（无 lint/typecheck 工具）
PYTHONPATH=src uv run python -c "import web.server"   # 导入自检
```

**没有单元测试框架**，验证方式是 `tests/*.http`（IDEA/VSCode 的 REST Client 手动跑）。

## 目录结构

```
src/
  agent/            # Agent 体系（与 web 层解耦）
    llm/            # 模型创建（create_chat_model，按 provider 拼 extra_body）
    memory/         # context / state / checkpointer / store / namespace
    middleware/     # 自定义中间件（prebuild/、local_filesystem、system_time…）
    permission/     # 权限模型（tools.py 工具权限、agents.py 子代理权限、roles.py 角色解析）
    subagents/      # 子代理体系（main.py 组装；permission/ 为带权限的并行体系）
    router/         # 路由代理体系（agent.py 组装；permission/ 为带权限的并行体系）
    hitl/           # 人工审批
    executor/       # stream_events：把 graph 事件转成统一 Event
    prompts/ tools/ skills/
  web/              # FastAPI 层（api/ service/ middleware/ schemas/）
```

## 代码约定

- **注释与文档字符串用中文**，与既有代码保持一致
- 类型标注齐全；公开函数写 docstring（Args/Returns）
- 日志用 `from log import get_logger`，格式 `logger.info("xxx=%s", value)`
- 异常：自定义异常放 `src/exception/`，统一在 `web/server.py` 的全局异常处理器里转成 `ApiResult`
- 配置：`src/config/settings.py` + `.env` / `.env.dev` / `.env.prod`，不要在业务代码里读环境变量

## 关键机制

### 中间件顺序语义（`create_agent` 的 middleware 列表）

- `before_*` 钩子：按列表**正序**执行
- `after_*` 钩子：按列表**倒序**执行
- `wrap_*` 钩子：**嵌套**，列表靠前的包住靠后的

由此产生两条硬性约定：

1. `ToolPermissionMiddleware` 必须放在 middleware 列表**最后**（最内层），否则看不到 `SkillsMiddleware` / `MCPClientMiddleware` 动态注入的工具。
2. 权限校验抛出的异常要能被 `ToolErrorHandlingMiddleware` 捕获并转成模型可见的错误 ToolMessage → 校验点必须落在**工具执行内部**或比 `ToolErrorHandlingMiddleware` 更内层，不能在更外层的中间件里直接抛。

### 权限体系

- 权限随请求上下文传递：`AppAgentContext.permission_tools`（工具名集合）/ `permission_agents`（子代理名集合），`None` 表示不限制。**不要用全局变量存"当前用户权限"**，主 Agent 是全局单例，并发会串号。
- 角色来自请求头 `user-role`，支持逗号分隔多角色，权限取并集（`agent/permission/roles.py` 的 `parse_roles`）。
- 工具权限两层：`wrap_model_call` 过滤可见工具（模型看不见），`wrap_tool_call` 执行前兜底。判定逻辑支持注入自定义 `predicate`。
- 子代理权限两层：
  - `SubAgentMiddleware`（`task` 工具）：可见性=按权限重写 `task` 工具描述里的代理清单（一个都无权就移除 `task` 工具）；兜底=在 `task` 工具函数内部校验，抛 `PermissionError`（措辞伪装成"未知代理"）。
  - `RouteAgentMiddleware`（`route` 工具）：可见性=按权限生成路由提示词里的代理清单；兜底=过滤路由结果 + 调用前再判一次（无权则跳过，静默不暴露权限差异）。
- HITL 与权限共存时：HITL 的 `when` 必须复用**同一个权限中间件实例**的 `is_permitted`，否则会出现"无权限却弹审批"或"HITL 放行但被强制点拒绝"的分叉。

### 路由代理的内部结构

`RouteAgentMiddleware` 内部是 `router -> call_agent -> join` 的 StateGraph：

- 子代理**不是**独立的 tool，而是 `route` 工具的参数（`agent_name`）；代理清单在**工具描述/提示词**里
- 路由结果存 `RouterState.routers`，用 `Send` 分发到 `call_agent`
- `RouteTask` 是 **TypedDict**（不是 pydantic 模型）：运行时就是 dict，序列化进 checkpoint 不需要注册自定义类型（langgraph 的 msgpack 只允许白名单类型，自定义 pydantic 类型会在反序列化时告警、未来版本会被拦截）

### checkpointer / store

- `MEMORY_BACKEND=postgres` 走 Postgres，否则用内存实现
- `thread_id` 由 `user_id + chat_id` 哈希得到 → **不同接口共用同一 chat-id 会共享会话历史**
- namespace 前缀见 `agent/memory/namespace.py` 的 `ns()`
