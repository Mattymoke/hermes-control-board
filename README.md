# Hermes Control Board

Hermes Control Board is a local web control board for the Hermes agent team on this machine. It shows what every worker is doing and lets you run the team from the browser.

## Start it

    python3 build_dashboard.py --serve

Run that inside this folder, then open http://127.0.0.1:8787/ . Use `--port 8790` for a second copy; "Address already in use" means one is already running.
Without `--serve` it writes a read-only snapshot to dashboard.html (no buttons).

## Install on any machine (your PC or a server)

Needs: Linux with systemd, python3 3.9+, and Hermes. Ollama and an NVIDIA GPU are optional (their panels just say "not found").
Works the same on Arch/CachyOS, Ubuntu/Debian and Fedora: nothing in the board is tied to one PC.

1. Copy this folder to the machine, for example with `git clone` or `rsync -a team-dashboard/ server:agent-work/team-dashboard/`.
2. Check the machine and write the service file (changes nothing else):

       ./install.sh

3. Start it now and at every login:

       ./install.sh --enable

   On a server nobody logs in to, also run `sudo loginctl enable-linger $USER` so it keeps running.
4. To remove it: `./install.sh --remove`

### Open it from another computer

The board has no login, so it only listens on 127.0.0.1 and refuses anything else. From your PC, tunnel to the server:

    ssh -L 8787:127.0.0.1:8787 you@server

then open http://127.0.0.1:8787/ on your PC. Close the ssh session to close the tunnel.

### Settings

Everything machine-specific is in settings.py and is found automatically. Override with environment variables
(put them before ./install.sh and they go into the service) or a board.json file next to settings.py:

| Setting | Default | What it is |
|---|---|---|
| BOARD_HERMES_HOME | ~/.hermes | Hermes data folder (not HERMES_HOME: Hermes changes that inside workers) |
| HERMES_BIN | hermes on PATH | the hermes command |
| BOARD_WORK_ROOT | ~/agent-work | where workers write output |
| BOARD_OLLAMA_URL | from OLLAMA_HOST, else http://127.0.0.1:11434 | Ollama address |
| BOARD_PORT | 8787 | port (install.sh only) |

Workers are found by looking in the Hermes profiles folder, the local model is read from the local profile, and the GPU is detected at start.

## Local-only or cloud models

The local worker runs fully on this machine: its helper jobs (history compression, titles, image reading) and its fallback all use Ollama, so it never makes a paid call.
The cloud setup is saved and can come back any time with the team kit's switcher:

    ~/Projects/hermes-agent-team/tools/model-mode.py status local
    ~/Projects/hermes-agent-team/tools/model-mode.py cloud local     # back to OpenRouter helpers
    ~/Projects/hermes-agent-team/tools/model-mode.py local local     # local-only again
    systemctl --user restart hermes-gateway                          # after switching

## What is on the board

The board is laid out as an app: a sidebar on the left (Boss, Chat, Overview, Command, Cards, then Team, Models, System, then Spend, Activity, Output) and one view at a time on the right. Boss chat is the home view. The sidebar shows how many cards are running (Overview) and stuck (Cards), and the address bar follows the view, so links, bookmarks and Back work. It has a light and a dark theme (the switch is at the bottom of the sidebar; it starts from your system setting) and on a phone the sidebar folds behind a menu button. The look takes its cue from Odysseus (github.com/odysseus-dev/odysseus): slate and near-black, a coral accent, monospace text. The one-off snapshot (build_dashboard.py without --serve) has no scripts, so it shows every view one under another.

