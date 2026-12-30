# Slop audit playbook

Use for `repo-audit slop` sweeps. Explicitly invoking the slop playbook
authorizes spawning the adversarial second-agent defender required in step 3.
Follow the [audit delivery rules](../SKILL.md#delivery) for confirmed cleanup
and apply the deletion safeguards below.

## 1. LLM-junk catalog

Inspect files against concrete failure classes rather than style preferences:

- **Vacuous or tautological tests:** Tests that pass when the tested behavior
  is broken, assert only mocked return values, test language/runtime trivia, or
  duplicate an identical case with cosmetic renaming.
- **Do-nothing wrappers and pass-through layers:** Functions, classes, adapters,
  or re-export barrels that add indirection without enforcing an invariant,
  adapting a contract, or isolating a boundary.
- **Unneeded legacy shims and dead compatibility paths:** Fallback branches,
  migration shims, feature flags, or deprecated endpoints with zero live
  callers or external consumers.
- **Impossible-case handling:** Defensive branches guarding states already ruled
  out by types, schema validation, or upstream invariants, when removal does
  not weaken boundary safety.
- **Repeated logic:** The same non-trivial algorithm or glue copy-pasted three
  or more times where one shared helper simplifies maintenance cleanly.
- **Dead code and tautological comments:** Unreachable functions, unused
  exports, orphan fixtures/scripts, and comments that merely restate the next
  line.

## 2. Exhaustive discovery

- Inventory every source and test file in the targeted scope first; read files
  in full rather than sampling. Partition cleanly by directory or subsystem
  across parallel read-only workers (spread across distinct model families when
  available).
- Record exact file paths, line ranges, catalog category, estimated removable
  lines, and risk (`Low`, `Medium`, `High`).
- **Capture real bugs separately:** Whenever exhaustive reading uncovers an
  actual defect (security flaw, concurrency race, swallowed error, broken
  contract), file it in a separate **Real Bugs Found** section (and separate
  PR/issue) rather than folding it into dead-code cleanup.

## 3. Mandatory adversarial challenge with planted decoys

Never trust first-pass "unused" claims:

1. **Plant known-needed decoys:** Mix 10–20% genuinely load-bearing code items
   (live routes, CLI entry points, dynamic hooks, boundary guards) into the
   candidate list without labeling them.
2. **Independent defender pass:** Give every candidate to a second agent (prefer
   a different model family) whose sole job is to **prove the code is needed**.
   Imports are not the only callers; the defender must check:
   - Config files, package manifests (`package.json`, `Cargo.toml`, `pyproject.toml`), and service units
   - CLI entry points, bin wrappers, shell scripts, and Git hooks
   - Build/CI workflows and code generators
   - Dynamic imports, reflection, string-keyed registries, templates, and CSS/HTML hooks
   - External forks, installed tools, or sibling repos in the workspace
3. **Score decoy recall first:** If the defender fails to defend planted decoys,
   treat its "not needed" verdicts as unreliable and re-run with tighter
   caller-search instructions.
4. **Deduplicate counts:** Merge overlapping findings so every removable line
   is counted once.

## 4. Deletion safety gate (when implementing)

- **Mandatory independent cross-family review:** Every deletion PR must pass an
  independent second-agent review (preferring a different model family) before
  merge; even 100% decoy recall still misses subtle live paths in large sweeps.
- **Outside-repo/runtime evidence:** Never delete HTTP routes, CLI flags,
  persisted-schema compatibility readers, or error fallbacks without evidence
  from outside the static import graph (live logs, caller inventory, or
  explicit user confirmation). When a specific candidate lacks external caller
  proof, park that candidate as a follow-up issue or note and continue landing
  all confirmed cleanups—never drop the sweep to report-only.
- **Proportional verification:** Run the full test suite, typecheck, build, and
  live end-to-end smoke checks after deletion. When deleting redundant tests,
  verify via targeted mutation that remaining tests still fail when the
  protected behavior breaks (bound mutation output so a broken test cannot flood
  stdout/RAM).
