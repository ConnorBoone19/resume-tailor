"""
Regenerate tracker/dashboard.html from tracker/applications.csv.

Usage:
    python dashboard.py
Then open tracker/dashboard.html in a browser (double-click it, no server needed).
"""
from __future__ import annotations

import csv
import html
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CSV_PATH = ROOT / "tracker" / "applications.csv"
TRACKER_DIR = ROOT / "tracker"
OUT_PATH = ROOT / "tracker" / "dashboard.html"


def render_notes_md(text: str) -> str:
    """Minimal markdown-ish -> HTML: headers, bullets, paragraphs. No external deps."""
    lines = text.splitlines()
    out = []
    in_list = False
    for line in lines:
        stripped = line.strip()
        if not stripped:
            if in_list:
                out.append("</ul>")
                in_list = False
            continue
        if stripped.startswith("### "):
            if in_list:
                out.append("</ul>")
                in_list = False
            out.append(f"<h4>{esc(stripped[4:])}</h4>")
        elif stripped.startswith("## "):
            if in_list:
                out.append("</ul>")
                in_list = False
            out.append(f"<h3>{esc(stripped[3:])}</h3>")
        elif stripped.startswith("# "):
            if in_list:
                out.append("</ul>")
                in_list = False
            out.append(f"<h2>{esc(stripped[2:])}</h2>")
        elif stripped.startswith("- ") or stripped.startswith("* "):
            if not in_list:
                out.append("<ul>")
                in_list = True
            out.append(f"<li>{esc(stripped[2:])}</li>")
        else:
            if in_list:
                out.append("</ul>")
                in_list = False
            out.append(f"<p>{esc(stripped)}</p>")
    if in_list:
        out.append("</ul>")
    return "\n".join(out)

STATUS_COLORS = {
    "Drafted": "#888",
    "Applied": "#2563eb",
    "Interview": "#a16207",
    "Offer": "#15803d",
    "Rejected": "#b91c1c",
    "Ghosted": "#6b7280",
    "Withdrawn": "#6b7280",
}


def read_rows() -> list[dict]:
    if not CSV_PATH.exists():
        return []
    with CSV_PATH.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def esc(s: str) -> str:
    return html.escape(s or "")


