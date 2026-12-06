# 概述

专用于 AI Agent 服务的项目模版，基于 LangChain + LangGraph 构建，支持多子代理协作、路由代理协作和人工审批流程。

## 技术栈

- **Python**: 3.12+
- **Web 框架**: FastAPI
- **Agent 框架**: LangChain + LangGraph
- **LLM**: OpenAI API (兼容)
- **包管理**: uv
- **服务器**: Uvicorn

## 项目结构

```
agent-template/
├── src/
│   ├── main.py                 # 应用入口
│   ├── config/                 # 配置管理
│   │   ├── settings.py         # Pydantic Settings
│   │   ├── types.py            # 配置类型定义
│   │   └── constants.py        # 项目路径常量
│   ├── agent/                  # Agent 核心模块
│   │   ├── subagents/          # 子代理模块
│   │   │   ├── main.py         # 主 Agent 创建函数
│   │   │   ├── file_manager.py # 文件管理代理
│   │   │   ├── research.py     # 研究代理
│   │   │   ├── writing.py      # 写作代理
│   │   │   ├── review.py       # 审核代理
│   │   │   ├── greeting.py     # 问候代理
│   │   │   ├── user.py         # 用户代理
│   │   │   ├── agent_enum.py   # 子代理枚举
│   │   │   └── permission/     # 带权限的子代理体系（与常规体系并行）
│   │   │       ├── main.py         # 带权限的主 Agent 创建函数
│   │   │       ├── file_manager.py # 带权限的文件管理代理
│   │   │       ├── research.py     # 带权限的研究代理
│   │   │       ├── greeting.py     # 带权限的问候代理
│   │   │       └── user.py         # 带权限的用户代理
│   │   ├── router/             # 路由代理模块
│   │   │   ├── agent.py        # 路由模式主 Agent 创建函数
│   │   │   ├── hold.py         # 任务代理注册表
│   │   │   ├── file_manager.py # 路由文件管理代理
│   │   │   ├── research.py     # 路由研究代理
│   │   │   ├── writing.py      # 路由写作代理
│   │   │   ├── review.py       # 路由审核代理
│   │   │   ├── greeting.py     # 路由问候代理
│   │   │   └── permission/     # 带权限的路由代理体系（与常规体系并行）
│   │   │       ├── main.py         # 带权限的路由主 Agent 创建函数
│   │   │       ├── file_manager.py # 带权限的路由文件管理代理
│   │   │       ├── research.py     # 带权限的路由研究代理
│   │   │       ├── writing.py      # 带权限的路由写作代理
│   │   │       ├── review.py       # 带权限的路由审核代理
│   │   │       ├── greeting.py     # 带权限的路由问候代理
│   │   │       └── user.py         # 带权限的路由用户代理
│   │   ├── permission/         # 权限模型
│   │   │   ├── roles.py        # 角色解析（支持多角色取并集）
│   │   │   ├── tools.py        # 工具权限表（角色 → 权限标识 → 工具名）
│   │   │   └── agents.py       # 子代理权限表（sub-agent 与 router 各一张）
│   │   ├── hitl/               # 人工介入模块
│   │   │   └── approve.py      # 审批内容生成
│   │   ├── llm/                # LLM 模型封装
│   │   │   └── model.py
│   │   ├── middleware/         # 中间件
│   │   │   ├── __init__.py     # 中间件导出
│   │   │   ├── local_filesystem.py  # 本地文件系统
│   │   │   ├── message_record.py    # 记录对话消息
│   │   │   ├── system_time.py  # 系统时间注入
│   │   │   └── prebuild/       # 预构建中间件
│   │   │       ├── skills.py   # Skills 支持
│   │   │       ├── subagents.py           # 子代理支持
│   │   │       ├── router_agent.py        # 路由代理支持
│   │   │       ├── task_agent.py          # 任务代理基类与代理权限策略
│   │   │       ├── tool_calls_patch.py    # 工具调用检查
│   │   │       ├── tool_error_handling.py # 工具调用错误处理
│   │   │       ├── tool_permission.py     # 工具权限控制
│   │   │       └── mcp_client.py          # MCP Client 中间件
│   │   ├── memory/             # 状态管理
│   │   │   ├── accessor.py     # Checkpointer/Store 入口
│   │   │   ├── state.py        # Agent 状态定义
│   │   │   ├── router_state.py # 路由代理状态定义
│   │   │   ├── context.py      # Agent 上下文定义
│   │   │   ├── postgres_checkpointer.py  # Postgres Checkpointer
│   │   │   └── postgres_store.py         # Postgres Store
│   │   ├── prompts/            # 提示词
│   │   │   └── agent_prompts.py
│   │   └── tools/              # 工具函数
│   │       ├── file.py
│   │       ├── greet.py
│   │       └── user.py
│   ├── web/                    # Web 服务
│   │   ├── server.py           # FastAPI 应用
│   │   ├── api/                # API 路由
│   │   │   ├── __init__.py     # 路由模块导出
│   │   │   ├── health.py       # 健康检查路由
│   │   │   ├── chat.py         # 对话路由
│   │   │   ├── router_chat.py # 路由 Agent 对话路由
│   │   │   ├── permission_chat.py       # 带权限的对话路由
│   │   │   ├── router_permission_chat.py # 带权限的路由对话路由
│   │   │   └── message.py      # 消息管理路由
│   │   ├── middleware/         # 中间件
│   │   │   ├── auth.py         # 认证中间件
│   │   │   ├── permission.py   # 权限中间件（解析角色并注入权限）
│   │   │   └── chat.py         # 对话状态中间件
│   │   ├── schemas/            # 数据模型
│   │   │   ├── chat.py         # 对话相关模型
│   │   │   ├── message.py      # 消息相关模型
│   │   │   ├── api.py          # API 通用模型
│   │   │   ├── api_code.py     # 响应码定义
│   │   │   └── state.py        # 应用状态模型
│   │   ├── service/            # 服务层
│   │   │   ├── chat_service.py # 对话服务
│   │   │   ├── router_chat_service.py # 路由 Agent 对话服务
│   │   │   ├── permission_chat_service.py       # 带权限的对话服务
│   │   │   ├── router_permission_chat_service.py # 带权限的路由对话服务
│   │   │   └── message_service.py # 消息服务
│   ├── session/                # 会话管理
│   │   ├── __init__.py
│   │   └── chat.py             # 对话会话管理
│   ├── log/                    # 日志模块
│   │   └── log.py
│   ├── monitor/                # 链路追踪模块
│   │   └── tracing.py          # OpenTelemetry 追踪
│   ├── utils/                  # 工具函数
│   │   ├── http_client.py
│   │   └── json_util.py
│   ├── exception/              # 异常定义
│   │   └── sys.py              # 系统异常
│   └── skills/                 # 技能目录
│       └── greeting/           # 示例技能
│           ├── SKILL.md
│           └── references/
│               └── greeting.md
├── tests/
│   ├── chat_api.http                # 子代理模式对话 API 测试
│   ├── router_chat_api.http         # 路由模式对话 API 测试
│   ├── permission_chat_api.http     # 带权限的对话 API 测试
│   ├── router_permission_chat_api.http # 带权限的路由对话 API 测试
│   ├── human-in-the-loop.http       # 人工介入 API 测试
│   ├── mcp.http                     # MCP 工具 API 测试
│   ├── message_api.http             # 消息管理 API 测试
│   ├── multimodal_api.http          # 多模态 API 测试
│   └── skills_api.http              # 技能 API 测试
├── pyproject.toml              # 项目配置
├── .env.example                # 环境变量示例
├── .env                        # 公共环境变量
├── .env.dev                    # 开发环境变量
├── .env.prod                   # 生产环境变量
├── .python-version             # Python 版本
├── LICENSE
└── README.md
```

