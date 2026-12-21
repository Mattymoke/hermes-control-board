"""Boss chat section tests. Run: cd /home/matty/agent-work/team-dashboard && python3 tests/test_bosschat.py"""
import os
import sys
from html.parser import HTMLParser

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import sections  # noqa: E402
import settings  # noqa: E402
from sections import bosschat, util  # noqa: E402

FAILS = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        FAILS.append(name)


class Tags(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))


def parse(html):
    p = Tags()
    p.feed(html)
    return p.tags


def main():
    util.CONTEXT = {}
    check("not live: exact hint", bosschat.render() == '<p class="muted">Open the live board (build_dashboard.py --serve) to chat with the boss.</p>')
    util.CONTEXT = {"live": True}
    real_key = settings.cloud_key_present
    settings.cloud_key_present = lambda: False
    check("no key: exact hint", bosschat.render() == '<p class="muted">Boss chat needs an OpenRouter key: add OPENROUTER_API_KEY to the Hermes .env file, then restart the board.</p>')
    settings.cloud_key_present = lambda: True
    settings.BOSS_MODELS = ["first/model", 'evil"<model>']
    bosschat._spend_text = lambda: "$0.04 of $25 this month"
    html = bosschat.render()
    tags = parse(html)
    forms = [a for t, a in tags if t == "form"]
    check("one form with id boss-form", len(forms) == 1 and forms[0].get("id") == "boss-form")
    check("chat log present and live", any(t == "div" and a.get("id") == "boss-log" and a.get("aria-live") == "polite" for t, a in tags))
    ta = [a for t, a in tags if t == "textarea"]
    check("message box", len(ta) == 1 and ta[0].get("name") == "message" and ta[0].get("maxlength") == "4000" and "required" in ta[0])
    opts = [a for t, a in tags if t == "option"]
    check("one option per model", [o.get("value") for o in opts] == ["first/model", 'evil"<model>'])
    check("first model selected", "selected" in opts[0] and "selected" not in opts[1])
    check("model names escaped", "evil&quot;&lt;model&gt;" in html and 'evil"<model>' not in html)
    btns = [a for t, a in tags if t == "button"]
    check("Send and New chat buttons", any(b.get("type") == "submit" for b in btns) and any(b.get("id") == "boss-new" and b.get("type") == "button" for b in btns))
    check("spend shown", "$0.04 of $25 this month" in html and "Paid · OpenRouter" in html)
    settings.cloud_key_present = real_key
    check("section settings", bosschat.KEEP is True and bosschat.POSITION == "top" and bosschat.ANCHOR == "boss")
    check("bosschat right after alerts in SECTIONS", sections.SECTIONS[:3] == ["alerts", "bosschat", "command"])
    check("no TODO left", "TODO" not in open(bosschat.__file__).read())
    print()
    print("ALL PASS" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
