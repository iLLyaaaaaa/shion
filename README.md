<div align="center">

# Shion · 诗音

**A desktop companion that works alongside Claude Code — and keeps an eye on ChatGPT (Codex) too**

<img src="docs/images/hero.gif" alt="Shion blinking, bouncing back from a cheek pinch, enjoying a headpat, working with a laptop and hopping happily" width="360">

English · [中文](README.zh.md) · [日本語](README.ja.md)

</div>

> [!NOTE]
> **Unofficial project.** Shion is an independent, open-source fan project. It is not affiliated with, endorsed by, or sponsored by Anthropic. "Claude" and "Claude Code" are trademarks of Anthropic, and "ChatGPT" and "Codex" are trademarks of OpenAI; they are used here only to describe compatibility. Shion is not affiliated with OpenAI either.

---

## Who is she?

Shion is a little girl who lives on your desktop. She blinks, breathes, idles, and sometimes talks to herself. She is a paper-doll style character: she breathes, blinks, and her hair sways gently.
While you work with Claude Code, Claude Desktop chat (or ChatGPT's Codex), she **keeps you company**: she gets serious when it starts working, lets you know when it's done, and brings permission requests right to you.

She doesn't read your code, doesn't go online, and doesn't chat with the AI on your behalf. She's just there with you.

## Features

### Claude Code integration
- **Status awareness**: changes expression and speaks up when work starts, finishes, fails, or needs your confirmation
- **Small motions while working**: while Claude Code runs tools, she bows her head to focus, shows thinking dots on long tool calls, reacts to successes and failures, tilts her head in the gaps and yawns after long stretches of work. Only Claude Code triggers these; turn them off under right-click → **Settings** → **Small motions while working**
- **Typing and prop bubbles**: she types while Claude Code edits files, and a thought bubble with a book, magnifier, terminal or telescope appears while it reads, searches, runs commands or goes online (same switch as above)
  <p align="center"><img src="docs/images/typing.gif" alt="While working, Shion shows a thought bubble with a book, then types on the keyboard, then the bubble switches to a terminal, and she nods happily at the end" width="360"><br>A book while reading files, typing while editing, a terminal while running commands, and a happy nod on success.</p>
- **Answer permission requests**: when Claude Code wants to run a command or edit a file, Shion shows a panel with **Allow / Deny** (you can still answer inside Claude Code; whichever comes first wins — **she never allows anything by default**)
- **Read the request before answering**: The panel summarizes the action in plain language. For Bash and PowerShell, the full command is always visible and scrolls when needed. Recognized operations get a short summary, and a description supplied by Claude is labeled as such. Common risky operations get a red warning. **Details** shows the original tool name and the information sent by the hook.
- **Stop / Continue**: pauses at the next tool checkpoint, shows a "Paused" label, one click to continue
- **Interrupt now**: stops the running tool process and ends the turn at the next checkpoint; an ongoing text reply may finish its current sentence first. If the working process cannot be found, Shion pauses at the next checkpoint instead
- **Nice work / Something's wrong...**: quietly passes your feedback to the working AI as added context (no extra chat message appears)
- **Plan and completion reminders**: she sends you back to the session to read the plan or reply
- **Several sessions at once**: when more than one Claude Code session is working, Stop, Interrupt now, Nice work and Something's wrong... in **Work remote** open a submenu so you can pick one session (or **All**). Sessions are named after their project folder; two sessions in the same project also show the first few characters of their first message
- **Disable integration temporarily**: right-click → **AI connections** → **Claude Code** → **Disable integration temporarily**. While it's off, Shion shows no panels and Claude Code handles permission requests itself; turn it back on at any time
- **Connection check-up**: right-click → **AI connections** → **Connection check-up** shows the Claude Code connection, the last message received, the chat link, ChatGPT observation (when installed), the local ports, stamina data and Start with Windows, one line each. Opening or rechecking it changes no settings and sends nothing over the network; something changes only when you click a button on it. Shion also runs the check once after the first successful connection in each run and speaks up only if something needs a look
- **No slowdown when Shion isn't running**: hooks notice right away and hand control straight back to Claude Code, with no waiting

### Claude Desktop chat
- **Chat status reminders**: once connected, Claude tells Shion when a chat task that needs tools or takes a while starts, when it needs your reply, and when it's done; she gets serious, nudges you, or tells you to go look (her lines vary)
- **Observation only**: Shion can't pause or interrupt a chat. When only a chat is working, the whole **Work remote** group is greyed out; click Stop in Claude instead. When a chat and Claude Code work at the same time, **Stop** pauses Claude Code only and Shion keeps showing "Working"
- **Triggered by a personal preference**: Claude decides when to notify her, so you paste one sentence Shion provides into Claude's personal preferences (see "Connecting Claude Desktop chat" below)

### ChatGPT (Codex) observation
- Works with the Codex CLI and the Codex desktop app: Shion changes expression and speaks up when work starts, tools run, approval is needed, or the work is done
- **Observation only**: she can't approve, stop or interrupt Codex for you; when Codex needs you, she just reminds you to go back and check
- Managed separately from Claude Code: install, temporarily disable or remove it under right-click → **AI connections** → **ChatGPT**

### Task chips

- Chips beside Shion show Claude Code, Claude Desktop chat, and ChatGPT (Codex) tasks. Yellow means waiting, a blue dot means working, and a green check means finished. A working Claude Code chip shows the current action or a short task summary when available. Hover to see its session and more detail.
- When Claude Code keeps a task list, the first line of its chip shows the current task's title, with progress such as `2/5` on the right. Hover to see up to 12 tasks (done, current, not started) and the number of subagents running. This works with the `claude` command in a terminal and with the Code tab of Claude Desktop; lists made with `TodoWrite` are not supported. The desktop list relies on internal tools of the app, so an app update may stop progress from showing. When a round ends with the whole list done, the chip shows a green ✓; if items are still open (for example, Claude stopped to ask you something), it shows an amber ⏸ and Shion doesn't say it's all done
- Click a finished chip to dismiss it, or use **Clear all** when it appears. Click **+N** to see the rest. A waiting Claude Code chip can bring its permission or checkpoint panel to the front. For a plan awaiting review, click the chip to dismiss the reminder.
- Turn chips on or off under right-click → **Settings** → **Show task chips**. **Status only (hide details)** hides task content.

<p align="center"><img src="docs/images/task-chips.png" alt="Shion beside task chips: a yellow waiting chip, two blue working indicators, a green completion check, and a +1 row" width="480"><br>Task chips with synthetic data.</p>

### Claude Code token budgets

- Right-click a Claude Code task chip to set its session budget. In **Settings**, use **Default budget for new sessions** and **CC daily total**. Both default to unlimited and support presets and custom limits.
- Budgets count input, output, cache writes, cache reads, and subagent usage in Claude Code. Claude chat is excluded. Session usage counts from the start of the session. Daily usage resets at local midnight and may lag by about a minute.
- A session pauses at its next checkpoint, so usage can go slightly over the limit. When both limits are reached, the daily limit takes priority. From the daily panel you can raise today's limit, choose **Unlimited today**, or end every turn paused for the daily limit.
- Turning off **Usage statistics** greys out the budget settings and disables budget pauses and reminders.

### System tray icon

- Click Shion's icon in the Windows notification area to bring her back, or right-click it for the menu. Hover to see today's Claude Code usage and limit.

### Shion Weekly
- Right-click → **Shion Weekly**. It opens last week by default; switch to **This week** in the window. On the first launch each Monday, Shion holds up the report to let you know
- The card shows a weekly title, Claude Code total and output tokens, a tokens-per-day chart, active days, latest activity, and what Shion counted herself: tasks finished, working time, approvals / denials, and head pats
- **API price estimate**: based on Anthropic's published standard API prices (price table as of 2026-11-02). For reference only; subscriptions are not billed this way
- If a 7-day quota was received, the card also shows this week's peak 7-day quota (that percentage includes chat and all other usage)
- **Save image** or **Copy to clipboard**. Under right-click → **Settings** you can turn off **Usage statistics** or **Show project link on weekly card**
- **Tokens count Claude Code only**: they come from Claude Code's local transcripts; regular chats on claude.ai or in the desktop app are not included

<p align="center"><img src="docs/images/weekly.en.png" alt="Shion Weekly card: weekly title Night Owl, total tokens, API price estimate and a tokens-per-day chart (synthetic data)" width="360"><br>The weekly card (synthetic data).</p>

### Stamina
- Four tiers based on Claude Code's **5-hour quota**: under 50% fresh, 50–80% yawning, 80–95% slumped, 95% and up collapsed (flat out on the floor in a dedicated pose). She says a line when entering each tier, and when the quota resets she bounces back with a jump
- **The four tiers work in terminal Claude Code only**: the data comes from `rate_limits` in the statusLine input (Pro / Max subscriptions, after the first reply in a session)
- **Code in the Claude desktop app** doesn't run the statusLine, so there are just two states: she collapses when you hit the limit (`StopFailure` hook) and recovers when the quota auto-resumes
- Double-click Shion to see the **5-hour quota** (fresh data only) and the **7-day quota** (last known value, marked with its age when older, e.g. "73% (3 h ago)")
- When the quota is unknown she doesn't guess, and **never estimates it from tokens**: per-model weights and limits aren't published and regular chat usage isn't visible locally, so an estimate would be misleading
- Stamina only changes her idle look; permission panels, Stop / Continue and other controls always come first

<p align="center"><img src="docs/images/stamina.en.png" alt="Four stamina tiers: fresh, yawning, slumped and collapsed, for 5-hour quota under 50%, 50 to 80%, 80 to 95% and 95% or more" width="720"></p>

### Everyday interaction
- Headpats (with hearts), head knocks (little stars; knock repeatedly and she protests), pokes, tummy tickles
- **Cheek pinch**: pinch a cheek and pull sideways; she puffs it out and bounces back on release, and gets sulky if you pinch repeatedly. **Pinch her cheek and pull up to pick her up and move her** (dragging her body does nothing): she stays where you drop her, she struggles at first and then goes limp, swings as you move her, a hard fling or dropping her on the taskbar makes her fall, and shaking her or dropping her from high up makes her dizzy. A hint appears once, about 10 seconds after first launch
- Her cheek puffs out toward the side away from the screen edge she is near: put her down on the other half of the screen and she blinks and switches sides
- While Claude works she holds a laptop and nods now and then
- Open **Interact** and pick a preset conversation (no AI model involved)
- **Actions**: **Jump**, **Go to bed**, or **Rest at the desk**
- Time-aware greetings: asks about breakfast in the morning, tells you to sleep late at night
- **Affection**: grows slowly through headpats and talks; five levels unlock new talks and lines
- 中文 / English / 日本語

<table>
  <tr>
    <td align="center"><img src="docs/images/pinch.png" alt="Shion with one cheek pinched and pulled to the side" width="360"><br>Pinch a cheek and pull sideways; she bounces back with puffed cheeks.</td>
    <td align="center"><img src="docs/images/lift.png" alt="Shion picked up by the cheek, floating above the ground with a faint shadow under her feet" width="360"><br>Pinch a cheek and pull up to pick her up.</td>
  </tr>
</table>

<p align="center"><img src="docs/images/working.png" alt="Shion working while holding a laptop" width="360"><br>While Claude works she holds a laptop.</p>

<p align="center"><img src="docs/images/side.en.png" alt="Two Shions side by side: near the left screen edge her right cheek puffs out, near the right edge her left cheek puffs out, with arrows pointing at the puffed cheek" width="600"><br>Her cheek puffs out toward the side away from the screen edge she is near.</p>

### Stays out of your way
- Click-through on transparent areas
- Panels appear **without taking keyboard focus**. Clicking the conversation window enables number-key selection; clicking the feedback input lets you type
- "Always on top" can be turned off. When a Claude desktop app or Codex desktop app window comes to the foreground, Shion follows its window layer and stays just above it
- **Mute speech bubbles**, **Status only (hide details)**, four sizes and adjustable **Activity**

<table>
  <tr>
    <td align="center"><img src="docs/images/pat.png" alt="Shion enjoying a headpat with hearts" width="360"><br>Headpats bring out little hearts.</td>
    <td align="center"><img src="docs/images/desk.png" alt="Shion resting at her desk" width="360"><br>Rest at the desk for a quiet moment.</td>
  </tr>
  <tr>
    <td align="center"><img src="docs/images/permission.en.png" alt="Shion with an English Allow / Deny permission panel" width="360"><br>Choose Allow or Deny for a permission request.</td>
    <td align="center"><img src="docs/images/sleep-bed.png" alt="Shion asleep in bed with floating Zs" width="360"><br>Go to bed and drift off to sleep.</td>
  </tr>
  <tr>
    <td align="center"><img src="docs/images/menu-ai.en.png" alt="Right-click menu: Claude Code and ChatGPT under AI connections, with the Claude Code submenu open showing Disable integration temporarily" width="360"><br>Manage Claude Code and ChatGPT under AI connections.</td>
    <td align="center"><img src="docs/images/menu-sessions.en.png" alt="Work remote Stop submenu listing two sessions of the same project my-app and All" width="360"><br>With several sessions, stop just one of them.</td>
  </tr>
</table>

## Requirements

- Windows 10 / 11 (macOS / Linux not supported yet)
- Download about 75 MB (about 170 MB unpacked). Memory use is higher than in 2.x: about 225 MB measured at the default size, more at larger sizes
- [Claude Code](https://docs.claude.com/en/docs/claude-code) (the CLI or Code in the desktop app), Claude Desktop (for chat) and/or Codex (the CLI or the desktop app). Shion also works as a plain desktop pet without either

## Install

1. Download `Shion-3.6.0-win64.zip` from [Releases](../../releases)
2. Extract it to a **permanent location**, e.g. `D:\Apps\Shion` (if you move it later, reconnect: for Claude Code use right-click → **AI connections** → **Claude Code** → **Connect / inspect configuration**; for Claude Desktop chat, disconnect first, then connect)
3. Run `Shion.exe`
4. On first launch Shion asks whether to connect to Claude Code — click **Connect**

No Python required.

**Upgrading from an older version**: your save data, affection and settings carry over. Extract **over the original folder** and neither Claude Code nor Claude Desktop chat needs reconnecting; extract to a **new folder** and you need to reconnect both from Shion (for Claude Desktop chat, disconnect first, then connect; see below). Once the new version shows as connected, you can delete the old folder. **Upgrading from 3.3 or earlier to 3.4**: the new version listens to extra hook events for task progress, so the Claude Code connection has to be written once more even when you extract over the original folder. After startup Shion offers **Reconnect**; one click does it (changes are merged and backed up). You can also click **Reconnect** under Claude Code in the right-click menu. **Running from source and upgrading to 3.6**: the hook command changed, so restart Shion and reconnect Claude Code once; the packaged version extracted over the original folder does not need this.

> [!TIP]
> If Windows SmartScreen says "Windows protected your PC", click **More info → Run anyway**. This warning can appear because the app is not code-signed.

## Connecting to Claude Code

"Connect" adds Shion's hooks to your **user-level** config `%USERPROFILE%\.claude\settings.json`, so it works in every project.

- The original file is backed up first (`settings.json.shion-backup-<time>`)
- Only Shion's own entries are added or removed; all your other settings stay as they are
- If the file is malformed, Shion refuses to write rather than risk breaking it
- You can **right-click → AI connections → Claude Code → Disconnect and remove configuration** at any time; to pause for a while, choose **Disable integration temporarily** instead
- If an older source checkout has project-level Shion hooks, run `tools\uninstall_hooks.py` there before connecting with the exe; the exe cannot migrate those old project hooks
- Connecting also takes over `statusLine` (for stamina). If you already have a status line command, Shion runs it with the same input and prints its output unchanged; disconnecting puts your original setting back

Only **newly started** Claude Code sessions pick up the change.

## Connecting Claude Desktop chat

Right-click → **AI connections** → **Claude Desktop** → **Connect chat**:

1. In Claude's developer settings, choose **Edit Config** and note which configuration file it opens
2. **Fully quit** Claude from the tray (closing the window isn't enough)
3. Select that file in the dialog Shion opens. Shion suggests common locations as hints, but the file Edit Config opened is the one that counts
4. Restart Claude and check that `shion_working`, `shion_done` and `shion_need_input` appear in the client's tool list. The connection is live only once Shion receives the MCP online message; writing the configuration alone doesn't prove it
5. Choose **Copy personal preference** and paste it into Claude's personal preferences. It copies this sentence:

   > For tasks that require tools or take a while, call shion_working before starting and shion_done when finished. Skip these calls for simple questions.

- A local backup is saved first, and only Shion's own MCP entry is merged in. An existing shion entry, a damaged file, duplicate keys or a change during the write stops the update
- **Disconnecting**: fully quit Claude, choose **Disconnect chat**, then restart Claude. If nothing else changed, the original file is restored byte for byte; otherwise only the unchanged entry Shion registered is removed and your other additions stay
- If the configuration file was deleted, damaged or its shion entry was edited, Shion asks whether to **clear the connection record**: only Shion's own record is removed and the configuration is left alone, so open the file yourself afterwards and check whether a shion entry is left

## Connecting to ChatGPT (Codex)

The ChatGPT integration is installed separately: right-click → **AI connections** → **ChatGPT** → **Connect / inspect configuration**.

- Shion first shows the exact changes to your Codex config (`config.toml` and `hooks.json`, by default in `%USERPROFILE%\.codex`) and writes only after you confirm. Only Shion's own entries are inserted and no copy of your config is kept; disconnecting removes exactly those entries, and if they no longer match, Shion stops instead of overwriting your edits
- Afterwards, review each Shion hook in Codex with `/hooks` and check the connection with `/mcp`. After the first install, restart Codex, then start or reopen a session
- **Disable integration temporarily** and **Disconnect and remove configuration** are in the same submenu

## How to use

| Action | Effect |
|---|---|
| Left click | Poke |
| Hold left button and move over her head | Headpat |
| Click her head | Head knock (stars; knock repeatedly and she protests) |
| Pinch a cheek and pull sideways | Pinch her cheek; she puffs it out and bounces back on release |
| Pinch a cheek and pull up | Pick her up; she stays where you drop her. She struggles, then goes limp. A hard fling or the taskbar makes her fall; shaking or a long fall makes her dizzy. **This is the only way to move her; dragging her body does nothing** (a hint appears once, about 10 seconds after first launch) |
| Rub her tummy back and forth | Tickle (a single click on the tummy is just a poke) |
| Double click | Status (time together, affection level, connection, quota) |
| Right click | Menu: Interact, Work remote, Pet (Expression, Actions, Size…), AI connections, Settings (Language, Start with Windows)… |

## Privacy

- Everything stays on your machine: the local server listens on `127.0.0.1` only and rejects requests from web pages
- **No external network connections, no uploads, no AI model calls**; hooks communicate over localhost
- Shion receives hook events, including action details for permission requests. Ordinary activity uses short summaries; details such as file names can appear in local logs. Code files and conversation transcripts are not saved
- To show task progress, Shion also receives Claude Code's task and subagent events. She only observes them and never blocks or changes anything. Task titles (up to 80 characters), task and subagent IDs and the subagent type go only to Shion on your machine; task descriptions are not sent. Titles are kept in memory only, never in logs or save data. With **Status only (hide details)** on, titles are not sent, and turning it on clears the titles already held
- **Status only (hide details)** hides activity details and omits them from new event log entries; existing logs remain. Permission panels still show the action you need to approve
- Hooks and Shion authenticate each other with a one-time token (a new one every time Shion starts), and the local port is bound exclusively, to stop other programs on your PC from pretending to be Shion or a hook
- When several Claude Code sessions run in the same project, Shion keeps the first few characters of each session's first message in memory, only to tell them apart in the menu. They are not logged or saved and are gone when she quits; with **Status only (hide details)** on, hooks don't send them at all
- **Claude Desktop chat**: Shion receives only which tool Claude called (started / needs your reply / done) and the task name Claude fills in (at most 20 characters); **conversation content is never received**. The task name only appears in the bubble, is not logged, and is hidden with **Status only (hide details)** on. The backup made when connecting, `%APPDATA%\Shion\desktop-chat-backup.json`, contains the full original configuration (possibly including other MCP servers' environment variables) and is deleted after a successful disconnect or when you clear the connection record
- ChatGPT (Codex) observation also stays on your machine, and Shion cannot operate Codex
- **Weekly usage statistics** read only the `usage` field, model name and timestamp from Claude Code's local transcripts (`.jsonl` files under `%USERPROFILE%\.claude\projects`); **conversation content is never read**. Only daily totals are stored, in `%APPDATA%\Shion\usage.json` (kept for 8 weeks). Turn off **Usage statistics** under **Settings** to stop it
- **statusLine**: Shion takes only the 5-hour / 7-day quota percentages and reset times (plus the session ID) and sends them to the local address; nothing else is forwarded. Connecting takes over `statusLine` and runs your original command in a chain; its last successful output is cached in `%APPDATA%\Shion\statusline-last.bin` (shown if the original command times out). Disconnecting restores the original value and deletes the cache and record files
- Save data and logs live in `%APPDATA%\Shion`

## FAQ

**Shion doesn't react.**
Double-click her and check the connection status. If it says "Invalid path or incomplete connection", check the app location and reconnect via right-click → **AI connections** → **Claude Code** → **Connect / inspect configuration**. Then start a **new** Claude Code session.

**Shion doesn't start by itself when I use Codex.**
Claude Code sessions can launch Shion for you, but Codex sessions don't. If you use Codex, right-click → **Settings** → turn on **Start with Windows** so she is already there when you start working.

**ChatGPT (Codex) started working but Shion doesn't react.**
The Codex desktop app doesn't send a "work started" event, so Shion shows "Working" only after its first tool call. If she never reacts, check in Codex with `/hooks` that Shion's hooks are approved, then restart Codex.

**Claude Desktop chat is working but Shion doesn't react.**
Make sure you fully quit and restarted Claude after connecting, that the client's tool list shows `shion_working` and the other two tools, and that Shion's sentence is in your personal preferences. Claude decides when to notify her and occasionally misses a call; simple questions don't notify at all.

**"Port already in use".**
Shion uses local port `47613`. Make sure only one Shion is running.

**My antivirus flags it.**
Apps packaged with PyInstaller are occasionally misdetected. You can review the source and build it yourself (see below), or whitelist the folder.

**How do I uninstall?**
1. Right-click → **AI connections** → **Claude Code** → **Disconnect and remove configuration** (removes Shion's hooks from your Claude Code config and restores your original statusLine); if you installed the ChatGPT integration, do the same under **ChatGPT**; if you connected Claude Desktop chat, fully quit Claude first, then choose **Disconnect chat** under **Claude Desktop**
2. Right-click → turn off "Start with Windows" if enabled
3. Right-click → **Quit**, then delete the app folder and `%APPDATA%\Shion` (save data and logs)

## Known limitations

- Memory use is higher than in 2.x (about 225 MB measured at the default size, more at larger sizes)
- While she is in bed, resting at the desk or collapsed (stamina), cheek pinches and tickles do nothing (headpats and knocks still work); dragging anywhere other than a cheek only shows a hint to "pinch her cheek and pull up"
- The four stamina tiers (5-hour quota) work in terminal Claude Code only. The desktop app gets the two-state hook path (collapse at the limit, recover on auto-resume), and the 7-day quota can only show the last value received from a terminal. Desktop collapse / recovery hasn't been verified against a real limit hit yet
- Weekly tokens count Claude Code only (regular chats aren't included); the API price is an estimate for reference
- Your original status line command gets at most 1 second per refresh; if it times out, its previous output is shown. Without Git Bash it runs through PowerShell, whose cold start can exceed 1 second, so the first refresh may drop your original status line output
- Claude Desktop chat works with the local Claude Desktop app only. Claude starts the calls and may miss some; after 15 minutes without a follow-up, Shion quietly returns to idle. Quit Claude fully before connecting or disconnecting: Shion doesn't check whether Claude is still running, and a running Claude may overwrite the change with its in-memory configuration
- Chat tokens can't be counted locally and aren't included in the weekly card
- ChatGPT (Codex) and Claude Desktop chat are observation only: Shion can't approve, stop or interrupt them, and **Work remote** applies to Claude Code only
- The Codex desktop app sends no "start" event, so "Working" appears only after its first tool call
- Codex doesn't launch Shion automatically (see the FAQ above; turning on **Start with Windows** helps)
- Real-world testing with the Codex desktop app is still limited, so its status may occasionally be off

## Run from source

```bat
git clone https://github.com/iLLyaaaaaa/shion.git
cd shion
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
start.bat
```

Requires Python 3.10+. The character art is already generated (by `tools/v3_*.py`; the original images in `assets/sprites/raw` are not published), so regular users do not need to run those scripts. Build: `.venv\Scripts\python tools\build.py` (output in `dist\Shion\`). Tests: `.venv\Scripts\python -m pytest -q`.

## License

This project is licensed in two parts:

| Content | License | What you can do |
|---|---|---|
| Code and other content (except Shion's character images; includes dialogue and menu data) | [MIT](LICENSE) | Almost anything, including commercial use, while retaining copyright and license notices |
| Shion's character images (currently including `assets/sprites/`, `assets/weekly/`, `docs/images/` and `assets/icon/`) | [CC BY-NC 4.0](assets/LICENSE) | Share and adapt with attribution, a license link and change notices; **non-commercial only** |

Third-party libraries used by Shion (tomlkit, NumPy, SciPy, Pillow) are listed in the [third-party notices](THIRD_PARTY_NOTICES.md).

Shion / 诗音 is an original character by iLLyaaaaaa. Shion's character images, currently including `assets/sprites/`, `assets/weekly/` (weekly card art), `docs/images/` (screenshots, `hero.gif` and icon previews) and `assets/icon/`, use CC BY-NC 4.0. This also covers future Shion character icons (`.ico` / `.png`). Other content, including dialogue and menu data, uses MIT like the code. You may build your own desktop pet from the code; Shion's artwork is for non-commercial use only.

## Credits

- Character design & art: [iLLyaaaaaa](https://github.com/iLLyaaaaaa) (original character, made with the help of AI image tools)
- Developed with the help of AI coding tools

---

<div align="center">
<sub>Shion is an unofficial personal project and is not affiliated with Anthropic or OpenAI.</sub>
</div>
