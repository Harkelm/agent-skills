# Quality, correctness, and rabbit-hole playbook

Use for `repo-audit quality` sweeps ("what's wrong with this repo", "look at
recent work for gaps, wrong assumptions, biases, or rabbit holes"). Default to
`report` mode unless the user asks to file issues or implement/merge fixes.

## 1. Parallel audit lenses

Split discovery across focused, non-overlapping read-only lenses (routed across
distinct model families when available):

| Lens | Focus |
| --- | --- |
| **Domain accuracy and rabbit holes** | Wrong domain assumptions, biased heuristics, places recent work optimized a proxy or obscure edge case instead of the real user outcome |
| **Data safety, concurrency, and failure paths** | Lost updates on concurrent writes, non-atomic file replacements, silent error swallowing, failed scans reported as empty, capped diagnostic lists altering CLI exit codes or hiding failures |
| **Security, confinement, and boundaries** | Unbounded parser/XML/JSON allocations (OOM vectors), UI-thread blocking parses, path/symlink handling (catching both escapes and overly rigid guards that break valid symlinks/worktrees), shell-string subprocesses, credential/token leaks |
| **Dependencies, observability, CLI, and test fidelity** | Redundant or bloated dependencies, missing/unstructured logging on error paths, non-scriptable CLI behavior, omitted test modules in discovery, proxy tests that stay green when real behavior breaks |

## 2. Anti-rabbit-hole filter

Approach findings critically but reasonably:

- **Reject theoretical edge cases** that cannot occur under realistic inputs or
  have negligible user/operational impact.
- **Inspect recent PRs and commits first** to catch cross-PR coherence gaps
  (for example, one save path hardened while a sibling save path stays racy, or
  a new feature missing CLI/UI parity).
- **Check real behavior, not code appearance:** Reproduce every high- or
  medium-severity bug in a disposable fixture/tempdir before claiming it is
  real or writing a fix.

## 3. Grouping and delivery

- Group accepted fixes into cohesive, non-overlapping themes (for example:
  storage/concurrency safety, domain accuracy, security/confinement, CLI/docs
  polish) rather than scattering micro-PRs across shared files.
- In `land` mode, verify and merge each cohesive PR in order before starting the
  next; run an independent cross-family review pass for any PR touching
  protected/high-risk paths, security boundaries, persistence/migrations, or
  concurrency.
- Every bug fix must include a focused regression test (or disposable repro
  proof when no permanent test clears the repo bar) showing the failure before
  the fix and confirming the nearest valid case still works.
