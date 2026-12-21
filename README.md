# Hermes Team Dashboard

The Hermes Team Dashboard shows what each worker on your team is doing right now. It displays sections for: Working on now, System health, Team roster, Spend and tokens, Activity feed, Warnings and errors, Worker output, All cards, Past cards.

## Run it once

```bash
python3 /home/matty/agent-work/team-dashboard/build_dashboard.py
```
Then open `dashboard.html` in a browser.

## Run it live

```bash
python3 /home/matty/agent-work/team-dashboard/build_dashboard.py --serve
```
Then open http://127.0.0.1:8787/ in a browser.

## Start it at login (optional)

```bash
mkdir -p ~/.config/systemd/user
cp /home/matty/agent-work/team-dashboard/hermes-dashboard.service ~/.config/systemd/user/
systemctl --user enable --now hermes-dashboard
```

## Add a section

Create sections/<name>.py with TITLE, ANCHOR and render(), use the helpers in sections/util.py, escape everything with esc(), then add the name to SECTIONS in sections/__init__.py.

## Safety

Everything is read-only; databases are opened with mode=ro; the server listens on 127.0.0.1 only.
