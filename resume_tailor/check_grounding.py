"""
Deterministic (non-LLM) grounding check for a tailored resume_content.yaml
against profile/master_profile.md.

Two hard checks (fail the build if violated):
  1. Every skill listed must appear verbatim in the master profile's skill inventory.
  2. Every number/percentage that appears in a bullet must also appear somewhere
     in the master profile text (catches invented metrics).

One soft check (warns, doesn't fail):
  3. Every bullet should have meaningful word overlap with some bullet/sentence
     in the master profile (catches bullets that drifted into new claims via
     "light rephrasing" that went too far).

This is a blunt instrument by design -- it's the belt-and-suspenders backstop,
not the primary defense. The primary defense is: don't write resume_content.yaml
by inventing content, only by copying/selecting/reordering from master_profile.md.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import yaml

STOPWORDS = {
    "the", "a", "an", "and", "or", "to", "of", "in", "for", "with", "on", "as",
    "by", "at", "from", "into", "using", "used", "that", "this", "was", "is",
    "are", "be", "each", "new", "per", "via",
}


def load_master_profile_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def extract_skill_inventory(master_text: str) -> set[str]:
    lines = master_text.splitlines()
    in_section = False
    skills = set()
    for line in lines:
        if line.strip().startswith("## Skills Inventory"):
            in_section = True
            continue
        if in_section and line.strip().startswith("## "):
            break
        if in_section and line.strip().startswith("- "):
            skills.add(line.strip()[2:].strip())
    return skills


def extract_numbers(text: str) -> set[str]:
    return set(re.findall(r"\d[\d,]*\.?\d*%?", text))


def words(text: str) -> set[str]:
    toks = re.findall(r"[a-zA-Z]+", text.lower())
    return {t for t in toks if t not in STOPWORDS and len(t) > 2}


def check(resume_content_path: Path, master_profile_path: Path) -> int:
    master_text = load_master_profile_text(master_profile_path)
    master_numbers = extract_numbers(master_text)
    master_words = words(master_text)

    resume = yaml.safe_load(resume_content_path.read_text(encoding="utf-8"))
    skill_inventory = extract_skill_inventory(master_text)

    errors: list[str] = []
    warnings: list[str] = []

    for skill in resume.get("skills", []):
        if skill not in skill_inventory:
            errors.append(f"SKILL NOT IN MASTER INVENTORY: '{skill}'")

    all_bullets: list[str] = []
    for edu in resume.get("education", []):
        if edu.get("details"):
            all_bullets.append(edu["details"])
    for exp in resume.get("experience", []):
        all_bullets.extend(exp.get("bullets", []))
    for proj in resume.get("projects", []):
        all_bullets.extend(proj.get("bullets", []))
    if resume.get("summary"):
        all_bullets.append(resume["summary"])

    for bullet in all_bullets:
        for num in extract_numbers(bullet):
            if len(num.strip("%,.")) < 2:
                continue  # skip tiny numbers like single digits (years counts, list markers)
            if num not in master_numbers:
                errors.append(f"NUMBER NOT FOUND IN MASTER PROFILE: '{num}' in bullet: \"{bullet[:80]}...\"")

        bullet_words = words(bullet)
        if not bullet_words:
            continue
        overlap = bullet_words & master_words
        overlap_ratio = len(overlap) / len(bullet_words)
        if overlap_ratio < 0.5:
            warnings.append(
                f"LOW WORD OVERLAP ({overlap_ratio:.0%}) with master profile, review closely: \"{bullet[:100]}...\""
            )

    print(f"Grounding check: {len(errors)} error(s), {len(warnings)} warning(s)\n")
    for w in warnings:
        print(f"  WARN: {w}")
    for e in errors:
        print(f"  FAIL: {e}")

    if errors:
        print("\nGrounding check FAILED -- fix resume_content.yaml before rendering.")
        return 1
    print("\nGrounding check passed (hard checks). Review warnings above before approving.")
    return 0


def main() -> None:
    if len(sys.argv) != 3:
        print("Usage: python check_grounding.py <resume_content.yaml> <master_profile.md>", file=sys.stderr)
        sys.exit(1)
    sys.exit(check(Path(sys.argv[1]), Path(sys.argv[2])))


if __name__ == "__main__":
    main()
