"""One folder per job, as in the Kiro ISO Builder: the complete output, and a web page that says what was done. No GTK here.

Same look as the build summary of the Kiro ISO Builder. No computer name in it: people share these pages.
"""

import datetime
import html
import re
from pathlib import Path

import kln_i18n
import kln_packages
from kln_i18n import _

LOGS = Path.home() / ".config/kiro-lean/logs"
OUTPUT = "output.log"

_CSS = """
:root { --bg:#f6f7f9; --card:#fff; --fg:#1d2330; --dim:#667085; --line:#e3e6ec; --green:#1a7f4b; --orange:#b45309; }
@media (prefers-color-scheme: dark) {
  :root { --bg:#14171c; --card:#1d2128; --fg:#e6e9ef; --dim:#98a2b3; --line:#2c323c; --green:#4ade80; --orange:#fbbf24; }
}
* { box-sizing: border-box; }
body { margin:0; background:var(--bg); color:var(--fg); font:15px/1.5 system-ui, sans-serif; }
main { max-width:980px; margin:0 auto; padding:24px 16px 48px; }
h1 { margin:0 0 4px; font-size:26px; }
h2 { margin:0 0 10px; font-size:18px; }
.sub, footer, .note { color:var(--dim); }
.note { margin:0 0 10px; }
section, details { background:var(--card); border:1px solid var(--line); border-radius:10px; padding:16px 18px;
                   margin-top:16px; }
summary { cursor:pointer; font-weight:600; font-size:17px; }
.tiles { display:grid; grid-template-columns:repeat(auto-fit, minmax(150px, 1fr)); gap:10px; margin-top:16px; }
.tile { background:var(--card); border:1px solid var(--line); border-radius:8px; padding:10px 12px; }
.tile b { display:block; font-size:24px; }
table { border-collapse:collapse; width:100%; }
td { padding:5px 8px; border-top:1px solid var(--line); vertical-align:top; overflow-wrap:anywhere; }
td:first-child { font-family:ui-monospace, monospace; }
td:last-child { text-align:right; white-space:nowrap; color:var(--dim); }
.done h2 { color:var(--green); }
.kept { border-left:4px solid var(--orange); }
.kept h2 { color:var(--orange); }
footer { margin-top:20px; }
footer a { color:inherit; }
"""


def _table(rows):
    return "<table>" + "".join(
        "<tr>" + "".join(f"<td>{html.escape(str(cell))}</td>" for cell in row) + "</tr>" for row in rows) + "</table>"


def _part(title, rows, note="", css="", folded=False):
    """One block, or nothing when it has no rows."""
    if not rows:
        return ""
    head, text = f"{html.escape(title)} ({len(rows)})", f'<p class="note">{html.escape(note)}</p>' if note else ""
    if folded:
        return f"<details><summary>{head}</summary>{text}{_table(rows)}</details>"
    return f'<section class="{css}"><h2>{head}</h2>{text}{_table(rows)}</section>'


def _previous(job):
    """A link to the summary before this one, or nothing."""
    older = sorted(p for p in LOGS.glob("*/summary.html") if p.parent.name < job.name)
    if not older:
        return ""
    return f'<a href="../{older[-1].parent.name}/summary.html">{html.escape(_("Previous summary"))}</a> · '


def _page(job, title, tiles, parts, closing):
    now = datetime.datetime.now()
    boxes = "".join(f'<div class="tile"><b>{html.escape(str(value))}</b>{html.escape(name)}</div>' for name, value in tiles)
    lang = (kln_i18n.ACTIVE or kln_i18n.SYSTEM).replace("_", "-")
    return (f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            f"<title>Kiro Lean: {html.escape(title)}</title><style>{_CSS}</style></head><body><main>"
            f'<h1>{html.escape(title)}</h1><div class="sub">Kiro Lean · {now:%Y-%m-%d %H:%M}</div>'
            f'<div class="tiles">{boxes}</div>{"".join(parts)}<footer>{html.escape(closing)}<br>'
            f'{_previous(job)}<a href="{OUTPUT}">{html.escape(_("Complete output"))}</a></footer></main></body></html>\n')


def new_job(command):
    """A new folder for one job; command is remove or install."""
    job = LOGS / f"{datetime.datetime.now():%Y-%m-%d_%H-%M-%S}-{command}"
    job.mkdir(parents=True, exist_ok=True)
    return job


def _save(page, job):
    path = job / "summary.html"
    path.write_text(page, encoding="utf-8")
    return path


def everything():
    """[(page, when, what)] of all summaries, newest first; what is the title and the numbers of the page itself."""
    out = []
    for path in sorted(LOGS.glob("*/summary.html"), reverse=True):
        try:
            when = datetime.datetime.strptime(path.parent.name[:19], "%Y-%m-%d_%H-%M-%S")
            text = path.read_text(encoding="utf-8")
        except (OSError, ValueError):
            continue
        title = re.search(r"<h1>(.*?)</h1>", text, re.S)
        tiles = re.findall(r'<div class="tile"><b>(.*?)</b>(.*?)</div>', text, re.S)
        # The package counts say little in a list
        parts = [title.group(1) if title else "", *(f"{number} {name}" for number, name in tiles[:-2])]
        out.append((path, f"{when:%Y-%m-%d %H:%M}", html.unescape(" · ".join(part for part in parts if part))))
    return out


def latest():
    """The newest summary, or None."""
    pages = sorted(LOGS.glob("*/summary.html"))
    return pages[-1] if pages else None


def _rows(packages, database):
    return [(p, database.get(p, (0, ""))[1], kln_packages.human(database.get(p, (0, ""))[0]))
            for p in sorted(packages, key=lambda p: -database.get(p, (0, ""))[0])]


def write_removal(job, plan, before, after, entries, backup):
    """Save the summary of a removal in the job's folder; before and after are kln_packages.installed() of those moments."""
    gone = set(before) - set(after)
    chosen = [p for p in plan.remove if p in gone]
    along = gone - set(chosen)
    freed = sum(before[p][0] for p in gone)
    parts = [
        _part(_("Removed"), _rows(chosen, before), css="done"),
        _part(_("Went along"), _rows(along, before), _("Nothing else used these packages."), folded=True),
        _part(_("Stayed"), [(name, why, "") for name, why in sorted(plan.kept.items())],
              _("You wanted to remove these, but another app needs them."), css="kept"),
        _part(_("Hidden from your menu"), [(name, "", "") for name in entries], _("Put back shows them again.")),
        _part(_("Settings in the backup folder"), [(str(backup), "", "")] if backup else []),
    ]
    tiles = [(_("freed"), kln_packages.human(freed)), (_("apps removed"), len(chosen)),
             (_("packages before"), len(before)), (_("packages now"), len(after))]
    return _save(_page(job, _("What was removed"), tiles, parts,
                       _("Do you miss something? Open Kiro Lean, Put back.")), job)


def write_return(job, names, before, after, restored):
    """Save the summary of a Put back."""
    back = [p for p in names if p in after]
    others = set(after) - set(before) - set(back)
    parts = [
        _part(_("Back on your system"), _rows(back, after), css="done"),
        _part(_("Came along"), _rows(others, after), _("The apps need these packages."), folded=True),
        _part(_("Not found in your repositories"), [(p, "", "") for p in names if p not in after], css="kept"),
        _part(_("Your own settings are back too"), [(p, "", "") for p in restored]),
    ]
    tiles = [(_("apps back"), len(back)), (_("packages before"), len(before)), (_("packages now"), len(after))]
    return _save(_page(job, _("What came back"), tiles, parts, _("Your system was updated at the same time.")), job)
