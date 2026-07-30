"""
Fetch a job posting's text from a URL, tiered by reliability:

1. Greenhouse public API      (boards-api.greenhouse.io)
2. Lever public API           (api.lever.co)
3. JSON-LD JobPosting block embedded in the page HTML (schema.org)
4. Raw page text as a last resort (regular <script>/<style> stripped)

If all of these fail (JS-rendered SPA, login wall, blocked, etc.) the caller
should fall back to asking the user to paste the job description directly --
that path never breaks and doesn't belong in this script.

Usage:
    python fetch_job.py <url> > job_posting.txt
"""
from __future__ import annotations

import json
import re
import sys
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) resume-tailor/1.0"}
TIMEOUT = 15


def _try_greenhouse(url: str) -> str | None:
    m = re.search(r"greenhouse\.io/(?:embed/job_app\?for=)?([\w-]+)/?.*?[?&]?(?:gh_jid=|jobs/)(\d+)", url)
    if not m:
        return None
    board, job_id = m.group(1), m.group(2)
    api_url = f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs/{job_id}"
    r = requests.get(api_url, headers=HEADERS, timeout=TIMEOUT)
    if r.status_code != 200:
        return None
    data = r.json()
    title = data.get("title", "")
    # Greenhouse double-HTML-encodes this field (e.g. "&lt;div&gt;" not "<div>"), so the
    # first parse just unescapes entities into literal tag text -- parse again to strip
    # the now-real tags.
    raw = data.get("content", "")
    unescaped_once = BeautifulSoup(raw, "html.parser").get_text()
    content = BeautifulSoup(unescaped_once, "html.parser").get_text("\n")
    company = board.replace("-", " ").replace("_", " ").title()
    return f"Title: {title}\nCompany: {company}\n\n{content}".strip()


def _try_lever(url: str) -> str | None:
    m = re.search(r"jobs\.lever\.co/([\w-]+)/([\w-]+)", url)
    if not m:
        return None
    company, job_id = m.group(1), m.group(2)
    api_url = f"https://api.lever.co/v0/postings/{company}/{job_id}"
    r = requests.get(api_url, headers=HEADERS, timeout=TIMEOUT)
    if r.status_code != 200:
        return None
    data = r.json()
    title = data.get("text", "")
    desc_plain = data.get("descriptionPlain", "")
    lists = data.get("lists", [])
    parts = [f"Title: {title}", "", desc_plain]
    for lst in lists:
        parts.append(f"\n{lst.get('text', '')}")
        for item in lst.get("content", "").split("\n"):
            parts.append(item)
    return "\n".join(p for p in parts if p).strip()


def _try_json_ld(html: str) -> str | None:
    soup = BeautifulSoup(html, "html.parser")
    for script in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(script.string or "")
        except (json.JSONDecodeError, TypeError):
            continue
        candidates = data if isinstance(data, list) else [data]
        for c in candidates:
            if isinstance(c, dict) and c.get("@type") == "JobPosting":
                title = c.get("title", "")
                desc_html = c.get("description", "")
                desc = BeautifulSoup(desc_html, "html.parser").get_text("\n")
                org = c.get("hiringOrganization", {})
                org_name = org.get("name", "") if isinstance(org, dict) else ""
                return f"Title: {title}\nCompany: {org_name}\n\n{desc}".strip()
    return None


def _raw_text_fallback(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "header"]):
        tag.decompose()
    text = soup.get_text("\n")
    lines = [ln.strip() for ln in text.splitlines()]
    lines = [ln for ln in lines if ln]
    return "\n".join(lines)


def fetch_job_text(url: str) -> tuple[str, str]:
    """Returns (source_tier, text). Raises RuntimeError if nothing usable was found."""
    text = _try_greenhouse(url)
    if text:
        return "greenhouse_api", text

    text = _try_lever(url)
    if text:
        return "lever_api", text

    try:
        r = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
        r.raise_for_status()
    except requests.RequestException as e:
        raise RuntimeError(f"Could not fetch URL: {e}") from e

    text = _try_json_ld(r.text)
    if text:
        return "json_ld", text

    text = _raw_text_fallback(r.text)
    if len(text) < 200:
        raise RuntimeError(
            "Fetched page but couldn't extract meaningful job text "
            "(likely a JS-rendered page). Paste the job description manually instead."
        )
    return "raw_html_fallback", text


def main() -> None:
    # Windows console redirection defaults to the system codepage, not UTF-8, which
    # mangles curly quotes/em-dashes in scraped job text. Force UTF-8 on stdout/stderr.
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

    if len(sys.argv) != 2:
        print("Usage: python fetch_job.py <job_posting_url>", file=sys.stderr)
        sys.exit(1)

    url = sys.argv[1]
    parsed = urlparse(url)
    if not parsed.scheme:
        print(f"Not a valid URL: {url}", file=sys.stderr)
        sys.exit(1)

    try:
        tier, text = fetch_job_text(url)
    except RuntimeError as e:
        print(f"FAILED: {e}", file=sys.stderr)
        sys.exit(2)

    print(f"# source: {tier}", file=sys.stderr)
    print(text)


if __name__ == "__main__":
    main()