def build_html(rows: list[dict], editable: bool = False) -> str:
    rows = sorted(rows, key=lambda r: r.get("date_applied", ""), reverse=True)
    counts = Counter(r.get("status", "") for r in rows)

    count_chips = "".join(
        f'<span class="chip" data-status="{esc(status)}" data-color="{STATUS_COLORS.get(status, "#888")}" '
        f'style="border-color:{STATUS_COLORS.get(status, "#888")}">'
        f'{esc(status)}: {n}</span>'
        for status, n in sorted(counts.items())
    )

    body_rows = []
    for r in rows:
        status = r.get("status", "")
        color = STATUS_COLORS.get(status, "#888")
        if editable:
            options = "".join(
                f'<option value="{esc(s)}"{" selected" if s == status else ""}>{esc(s)}</option>'
                for s in STATUS_COLORS
            )
            status_cell = (
                f'<select class="status status-select" style="background:{color}" '
                f'data-company="{esc(r.get("company",""))}" data-role="{esc(r.get("role",""))}">'
                f'{options}</select>'
            )
        else:
            status_cell = f'<span class="status" style="background:{color}">{esc(status)}</span>'
        url = r.get("job_url", "")
        url_cell = f'<a href="{esc(url)}" target="_blank">link</a>' if url else ""
        resume = r.get("resume_file", "")
        if resume:
            resume_name = resume.rsplit("/", 1)[-1]
            resume_cell = f'<a href="{esc(resume)}" target="_blank">{esc(resume_name)}</a>'
        else:
            resume_cell = ""

        notes_file = r.get("notes_file", "")
        notes_html = ""
        if notes_file:
            notes_path = TRACKER_DIR / notes_file
            if notes_path.exists():
                notes_html = render_notes_md(notes_path.read_text(encoding="utf-8"))
            else:
                notes_html = f'<p class="missing">Notes file not found: {esc(notes_file)}</p>'

        body_rows.append(
            "<tr>"
            f'<td>{esc(r.get("date_applied",""))}</td>'
            f'<td>{esc(r.get("company",""))}</td>'
            f'<td>{esc(r.get("role",""))}</td>'
            f'<td>{status_cell}</td>'
            f'<td>{url_cell}</td>'
            f'<td>{resume_cell}</td>'
            f'<td>{esc(r.get("notes",""))}</td>'
            "</tr>"
        )
        if notes_file:
            body_rows.append(
                '<tr class="notes-row"><td colspan="7">'
                '<details><summary>Notes / prep</summary>'
                f'<div class="notes-body">{notes_html}</div>'
                f'<div class="notes-path">tracker/{esc(notes_file)} — edit this file directly, then re-run dashboard.py</div>'
                "</details></td></tr>"
            )
    rows_html = "\n".join(body_rows) if body_rows else '<tr><td colspan="7" class="empty">No applications logged yet.</td></tr>'

    filter_script = """
<script>
(function() {
  var searchInput = document.getElementById('search');
  var chips = document.querySelectorAll('.chip[data-status]');
  var activeStatus = null;

  function rowStatus(r) {
    var sel = r.children[3].querySelector('select');
    if (sel) return sel.value;
    return r.children[3].innerText.trim();
  }

  function applyFilters() {
    var q = searchInput.value.trim().toLowerCase();
    var tbody = document.querySelector('#t tbody');
    var mainRows = Array.from(tbody.querySelectorAll('tr:not(.notes-row)'));
    mainRows.forEach(function(r) {
      var company = r.children[1].innerText.toLowerCase();
      var role = r.children[2].innerText.toLowerCase();
      var status = rowStatus(r);
      var matchesText = !q || company.indexOf(q) !== -1 || role.indexOf(q) !== -1;
      var matchesStatus = !activeStatus || status === activeStatus;
      var show = matchesText && matchesStatus;
      r.style.display = show ? '' : 'none';
      var next = r.nextElementSibling;
      if (next && next.classList.contains('notes-row')) {
        next.style.display = show ? '' : 'none';
      }
    });
  }

  searchInput.addEventListener('input', applyFilters);

  chips.forEach(function(chip) {
    chip.addEventListener('click', function() {
      var status = chip.dataset.status;
      if (activeStatus === status) {
        activeStatus = null;
        chips.forEach(function(c) { c.classList.remove('active'); c.style.background = ''; c.style.color = ''; });
      } else {
        activeStatus = status;
        chips.forEach(function(c) {
          if (c.dataset.status === status) {
            c.classList.add('active');
            c.style.background = c.dataset.color;
            c.style.color = 'white';
          } else {
            c.classList.remove('active');
            c.style.background = '';
            c.style.color = '';
          }
        });
      }
      applyFilters();
    });
  });
})();
</script>
"""

    live_edit_script = ""
    if editable:
        live_edit_script = """
<script>
document.querySelectorAll('.status-select').forEach(function(sel) {
  sel.addEventListener('change', function() {
    fetch('/update-status', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({company: sel.dataset.company, role: sel.dataset.role, status: sel.value})
    }).then(function(r) {
      if (!r.ok) throw new Error('save failed');
      location.reload();
    }).catch(function() {
      alert('Could not save — is dashboard_server.py still running? (python tracker/dashboard_server.py)');
    });
  });
});
</script>
"""

    return f"""<!doctype html>
<html>
<head>
<meta charset="utf-8">
<title>Job Application Tracker</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; margin: 2rem; color: #1a1a1a; background: #fafafa; }}
  h1 {{ font-size: 1.4rem; margin-bottom: 0.25rem; }}
  .sub {{ color: #666; font-size: 0.85rem; margin-bottom: 1rem; }}
  .chips {{ margin-bottom: 1rem; }}
  #search {{ display: block; width: 100%; max-width: 320px; padding: 6px 10px; margin-bottom: 1rem; border: 1px solid #ccc; border-radius: 6px; font-size: 0.88rem; font-family: inherit; }}
  #search:focus {{ outline: none; border-color: #888; }}
  .chip {{ display: inline-block; border: 1.5px solid #888; border-radius: 999px; padding: 2px 10px; margin-right: 6px; font-size: 0.8rem; cursor: pointer; user-select: none; transition: background 0.1s, color 0.1s; }}
  .chip:hover {{ background: #eee; }}
  .chip.active:hover {{ opacity: 0.9; }}
  table {{ border-collapse: collapse; width: 100%; background: white; box-shadow: 0 1px 3px rgba(0,0,0,0.08); }}
  th, td {{ text-align: left; padding: 8px 10px; border-bottom: 1px solid #eee; font-size: 0.88rem; vertical-align: top; }}
  th {{ cursor: pointer; user-select: none; background: #f1f1f1; position: sticky; top: 0; }}
  th:hover {{ background: #e8e8e8; }}
  .status {{ color: white; border-radius: 4px; padding: 2px 8px; font-size: 0.78rem; white-space: nowrap; }}
  select.status {{ border: none; font-family: inherit; cursor: pointer; -webkit-appearance: none; appearance: none; }}
  select.status:focus {{ outline: 2px solid #333; }}
  .empty {{ text-align: center; color: #888; padding: 2rem; }}
  tr:hover {{ background: #f7f7f7; }}
  .notes-row td {{ background: #fbfaf7; padding: 0; }}
  .notes-row summary {{ cursor: pointer; padding: 6px 10px; font-size: 0.82rem; color: #555; }}
  .notes-body {{ padding: 4px 16px 12px 16px; font-size: 0.85rem; }}
  .notes-body h2, .notes-body h3, .notes-body h4 {{ margin: 10px 0 4px 0; font-size: 0.95rem; }}
  .notes-body p {{ margin: 3px 0; }}
  .notes-body ul {{ margin: 3px 0; padding-left: 20px; }}
  .notes-path {{ padding: 4px 16px 10px 16px; font-size: 0.75rem; color: #999; }}
  .missing {{ color: #b91c1c; }}
</style>
</head>
<body>
  <h1>Job Application Tracker</h1>
  <div class="sub">{"Status is live — change a dropdown and it saves to applications.csv immediately. Click a column header to sort." if editable else "Regenerated from tracker/applications.csv — click a column header to sort."}</div>
  <div class="chips">{count_chips}</div>
  <input id="search" type="text" placeholder="Search company or role...">
  <table id="t">
    <thead>
      <tr>
        <th data-i="0">Date Applied</th>
        <th data-i="1">Company</th>
        <th data-i="2">Role</th>
        <th data-i="3">Status</th>
        <th data-i="4">Posting</th>
        <th data-i="5">Resume Used</th>
        <th data-i="6">Notes</th>
      </tr>
    </thead>
    <tbody>
      {rows_html}
    </tbody>
  </table>
<script>
document.querySelectorAll('th').forEach(function(th) {{
  th.addEventListener('click', function() {{
    var i = parseInt(th.dataset.i, 10);
    var tbody = document.querySelector('#t tbody');
    var mainRows = Array.from(tbody.querySelectorAll('tr:not(.notes-row)'));
    var pairs = mainRows.map(function(r) {{
      var next = r.nextElementSibling;
      var notes = (next && next.classList.contains('notes-row')) ? next : null;
      return {{ main: r, notes: notes }};
    }});
    var asc = th.dataset.asc !== '1';
    document.querySelectorAll('th').forEach(function(o) {{ delete o.dataset.asc; }});
    th.dataset.asc = asc ? '1' : '0';
    pairs.sort(function(a, b) {{
      var av = a.main.children[i].innerText.trim();
      var bv = b.main.children[i].innerText.trim();
      return asc ? av.localeCompare(bv) : bv.localeCompare(av);
    }});
    pairs.forEach(function(p) {{
      tbody.appendChild(p.main);
      if (p.notes) tbody.appendChild(p.notes);
    }});
  }});
}});
</script>
{filter_script}
{live_edit_script}
</body>
</html>
"""


def main() -> None:
    rows = read_rows()
    OUT_PATH.write_text(build_html(rows), encoding="utf-8")
    print(f"Wrote {OUT_PATH} ({len(rows)} application{'s' if len(rows) != 1 else ''})")


if __name__ == "__main__":
    main()
