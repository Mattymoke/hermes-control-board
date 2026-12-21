"""One-off: move the CSS inside build_dashboard.py into static/style.css and link it instead.
Run once: cd /home/matty/agent-work/team-dashboard && python3 tools/extract_css.py"""
import os
import re
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
src_path = os.path.join(HERE, "build_dashboard.py")
css_path = os.path.join(HERE, "static", "style.css")
src = open(src_path, encoding="utf-8").read()
m = re.search(r"[ \t]*<style>\n(.*?)\n[ \t]*</style>", src, re.S)
if not m:
    sys.exit("no <style> block found (already extracted?)")
css = "\n".join(line[8:] if line.startswith("        ") else line.strip() for line in m.group(1).splitlines())
os.makedirs(os.path.dirname(css_path), exist_ok=True)
with open(css_path, "w", encoding="utf-8") as f:
    f.write("/* Hermes control board styles (moved out of build_dashboard.py) */\n" + css.strip() + "\n")
src = src[:m.start()] + '    <link rel="stylesheet" href="static/style.css">' + src[m.end():]
with open(src_path, "w", encoding="utf-8") as f:
    f.write(src)
print(f"moved {len(css.splitlines())} CSS lines to {css_path}")
