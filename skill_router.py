#!/usr/bin/env python3
"""
auto-skill-router: Zero-dependency deterministic skill trigger auditor,
rule-block compiler, and prompt matcher for AI coding agents.

Works on Windows, macOS, and Linux with Python 3.8+ standard library only.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

START_MARKER = "<!-- AUTO_SKILL_ROUTER_START -->"
END_MARKER = "<!-- AUTO_SKILL_ROUTER_END -->"

TRIGGER_PATTERN = re.compile(
    r"\b(use\s+when|use\s+for|use\s+only|use\s+before|use\s+whenever|"
    r"trigger\s+when|triggers?:|activate\s+when|invoke\s+when|"
    r"run\s+before|apply\s+when|aktif\s+saat|gunakan\s+saat|"
    r"pakai\s+saat|saat|ketika|sebelum)\b",
    re.IGNORECASE,
)

STOPWORDS = {
    "a", "an", "the", "and", "or", "for", "to", "of", "in", "on", "with",
    "by", "is", "are", "be", "as", "at", "from", "that", "this", "it",
    "when", "use", "only", "via", "any", "all", "into", "before", "after",
    "your", "you", "their", "them", "can", "will", "should", "must",
    "dan", "atau", "yang", "di", "ke", "dari", "untuk", "dengan", "pada",
    "ini", "itu", "bila", "saat", "jika", "juga", "agar", "dalam",
}


def parse_frontmatter(text: str) -> Tuple[Optional[Dict[str, str]], Optional[str]]:
    """Parse minimal YAML frontmatter from a SKILL.md file using stdlib only."""
    m = re.match(r"^---[ \t]*\r?\n(.*?)\r?\n---(?:\r?\n|\Z)", text, re.DOTALL)
    if not m:
        return None, "missing_frontmatter"

    raw = m.group(1)
    fields: Dict[str, str] = {}
    current_key: Optional[str] = None
    buf: List[str] = []

    def flush() -> None:
        nonlocal current_key, buf
        if current_key is not None:
            val = " ".join(s.strip() for s in buf).strip()
            val = val.strip('"').strip("'").replace('\\"', '"')
            fields[current_key] = val
        current_key = None
        buf = []

    for line in raw.splitlines():
        if re.match(r"^[a-zA-Z0-9_-]+:\s*", line):
            flush()
            key, val = line.split(":", 1)
            current_key = key.strip().lower()
            v = val.strip()
            if v in (">", "|", ">-", "|-"):
                buf = []
            else:
                buf = [v]
        elif current_key is not None and (line.startswith(" ") or line.startswith("\t")):
            buf.append(line.strip())
        elif line.strip() == "":
            continue
        else:
            # Ignore nested unknown lines after non-scalar block
            continue
    flush()
    return fields, None


def discover_skills(skills_dir: Path) -> List[Dict[str, object]]:
    """Find all immediate subdirectories containing SKILL.md."""
    if not skills_dir.exists() or not skills_dir.is_dir():
        raise FileNotFoundError(f"Skills directory not found: {skills_dir}")

    results: List[Dict[str, object]] = []
    for entry in sorted(skills_dir.iterdir(), key=lambda p: p.name.lower()):
        if not entry.is_dir() or entry.name.startswith("."):
            continue
        skill_file = entry / "SKILL.md"
        if not skill_file.exists():
            continue
        raw = skill_file.read_text(encoding="utf-8", errors="replace")
        fields, err = parse_frontmatter(raw)
        name = (fields or {}).get("name") or entry.name
        desc = (fields or {}).get("description", "")
        results.append(
            {
                "folder": entry.name,
                "name": name,
                "description": desc,
                "path": str(skill_file),
                "parse_error": err,
            }
        )
    return results


def load_triggers(triggers_path: Optional[Path]) -> Dict[str, dict]:
    """Load optional triggers.json overrides."""
    if triggers_path is None:
        return {}
    if not triggers_path.exists():
        raise FileNotFoundError(f"Triggers file not found: {triggers_path}")
    data = json.loads(triggers_path.read_text(encoding="utf-8"))
    if isinstance(data, dict) and "skills" in data and isinstance(data["skills"], dict):
        return data["skills"]
    if isinstance(data, dict):
        return data
    raise ValueError("triggers.json must be a JSON object mapping skill names to trigger configs.")


def audit_skills(
    skills: List[Dict[str, object]],
    min_desc: int = 55,
    max_desc: int = 260,
) -> Dict[str, object]:
    """Audit skill frontmatter quality and return findings plus health score."""
    findings: List[Dict[str, str]] = []
    seen_names: Dict[str, str] = {}

    for s in skills:
        folder = str(s["folder"])
        name = str(s["name"])
        desc = str(s["description"])
        err = s["parse_error"]

        if err:
            findings.append(
                {
                    "skill": folder,
                    "severity": "HIGH",
                    "code": "MISSING_FRONTMATTER",
                    "message": "SKILL.md lacks valid YAML frontmatter (--- ... ---).",
                }
            )
            continue

        norm_name = name.lower().strip()
        if norm_name in seen_names:
            findings.append(
                {
                    "skill": folder,
                    "severity": "HIGH",
                    "code": "DUPLICATE_NAME",
                    "message": f"Duplicate skill name '{name}' (also in '{seen_names[norm_name]}').",
                }
            )
        else:
            seen_names[norm_name] = folder

        if not desc:
            findings.append(
                {
                    "skill": folder,
                    "severity": "HIGH",
                    "code": "EMPTY_DESCRIPTION",
                    "message": "Frontmatter 'description' is empty; host agent cannot auto-match this skill.",
                }
            )
            continue

        if len(desc) < min_desc:
            findings.append(
                {
                    "skill": folder,
                    "severity": "MEDIUM",
                    "code": "SHORT_DESCRIPTION",
                    "message": f"Description is short ({len(desc)} chars < {min_desc}); add scope and trigger keywords.",
                }
            )
        elif len(desc) > max_desc:
            findings.append(
                {
                    "skill": folder,
                    "severity": "LOW",
                    "code": "LONG_DESCRIPTION",
                    "message": f"Description is long ({len(desc)} chars > {max_desc}); consider trimming to save prompt tokens.",
                }
            )

        if not TRIGGER_PATTERN.search(desc):
            findings.append(
                {
                    "skill": folder,
                    "severity": "MEDIUM",
                    "code": "MISSING_TRIGGER_PHRASE",
                    "message": "No explicit trigger phrase found (e.g. 'Use when ...' or 'Use before ...').",
                }
            )

    penalties = {"HIGH": 12, "MEDIUM": 4, "LOW": 1}
    total_penalty = sum(penalties.get(f["severity"], 0) for f in findings)
    max_possible = max(len(skills) * 8, 1)
    score = max(0, round(100 - (total_penalty / max_possible) * 100)) if skills else 0

    counts = {
        "HIGH": sum(1 for f in findings if f["severity"] == "HIGH"),
        "MEDIUM": sum(1 for f in findings if f["severity"] == "MEDIUM"),
        "LOW": sum(1 for f in findings if f["severity"] == "LOW"),
    }
    return {
        "total_skills": len(skills),
        "health_score": score,
        "counts": counts,
        "findings": findings,
    }


def extract_trigger_clause(desc: str, max_len: int = 72) -> str:
    """Pull a concise trigger clause from a skill description."""
    m = re.search(
        r"(?:use\s+when|use\s+for|use\s+only\s+when|use\s+before|use\s+whenever|"
        r"trigger\s+when|activate\s+when|aktif\s+saat|gunakan\s+saat)\s+(.+)",
        desc,
        re.IGNORECASE,
    )
    clause = m.group(1).strip() if m else desc.strip()
    clause = re.sub(r"\s+", " ", clause).rstrip(".")
    if len(clause) > max_len:
        clause = clause[: max_len - 1].rsplit(" ", 1)[0].rstrip(",;") + "…"
    return clause


def compile_rule_block(
    skills: List[Dict[str, object]],
    triggers: Dict[str, dict],
    max_bytes: int = 1800,
    only_priority: bool = False,
) -> str:
    """Compile a compact, token-budgeted Markdown trigger block for AGENTS.md/CLAUDE.md."""
    skill_map = {str(s["folder"]): s for s in skills}
    entries: List[Tuple[int, str, str]] = []

    for folder, s in skill_map.items():
        cfg = triggers.get(folder) or triggers.get(str(s["name"])) or {}
        if cfg.get("skip") is True:
            continue
        is_priority = bool(cfg.get("priority", False))
        if only_priority and not is_priority:
            continue
        rank = 0 if is_priority else 1
        when_text = str(cfg.get("when") or "").strip()
        if not when_text:
            when_text = extract_trigger_clause(str(s["description"]))
        entries.append((rank, folder, when_text))

    entries.sort(key=lambda item: (item[0], item[1].lower()))

    header = (
        f"{START_MARKER}\n"
        "### Auto-Skill Triggers (read `SKILL.md` automatically when matched)\n"
        "Before acting, check if the task matches a row below and load that skill's `SKILL.md` first.\n\n"
        "| Task signal | Skill |\n"
        "|---|---|\n"
    )
    footer = f"{END_MARKER}\n"

    rows: List[str] = []
    omitted = 0
    current_bytes = len((header + footer).encode("utf-8"))

    for _rank, folder, when_text in entries:
        safe_when = when_text.replace("|", "/")
        row = f"| {safe_when} | `{folder}` |\n"
        row_bytes = len(row.encode("utf-8"))
        if current_bytes + row_bytes + 80 <= max_bytes:
            rows.append(row)
            current_bytes += row_bytes
        else:
            omitted += 1

    note = ""
    if omitted > 0:
        note = f"\n_{omitted} more skill(s) matched by frontmatter description._\n"

    return header + "".join(rows) + note + footer


def inject_block(target_path: Path, block: str) -> str:
    """Idempotently replace or append the marker-delimited block in a rules file."""
    existing = target_path.read_text(encoding="utf-8") if target_path.exists() else ""
    pattern = re.compile(
        re.escape(START_MARKER) + r".*?" + re.escape(END_MARKER) + r"\r?\n?",
        re.DOTALL,
    )
    if pattern.search(existing):
        updated = pattern.sub(block, existing, count=1)
        action = "updated"
    else:
        sep = "\n\n" if existing and not existing.endswith("\n\n") else ""
        if existing.endswith("\n") and not existing.endswith("\n\n"):
            sep = "\n"
        updated = existing + sep + block
        action = "appended"
    target_path.parent.mkdir(parents=True, exist_ok=True)
    target_path.write_text(updated, encoding="utf-8")
    return action


def tokenize(text: str) -> List[str]:
    tokens = re.findall(r"[a-z0-9][a-z0-9._+-]*", text.lower())
    return [t for t in tokens if len(t) > 1 and t not in STOPWORDS]


def match_prompt(
    prompt: str,
    skills: List[Dict[str, object]],
    triggers: Dict[str, dict],
    top_k: int = 5,
) -> List[Dict[str, object]]:
    """Deterministically rank skills for a prompt with zero LLM calls."""
    q_tokens = set(tokenize(prompt))
    q_lower = prompt.lower()
    if not q_tokens:
        return []

    # Build lightweight IDF across skill corpus
    docs: List[Tuple[Dict[str, object], set, List[str], bool]] = []
    df: Dict[str, int] = {}
    for s in skills:
        folder = str(s["folder"])
        cfg = triggers.get(folder) or triggers.get(str(s["name"])) or {}
        phrases = [str(p).lower() for p in cfg.get("keywords", [])]
        corpus_text = " ".join(
            [
                folder.replace("-", " ").replace("_", " "),
                str(s["name"]),
                str(s["description"]),
                str(cfg.get("when", "")),
                " ".join(phrases),
            ]
        )
        d_tokens = set(tokenize(corpus_text))
        for tok in d_tokens:
            df[tok] = df.get(tok, 0) + 1
        docs.append((s, d_tokens, phrases, bool(cfg.get("priority", False))))

    n_docs = max(len(docs), 1)
    scored: List[Dict[str, object]] = []
    for s, d_tokens, phrases, is_priority in docs:
        overlap = q_tokens & d_tokens
        score = 0.0
        reasons: List[str] = []
        for tok in sorted(overlap):
            idf = math.log((n_docs + 1) / (df[tok] + 1)) + 1.0
            score += idf
            reasons.append(tok)

        # Exact phrase bonus from triggers.json
        for ph in phrases:
            if ph and ph in q_lower:
                score += 4.0
                reasons.append(f"phrase:{ph}")

        # Exact skill name mention bonus
        folder_lower = str(s["folder"]).lower()
        if folder_lower in q_lower or folder_lower.replace("-", " ") in q_lower:
            score += 5.0
            reasons.append(f"name:{folder_lower}")

        if score > 0 and is_priority:
            score *= 1.15

        if score > 0:
            scored.append(
                {
                    "skill": str(s["folder"]),
                    "score": round(score, 2),
                    "matched": reasons,
                    "path": str(s["path"]),
                }
            )

    scored.sort(key=lambda r: (-float(r["score"]), str(r["skill"])))
    return scored[:top_k]


def cmd_audit(args: argparse.Namespace) -> int:
    skills = discover_skills(Path(args.skills))
    report = audit_skills(skills, min_desc=args.min_desc, max_desc=args.max_desc)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(
            f"SKILLS={report['total_skills']} | HEALTH_SCORE={report['health_score']}/100 "
            f"| HIGH={report['counts']['HIGH']} MEDIUM={report['counts']['MEDIUM']} LOW={report['counts']['LOW']}"
        )
        for f in report["findings"]:
            print(f"  [{f['severity']}] {f['skill']} ({f['code']}): {f['message']}")
        if not report["findings"]:
            print("  All skills passed frontmatter and trigger checks.")
    if args.strict and (report["counts"]["HIGH"] > 0 or report["counts"]["MEDIUM"] > 0):
        return 1
    return 0


def cmd_compile(args: argparse.Namespace) -> int:
    skills = discover_skills(Path(args.skills))
    triggers = load_triggers(Path(args.triggers) if args.triggers else None)
    block = compile_rule_block(
        skills,
        triggers,
        max_bytes=args.max_bytes,
        only_priority=args.priority_only,
    )
    if args.target and args.write:
        action = inject_block(Path(args.target), block)
        print(
            f"COMPILED ({action}) -> {args.target} ({len(block.encode('utf-8'))} bytes)"
        )
    else:
        print(block, end="")
    return 0


def cmd_match(args: argparse.Namespace) -> int:
    skills = discover_skills(Path(args.skills))
    triggers = load_triggers(Path(args.triggers) if args.triggers else None)
    hits = match_prompt(args.prompt, skills, triggers, top_k=args.top)
    if args.json:
        print(json.dumps(hits, indent=2))
    else:
        if not hits:
            print("NO_MATCH: No skill matched this prompt.")
            return 0
        for rank, h in enumerate(hits, 1):
            print(
                f"  {rank}. {h['skill']} (score={h['score']}) | matched={', '.join(h['matched'])}"
            )
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="skill_router.py",
        description="Zero-dependency auto-skill trigger auditor, rule-block compiler, and prompt matcher.",
    )
    sub = p.add_subparsers(dest="command", required=True)

    pa = sub.add_parser("audit", help="Audit SKILL.md frontmatter and trigger quality.")
    pa.add_argument("--skills", required=True, help="Path to skills directory.")
    pa.add_argument("--min-desc", type=int, default=55, help="Minimum description length.")
    pa.add_argument("--max-desc", type=int, default=260, help="Maximum description length.")
    pa.add_argument("--json", action="store_true", help="Output JSON report.")
    pa.add_argument("--strict", action="store_true", help="Exit 1 on HIGH or MEDIUM findings.")
    pa.set_defaults(func=cmd_audit)

    pc = sub.add_parser("compile", help="Compile a compact auto-skill trigger block for rules files.")
    pc.add_argument("--skills", required=True, help="Path to skills directory.")
    pc.add_argument("--triggers", help="Optional path to triggers.json priority config.")
    pc.add_argument("--target", help="Target rules file (e.g. AGENTS.md or CLAUDE.md).")
    pc.add_argument("--write", action="store_true", help="Inject block into --target between markers.")
    pc.add_argument("--max-bytes", type=int, default=1800, help="Hard UTF-8 byte budget for compiled block.")
    pc.add_argument("--priority-only", action="store_true", help="Include only skills marked priority=true.")
    pc.set_defaults(func=cmd_compile)

    pm = sub.add_parser("match", help="Test which skill(s) match a sample user prompt.")
    pm.add_argument("prompt", help="Sample prompt text.")
    pm.add_argument("--skills", required=True, help="Path to skills directory.")
    pm.add_argument("--triggers", help="Optional path to triggers.json priority config.")
    pm.add_argument("--top", type=int, default=5, help="Number of results to show.")
    pm.add_argument("--json", action="store_true", help="Output JSON matches.")
    pm.set_defaults(func=cmd_match)

    return p


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
