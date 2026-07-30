"""
Deterministic keyword-overlap ATS scanner: compares a tailored resume_content.yaml
against a job posting's text and reports which important job-posting keywords/phrases
are present vs. missing.

This is the same technique real "ATS scanner" products (Jobscan, etc.) use under the
hood -- keyword/phrase frequency matching, not magic. Building it in-house instead of
pulling a GitHub repo keeps it dependency-free, fully auditable (it's processing your
real resume/job-search data), and lets it plug straight into resume_content.yaml / job
posting text already produced by this pipeline. No open-source ATS scanner has
privileged insight into real ATS internals to offer instead -- they're all heuristic
approximations in the same category as this script.

Two matching passes:
  1. Frequency extraction (posting -> resume): what shows up often in the posting that
     the resume doesn't mention. Boilerplate (EEO/ITAR/comp/benefits legal language) is
     stripped BEFORE counting via paragraph-level trigger-phrase suppression -- section
     headers are NOT used for this, because boilerplate paragraphs (e.g. the EEO block)
     often have no header at all, so header-scoping alone misses exactly the paragraph
     that matters most.
  2. Whitelist match (resume -> posting): which of your master_profile.md skills are
     explicitly asked for in this posting. Immune to the boilerplate problem entirely,
     since it never extracts *from* the noisy side.

This is a signal, not a verdict: a low score on a rare/oddly-phrased term doesn't mean
the resume is bad, and a high score doesn't mean it'll pass a real ATS. Use it to spot
obvious gaps -- then only close a gap by adding something TRUE from master_profile.md,
never by stuffing a keyword that isn't backed by a real skill/fact. Re-run
check_grounding.py after any edit made in response to this report.

Usage:
    python ats_score.py <job_posting.txt> <resume_content.yaml> [master_profile.md]
"""
from __future__ import annotations

import re
import sys
from collections import Counter
from pathlib import Path

import yaml

import check_grounding

STOPWORDS = {
    "the", "a", "an", "and", "or", "to", "of", "in", "for", "with", "on", "as",
    "by", "at", "from", "into", "will", "you", "your", "our", "we", "is", "are",
    "be", "this", "that", "it", "its", "their", "them", "they", "who", "what",
    "all", "any", "may", "can", "must", "have", "has", "had", "not", "but",
    "if", "such", "other", "than", "then", "so", "up", "out", "about", "over",
    "per", "each", "more", "most", "some", "also", "including", "include",
    "job", "role", "position", "company", "team", "work", "working", "years",
    "year", "experience", "ability", "skills", "requirements", "required",
    "preferred", "responsibilities", "qualifications", "basic", "additional",
    "through", "where", "every", "within", "across", "toward", "towards",
    "while", "when", "there", "here", "these", "those", "between",
}

# Legally-templated language (EEO, ITAR/export-control, compensation/benefits) is
# lexically distinctive and stable across nearly all US employers -- unlike section
# headers, which vary by company/ATS. Dropping any paragraph that contains one of
# these is more robust than trying to detect/skip a "benefits section".
BOILERPLATE_TRIGGER_PHRASES = [
    "equal opportunity employer", "protected veteran", "veteran status",
    "disability status", "reasonable accommodation", "sexual orientation",
    "gender identity", "marital status", "national origin", "export regulations",
    "export control", "itar", "u.s. department of state", "affirmative action",
    "pay range", "base salary", "total rewards", "401(k)", "401k",
    "paid holidays", "paid vacation", "sick leave", "stock purchase plan",
    "employee stock", "discretionary bonus", "medical, vision", "dental coverage",
    "life insurance", "disability insurance", "parental leave",
    "drug and alcohol testing", "background check", "e-verify",
]


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-zA-Z][a-zA-Z+\-/]*", text.lower())


def _is_content_word(w: str) -> bool:
    return w not in STOPWORDS and len(w) > 2


def strip_boilerplate(job_text: str) -> str:
    paragraphs = re.split(r"\n\s*\n", job_text)
    kept = []
    for para in paragraphs:
        low = para.lower()
        if any(phrase in low for phrase in BOILERPLATE_TRIGGER_PHRASES):
            continue
        kept.append(para)
    return "\n\n".join(kept)


def _header_and_company_stopwords(job_text: str) -> set[str]:
    """Pull the "Title: ..." / "Company: ..." header lines fetch_job.py prepends and
    return their words so the company/role name doesn't pollute the keyword list."""
    extra = set()
    for line in job_text.splitlines()[:5]:
        m = re.match(r"(?:Title|Company)\s*:\s*(.+)", line)
        if m:
            extra.update(_tokenize(m.group(1)))
    return extra


