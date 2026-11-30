# 3.4 S0 探针：任务 / 子代理 hook 事件的真实字段

日期：2026-11-30 · Claude Code 2.1.316（Windows）· 脚本 `tools/probe_task_events.py`

## 怎么测的

- hook 只登记在临时项目 `build/probe-task-events/proj/.claude/settings.json`：TaskCreated、TaskCompleted、SubagentStart、SubagentStop，加 PostToolUse（matcher `TaskCreate|TaskUpdate|TodoWrite`）。为了回答第 5 问，另加了一组 PostToolUse matcher `Read|Glob|Grep`（子代理只用这几个工具）。用户级设置和诗音的 hook 没有读也没有改。
- 无头运行：`claude -p ... --setting-sources project --strict-mcp-config --model sonnet`，只放行 Task 系列、TodoWrite、Agent 和只读工具，禁用 Bash / Write / Edit。共 5 个阶段：
  1. 新会话：建 3 个任务，逐项 in_progress → Read → completed，做第 2 项时开一个 Explore 子代理，最后 TaskList；
  2. `--resume` 同一会话（新一轮）：再建 2 个任务并做完；
  3. `--resume` 发 `/compact`；
  4. `--resume` 压缩后：TaskList，再建 1 个任务并做完；
  5. 另开新会话：要求只用 TodoWrite。
- 记录内容只有事件名、键名、类型、字符串长度；候选标题字段（键名含 subject / title / content / activeForm / description）记前 12 个字。原始记录在 `build/`，不提交。
- 共 40 条事件。hook 全部退出码 0、stdout 为空。

### 踩坑

第一次运行一条事件都没记到：本机 CC 用 PowerShell 执行字符串形式的 hook 命令，`"python.exe" "脚本" --hook` 在 PowerShell 里是语法错误（要加 `&`），hook 以退出码 1 失败（非阻断，CC 照常运行）。改成和 `tools/hooks_config.py` 一样的 exec 形式（`command` + `args`，不经过 shell）后正常。诗音正式 hook 本来就是 exec 形式，不受影响。

## 结论

### 1. 任务事件的字段

TaskCreated 和 TaskCompleted 的键完全一样：

| 键 | 类型 | 说明 |
|---|---|---|
| `session_id` | str(36) | 和其他事件相同 |
| `prompt_id` | str(36) | 本轮用户消息的 ID |
| `transcript_path` / `cwd` / `scratchpad_dir` | str | |
| `hook_event_name` | str | |
| `task_id` | str | 本次都是 1 个字（`1`…`6`） |
| `task_subject` | str | **标题** |
| `task_description` | str | 描述 |

- 没有 `activeForm`，也没有 `status`、`permission_mode`。
- `activeForm` 只在 PostToolUse（TaskCreate）的 `tool_input.activeForm` 里。TaskCreate 的 `tool_input` 是 `subject` / `description` / `activeForm`；`tool_response.task` 是 `{id, subject}`。
- 6 次创建对应 6 条 TaskCreated，6 次完成对应 6 条 TaskCompleted，没有重复也没有漏。
- 顺序：TaskCreated 在对应的 PostToolUse 之前约 0.17 秒；TaskCompleted 也在把它标完成的那次 TaskUpdate 的 PostToolUse 之前。

### 2. "进行中"有没有事件

- 没有专门的 hook 事件。
- 但 PostToolUse（TaskUpdate）带得到：`tool_input` 是 `{taskId, status}`，`tool_response` 是 `{success, taskId, updatedFields, statusChange: {from, to}}`。本次所有 in_progress 都出现了 `statusChange` pending → in_progress（按长度 7 → 11 判断；探针不记值）。
- 注意并行：Claude 会把"上一项标完成"和"下一项标进行中"放在同一批里调用，PostToolUse 的先后不固定（本次出现过"下一项 in_progress"的 PostToolUse 早于"上一项 completed"）。按 `taskId` 处理，不要依赖顺序。
- 设计上两种做法都可行：用 PostToolUse TaskUpdate 的 `statusChange.to == "in_progress"` 定当前任务；收不到时退回"按创建顺序第一个没完成的"。要用前一种，S1 需要多注册一个 PostToolUse（matcher `TaskUpdate`），或在现有 PostToolUse 里识别 TaskUpdate。

