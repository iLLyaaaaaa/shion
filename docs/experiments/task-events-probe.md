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
6. hook 的执行顺序与并行：同一批工具调用的 PostToolUse 顺序不固定，全部按 ID 处理。