## 核心模块

### Agent 模块 (`src/agent/`)

**主 Agent** - 通过 `create_main_agent()` 创建（位于 `subagents/main.py`），负责整体对话协调，通过 `task` 工具调度子代理。

**路由 Agent** - 通过 `create_router_agent()` 创建（位于 `router/agent.py`），使用 `RouteAgentMiddleware` 注册 `route` 工具。主 Agent 调用该工具后，内部 `StateGraph` 会先根据用户输入选择一个或多个路由任务代理，再并发调用对应代理并合并结果。

**状态与持久化** (`agent/memory/`):
- `accessor.py`: Checkpointer 和 Store 的统一入口
  - `get_checkpointer()`: 获取当前 checkpointer，按 `MEMORY_BACKEND` 返回 Postgres 或内存实现
  - `get_store()`: 获取当前 store，按 `MEMORY_BACKEND` 返回 Postgres 或内存实现
  - `init_checkpointer()` / `close_checkpointer()`: 按需初始化和关闭 Postgres Checkpointer 连接池
  - `init_store()` / `close_store()`: 按需初始化和关闭 Postgres Store 连接池
- `AppAgentContext`: 用户上下文，包含 `user_id`、`agents`（指定的任务代理，为空时由路由模型自动选择）、`permission_tools`（允许使用的工具名集合）、`permission_agents`（允许调用的子代理名集合），后两者为 `None` 表示不限制
- `AppAgentState`: Agent 状态，继承自 `AgentState`，包含 `sub_agent_calls` 记录调用的子代理
- `RouterState`: 路由代理状态，包含 `query`、`target_agents`、`routers`、`router`、`results` 和 `final_result`
- 默认使用内存存储 (`InMemorySaver` 和 `InMemoryStore`)，通过 `MEMORY_BACKEND=postgres` 切换为 PostgreSQL

