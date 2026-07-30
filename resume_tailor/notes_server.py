"""
Local HTML viewer/editor for a single tracker notes file (tracker/notes/*.md),
with one section made live-editable — whichever heading looks like a call/
interview notes section (matched case-insensitively against "call...notes" or
"interview notes"). Saving writes straight back into the source .md file, so
the plain-text version stays the source of truth and stays in sync.

Usage:
    python notes_server.py tracker/notes/example-aerospace-mechanical-design-engineer-i.md [--port 8788]
Then open http://localhost:8788 in a browser. Leave running in a terminal;
Ctrl+C to stop. Rendering is a small dependency-free markdown-ish -> HTML
pass (headings, bold/italic/code, blank-line-separated blocks) -- not a full
markdown parser, but enough for how these notes files are actually written.
"""
from __future__ import annotations

import argparse
import html as html_mod
import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

CALL_NOTES_RE = re.compile(r"call.*notes|interview notes", re.IGNORECASE)


def esc(s: str) -> str:
    return html_mod.escape(s or "")


def render_inline(text: str) -> str:
    text = esc(text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<!\*)\*([^*\n]+?)\*(?!\*)", r"<em>\1</em>", text)
    text = re.sub(r"`([^`]+?)`", r"<code>\1</code>", text)
    return text


def render_prewrap(text: str) -> str:
    return "\n".join(render_inline(line) for line in text.split("\n"))


def render_chunks(body_lines: list[str]) -> str:
    """Split a section's lines on blank lines into chunks; render each as an
    <h3> (single '### ' line) or a pre-wrapped paragraph/list block."""
    chunks: list[list[str]] = [[]]
    for line in body_lines:
        if line.strip() == "":
            if chunks[-1]:
                chunks.append([])
        else:
            chunks[-1].append(line)
    chunks = [c for c in chunks if c]

    out = []
    for chunk in chunks:
        if len(chunk) == 1 and chunk[0].strip().startswith("### "):
            out.append(f"<h3>{esc(chunk[0].strip()[4:])}</h3>")
        else:
            out.append(f'<div class="chunk">{render_prewrap(chr(10).join(chunk))}</div>')
    return "\n".join(out)


def parse_sections(md_text: str) -> tuple[list[str], list[dict]]:
    lines = md_text.split("\n")
    preamble: list[str] = []
    sections: list[dict] = []
    current: dict | None = None
    for line in lines:
        if line.startswith("## "):
            if current is not None:
                sections.append(current)
            current = {"title": line[3:].strip(), "body": []}
        elif current is None:
            preamble.append(line)
        else:
            current["body"].append(line)
    if current is not None:
        sections.append(current)
    return preamble, sections


def find_editable_section(sections: list[dict]) -> dict | None:
    for s in sections:
        if CALL_NOTES_RE.search(s["title"]):
            return s
    return None