- Alerts: gateway, pause status, card states, spend warnings, machine health, and log alerts
- Boss chat: talk to a cloud boss model (DeepSeek V4.1 Flash by default, via OpenRouter) that turns your requests into cards for the local worker, checks their results, and does quick jobs itself. It has the full Hermes toolsets (shell commands, files, code, web, browser, the board), up to 40 steps and 10 minutes per turn. Commands Hermes flags as dangerous are refused automatically, because board turns run with approvals.single_query_mode: deny and nobody is there to approve; it is also told to ask you in the chat before deleting, installing, changing system settings or spending money. It is a cheaper model that reads card text, logs and web pages, so treat it like a capable assistant, not a careful one. It runs one turn at a time, shows what it ran or changed and what each turn cost, and switches off once the month's spend reaches the budget (BOARD_BUDGET_USD, default $25). Models are set in settings.BOSS_MODELS or board.json.
- Chat: a normal chat with one local model, picked from the chat-capable models Ollama has installed. Messages go straight to Ollama: no boss, no tools, no cards, no hidden instructions, no cost. Replies stream in as they are written and Stop ends one early. The conversation is kept in your browser only; when it gets long, the oldest messages are left out of what the model sees and the chat says so.
- Command center (with card templates): create a new card, comment, unblock, reassign, archive, pause or resume Hermes
- Working on now: cards currently in todo or ready with an open task
- Live worker feed: current tool calls and summaries from active workers
- Ask local: use the local model to answer questions about your system or files
- System health: uptime, memory usage, CPU load, disk space
- Local models: list of models installed and loaded in Ollama with unload button
- Team roster: cards on each worker plus who is running what command, and a model menu per worker. The local worker can switch to any installed Ollama model that can call tools; the OpenRouter workers get a short list with prices (settings.CLOUD_MODELS) plus "Other…" for any OpenRouter model id, checked against OpenRouter's public list. Switching uses `hermes config set` (Hermes keeps a backup in the profile's backups/config folder); a running card keeps its model and the next card uses the new one, no restart needed. When local switches, its background helpers (compression, titles and so on) move with it so only one model sits on the GPU. Models whose name says abliterated/uncensored are marked "no refusals" and ask before switching.
- Spend and tokens: total spend estimate and token counts by model
- Trends (14 days): recent activity grouped by day
- Activity feed: recent events from the kanban system
- Warnings and errors: collected alerts routed to their target sections
- Worker output: current stdout/stderr from running workers
- All cards: search and filter by status, assignee, priority, tags
- Past cards: archived tasks that are no longer in the active board

Each card page shows its instructions, runs history, comments, events and controls. Click any card id to open /card/<id> with its details.

## What you can do from it

| Action | Where | What it runs |
|--------|-------|---------------|
| Pause / Resume Hermes | Command center | hermes pause --reason <reason> or hermes resume |
| Create a card | Command center | hermes kanban create <title> --assignee <assignee> ... |
| Comment | Any task | hermes kanban comment <id> <text> --author control-board |
| Reassign | Any task | hermes kanban reassign <id> <assignee> --reclaim ... |
| Unblock | Any task | hermes kanban unblock <id> [--reason <reason>] |
| Archive (never permanent delete) | Any task | hermes kanban archive <id> |
| Unload a model | Models section | Ollama API to unload the specified model |
| Chat with a local model | Chat | Ollama API chat, streamed |
| Ask the local model | Ask local | Ollama API prompt generation |

## Safety

- Listens on 127.0.0.1 only by default; use --host to expose externally.
- Host header check blocks DNS rebinding attacks from web pages.
- Every POST must carry the per-start CSRF token in X-CSRF-Token and be same-origin.
- Actions are a fixed allow-list with input checks that never pass user input as shell commands.
- Databases are opened read-only where applicable.
- Archive never purges data; it moves cards to an archive section for later review.
- Pause stops only new work; existing running tasks continue until completion.

## Add a section

Steps: create sections/<name>.py with TITLE, ANCHOR, render() (and KEEP = True if it has a form); use the helpers in sections/util.py; escape every value with esc(); add the name to SECTIONS in sections/__init__.py; put its ANCHOR in a view in layout.VIEWS (tests/test_layout.py fails if you forget); add a test in tests/.

## Tests

    cd team-dashboard && python3 tests/run_all.py
One line on what they cover and that action tests use a fake hermes, so they never touch the real board.

## Files

- build_dashboard.py: builds the HTML page using templates and sections.
- layout.py: the app layout: which view each section is in, the sidebar, the icons.
- modelswitch.py: switches a worker's model (checks Ollama or OpenRouter first, then runs hermes config set).
- server.py: HTTP server with CSRF protection and Host header validation.
- actions.py: validates inputs and runs fixed hermes commands for each action.
- ask.py: handles Ask local requests to prompt Ollama.
- chat.py: the plain Chat backend (straight to Ollama, streamed).
- boss.py: the Boss chat backend (runs Hermes's boss profile with the full toolsets, budget gate, cost per turn).
- cardview.py: loads card details from the database and renders controls.
- sections/: dashboard sections (alerts, command, plainchat, live, asklocal, system, models, roster, costs, trends, activity, logs, files).
- static/: style.css (all colours are tokens at the top; :root.light is the light theme), views.js (one view at a time, menu, theme switch), theme.js, and the other scripts.
- tests/: unit tests that mock hermes calls so they never affect the real board.
- tools/: utilities for scraping agent outputs and building reports.
- settings.py: everything machine-specific (paths, workers, Ollama address, GPU), found automatically.
- install.sh: checks the machine, writes the systemd user service, --enable / --remove.
- templates.py: card templates for the Command center.

## Credits

Built by the local worker (Qwen 3.5 9B on the RTX 5070) from cards written by the Boss.

## License

MIT: see LICENSE.
