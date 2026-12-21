# Hermes Control Board

Hermes Control Board is a local web control board for the Hermes agent team on this machine. It shows what every worker is doing and lets you run the team from the browser.

## Start it

    python3 /home/matty/agent-work/team-dashboard/build_dashboard.py --serve
then open http://127.0.0.1:8787/ . Mention --port to use another port, and that "Address already in use" means one is already running.

Also: running it without --serve writes a static snapshot to dashboard.html (no controls).

To auto-start, run: mkdir -p ~/.config/systemd/user ; cp .../hermes-dashboard.service ~/.config/systemd/user/ ; systemctl --user enable --now hermes-dashboard

Stop with: systemctl --user disable --now hermes-dashboard

## Start it at login (optional)
Copy the unit file and enable it (these change your user services, so run them yourself):

    mkdir -p ~/.config/systemd/user
    cp /home/matty/agent-work/team-dashboard/hermes-dashboard.service ~/.config/systemd/user/
    systemctl --user enable --now hermes-dashboard

To stop it starting at login: systemctl --user disable --now hermes-dashboard

## What is on the board

- Alerts: gateway, pause status, card states, spend warnings, machine health, and log alerts
- Command center (with card templates): create a new card, comment, unblock, reassign, archive, pause or resume Hermes
- Working on now: cards currently in todo or ready with an open task
- Live worker feed: current tool calls and summaries from active workers
- Ask local: use the local model to answer questions about your system or files
- System health: uptime, memory usage, CPU load, disk space
- Local models: list of models installed and loaded in Ollama with unload button
- Team roster: cards on each worker plus who is running what command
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

Steps: create sections/<name>.py with TITLE, ANCHOR, render() (and KEEP = True if it has a form); use the helpers in sections/util.py; escape every value with esc(); add the name to SECTIONS in sections/__init__.py; add a test in tests/.

## Tests

    cd /home/matty/agent-work/team-dashboard && python3 tests/run_all.py
One line on what they cover and that action tests use a fake hermes, so they never touch the real board.

## Files

- build_dashboard.py: builds the HTML page using templates and sections.
- server.py: HTTP server with CSRF protection and Host header validation.
- actions.py: validates inputs and runs fixed hermes commands for each action.
- ask.py: handles Ask local requests to prompt Ollama.
- cardview.py: loads card details from the database and renders controls.
- sections/: dashboard sections (alerts, command, asklocal, system, models, roster, costs, activity, logs, files).
- static/: CSS styles and favicons for the interface.
- tests/: unit tests that mock hermes calls so they never affect the real board.
- tools/: utilities for scraping agent outputs and building reports.
- hermes-dashboard.service: systemd user service for auto-start on login.
- templates.py: card templates for the Command center.

## Credits

Built by the local worker (Qwen 3.5 9B on the RTX 5070) from cards written by the Boss.
