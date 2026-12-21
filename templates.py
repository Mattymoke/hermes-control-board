"""Card templates for the Command center's "Start from a template" menu.

Each template fills the new-card form. A good card body (the Boss's house style) has:
Goal (one sentence), Inputs (paths/URLs), Steps (numbered), Definition of done, Output path under
<WORK_ROOT>/<slug>/, and tells the worker to use FULL paths (never "~") in file tools.
"""

import settings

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
            "Input: <full path to the file>\n\n"
            "Steps:\n"
            "1. Read the file (use the full path, never tilde notation).\n"
            "2. Write a summary of at most 15 bullet points: what it is, the key facts, anything that needs action.\n"
            f"3. Save it to {settings.WORK_ROOT}/summaries/<file name>.md\n\n"
            "Definition of done: the summary file exists and every bullet is backed by the input. "
            "Call kanban_complete with the summary path."
        ),
    },
    "log-check": {
        "label": "Check a log for errors",
        "title": "Check <log> for errors",
        "assignee": "local",
        "fallback": "sysadmin",
        "body": (
            "Goal: read the last 2000 lines of a log file and list ERROR/WARNING lines grouped by message with counts.\n\n"
            "Input: <full path to the log file>\n\n"
            "Steps:\n"
            "1. Use tail -2000 to read the end of the log (full path, never tilde notation).\n"
            "2. Filter lines containing ERROR or WARNING.\n"
            "3. Group by message text and count occurrences.\n"
            f"4. Save results to {settings.WORK_ROOT}/log-checks/<name>.md in markdown format.\n\n"
            "Definition of done: the check file exists, shows grouped errors/warnings with counts, and lists healthy if no issues found."
        ),
    },
    "extract-csv": {
        "label": "Extract data to CSV",
        "title": "Extract fields to CSV",
        "assignee": "local",
        "fallback": "coder",
        "body": (
            "Goal: pull named fields from a text/HTML/JSON file into a CSV with a header row.\n\n"
            "Input: <full path to the source file> and field names to extract\n\n"
            "Steps:\n"
            "1. Parse the source file to find JSON, HTML tables, or CSV data.\n"
            "2. Extract the requested named fields into a list of dictionaries.\n"
            f"3. Write to {settings.WORK_ROOT}/extracts/<name>.csv with a header row and one data row per entry.\n\n"
            "Definition of done: the CSV exists at the specified path, has a header row, contains all extracted data rows."
        ),
    },
    "research": {
        "label": "Research a question",
        "title": "Research <question>",
        "assignee": "researcher",
        "fallback": "",
        "body": (
            "Goal: answer a research question with 3-6 cited sources, optional comparison table, and save findings.\n\n"
            "Input: search query or URL; topic to investigate\n\n"
            "Steps:\n"
            "1. Web search for the question using relevant keywords.\n"
            "2. Extract key facts from 3-6 credible sources with URLs.\n"
            "3. Write a comparison table if multiple approaches/products exist.\n"
            f"4. Save to {settings.WORK_ROOT}/research/<slug>.md with citations and summary.\n\n"
            "Definition of done: the research file exists at the path, cites 3-6 sources with URLs, contains facts and analysis."
        ),
    },
    "write-up": {
        "label": "Write a document",
        "title": "Write <document>",
        "assignee": "writer",
        "fallback": "",
        "body": (
            "Goal: write a polished document (email, README, report) from notes/inputs given in the body.\n\n"
            "Input: notes, outline, or rough draft content\n\n"
            "Steps:\n"
            "1. Organize the input notes into a logical structure.\n"
            "2. Write clear prose with proper headings and formatting.\n"
            "3. Proofread for clarity and correctness.\n"
            f"4. Save to {settings.WORK_ROOT}/writing/<slug>.md with a clean title at the top.\n\n"
            "Definition of done: the document exists, is well-structured, polished, and saved at the specified path."
        ),
    },
    "script": {
        "label": "Write a small script",
        "title": "Create <script>",
        "assignee": "local",
        "fallback": "coder",
        "body": (
            "Goal: write a standalone script under the scripts directory with usage line at top, and run once to verify.\n\n"
            "Input: problem description and desired functionality\n\n"
            "Steps:\n"
            f"1. Create directory {settings.WORK_ROOT}/scripts/<name>/ if needed.\n"
            "2. Write the script in Python with a usage() function at module level.\n"
            "3. Add argparse or sys.argv handling for command-line arguments.\n"
            "4. Run once on sample input to demonstrate functionality (read-only, no package installs).\n"
            f"5. Save output log to {settings.WORK_ROOT}/scripts/<name>/run.log.\n\n"
            "Definition of done: the script file exists, has usage line at top, runs successfully with sample input, and log shows output."
        ),
    },
}


def options_html(esc):
    """<option> tags for the template menu (the first option is a blank 'Start from a template…')."""
    # Only include templates whose assignee exists on this machine
    available_assignees = set(settings.WORKERS)
    out = ['<option value="">Start from a template…</option>']
    filtered_templates = {k: t for k, t in TEMPLATES.items() if t["assignee"] in available_assignees}
    out += [f'<option value="{esc(k)}">{esc(t["label"])}</option>' for k, t in filtered_templates.items()]
    return "".join(out)


def json_data():
    """The templates as JSON for the page script."""
    import json
    # Only include templates whose assignee exists on this machine
    available_assignees = set(settings.WORKERS)
    data = json.dumps({k: {f: t[f] for f in ("title", "assignee", "fallback", "body")} 
                       for k, t in TEMPLATES.items() if t["assignee"] in available_assignees})
    return data.replace("</", "<\\/")  # safe inside a <script> tag
