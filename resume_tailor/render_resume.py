"""
Render resume_content.yaml -> PDF via Jinja2 (HTML) + Playwright (PDF).

Runs the deterministic grounding check first and refuses to render if it fails.
Does NOT bypass the human-review step -- that happens before this script is run,
by the person looking at resume_content.yaml against master_profile.md themselves.

Usage:
    python render_resume.py <resume_content.yaml> <output.pdf>
"""
from __future__ import annotations

import sys
from pathlib import Path

import yaml
from jinja2 import Environment, FileSystemLoader
from playwright.sync_api import sync_playwright
from pypdf import PdfReader

import check_grounding

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE_DIR = ROOT / "templates"
MASTER_PROFILE = ROOT / "profile" / "master_profile.md"

DEFAULT_SECTION_ORDER = [
    "summary", "skills", "education", "experience", "projects", "awards", "publications",
]


def render_pdf(resume_content_path: Path, output_path: Path) -> None:
    rc = check_grounding.check(resume_content_path, MASTER_PROFILE)
    if rc != 0:
        print("\nRefusing to render: grounding check failed.", file=sys.stderr)
        sys.exit(rc)

    data = yaml.safe_load(resume_content_path.read_text(encoding="utf-8"))
    data.setdefault("section_order", DEFAULT_SECTION_ORDER)

    env = Environment(loader=FileSystemLoader(str(TEMPLATE_DIR)))
    template = env.get_template("resume.html.j2")
    html = template.render(**data)

    output_path.parent.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.set_content(html)
        page.pdf(
            path=str(output_path),
            format="Letter",
            print_background=True,
        )
        browser.close()

    page_count = len(PdfReader(str(output_path)).pages)
    print(f"Wrote {output_path} ({page_count} page{'s' if page_count != 1 else ''})")
    if page_count > 1:
        print(
            "WARNING: resume is more than 1 page. Trim a bullet/coursework line in "
            "resume_content.yaml (or tighten templates/resume.html.j2 margins) and re-render.",
            file=sys.stderr,
        )


def main() -> None:
    if len(sys.argv) != 3:
        print("Usage: python render_resume.py <resume_content.yaml> <output.pdf>", file=sys.stderr)
        sys.exit(1)
    render_pdf(Path(sys.argv[1]), Path(sys.argv[2]))


if __name__ == "__main__":
    main()
