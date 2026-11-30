# 诗音 3.4.0 计划：任务进度芯片 + 连接体检

> 前提（2026-11-30 调整）：不等 3.3.1 发布，`feature/v34` 从当前 `master`（含 3.3.1 A+B）派生；3.3.1 验收若要修，修在 master 上再合进 feature/v34。新分支，用 worktree（移除前照 CLAUDE.md 先扫描并解除 reparse point）。
> 全程纯代码，**不加新美术**。用户已拍板：芯片显示当前任务标题、悬停显示完整清单；进度用**方案 A（贴在第一行右侧）**；**不做诊断包**。
> 每个阶段做完：本地提交、更新 `docs/progress.md`、停下等用户验收；不 push。

## 总规矩（每阶段都适用）

- 新增的 4 个 hook 事件（TaskCreated / TaskCompleted / SubagentStart / SubagentStop）**只观察**：hook 永远退出码 0、stdout 不输出任何决定 JSON。官方文档：TaskCreated 返回退出码 2 或 `decision: "block"` 会取消任务，TaskCompleted 退出码 2 会阻止标记完成，SubagentStop 退出码 2 会阻止子代理结束——诗音绝不能触发这些。诗音没开、连不上、超时都一样静默放行。
- 任务标题是 Claude 写的内容：只在内存里，不写日志、不进存档；隐私模式下 hook 不发标题，芯片只显示数字。日志只记事件类型和会话 ID。
- Codex / ChatGPT 侧不动。
- 只用标准库和现有依赖。

## S0 探针（不改产品代码）

目的：确认真实字段，不靠猜。

- 写 `tools/probe_task_events.py`：在一个临时项目目录（放在被忽略的 `build/probe-task-events/proj/`）的 `.claude/settings.json` 里注册这 4 个事件 + PostToolUse（matcher `TaskCreate|TaskUpdate|TodoWrite`）的记录 hook。
- 记录内容**只有**：事件名、顶层键名、每个键的类型；字符串只记长度；`tool_input` 同样只记键名和类型。唯一例外：为了确认哪个字段是"标题"，把候选标题字段的**前 12 个字**记下来（探针专用，结果在 `build/`，不提交）。
- 优先由 CC 自己用无头模式触发（在临时目录里运行 `claude -p`，让它建一个 3 项的任务清单、逐项做完，中途开一个 Explore 子代理），不需要用户操作；找不到 `claude` 命令或无头模式跑不通时，停下告诉用户，改为用户在桌面端 Code 标签手动操作。
- 要回答的问题，写进 `docs/experiments/task-events-probe.md`（脱敏后提交）：
  1. 两个任务事件里标题、任务 ID 的字段名；有没有描述、activeForm。
  2. 一项任务变成"进行中"时有没有事件（TaskCompleted 之外 TaskUpdate 是否能从 PostToolUse 拿到状态）。没有的话，"当前任务" = 按创建顺序第一个没完成的。
  3. 任务 ID 在会话内是否唯一；新开一轮、压缩上下文后清单是否延续。
  4. TodoWrite 会不会触发这两个事件（不会就不支持 TodoWrite，写明）。
  5. SubagentStart/Stop 的字段（agent_id、agent_type），子代理里的工具事件是否带 agent_id。
- 结论出来后先给用户和 Claude 过目，再进 S1；如果字段与下面设计不符，按事实改设计并在 progress.md 写明。

**S0 已完成（2026-11-30）**，结论见 `docs/experiments/task-events-probe.md`。据此调整了下面的 S1、S2（标"S0 调整"的地方）。用户已拍板：**CLI 的 Task 工具和桌面端 Code 标签的 `update_plan` 两边都支持**。

两边的事实（S0 调整）：

| | CLI（`claude` 命令） | 桌面端 Code 标签 |
|---|---|---|
| 清单工具 | TaskCreate / TaskUpdate | `mcp__ccd_turn__update_plan`，收尾 `mcp__ccd_turn__wrap_up` |
| 专门的事件 | TaskCreated / TaskCompleted（`task_id`、`task_subject`、`task_description`） | 没有，只有 PostToolUse |
| "进行中" | PostToolUse TaskUpdate：`tool_input.status`、`tool_response.statusChange.to` | `items[].status`；推进只传 `{advance: true}`，另有 `done` / `start`（从 1 开始的序号） |
| 任务 ID | 有，会话内唯一递增，跨轮、跨压缩延续 | 没有，只有顺序；每次传 `items` 整张替换 |
| 全部完成 | 每项一条 TaskCompleted | `wrap_up` 会把剩下的勾完 |

