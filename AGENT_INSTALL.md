# Agent Setup Guide (`AGENT_INSTALL.md`)

This document is written so **any AI coding agent** (Claude Code, Codex, OpenCode, Cursor, Windsurf, Cline, Kiro, GitHub Copilot, Gemini CLI, Antigravity) can read this repository and set up automatic skill triggering on the user's machine cleanly, safely, and without hardcoding anyone else's paths.

## What to Do When a User Pastes This Repo Link

Follow these 6 steps in order. Do not skip verification.

### 1. Discover the User's Environment
Ask or inspect locally to identify:
- **Skills directory** (the folder containing `<skill-name>/SKILL.md` subdirectories).
  Common locations:
  - `~/.claude/skills`
  - `~/.codex/skills`
  - `~/.agents/skills`
  - `~/.config/opencode/skills`
  - `.claude/skills` or `.agents/skills` inside the project
- **Agent rules file** (the always-loaded instruction file).
  Common locations:
  - `AGENTS.md`, `CLAUDE.md`, `.cursorrules`, `.cursor/rules/*.mdc`, `.github/copilot-instructions.md`, `GEMINI.md`
- **Python 3 availability** (`python3 --version` or `python --version`). No `pip install` is needed.

If the user has multiple agents sharing one rules template, prefer updating the single source template instead of editing generated outputs manually.

### 2. Audit Existing `SKILL.md` Descriptions
Run:
```bash
python3 skill_router.py audit --skills "<SKILLS_DIR>"
```
(Use `python` instead of `python3` on Windows if needed.)

Review every finding:
- `MISSING_FRONTMATTER`: add valid YAML `---` header with `name` and `description`.
- `DUPLICATE_NAME`: rename or merge duplicate skill folders.
- `SHORT_DESCRIPTION` / `EMPTY_DESCRIPTION`: expand with what the skill does.
- `MISSING_TRIGGER_PHRASE`: add an explicit trigger clause (`Use when ...`, `Use before ...`, etc.) using natural keywords the user actually types.
- `LONG_DESCRIPTION`: trim fluff so prompt token cost stays low.

### 3. Tighten Weak Descriptions (Ask Before Bulk Rewrites)
Show the user a short diff or summary of proposed `description` updates before editing many `SKILL.md` files. Keep every description:
- Factual and specific (no hype)
- Under ~200 characters
- Written with the real language(s) the user uses when prompting

### 4. Optionally Create a `triggers.json` for High-Stakes Skills
Copy `triggers.example.json` to a local `triggers.json` (never commit private paths or secrets) and mark only the **3 to 8 highest-stakes skills** with `"priority": true` (for example: pre-publish secret scans, prose rewriting, UI design tokens, security audits, or test-first rules).

### 5. Compile & Inject the Compact Trigger Block
First preview the generated block without modifying anything:
```bash
python3 skill_router.py compile --skills "<SKILLS_DIR>" --triggers triggers.json --priority-only --max-bytes 1200
```
Once approved by the user, inject it idempotently between markers inside their rules file:
```bash
python3 skill_router.py compile --skills "<SKILLS_DIR>" --triggers triggers.json --priority-only --max-bytes 1200 --target "<RULES_FILE>" --write
```
Re-running this command replaces **only** the text between `<!-- AUTO_SKILL_ROUTER_START -->` and `<!-- AUTO_SKILL_ROUTER_END -->`, leaving the rest of the rules file untouched.

### 6. Verify With Real Sample Prompts
Run deterministic match checks (no LLM tokens used):
```bash
python3 skill_router.py match "review this diff before git push" --skills "<SKILLS_DIR>" --triggers triggers.json
```
Re-run the audit to confirm the score improved:
```bash
python3 skill_router.py audit --skills "<SKILLS_DIR>"
```
Report the before/after health score, exact files edited, and byte size added to the rules file.

## Safety Rules for Agents
- Do **not** install third-party packages or download remote scripts.
- Do **not** create a duplicate meta-router skill folder (that causes a chicken-and-egg problem).
- Do **not** overwrite an entire rules file; always use the marker-delimited `--write` injection or show a targeted diff.
- Do **not** exceed ~1.5 KB for the injected trigger table; let `SKILL.md` frontmatter carry the long tail.
