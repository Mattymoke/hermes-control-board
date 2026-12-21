"""Card templates for the Command center's "Start from a template" menu.

Each template fills the new-card form. A good card body (the Boss's house style) has:
Goal (one sentence), Inputs (paths/URLs), Steps (numbered), Definition of done, Output path under
/home/matty/agent-work/<slug>/, and tells the worker to use FULL paths (never "~") in file tools.
"""

# Each entry: key -> {"label", "title", "assignee", "fallback", "body"}.
# assignee is one of local, sysadmin, coder, researcher, writer; fallback is "" or a worker other than local.
TEMPLATES = {
    "summarise-file": {
        "label": "Summarise a file",
        "title": "Summarise <file>",
        "assignee": "local",
        "fallback": "writer",
        "body": (
            "Goal: write a short plain-English summary of one file.\n\n"
            "Input: /home/matty/<path to the file>\n\n"
            "Steps:\n"
            "1. Read the file (use the full path, never ~).\n"
            "2. Write a summary of at most 15 bullet points: what it is, the key facts, anything that needs action.\n"
            "3. Save it to /home/matty/agent-work/summaries/<file name>.md\n\n"
            "Definition of done: the summary file exists and every bullet is backed by the input. "
            "Call kanban_complete with the summary path."
        ),
    },
    # TODO (local): add FIVE more templates in exactly the same shape, with these keys and purposes:
    #   "log-check"      label "Check a log for errors"   assignee local     fallback sysadmin
    #        read the last 2000 lines of a log file, list ERROR/WARNING lines grouped by message with counts,
    #        save to /home/matty/agent-work/log-checks/<name>.md
    #   "extract-csv"    label "Extract data to CSV"      assignee local     fallback coder
    #        pull named fields out of a text/HTML/JSON file into /home/matty/agent-work/extracts/<name>.csv with a header row
    #   "research"       label "Research a question"      assignee researcher fallback ""
    #        answer a question with 3-6 cited sources (URLs), a comparison table if useful,
    #        save to /home/matty/agent-work/research/<slug>.md
    #   "write-up"       label "Write a document"         assignee writer    fallback ""
    #        write a polished document (email, README, report) from notes/inputs given in the body,
    #        save to /home/matty/agent-work/writing/<slug>.md
    #   "script"         label "Write a small script"     assignee local     fallback coder
    #        write a standalone script under /home/matty/agent-work/scripts/<name>/, with a usage line at the top,
    #        and run it once on a sample to show it works (read-only, no installs)
    # Every body must contain the words "Goal:", "Steps:", "Definition of done:" and a /home/matty/agent-work/ output path,
    # and must never say "~". Keep each body under 1200 characters.
}


def options_html(esc):
    """<option> tags for the template menu (the first option is a blank 'Start from a template…')."""
    out = ['<option value="">Start from a template…</option>']
    out += [f'<option value="{esc(k)}">{esc(t["label"])}</option>' for k, t in TEMPLATES.items()]
    return "".join(out)


def json_data():
    """The templates as JSON for the page script."""
    import json
    data = json.dumps({k: {f: t[f] for f in ("title", "assignee", "fallback", "body")} for k, t in TEMPLATES.items()})
    return data.replace("</", "<\\/")  # safe inside a <script> tag