### 3. 任务 ID 与延续

- 同一会话内 ID 唯一且递增：第一轮 1–3，新一轮（`--resume`）接着 4–5，压缩之后接着 6。三次 TaskList 都显示完整的 1–6（这一条来自 `claude -p` 打印的 TaskList，探针本身不记 ID 的值）。
- 新开一轮、压缩上下文后，清单都延续，不会清空，也不会从 1 重新编号。所以"全部完成后再来 TaskCreated 就当新清单"会把 4、5 当成新清单的第 1、2 项；如果要显示整个会话的累计（如 `5/5`），就不要清。建议：清单按会话累计，全部完成后再有新任务时，进度只算"最近一批全完成之后新建的"，S2 定。
- TaskList 偶尔滞后一步：刚标完成后立刻 TaskList，会看到上一项还是 in_progress（三轮里出现两次）。hook 事件本身不滞后。
- 压缩时出现一条**没有 SubagentStart 的 SubagentStop**，`agent_type` 是空字符串，`last_assistant_message` 很长（6646 字，是压缩摘要）。见第 5 条。

### 4. TodoWrite

- 本版本无头模式下没有 TodoWrite 工具（Claude 回答"工具列表和延迟工具里都没有"），第 5 阶段没有任何事件。所以没法测 TodoWrite 会不会触发这两个事件。
- 结论：**3.4 不支持 TodoWrite**，只认 TaskCreated / TaskCompleted。

### 5. 子代理

- SubagentStart：`agent_id`（str，17 字）、`agent_type`（本次 `Explore`，7 字），加通用的 `session_id` / `prompt_id` 等；没有 `permission_mode`。
- SubagentStop：同上，另有 `stop_hook_active`、`agent_transcript_path`、`last_assistant_message`、`background_tasks`（list）、`session_crons`（list）。`last_assistant_message` 是子代理的最终回复，**诗音不能转发**。
- 子代理里的工具事件（PostToolUse Glob）**带 `agent_id` 和 `agent_type`**；主线程的工具事件没有这两个键。可以用 `agent_id` 是否存在区分。
- 压缩会产生一条孤立的 SubagentStop（`agent_type` 为空，没有对应的 Start）。服务端只对"见过 Start 的 `agent_id`"做减法，没见过的 Stop 直接忽略，计数不能变负。

## 对设计的影响

