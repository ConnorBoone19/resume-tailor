# resume-tailor

A small pipeline for tailoring a one-page resume per job posting **without letting
anything untrue onto the page.**

The premise is that the risky part of tailoring a resume isn't formatting, it's
drift: each rewrite is a chance to round "coursework in X" up to "experience with
X", or to sharpen a real 35% into a better-sounding 40%. Nobody does that on
purpose — it happens one small rephrase at a time.

So this pipeline keeps one file, `profile/master_profile.md`, as the single source
of truth, and treats every tailored resume as a **selection** from it: choose,
reorder, and trim, never add. A deterministic (non-LLM) grounding check enforces
that, and the renderer refuses to produce a PDF if the check fails.

## The grounding check

`check_grounding.py` runs two hard checks and one soft one against your master
profile. It's deliberately blunt — a backstop, not a judge of writing quality:

| | Check | Catches |
|---|---|---|
| **Hard** | Every listed skill appears verbatim in the profile's `## Skills Inventory` | Claiming a tool you've never used |
| **Hard** | Every number in a bullet appears somewhere in the profile text | Inflated or invented metrics |
| Soft | Every bullet shares ≥50% of its meaningful words with the profile | A bullet that "light rephrasing" drifted into a new claim |

See it work:

```bash
pip install -r requirements.txt
playwright install chromium

cp profile/master_profile.example.md profile/master_profile.md
python resume_tailor/check_grounding.py examples/resume_content_example.yaml profile/master_profile.md
#=> Grounding check: 0 error(s), 0 warning(s)
```

Now break it on purpose — change `35%` to `87%` in
`examples/resume_content_example.yaml`, or add a skill like `CREO` that isn't in
the inventory:

```
FAIL: NUMBER NOT FOUND IN MASTER PROFILE: '87%' in bullet: "Redesigned a workholding fixture..."
FAIL: SKILL NOT IN MASTER INVENTORY: 'CREO'
```

## Rendering

```bash
python resume_tailor/render_resume.py examples/resume_content_example.yaml output/resume.pdf
#=> Grounding check: 0 error(s), 0 warning(s)
#=> Wrote output/resume.pdf (1 page)
```

`render_resume.py` runs the grounding check first and **exits without writing a
PDF if it fails**, so an ungrounded resume can't be produced by accident. It also
counts pages afterward and warns if the result spilled past one.

Jinja2 renders `templates/resume.html.j2`, then Playwright prints it to PDF —
which means layout is plain HTML/CSS you can edit, with none of the fighting that
`.docx` templating usually involves.

## Tracking applications

```bash
python resume_tailor/track_application.py add \
  --company "Example Aerospace" --role "Mechanical Design Engineer I" \
  --status Applied --url https://example.com/jobs/1234

python resume_tailor/dashboard_server.py     # browse/edit at localhost:8021
```

`tracker/applications.csv` is a plain CSV (see
`tracker/applications.example.csv` for the schema) with statuses `Drafted`,
`Applied`, `Interview`, `Offer`, `Rejected`, `Withdrawn`. `dashboard.py` renders
it as a static page; `dashboard_server.py` serves it with editable statuses and
search, and links each row to its resume PDF and notes file.

## Other pieces

- **`fetch_job.py`** — pulls a posting into plain text, trying JSON-LD first and
  falling back to HTML. Workday's individual posting pages are server-rendered
  for SEO and scrape cleanly, even though its application flow is login-gated.
- **`ats_score.py`** — keyword overlap between a posting and a rendered resume.
  A sanity check on coverage, not a real ATS simulator; don't over-trust it.
- **`notes_server.py`** — small editor for the per-application notes files.

## Layout

```
profile/master_profile.md      your facts — the only thing resumes may draw from
examples/                     a worked example that passes the grounding check
templates/resume.html.j2      layout
tracker/applications.csv      application log
output/                       rendered PDFs
```

## Your data stays out of git

`.gitignore` excludes `profile/master_profile.md`, `tracker/applications.csv`,
`tracker/notes/`, and `output/` — only the `.example` fixtures are tracked. That's
deliberate: an application log records where you applied and what happened, and
per-application notes tend to contain frank assessments of your own gaps written
for your own decision-making. Useful privately, actively harmful in public. Keep
them local, or in a private repo.

## Notes from actually using this

- **Quote skill strings containing a colon.** `Machine Shop: CNC mill, ...`
  unquoted parses as a YAML mapping and crashes the check. Quote it and it
  matches the inventory verbatim.
- **The grounding check is not the primary defense** — writing the YAML by
  selecting from the master profile is. The check exists to catch the times you
  didn't.
- **Fixing a bad claim belongs in `master_profile.md`, not in one resume.** Patch
  it at the source or it will reappear in the next tailored version.
- **The soft word-overlap warning is usually right.** When it fires, the bullet
  has generally drifted further from the truth than intended; tightening the
  wording back toward the profile's own phrasing clears it.

## License

MIT — see [LICENSE](LICENSE).