两边都会出现没有 SubagentStart 的 SubagentStop（`agent_type` 为空：压缩时、桌面端回合结束后）。

## S1 hook 与服务端

- `tools/hooks_config.py` 的 `EVENTS` 加 4 个事件；超时用默认 5 秒或更短；不加 statusMessage。
- （S0 调整）PostToolUse 现在已经用 matcher `*` 登记，TaskUpdate、`update_plan`、`wrap_up` 本来就会进诗音的 hook，**不用加新 matcher**。在现有 PostToolUse 里**额外**识别这三个工具，把解析结果附在现有消息里发给服务端；现有 PostToolUse 的行为和输出（暂停检查点、反馈附加上下文等）一律不变。解析任何一步失败都静默丢掉这部分，不影响原有流程。
  - TaskUpdate：只取 `taskId` 和 `status`（`tool_input`，`statusChange.to` 作备用）。
  - `update_plan`：`items` 存在时取每项 `content`（当标题，按下面同样的规则清理）和 `status`，最多 50 项；否则取 `advance` / `done` / `start`。不认识的键忽略。
  - `wrap_up`：只发一个"清单收尾"标记，不发 `recap`。
  - 这两个是桌面 App 的内部工具，名字和参数可能随 App 版本变；写成一张可替换的小表，测试里固定当前结构。
- `hooks/shion_hook.py`：新事件映射到新的 kind（如 `task_created` / `task_done` / `subagent_start` / `subagent_stop`），只发：会话 ID、`project`（同现有）、任务 ID（≤64 字）、标题（同 `prompt_head` 的清理：去 Cc/Cf、压缩空白，**最多 80 字**，隐私模式或读档失败不发）、子代理 ID。不发描述（`task_description`）、不发 `last_assistant_message`。
- 服务端照 `clean_prompt_head` / `clean_project` 的方式清理；字段不合法只丢该字段，事件照常。
- **升级兼容**：`EVENTS` 变长后，老用户的安装会被判为 `stale`。先查清现在 stale 时界面怎么提示；要求：升级到 3.4 后用户能看到一键"重新连接"，不会静默失效；重新连接是合并写入、有备份（沿用现有逻辑）。在三语 README 更新说明里写一句。
- 测试：hook 对新事件永远退出码 0 且 stdout 为空（包括诗音没开、令牌错误、超时）；隐私模式不发标题；清理规则；stale 判定与重新连接。`bundle_smoke.py` 的事件表同步。
- （S0 调整）测试再加：PostToolUse 对 TaskUpdate / `update_plan` / `wrap_up` 的输出和退出码与改动前完全一样；`tool_input` 结构不对（缺键、类型错、超长、未知键）时静默跳过；用 S0 记到的结构做样例。

## S2 任务进度芯片（方案 A）

数据（`task_board.py`）：
- 每个 CC 会话一份清单：按创建顺序的 `{任务 ID: (标题, 是否完成)}`，以及正在运行的子代理集合。只在内存，随会话淘汰、`forget_all` 清掉；打开隐私模式时清掉已记的标题（数字保留）。
- 进度 = 已完成数 / 总数；当前任务按 S0 结论确定。清单全部完成后再来新的 TaskCreated 视为新清单（以 S0 结论为准）。
- 清单上限 50 项，超出只计数。
- （S0 调整）每个会话的清单记一个来源：`task`（CLI）或 `plan`（桌面端），后到的来源覆盖先到的。
  - `task`：按 `task_id` 记。当前任务 = 最近一次 TaskUpdate 标成 `in_progress` 且还没完成的；没有就取按创建顺序第一个没完成的。ID 跨轮延续，所以"全部完成后再来 TaskCreated 视为新清单"照旧成立（新清单里的 ID 接着往上走，不从 1 开始）。不认识的 `task_id` 的完成事件忽略。TaskUpdate 的 PostToolUse 顺序不固定（Claude 会并行调用），一律按 ID 处理。
  - `plan`：收到 `items` 就整张替换（这就是"新清单"），状态以 `items[].status` 为准；`advance` = 当前项标完成、下一项标进行中；`done` / `start` 按序号改；`wrap_up` = 全部标完成。序号越界、清单为空时忽略。