**中间件系统**:

| 中间件 | 功能 |
|--------|------|
| `SubAgentMiddleware` | 子代理调度，通过 `task` 工具分发任务给子代理 |
| `RouteAgentMiddleware` | 路由代理调度，通过 `route` 工具自动选择并调用路由任务代理 |
| `SkillsMiddleware` | 技能系统支持，动态加载技能，向系统提示词注入可用技能列表 |
| `SummarizationMiddleware` | 消息超过 30 条或 token 超过 10000 时自动摘要 |
| `ToolCallsPatchMiddleware` | 检查工具调用是否正确执行，补充缺失的 ToolMessage |
| `ToolErrorHandlingMiddleware` | 工具调用错误时返回 ToolMessage，让 agent 继续运行 |
| `HumanInTheLoopMiddleware` | 人工介入，支持 approve/reject 决策 |
| `MCPClientMiddleware` | MCP Client 中间件，连接 MCP Server 并动态注入工具 |
| `ToolPermissionMiddleware` | 工具权限控制，把无权使用的工具从模型可见列表移除，并在执行前兜底校验 |
| `FilesystemMiddleware` | 本地系统文件，提供本地文件操作工具 |
| `MessageRecordMiddleware` | 记录用户和 Agent 的对话消息 |
| `SystemTimeMiddleware` | 动态注入系统当前时间到提示词，帮助 Agent 准确回答时间相关问题 |

**权限模型** (`agent/permission/`):
- `roles.py`: 角色解析 `parse_roles()`，支持请求头 `user-role` 逗号分隔的多个角色，各角色权限取并集
- `tools.py`: 工具权限表，`ROLE_PERMISSIONS`（角色 → 权限标识）与 `PERMISSION_TOOLS`（权限标识 → 工具名，支持 `prefix*` 通配符）
- `agents.py`: 子代理权限表，sub-agent 体系与 router 体系各一张，解析出允许调用的代理名集合
- 权限随请求上下文传递（`AppAgentContext.permission_tools` / `permission_agents`），不使用全局变量

**子代理系统** (`subagents/`):

| 子代理 | 功能 |
|--------|------|
| `FileManagerAgent` | 文件管理（读取/写入） |
| `ReseachAgent` | 从多个信息源收集整理信息 |
| `WritingAgent` | 撰写高质量内容 |
| `ReviewAgent` | 审核文本并提供改进建议 |
| `GreetingAgent` | 处理问候和基础交互 |
| `UserAgent` | 用户相关操作代理 |

- `permission/`: 带权限的并行体系，主 Agent 用 `SubAgentMiddleware(agent_permission=...)` 控制可调度的子代理

**路由代理系统** (`router/`):

| 路由任务代理 | 功能 |
|--------------|------|
| `FileManagerAgent` | 文件管理（读取/写入），支持人工审批 |
| `ResearchAgent` | 从多个信息源收集整理信息 |
| `WritingAgent` | 撰写高质量内容 |
| `ReviewAgent` | 审核文本并提供改进建议 |
| `GreetingAgent` | 处理问候和基础交互 |

- `hold.py`: 任务代理注册表 `TaskAgentHolder`，供路由图注册、`/router/chat/agents` 接口查询和指定代理名称校验
- 指定任务代理：调用方通过 `AppAgentContext.agents` 或请求体 `agents` 字段指定，指定后跳过路由模型的路由判断
- `permission/`: 带权限的并行体系，路由用 `RouteAgentMiddleware(agent_permission=...)` 控制可选的任务代理

**人工介入模块** (`hitl/`):
- `approve.py`: 审批内容生成，将工具调用转换为用户可读的审批信息

