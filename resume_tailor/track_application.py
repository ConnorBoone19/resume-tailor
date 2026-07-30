"""
Log and update job application status in tracker/applications.csv.

Usage:
    python track_application.py add --company "Example Aerospace" --role "Mechanical Design Engineer I" \\
        [--status Applied] [--date 2026-07-24] [--url ...] [--resume ...] [--notes ...]
    python track_application.py update --company "Example Aerospace" --role "Mechanical Design Engineer I" \\
        --status Interview [--notes ...]
    python track_application.py list
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CSV_PATH = ROOT / "tracker" / "applications.csv"
NOTES_DIR = ROOT / "tracker" / "notes"
FIELDNAMES = ["company", "role", "date_applied", "status", "job_url", "resume_file", "notes", "notes_file"]

KNOWN_STATUSES = {"Drafted", "Applied", "Interview", "Offer", "Rejected", "Ghosted", "Withdrawn"}

NOTES_TEMPLATE = """# {company} — {role}

## Elevator pitch

## Why this company / role

## Questions to ask

## Call / interview notes
"""


def _slug(company: str, role: str) -> str:
    text = f"{company}-{role}".lower()
    text = "".join(c if c.isalnum() else "-" for c in text)
    while "--" in text:
        text = text.replace("--", "-")
    return text.strip("-")


def read_rows() -> list[dict]:
    if not CSV_PATH.exists():
        return []
    with CSV_PATH.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write_rows(rows: list[dict]) -> None:
    with CSV_PATH.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
        writer.writeheader()
        writer.writerows(rows)


def cmd_add(args: argparse.Namespace) -> None:
    if args.status not in KNOWN_STATUSES:
        print(f"Note: '{args.status}' isn't a standard status ({', '.join(sorted(KNOWN_STATUSES))}). Using it as-is.", file=sys.stderr)

    notes_filename = f"notes/{_slug(args.company, args.role)}.md"
    notes_path = ROOT / "tracker" / notes_filename
    if not notes_path.exists():
        notes_path.parent.mkdir(parents=True, exist_ok=True)
        notes_path.write_text(NOTES_TEMPLATE.format(company=args.company, role=args.role), encoding="utf-8")

    rows = read_rows()
    rows.append({
        "company": args.company,
        "role": args.role,
        "date_applied": args.date or dt.date.today().isoformat(),
        "status": args.status,
        "job_url": args.url or "",
        "resume_file": args.resume or "",
        "notes": args.notes or "",
        "notes_file": notes_filename,
    })
    write_rows(rows)
    print(f"Added: {args.company} - {args.role} ({args.status})")
    print(f"Notes file: tracker/{notes_filename}")


def update_status(
    company: str,
    role: str,
    *,
    status: str | None = None,
    notes: str | None = None,
    url: str | None = None,
) -> int:
    """Update matching row(s) in place. Returns the number of rows updated. Shared by
    the CLI (cmd_update) and dashboard_server.py's live-editable dashboard."""
    rows = read_rows()
    matches = [
        r for r in rows
        if r["company"].strip().lower() == company.strip().lower()
        and r["role"].strip().lower() == role.strip().lower()
    ]
    for r in matches:
        if status:
            r["status"] = status
        if notes:
            r["notes"] = (r["notes"] + " | " + notes).strip(" |") if r["notes"] else notes
        if url:
            r["job_url"] = url
    if matches:
        write_rows(rows)
    return len(matches)


def cmd_update(args: argparse.Namespace) -> None:
    n = update_status(args.company, args.role, status=args.status, notes=args.notes, url=args.url)
    if n == 0:
        print(f"No entry found for {args.company} / {args.role}. Use 'add' first.", file=sys.stderr)
        sys.exit(1)
    print(f"Updated {n} entr{'y' if n == 1 else 'ies'} for {args.company} / {args.role}")


def cmd_list(args: argparse.Namespace) -> None:
    rows = read_rows()
    if not rows:
        print("No applications logged yet.")
        return
    rows.sort(key=lambda r: r["date_applied"], reverse=True)
    for r in rows:
        print(f"{r['date_applied']}  {r['status']:<10}  {r['company']} - {r['role']}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_add = sub.add_parser("add")
    p_add.add_argument("--company", required=True)
    p_add.add_argument("--role", required=True)
    p_add.add_argument("--status", default="Applied")
    p_add.add_argument("--date", default=None, help="YYYY-MM-DD, defaults to today")
    p_add.add_argument("--url", default=None)
    p_add.add_argument("--resume", default=None, help="Path to the resume PDF submitted")
    p_add.add_argument("--notes", default=None)
    p_add.set_defaults(func=cmd_add)

    p_update = sub.add_parser("update")
    p_update.add_argument("--company", required=True)
    p_update.add_argument("--role", required=True)
    p_update.add_argument("--status", default=None)
    p_update.add_argument("--url", default=None)
    p_update.add_argument("--notes", default=None)
    p_update.set_defaults(func=cmd_update)

    p_list = sub.add_parser("list")
    p_list.set_defaults(func=cmd_list)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