- （S0 调整）子代理：只对见过 SubagentStart 的 `agent_id` 做减法；没见过的 SubagentStop 直接忽略，计数不能变负。`agent_type` 为空的不显示。

芯片（`task_chips.py`，参考图见对话中的 chips_A）：
- 有清单时，第一行名字换成**当前任务标题**；没有清单的会话照旧显示原来的名字。
- 进度文字（如 `3/7`）右对齐，放在状态点左边、间隔 6 像素；颜色：普通 `#B8A99A`，等待（黄底）`#8A6A3A`。标题宽度 = 原宽度减去进度宽度和间隔，照旧右侧省略号。
- 完成的芯片保留最后的进度（如 `4/4`）。第二行（预算用量）不变。
- 芯片宽度、行高、排布、换边规则都不变。

悬停提示：
- 第一行：`文件夹名 · 任务 2/5`（隐私模式下没有文件夹名的照现有规则）。
- 每项一行：已完成 `✓`（绿 `#82CF9A`）、当前 `▶`（蓝 `#75B9F8`）、未开始 `○`（暗色）；最多显示 12 项，多出的写"……还有 n 项"。
- 有子代理在跑时加一行"子代理 ×n"。原有的预算行等内容保留在后面。
- 所有文字走现有的 HTML 转义；新文案三语（zh / en / ja），加进 lines 并通过 `test_lines.py`。

测试与截图：
- 单元测试覆盖：创建 / 完成 / 乱序完成 / 重复事件去重 / 新清单 / 隐私模式切换 / 会话淘汰 / 没有清单时不变。
- 现有生成芯片截图的工具里加一个有进度的场景，三语自查，截图不提交。

## S3 连接体检

- 右键菜单（连接管理附近）加「连接体检」，三语。打开一个面板（风格同 ConnectionPanel，不抢焦点），每项一行 ✅ / ⚠️ / ❌ + 一句话说明，需要时带按钮：
  1. Claude Code 连接：`connected` ✅ / `stale` ⚠️「重新连接」/ `disconnected` ❌「连接」/ `error` ❌（显示原因）。按钮调用现有连接代码。
  2. 最近一次收到 CC 事件：多久以前；从没收到时提示"在 Claude Code 里发一句话试试"。只读。
  3. 聊天联动：已配置与否 + 最近一次调用时间；未配置给「连接」。
  4. ChatGPT 观察：只在已安装时显示，用现有 `connection_state()`。
  5. 本机端口 47613 / 47614：本进程自检是否在监听。
  6. 体力数据：来源和多久以前（沿用现有显示规则）。
  7. 开机自启：开 / 关，带开关按钮。
- 面板打开时现场检查一次，另有「重新检查」按钮。全部只读，除了用户点的按钮；不联网。
- 首次连接成功后自动跑一次：全部正常不打扰；有 ⚠️ / ❌ 时诗音说一句并可点开面板。
- 测试：每项各种状态的显示和按钮；不会在没点按钮时写任何配置。

## S4 收尾

- 全量 pytest（`PYTHONUTF8=1`），`reviewer` 子代理审查（重点：新 hook 永不阻断、隐私、升级 stale 流程）。
- 打包，用 `tools/replacer` 替换到 Shion-dev，生成三语发布说明草稿。
- 用户真机验收清单：
  1. 老配置升级后看到重新连接提示，点一下变 ✅。
  2. 让 Claude 建一个多项任务清单：芯片显示当前任务标题和 `n/m`，做完一项数字变化，悬停看到完整清单。**终端里的 `claude` 和桌面端 Code 标签各测一次**（S0 调整）。
  3. 开一个子代理：悬停出现"子代理 ×1"，结束后消失。
  4. 隐私模式：芯片只剩数字。
  5. 不建清单的普通对话：芯片和 3.3 一样。
  6. 关掉诗音再用 CC：任务正常创建和完成，没有任何卡顿或拦截。
  7. 连接体检各项显示正确，故意断开连接后显示 ❌，点按钮能修好。
