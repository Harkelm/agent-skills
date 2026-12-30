---
name: repo-audit
description: >-
  Operator-invoked repository audit across performance (CPU, RAM, compute, and
  tool-call latency), LLM slop or dead code, and broad quality, correctness, or
  rabbit-hole risks. By default, fix findings, open verified PRs, and merge
  them until the audit is clean. Use when asked to audit a repo, optimize
  CPU/RAM or compute, speed up slow tool calls, clean up dead code or slop, or
  answer "what's wrong with this repo" (or when `/repo-audit` is invoked).
---

# Repo audit

Resolve relative paths below from this skill's real directory (`realpath` on the
installed `SKILL.md` first).

Run as **one coordinator** per repository so discovery across aspects is
deduplicated before branches or PRs exist. Never self-trigger on ordinary coding
tasks. Invoking `repo-audit` (or asking to audit, optimize, clean up, or fix
problems in a repo) authorizes its full multi-agent discovery fan-out,
adversarial slop defender, independent cross-family review pass, PR filing, and
merging verified PRs until clean.

## Delivery

**Default to `land` for every audit.** Invoking this skill requests
implementation and authorizes opening and merging PRs in the audited
repository. A bare `$repo-audit` or `/repo-audit` covers all three aspects.
Naming an aspect narrows discovery and keeps the same delivery.

1. Reproduce, rank, and group actionable findings. Fix each group with
   regression coverage, verify the actual results, and run required reviews.
2. Open a real PR from an isolated task branch or disposable worktree, resolve
   CI failures and review findings, merge the verified head, and confirm it on
   the default branch. Run an independent cross-family review pass for
   high-risk changes, protected paths, and deletions. Finish one cohesive PR
   before opening the next so open PR pileups do not form. Never leave verified
   PRs sitting open unmerged in `land` mode.
3. Recheck the integrated default branch and repeat until checks pass and no
   actionable in-scope findings remain. Close with the merged PRs and evidence.
   If the initial sweep is clean, show proof without creating an empty PR.

Only an explicit user instruction or an active merge hold changes delivery.

| Mode | When to use | Behavior |
| --- | --- | --- |
| `report` | Explicit report-only, read-only, or no-edits request | Return ranked findings and evidence without making changes. |
| `issues` | Explicit request to track findings instead of fixing them | Create deduplicated issues in the repo's issue tracker. If both tracking and repairs are requested, also land the repairs. |
| `hold` | Explicit instruction to leave PRs open or wait for approval | Prepare verified, non-overlapping PRs, test-merge the combined stack on a disposable integration branch to verify the combined tree, and hold for approval. |

Never switch to report-only because of a dirty checkout, missing remote,
unavailable PR tooling, or failed checks. Isolate changes from existing edits
and unpublished work. In a local-only repo, verify and commit on the local
default branch without creating a remote. If delivery is blocked, finish all
independent work, preserve verified commits, and identify the exact remaining
blocker. A report alone does not complete a landing request.

## Aspects

Load only the reference playbook(s) matching the request:

| Aspect | Aliases / trigger phrasing | Playbook | PR body header |
| --- | --- | --- | --- |
| `performance` | `compute`, `latency`, `tool-calls`, "compute wins", "tool call wins", "slow tool calls", "CPU/RAM bottlenecks" | [performance.md](references/performance.md) | `COMPUTE WINS` or `TOOL CALL WINS` (or `PERF WINS` when combined) |
| `slop` | "slop audit", "dead code", "redundant tests", "LLM junk" | [slop.md](references/slop.md) | `SLOP AUDIT` |
| `quality` | "what's wrong with this repo", "gaps", "rabbit holes", "wrong assumptions", "broad audit" | [quality.md](references/quality.md) | `QUALITY AUDIT` |
| `all` | Full multi-aspect sweep | Load all three | `REPO AUDIT` (or specific lens tag per PR) |

## Pre-flight

1. **Repo and tracker state:** Inspect `git status`, `git remote -v`,
   protected/high-risk paths (`CODEOWNERS`, auth/security/persistence/schema
   paths, or repo review config), open PRs (`gh pr list`), and open issues.
   Inventory any unpushed commits on the default branch and never auto-push
   unrelated local work. If an existing pileup of open PRs overlaps the audit,
   account for or integrate eligible PRs rather than stacking duplicate
   branches or dropping to report-only.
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
