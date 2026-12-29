# Agent Skills

Reusable, harness-agnostic skills and companion CLI scripts for AI coding agents.

Each skill lives under `skills/<name>/SKILL.md` with its own references and companion scripts, matching the standard layout used by Claude Code, Codex, Antigravity, Gemini CLI, and other `SKILL.md`-compatible harnesses.

## Included skills

| Skill | What it does | Dependencies |
| --- | --- | --- |
| [`repo-audit`](skills/repo-audit/SKILL.md) | Structured repository audit across performance (compute + tool-call latency), LLM slop / dead code with decoy-tested adversarial defense, and correctness/quality. | Optional: Python 3 stdlib (`scripts/session_profiler.py`) |
| [`identify-this`](skills/identify-this/SKILL.md) | Forensic multi-agent visual identification from photos using unanchored first impressions, deterministic crops/measurements, blind cross-family lanes, and adversarial falsification. | Python 3 + `pillow`, `numpy` (optional: `exiftool`, `zbarimg`, ImageMagick) |
| [`brain-dump`](skills/brain-dump/SKILL.md) | Turn messy or voice-dictated multi-topic prompts into one bounded executable slice, parked backlog items, and explicit locked assumptions. | None |
| [`visual-brief`](skills/visual-brief/SKILL.md) | Turn dense benchmarks, audit rankings, or architecture walkthroughs into compact responsive HTML visual cards from structured JSON. | Python 3 stdlib (`scripts/visual_card.py`) |

## Install

Clone once and symlink the skills you want into your agent harness skills directory:

```sh
git clone https://github.com/Harkelm/agent-skills.git
cd agent-skills

# Example: Claude Code (~/.claude/skills), Codex (~/.codex/skills), or Antigravity (~/.gemini/config/skills)
mkdir -p ~/.claude/skills
for s in skills/*; do ln -sfn "$PWD/$s" ~/.claude/skills/$(basename "$s"); done
```

Or copy a single skill folder (for example `skills/repo-audit/`) directly into a project's `.agents/skills/` directory.

## Companion scripts

- `skills/repo-audit/scripts/session_profiler.py`: stdlib-only Python CLI that profiles local Claude Code, Codex, Pi, and Antigravity JSONL session logs (`python3 skills/repo-audit/scripts/session_profiler.py time --project /path/to/repo --days 30`).
- `skills/identify-this/scripts/forensics.py`: deterministic EXIF/barcode intake, coordinate grid plates, shadow-lift/detail enhancement, ROI crops, channel separation, dimensionless measurement, and side-by-side comparison plates (`uv run --with pillow --with numpy python3 skills/identify-this/scripts/forensics.py --help`).
- `skills/visual-brief/scripts/visual_card.py`: stdlib-only Python CLI that renders compact JSON specs into responsive dark/light HTML cards (`python3 skills/visual-brief/scripts/visual_card.py --help`).

## License

MIT. See [LICENSE](LICENSE).
