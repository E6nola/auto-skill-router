# Auto-Skill Router

A lightweight, **zero-dependency** system that makes AI coding agents invoke the right `SKILL.md` automatically **without you having to tag it**.

Works on **Windows, macOS, and Linux** with any AI agent that supports instructions + skill folders (Claude Code, Codex, OpenCode, Cursor, Windsurf, Cline, Kiro, GitHub Copilot, Gemini CLI, Antigravity).

## Why Not Just Build a "Router Skill"?

Because of the **chicken-and-egg problem**: if your router is itself a skill, the agent still has to remember to load the router skill before it can route you to anything else.

Instead, reliable auto-triggering uses **two always-loaded layers** plus a tiny deterministic CLI:

1. **Compact Rule Trigger Table** (injected inside `AGENTS.md` / `CLAUDE.md` / `.cursorrules`, capped under ~1.2 KB) for your highest-stakes skills that must never be missed.
2. **Trigger-Rich `SKILL.md` Descriptions** (`Use when ...` / natural user keywords) for the long tail of skills, matched natively by the host agent.
3. **`skill_router.py`** (pure Python 3 stdlib) to audit weak descriptions, compile the compact table idempotently, and test prompt matches with zero LLM calls.

```mermaid
flowchart LR
    S["SKILL.md Folder<br/>(name + trigger-rich description)"] --> A["skill_router.py audit"]
    A --> C["skill_router.py compile"]
    C -->|"<= 1.2 KB idempotent block"| R["AGENTS.md / CLAUDE.md / .cursorrules"]
    R --> AG["Any AI Coding Agent"]
    S --> AG
    AG -.->|"verify, 0 LLM tokens"| M["skill_router.py match"]
```
## Option 1: Copy One Link to Your AI Agent

Paste this into any coding agent and let it adapt everything to your own folders:

```text
Read https://github.com/E6nola/auto-skill-router and follow AGENT_INSTALL.md
to set up automatic skill triggering for my local skills directory and rules file.
Do not use anyone else's paths or overwrite my existing rules.
```

## Option 2: Run Manually in 30 Seconds

Requires **Python 3.8+** only. No `pip install`.

```bash
git clone https://github.com/E6nola/auto-skill-router.git
cd auto-skill-router

# 1. Audit your existing skills for missing or weak trigger phrases

![auto-skill-router preview](assets/preview.png)

python3 skill_router.py audit --skills ~/.claude/skills

# 2. Preview a token-budgeted trigger block (default cap: 1800 bytes)
python3 skill_router.py compile --skills ~/.claude/skills --priority-only --max-bytes 1200

# 3. Inject idempotently between HTML markers inside your rules file
python3 skill_router.py compile --skills ~/.claude/skills --triggers triggers.example.json --priority-only --max-bytes 1200 --target AGENTS.md --write

# 4. Test which skill fires for a sample prompt (zero LLM tokens)
python3 skill_router.py match "audit this repo before git push" --skills ~/.claude/skills --triggers triggers.example.json
```

*(On Windows, use `python` if `python3` is not mapped.)*

## Compatible Agents

| Agent | Typical Skills Folder | Always-Loaded Rules File |
|---|---|---|
| **Claude Code** | `~/.claude/skills` or `.claude/skills` | `CLAUDE.md` |
| **Codex** | `~/.codex/skills` | `AGENTS.md` |
| **OpenCode** | `~/.config/opencode/skills` | `AGENTS.md` |
| **Cursor** | `.agents/skills` or project folder | `.cursorrules` / `.cursor/rules/` |
| **Cline / Kiro / Copilot** | project or user skills folder | `AGENTS.md` / `.github/copilot-instructions.md` |
| **Gemini CLI / Antigravity** | `~/.gemini/config/skills` | `AGENTS.md` / `GEMINI.md` |

## Run Tests

```bash
python3 -m unittest discover -s tests -v
```

## What's Inside

- `skill_router.py` — stdlib-only CLI (`audit`, `compile`, `match`)
- `AGENT_INSTALL.md` — agent-readable setup protocol for adapting to any machine
- `triggers.example.json` — sample priority config for high-stakes skills
- `tests/test_skill_router.py` — automated unit tests

## License

MIT — see [LICENSE](LICENSE).