1. 标题字段是 `task_subject`，ID 是 `task_id`；描述 `task_description` 不发（同计划）。
2. 当前任务：优先 PostToolUse TaskUpdate 的 `statusChange`；S1 要决定是否为此加 matcher。
3. 清单跨轮、跨压缩延续，ID 在会话内唯一——"新清单"的判定需要按这个事实重写（计划 S2 原文"全部完成后再来新的 TaskCreated 视为新清单"要改）。
4. SubagentStop 可能没有 Start、`agent_type` 可能为空；计数必须防负。
5. **风险**：在 Claude 桌面端 Code 标签里，本会话的工具列表没有 TaskCreate / TodoWrite，桌面端用自己的任务清单工具代替（这条是做探针的会话自己看到的，不是探针记录）。如果桌面端会话都这样，桌面端用户就收不到 TaskCreated，芯片也就不会有进度；终端里的 `claude` 才有。
   - **桌面端手动试验（2026-11-30）**：用户在桌面端 Code 标签里对 `build/probe-task-events/proj` 跑了一次任务清单。之后 `events.jsonl` 仍是无头运行留下的 40 条，最后修改时间停在无头运行结束时，**一条新记录都没有**：没有 TaskCreated、TaskCompleted，也没有 PostToolUse（TaskUpdate / TodoWrite / Read / Glob / Grep 都没有）。本机只有这一个探针目录。
   - 用的是什么工具名，从日志答不了：一条记录都没有；而且探针本来就不记 `tool_name` 的值，只记长度和 `tool_input` 的键。
   - 原因有两种可能，现有数据分不开：(a) 桌面端的任务清单根本不走 TaskCreate / TaskUpdate（与上面看到的工具列表一致）；(b) 桌面端这次没加载项目里的 `.claude/settings.json` hook。如果那次会话里 Claude 读过文件（Read / Glob / Grep），那么连这几个工具的 PostToolUse 也没记到，更像是 (b)；没读过就分不出。
   - 现阶段结论：**桌面端 Code 标签下，没有证据表明诗音能收到任务事件**。S1 之前要先分清 (a)/(b)：例如在同一目录的桌面端会话里让 Claude Read 一个文件，看有没有 PostToolUse 记录。
   - **第二次桌面端试验（2026-11-30）**：探针先加了三样：`tool_name` 记原文；PostToolUse 加一组 matcher `.*`（覆盖所有工具）；加 SessionStart（只记键名）。用户随后在桌面端开会话"任务清单功能演示"，让 Claude 先 Read 一个文件，再建 3 项清单逐项推进，最后说出工具名。
     - 探针日志：**没有任何新记录**，SessionStart 和 Read 都没有。
     - 原因：这个会话的工作目录是 worktree 根目录（App 的会话信息里 `cwd` / `originCwd` 都是根目录），不是 `build/probe-task-events/proj`。Claude 读的也是根目录的 `CLAUDE.md`。根目录的 `.claude/settings.json` 是仓库自带的，没有 hook，所以探针 hook 根本没加载。**这次试验没测到 hook 行为**；第一次桌面端试验很可能也是同一原因，前面 (b) 那条更像是"没在 proj 目录里开会话"。
     - 工具名（来自那次会话的记录，不是探针）：调用的是 **`mcp__ccd_turn__update_plan`**，收尾时还调了 `mcp__ccd_turn__wrap_up`（它会把最后一项勾掉）。从头到尾没有调用 TaskCreate / TaskUpdate / TodoWrite。Claude 的自述一致：说清单工具是 `mcp__ccd_turn__update_plan`，是桌面 App 自带的，不是 CLI 的 TaskCreate / TaskUpdate。
     - 参数的键（来自做探针的会话自己的工具定义和那次会话的自述，探针没记到）：`items`（整张清单，每项 `content`、`status`，可选 `session`）、`scope`、`advance`、`done`、`start`。第一次传整张清单，之后每推进一步只传 `{"advance": true}`。**没有任务 ID**，按位置（从 1 开始的序号）指代；每次传 `items` 会整张替换。
   - **更新后的结论**：桌面端 Code 标签的任务清单走的是 App 的 MCP 工具 `mcp__ccd_turn__update_plan`，不是 Task 工具，所以**桌面端不会有 TaskCreated / TaskCompleted**（(a) 成立）。3.4 若要在桌面端显示进度，只能靠 PostToolUse（matcher `mcp__ccd_turn__update_plan`）去解析它的 `tool_input`，字段、ID、"进行中"的表示方式都和 Task 工具不同。还没验证的：桌面端的 MCP 工具调用会不会触发项目 hook 的 PostToolUse、`tool_input` 实际长什么样。要验证，需要在 `build/probe-task-events/proj` **这个目录本身**开桌面端会话再测一次，先看有没有 SessionStart 记录。
   - **第三次桌面端试验（2026-11-30，有效）**：临时项目原样复制到仓库外的独立目录（它和各级上级目录都不在 git 仓库里），hook 用绝对路径指回探针脚本，日志写回 `build/probe-task-events/`。用户在桌面端以这个目录为工作文件夹新开会话：先读一个文件，再建 3 项清单逐项推进。共 10 条新记录：
     - **SessionStart 有**：键是 `session_id`、`transcript_path`、`cwd`、`scratchpad_dir`、`hook_event_name`、`source`。说明桌面端会加载项目 `.claude/settings.json` 里的 hook。
     - **Read / Glob 的 PostToolUse 有**（`Read|Glob|Grep` 组和 `.*` 组各一条），没有 `agent_id`（主线程）。
     - **`mcp__ccd_turn__update_plan` 的 PostToolUse 有**，共 3 条；**`mcp__ccd_turn__wrap_up` 的 PostToolUse 有** 1 条。都只有 `.*` 组记到，因为前两组的 matcher 不包含它们。
     - **没有 TaskCreated / TaskCompleted**，也没有 TaskCreate / TaskUpdate / TodoWrite 的 PostToolUse。
     - 这几条 MCP 工具的 PostToolUse 顶层键和普通工具一样（`session_id`、`prompt_id`、`permission_mode`、`effort`、`tool_name`、`tool_input`、`tool_response`、`tool_use_id`、`duration_ms` 等），另多一个 **`mcp_server`**：`{name, source}`（name 8 个字，source 3 个字；探针不记值）。
     - `tool_input` 的键结构：

       | 调用 | `tool_input` |
       |---|---|
       | 第 1 次 update_plan（建清单） | `items`: list(3)，每项只有 `content`(str)、`status`(str)；`scope`(str) |
       | 第 2、3 次 update_plan（推进） | 只有 `advance`(bool)，没有序号、没有内容 |
       | wrap_up（收尾） | 只有 `recap`(str) |

       第 1 次的 `status` 长度依次是 11、7、7，对应 `in_progress`、`pending`、`pending`；`scope` 长度 10，对应 `first_task`。这次没有出现可选的 `session`、`done`、`start`。
     - `tool_response` 是 MCP 的内容列表：list(1)，元素是 `{type, text}`，探针不记文本。
     - 3 项清单只有 2 次 `advance`：最后一项是 `wrap_up` 勾掉的（工具说明里写的"收尾时把清单勾完"），所以 **wrap_up 也是一次"推进 / 完成"信号**。
     - 收尾 7 秒后来了一条**没有 SubagentStart 的 SubagentStop**（`agent_type` 为空，`last_assistant_message` 25 字），和压缩时那条一样。所以不只压缩，正常的桌面端回合结束后也会有孤立的 SubagentStop，计数防负那条更要做。
   - **结论**：桌面端会加载项目 hook，MCP 工具也会触发 PostToolUse；任务清单只能从 `mcp__ccd_turn__update_plan` 的 `tool_input` 里拿。它和 Task 工具差别很大：
     1. 没有任务 ID，只有顺序；`items` 每次整张替换，标题是 `content`。
     2. 状态在 `items[].status` 里，但推进时只传 `{advance: true}`，要靠诗音自己记住"当前是第几项"再往后挪一位；`done` / `start`（按 1 开始的序号）这次没出现，但工具定义里有，也得处理。
     3. `wrap_up` 会把清单勾完，要当成"全部完成"。
     4. 只有 PostToolUse，没有专门的任务事件，所以 S1 要加一组 matcher 为 `mcp__ccd_turn__update_plan|mcp__ccd_turn__wrap_up` 的 PostToolUse，并在 hook 里解析 `tool_input`。
     5. 这些是桌面 App 的内部工具，名字和参数随 App 版本可能变；解析失败必须静默忽略。
   - 3.4 要不要同时支持 CLI 的 Task 工具和桌面端的 update_plan：**用户 2026-11-30 决定两边都支持**，设计调整写在 `docs/v34-plan.md`（标"S0 调整"）。
6. hook 的执行顺序与并行：同一批工具调用的 PostToolUse 顺序不固定，全部按 ID 处理。