def build_html(md_path: Path) -> str:
    md_text = md_path.read_text(encoding="utf-8")
    preamble, sections = parse_sections(md_text)
    editable = find_editable_section(sections)

    title_line = next((l for l in preamble if l.startswith("# ")), "")
    page_title = title_line[2:].strip() if title_line else md_path.stem
    sub_lines = [l for l in preamble if l.strip() and not l.startswith("# ")]
    sub_html = render_prewrap("\n".join(sub_lines))

    cards = []
    for s in sections:
        if editable is not None and s is editable:
            body_text = "\n".join(s["body"]).strip("\n")
            cards.append(f"""
  <div class="card card-editable">
    <div class="card-title">{esc(s['title'])} <span class="live-tag">live — saves to file</span></div>
    <div class="card-body">
      <textarea id="notes-editor" spellcheck="false">{esc(body_text)}</textarea>
      <div class="save-row">
        <button id="save-btn" type="button">Save</button>
        <span id="save-status"></span>
      </div>
    </div>
  </div>""")
        else:
            cards.append(f"""
  <div class="card">
    <div class="card-title">{esc(s['title'])}</div>
    <div class="card-body">{render_chunks(s['body'])}</div>
  </div>""")

    section_title_json = json.dumps(editable["title"]) if editable else "null"

    return f"""<!doctype html>
<html>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(page_title)}</title>
<style>
  :root{{
    --bg:#f6f5f2; --card:#ffffff; --ink:#1c1e22; --muted:#6b6f76; --line:#e4e2dc;
    --accent:#3a5a78; --accent-ink:#ffffff; --mono-bg:#f1efe9; --ok:#2f7a4f;
    --shadow: 0 1px 2px rgba(28,30,34,0.04), 0 4px 14px rgba(28,30,34,0.05);
  }}
  @media (prefers-color-scheme: dark){{
    :root{{
      --bg:#16181c; --card:#1e2126; --ink:#eceae5; --muted:#9a9da4; --line:#2c2f35;
      --accent:#7fa8c9; --accent-ink:#12191f; --mono-bg:#181a1e; --ok:#5fbf85;
      --shadow: 0 1px 2px rgba(0,0,0,0.3), 0 4px 14px rgba(0,0,0,0.25);
    }}
  }}
  * {{ box-sizing:border-box; }}
  html,body{{ margin:0; background:var(--bg); color:var(--ink); font-family:-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif; }}
  body{{ padding:40px 20px 80px; }}
  .wrap{{ max-width:760px; margin:0 auto; display:flex; flex-direction:column; gap:22px; }}
  header h1{{ font-size:1.5rem; font-weight:650; letter-spacing:-0.01em; margin:0 0 6px; text-wrap:balance; }}
  header .sub{{ color:var(--muted); font-size:0.88rem; line-height:1.5; white-space:pre-wrap; }}
  .card{{ background:var(--card); border:1px solid var(--line); border-radius:10px; box-shadow:var(--shadow); overflow:hidden; }}
  .card-title{{ display:flex; align-items:center; gap:8px; padding:12px 18px; font-size:0.72rem; font-weight:650; text-transform:uppercase; letter-spacing:0.06em; color:var(--muted); border-bottom:1px solid var(--line); }}
  .live-tag{{ font-size:0.62rem; font-weight:650; text-transform:none; letter-spacing:0; color:var(--accent); background:color-mix(in srgb, var(--accent) 14%, transparent); border-radius:5px; padding:1px 7px; }}
  .card-body{{ padding:14px 18px 18px; font-size:0.88rem; line-height:1.6; }}
  .card-body h3{{ font-size:0.85rem; margin:14px 0 4px; color:var(--ink); }}
  .card-body .chunk{{ white-space:pre-wrap; margin:0 0 12px; }}
  .card-body .chunk:last-child{{ margin-bottom:0; }}
  .card-body code{{ background:var(--mono-bg); border-radius:4px; padding:1px 5px; font-family:ui-monospace,"SF Mono","Cascadia Mono",Consolas,monospace; font-size:0.85em; }}
  textarea#notes-editor{{
    width:100%; min-height:220px; resize:vertical; border:1px solid var(--line); border-radius:8px;
    background:var(--mono-bg); color:var(--ink); font-family:ui-monospace,"SF Mono","Cascadia Mono",Consolas,monospace;
    font-size:0.85rem; line-height:1.55; padding:12px; box-sizing:border-box;
  }}
  textarea#notes-editor:focus{{ outline:2px solid var(--accent); outline-offset:1px; }}
  .save-row{{ display:flex; align-items:center; gap:10px; margin-top:10px; }}
  #save-btn{{ background:var(--accent); color:var(--accent-ink); border:none; border-radius:7px; padding:7px 16px; font-size:0.82rem; font-weight:600; cursor:pointer; }}
  #save-btn:hover{{ filter:brightness(1.06); }}
  #save-btn:active{{ transform:scale(0.98); }}
  #save-status{{ font-size:0.78rem; color:var(--muted); }}
  #save-status.ok{{ color:var(--ok); }}
  footer{{ text-align:center; color:var(--muted); font-size:0.76rem; padding-top:4px; }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <h1>{esc(page_title)}</h1>
    <div class="sub">{sub_html}</div>
  </header>
  {"".join(cards)}
  <footer>{esc(str(md_path))}</footer>
</div>
<script>
(function(){{
  var btn = document.getElementById('save-btn');
  if (!btn) return;
  var ta = document.getElementById('notes-editor');
  var status = document.getElementById('save-status');
  var sectionTitle = {section_title_json};
  btn.addEventListener('click', function(){{
    status.textContent = 'Saving...';
    status.className = '';
    fetch('/save', {{
      method: 'POST',
      headers: {{'Content-Type': 'application/json'}},
      body: JSON.stringify({{section_title: sectionTitle, content: ta.value}})
    }}).then(function(r){{
      if (!r.ok) throw new Error('save failed');
      status.textContent = 'Saved to ' + {json.dumps(str(md_path))};
      status.className = 'ok';
    }}).catch(function(){{
      status.textContent = 'Could not save — is notes_server.py still running?';
      status.className = '';
    }});
  }});
}})();
</script>
</body>
</html>
"""


def save_section(md_path: Path, section_title: str, content: str) -> bool:
    if not CALL_NOTES_RE.search(section_title or ""):
        return False
    lines = md_path.read_text(encoding="utf-8").split("\n")
    start = None
    end = len(lines)
    for i, line in enumerate(lines):
        if line.startswith("## ") and line[3:].strip() == section_title:
            start = i
            continue
        if start is not None and line.startswith("## "):
            end = i
            break
    if start is None:
        return False
    new_body = content.strip("\n").split("\n")
    new_lines = lines[: start + 1] + [""] + new_body + [""] + lines[end:]
    md_path.write_text("\n".join(new_lines), encoding="utf-8")
    return True


def make_handler(md_path: Path):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            path = urlparse(self.path).path
            if path in ("/", "/index.html"):
                body = build_html(md_path).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            else:
                self.send_response(404)
                self.end_headers()

        def do_POST(self) -> None:
            path = urlparse(self.path).path
            if path != "/save":
                self.send_response(404)
                self.end_headers()
                return
            length = int(self.headers.get("Content-Length", 0))
            try:
                payload = json.loads(self.rfile.read(length))
                section_title, content = payload["section_title"], payload["content"]
            except (KeyError, json.JSONDecodeError):
                self.send_response(400)
                self.end_headers()
                return
            ok = save_section(md_path, section_title, content)
            if not ok:
                self.send_response(404)
                self.end_headers()
                return
            body = json.dumps({"ok": True}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format, *args):  # quieter console output
            pass

    return Handler


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("notes_file", type=Path)
    parser.add_argument("--port", type=int, default=8788)
    args = parser.parse_args()

    md_path = args.notes_file.resolve()
    if not md_path.exists():
        raise SystemExit(f"Not found: {md_path}")

    server = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(md_path))
    server.daemon_threads = True
    print(f"Serving {md_path} at http://localhost:{args.port} (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