**MCP Client 中间件** (`prebuild/mcp_client.py`):
- `MCPClientMiddleware`: 连接 MCP (Model Context Protocol) Server，动态加载和注入工具
- 支持配置多个 MCP Server 连接
- 工具名称自动添加前缀以避免冲突（格式：`servername_toolname`）
- 支持 `ignore_tools` 参数屏蔽不需要的工具
- 支持 `callbacks` 和 `tool_interceptors` 扩展功能

**技能系统** (`skills/`):
- `SkillLoader`: 技能加载器抽象定义
- `DirectorySkillLoader`: 从本地目录加载技能
- `RemoteSkillLoader`: 从远程加载技能

**链路追踪** (`monitor/`):
- `init_tracing()` / `close_tracing()`: 初始化和关闭全局 TracerProvider，导出未处理完的 span
- `get_current_trace_id()`: 获取当前上下文中的 trace id，无有效 span 时返回 `None`
- `build_trace_header(*trace_keys)`: 构造下游请求头，包含标准 `traceparent` 和自定义追踪字段
- `TracingMiddleware`: 提取上游追踪上下文创建服务端 span，并把 trace id 写入响应头 `otel-trace-id`
- 日志会自动注入 `trace_id` 字段，便于按链路检索日志

### Web 模块 (`src/web/`)

**服务** (`server.py`):
- 基于 FastAPI 的 REST 服务
- 全局异常处理（HTTPException、RequestValidationError、Exception）
- 认证中间件
- 生命周期管理（按 `MEMORY_BACKEND` 初始化/关闭 Postgres 连接）

**路由** (`api/`):

| 路由 | 方法 | 功能 |
|------|------|------|
| `/health` | GET | 健康检查 |
| `/chat/stream` | POST | SSE 流式对话（需认证） |
| `/router/chat/stream` | POST | SSE 路由 Agent 流式对话（需认证） |
| `/router/chat/agents` | GET | 获取路由可调用的代理列表（需认证） |
| `/permission/chat/stream` | POST | SSE 流式对话（带权限，角色来自 `user-role` 头） |
| `/router/permission/chat/stream` | POST | SSE 路由 Agent 流式对话（带权限，角色来自 `user-role` 头） |
| `/message/chat/create` | POST | 创建新对话 |
| `/message/all` | GET | 获取用户所有对话 |
| `/message/chat/{chat_id}` | GET | 获取指定对话的消息列表 |
| `/message/chat/{chat_id}` | DELETE | 删除指定对话的所有消息 |
| `/message/all` | DELETE | 删除用户所有对话 |

**中间件** (`middleware/`):
- `AuthMiddleware`: 基于请求头认证，公开路径白名单: `/docs`, `/openapi.json`, `/health`, `/test/chat/stream`, `/test/router/chat/stream`
- `ChatMiddleware`: 对话状态中间件，从请求中提取 `user_id` 和 `chat_id` 校验 `chat_id`
- `PermissionMiddleware`: 权限中间件，对带权限的路径解析 `user-role` 头，把工具权限与代理权限写入请求状态


## 环境配置

项目提供三套环境配置文件：
- `.env`      - 公共配置
- `.env.dev`  - 开发环境配置
- `.env.prod` - 生产环境配置

可增加额外的环境配置，配置文件名格式: `.env.环境名称`，然后在 `config/settings.py` 中增加对应的代码。


### 环境配置说明

| 变量 | 说明 | 默认值 |
|------|------|--------|
| `APP_HOST` | 监听地址 | 127.0.0.1 |
| `APP_PORT` | 监听端口 | 8000 |
| `LOG_LEVEL` | 日志级别 (debug/info/warning/error) | info |
| `LOG_HANDLERS` | 日志处理方式 (console/file) | ["console"] |
| `LOG_FORMAT_TYPE` | 日志格式类型 (text/json) | text |
| `LOG_FILE` | 日志文件路径 | logs/app.log |
| `CORS_ALLOW_ORIGINS` | CORS 允许的 origins，JSON 数组格式 | 空 |
| `CORS_ALLOW_CREDENTIALS` | 是否允许跨域请求携带凭证 | false |
| `OPENAI_PROVIDER` | 模型提供商，可选：bailian、volcengine、deepseek、bigmodel、minimax，取值非法时启动报错 | - (必填) |
| `OPENAI_BASE_URL` | OpenAI 兼容 API 地址，会自动补充 `/chat/completions` | - (必填) |
| `OPENAI_API_KEY` | API Key，可引用环境变量如 ${API_KEY} | - (必填) |
| `OPENAI_MODEL` | 模型名称 | - (必填) |
| `OPENAI_TEMPERATURE` | 温度参数 | 0.7 |
| `OPENAPI_URL` | Swagger 文档路径 (设为 "" 禁用) | /openapi.json |
| `MEMORY_BACKEND` | 记忆存储后端，可选：memory、postgres，取值非法时启动报错 | memory |
| `POSTGRES_MEMORY_CONN_STR` | Postgres 连接字符串（仅当 MEMORY_BACKEND=postgres 时需要） | 空 |


