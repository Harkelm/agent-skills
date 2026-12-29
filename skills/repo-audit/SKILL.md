---
name: repo-audit
description: >-
  Operator-invoked repository audit across performance (CPU, RAM, compute, and
  tool-call latency), LLM slop or dead code, and broad quality, correctness, or
  rabbit-hole risks, with explicit report, issue-filing, land-as-you-go, or
  hold-at-merge delivery. Use when asked to audit a repo, optimize CPU/RAM or
  compute, speed up slow tool calls, clean up dead code or slop, or answer
  "what's wrong with this repo" (or when `/repo-audit` is invoked).
---

# Repo audit

Resolve relative paths below from this skill's real directory (`realpath` on the
installed `SKILL.md` first).

Run as **one coordinator** per repository so discovery across aspects is
deduplicated before branches or PRs exist. Never self-trigger on ordinary coding
tasks.

## Aspects

Load only the reference playbook(s) matching the request:

| Aspect | Aliases / trigger phrasing | Playbook | PR body header |
| --- | --- | --- | --- |
| `performance` | `compute`, `latency`, `tool-calls`, "compute wins", "tool call wins", "slow tool calls", "CPU/RAM bottlenecks" | [performance.md](references/performance.md) | `COMPUTE WINS` or `TOOL CALL WINS` (or `PERF WINS` when combined) |
| `slop` | "slop audit", "dead code", "redundant tests", "LLM junk" | [slop.md](references/slop.md) | `SLOP AUDIT` |
| `quality` | "what's wrong with this repo", "gaps", "rabbit holes", "wrong assumptions", "broad audit" | [quality.md](references/quality.md) | `QUALITY AUDIT` |
| `all` | Full multi-aspect sweep | Load all three | `REPO AUDIT` (or specific lens tag per PR) |

## Delivery modes

Pick the delivery mode from the request and repository state:

| Mode | When to use | Behavior |
| --- | --- | --- |
| `report` | Generic audit prompt ("what's wrong...", "audit..."), `slop` discovery, or repos with no remote or active dirty edits unless fixes were requested | Read-only investigation; return ranked findings, evidence, and concrete next actions. Change no code. |
| `issues` | User asks to file issues or track findings | Create deduplicated issues in the repo's issue tracker (GitHub Issues, Linear, or local tracker) ranked by expected savings/impact and risk. |
| `land` | User asks to audit and fix/merge/clean up (default for implementation audits unless held) | **Land as you go:** verify and merge one cohesive PR before starting the next so PR pileups never form. Isolate high-risk, protected-path, and deletion PRs behind an independent second-agent review pass. |
| `hold` | User explicitly asks to open PRs without merging | Keep PRs cohesive and non-overlapping, test-merge the combined stack on a disposable integration branch to verify the combined tree before reporting, and hold for approval. |

When an implementation audit departs from a literal "leave all PRs open" prompt
(or vice versa), state the delivery mode explicitly in the final report.

## Pre-flight

1. **Repo and tracker state:** Inspect `git status`, `git remote -v`,
   protected/high-risk paths (`CODEOWNERS`, auth/security/persistence/schema
   paths, or repo review config), open PRs (`gh pr list`), and open issues.
   Inventory any unpushed commits on the default branch and never auto-push
   unrelated local work.
2. **Baseline check:** Inspect recent merged optimization/audit PRs so earlier
   fixes are not double-credited from stale logs. Still re-measure whether
   earlier performance wins actually hold under current host load.
3. **Workspace safety:** Never edit a dirty primary checkout belonging to
   another session, never point tools at live services or live databases, and
   never auto-create a remote repository without explicit approval.

## Multi-provider discovery and quota resilience

- Route parallel read-only discovery lanes across distinct model families or
  providers (for example Claude, GPT/Codex, Gemini) when available so a single
  provider's rate limit cannot stall the whole audit.
- Save durable audit checkpoints outside RAM-backed `/tmp` (for example under
  `~/.local/state/repo-audit/<repo>/`) recording `base_sha`, completed groups,
  evidence paths, and unfinished targets. Never leave uncommitted fixes solely
  in `/tmp`.

## Worth-fixing bar and non-goals

- Rank every candidate by **practical impact** (`per-run delta × real workload
  frequency`, or concrete user/data-safety severity) and **risk** (`Low`,
  `Medium`, `High`).
- Skip trivial cold-path tweaks, obscure edge-case rabbit holes that will not
  occur in real usage, and speculative abstractions.
- Never trade away output quality, correctness, or gate fidelity for speed (for
  example, do not lower render steps/seeds or weaken assertions).
- Every deletion PR requires an independent cross-family review pass before
  merge, plus outside-repo or runtime evidence before removing routes, CLI
  flags, or error fallbacks.

## Documentation and PR format

- Use Conventional Commit PR titles (`perf(...)`, `fix(...)`, `refactor(...)`),
  problem-first descriptions, and a secret/path check before pushing.
- Put the category label (`COMPUTE WINS`, `TOOL CALL WINS`, `SLOP AUDIT`,
  `QUALITY AUDIT`, or `REPO AUDIT`) as the **first line of the PR body**, not
  in the PR title.
- Include in both PRs and the final report:
  1. Ranked table: `Rank | Item/PR | Measured before -> after (or impact) | Win | Risk`.
  2. Verification summary: exact commands, equivalence proof, induced-failure
     check, and explicit list of anything **not** verified.
  3. Recommended landing order and explicit risk rationale for every `Medium`
     or `High` item (when PRs remain open).

## Shift-left escalation

When an audit reveals a recurring defect class (two or more occurrences or a
cross-repo pattern), fix it at the highest deterministic level that holds
(architecture -> types/lint/CI -> behavioral test -> docs last) instead of only
patching individual instances.