def extract_keywords(job_text: str, top_unigrams: int = 30, top_phrases: int = 20) -> list[tuple[str, int]]:
    clean_text = strip_boilerplate(job_text)
    dynamic_stopwords = _header_and_company_stopwords(job_text)

    def is_content_word(w: str) -> bool:
        return _is_content_word(w) and w not in dynamic_stopwords

    words = _tokenize(clean_text)

    unigram_counts = Counter(w for w in words if is_content_word(w))

    phrase_counts: Counter[str] = Counter()
    for n in (2, 3):
        for i in range(len(words) - n + 1):
            gram = words[i:i + n]
            if all(is_content_word(w) for w in gram):
                phrase_counts[" ".join(gram)] += 1
    phrase_counts = Counter({p: c for p, c in phrase_counts.items() if c >= 2})

    top_words = unigram_counts.most_common(top_unigrams)
    top_phr = phrase_counts.most_common(top_phrases)

    # drop unigrams that are substrings of a kept phrase (avoid double-counting "finite"
    # when "finite element analysis" is already tracked as its own keyword)
    phrase_text = " ".join(p for p, _ in top_phr)
    top_words = [(w, c) for w, c in top_words if w not in phrase_text]

    combined = top_words + top_phr
    combined.sort(key=lambda x: x[1], reverse=True)
    return combined


def flatten_resume_text(resume: dict) -> str:
    parts: list[str] = [resume.get("name", ""), resume.get("summary", "") or ""]
    parts.extend(resume.get("skills", []))
    for edu in resume.get("education", []):
        parts.append(edu.get("degree", ""))
        parts.append(edu.get("school", ""))
        parts.append(edu.get("details", "") or "")
        parts.extend(edu.get("coursework", []) or [])
    for exp in resume.get("experience", []):
        parts.append(exp.get("title", ""))
        parts.append(exp.get("org", ""))
        parts.extend(exp.get("bullets", []) or [])
    for proj in resume.get("projects", []):
        parts.append(proj.get("title", ""))
        parts.append(proj.get("org", "") or "")
        parts.extend(proj.get("bullets", []) or [])
    parts.extend(resume.get("awards", []) or [])
    parts.extend(resume.get("publications", []) or [])
    return " ".join(parts)


def _skill_matches(skill: str, job_low: str) -> bool:
    """A skill inventory entry like 'Finite Element Analysis (FEA)' or 'AutoCAD /
    SolidWorks' should match a posting that only says 'FEA' or 'SolidWorks', not just
    the full compound phrase verbatim. Split on common separators and check each
    sub-term as a whole-word match."""
    if skill.lower() in job_low:
        return True
    parts = re.split(r"[/,()]| - ", skill)
    for part in parts:
        part = part.strip()
        if len(part) < 3:
            continue
        if re.search(r"\b" + re.escape(part.lower()) + r"\b", job_low):
            return True
    return False


def score(job_posting_path: Path, resume_content_path: Path, master_profile_path: Path | None = None) -> int:
    job_text = job_posting_path.read_text(encoding="utf-8", errors="replace")
    resume = yaml.safe_load(resume_content_path.read_text(encoding="utf-8"))
    resume_text = flatten_resume_text(resume).lower()

    keywords = extract_keywords(job_text)

    matched = [(kw, c) for kw, c in keywords if kw in resume_text]
    missing = [(kw, c) for kw, c in keywords if kw not in resume_text]

    total = len(keywords)
    match_pct = (len(matched) / total * 100) if total else 0.0

    print(f"ATS keyword match: {len(matched)}/{total} ({match_pct:.0f}%)\n")

    print("MATCHED:")
    for kw, c in matched:
        print(f"  [x] {kw} (x{c} in posting)")

    print("\nMISSING (present in posting, not found in resume):")
    for kw, c in missing:
        print(f"  [ ] {kw} (x{c} in posting)")

    if master_profile_path is None:
        master_profile_path = Path(__file__).resolve().parent.parent / "profile" / "master_profile.md"
    if master_profile_path.exists():
        master_text = master_profile_path.read_text(encoding="utf-8")
        skill_inventory = check_grounding.extract_skill_inventory(master_text)
        job_low = job_text.lower()
        asked_for = sorted(s for s in skill_inventory if _skill_matches(s, job_low))
        if asked_for:
            print("\nSKILLS YOU HAVE (in master_profile.md) THAT THIS POSTING EXPLICITLY ASKS FOR:")
            for s in asked_for:
                on_resume = "on resume" if s.lower() in resume_text else "NOT on this tailored resume"
                print(f"  - {s} ({on_resume})")

    print(
        "\nReminder: only add a missing keyword if it's actually true and already in "
        "master_profile.md (or you add it there first as a real fact). Never keyword-stuff."
    )
    return 0


def main() -> None:
    if len(sys.argv) not in (3, 4):
        print("Usage: python ats_score.py <job_posting.txt> <resume_content.yaml> [master_profile.md]", file=sys.stderr)
        sys.exit(1)
    master = Path(sys.argv[3]) if len(sys.argv) == 4 else None
    sys.exit(score(Path(sys.argv[1]), Path(sys.argv[2]), master))


if __name__ == "__main__":
    main()