## 对话流程

```
用户请求 → 认证中间件 → ChatService
                           ↓
                 MainAgent.astream() 异步流式处理
                           ↓
            ┌──────────────┴───────────────┐
            ↓                              ↓
        消息流 (messages)              更新流 (updates)
            ↓                              ↓
        渲染 AIMessageChunk           渲染完整消息/中断
            └───────────────┬──────────────┘
                            ↓
                        SSE 响应
```

## 子代理调度

主 Agent 通过 `task` 工具调用子代理系统：

1. 用户请求 → 主 Agent 处理
2. 主 Agent 判断需要调用的子代理类型
3. 通过 `task(agent_name, task_input)` 分发给对应子代理
4. 子代理执行完成后返回结果
5. 主 Agent 整合结果返回给用户

## 路由代理调度

路由模式下，主 Agent 不直接决定子代理，而是调用 `route` 工具交给路由图处理：

1. 用户请求 → Router Main Agent 处理
2. Router Main Agent 调用 `route`
3. 工具从当前消息历史提取用户输入，构造 `{"query": 用户输入}`
4. 内部路由图根据代理描述选择一个或多个 `RouteTaskAgent`
5. 多个任务代理可并发执行
6. 单个结果直接返回，多个结果由合并模型整理为 `final_result`

## 人工审批流程

某些危险操作（如文件写入）会触发人工审批：

1. 工具调用 → `HumanInTheLoopMiddleware` → `interrupt()` 中断
2. 返回审批请求给前端（`msg_type=approve`）
3. 用户提交决策（`approve`/`reject`）
4. 处理决策后继续或返回错误

## 权限控制

权限只作用于带权限的接口（`/permission/chat/stream`、`/router/permission/chat/stream`），常规接口不受影响。

角色来自请求头 `user-role`，支持逗号分隔的多个角色（如 `reader,writer`），各角色权限取**并集**：

```text
请求头 user-role: writer
    ↓
PermissionMiddleware   →  按角色解析出工具名集合与代理名集合
    ↓
AppState.permission_tools / permission_agents
    ↓
AppAgentContext.permission_tools / permission_agents
    ↓
ToolPermissionMiddleware（工具权限）
SubAgentMiddleware / RouteAgentMiddleware（代理权限）
```

控制分两层，缺一不可：

| | 「模型看不到」 | 「调用前兜底」 |
| --- | --- | --- |
| 工具权限 | 从 `request.tools` 移除无权工具 | `wrap_tool_call` 校验工具名 |
| 代理权限（sub-agent） | 改写 `task` 工具描述里的代理清单 | `task` 工具函数内部校验 `agent_name` |
| 代理权限（router） | 按权限生成路由提示词里的代理清单 | 过滤路由结果 + 调用代理前再判一次 |

- 工具权限与人工审批共存时，HITL 的 `when` 复用**同一个权限中间件实例**的 `is_permitted`，避免「无权限却弹审批」或「审批放行但被强制点拒绝」的分叉
- 权限随请求上下文传递，主 Agent 是全局单例，不能用全局变量保存

详见：[工具权限](./tool-permission.md)、[sub-agent 模式的 agent 权限](./subagent-permission.md)、[router 模式的 agent 权限](./router-permission.md)

## 技能系统

技能存储在 `skills/` 目录下，每个技能为一个文件夹：

```
skills/
├── <skill-name>/
│   ├── SKILL.md          # 技能描述，YAML frontmatter + 技能内容
│   └── references/       # 参考文档目录（可选）
│       └── <ref-file>    # 参考文件
```

`SKILL.md` 格式：
```markdown
---
name: <skill-name>
description: <技能简短描述>
---

# 技能名称

技能详细描述和指令，引用参考文件。
```

技能中间件会：
1. 扫描 `skills/` 下所有子目录的 `SKILL.md`
2. 解析 YAML frontmatter 获取名称和描述
3. 生成可用技能列表并注入系统提示词
4. 通过 `load_skill` 工具按需加载技能详情和来源路径
