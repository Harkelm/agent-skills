# Performance playbook (compute + tool-call latency)

Follow the [audit delivery rules](../SKILL.md#delivery) for measured wins.

Use for `repo-audit performance`, `compute`, or `latency` sweeps. Compute
(CPU, RAM, GPU, output tokens) and tool-call latency overlap in the same check
scripts, pipelines, and queries; audit them together under one coordinator and
tag PR bodies `COMPUTE WINS`, `TOOL CALL WINS`, or `PERF WINS` as appropriate.

## 1. Measure history honestly

Run the bundled read-only session profiler across local Claude Code, Codex, Pi,
and Antigravity JSONL stores (pure Python 3 stdlib; never query live desktop
SQLite databases):

```sh
python3 <skill_dir>/scripts/session_profiler.py time --project <repo> --days 30
```

Add `--json` for structured output (raw commands/excerpts stay omitted by
default; pass `--include-excerpts` only for local scratch analysis and never
commit extracts).

Timing rules:

- **Trust coverage first:** inspect `files_scanned`, `matched_sessions`,
  `paired_calls`, `unmatched_calls`, and `clock_anomalies`. An empty scan does
  not mean a fast repo.
- **Do not misrank batches:** a 16 ms file read sharing a parallel assistant
  turn with a 40 s command shows up under `top_batches`, not `top_solo_calls`.
  Use isolated benchmarks on current `main` to confirm real bottlenecks.
- **Separate totals:** distinguish `project_union_seconds` (wall clock with any
  tool active) from `summed_session_union_seconds` (total agent wait), and
  `failure_only_seconds` from `failure_associated_seconds`. Neither metric
  proves recoverable savings on its own.
- **Antigravity is count-only:** treat Antigravity call/sleep/error counts as
  frequency signals, never elapsed timings.

## 2. High-yield hunting grounds

Check these concrete classes first:

| Area | What to look for | Typical fix |
| --- | --- | --- |
| Repeat work and missing reuse | Full `tsc` re-runs, uncached CAD/slice/render/sheet/report builds, re-migrating SQLite per test, launching Chromium or decoding fonts per test, rebuilding 3D/CAD scenes in every worker, multi-run external tool startups, repeated full registry scans | Incremental `tsBuildInfo` in ignored cache, content-hashed artifact caches, template in-memory DB clones, shared browser pages/fonts, pass built scene to workers, batch external tool runs, single-pass grouping |
| Check harness and CI | Docs/root/private test edits triggering full monorepo checks, 1-minute load average starving idle cores on a busy host, ignoring cgroup memory limits, 400 KB passing-test logs, unbounded subprocess stdout capture OOMing parent, duplicate root CI jobs, `github.sha` main CI pileups | Tighten affected-target selection, size workers from short idle-core sample + active cgroup memory cap, compact passing output (totals + failures), bound capture (`tail -c`) inside memory scope, single affected CI job, `github.ref` concurrency where latest-tip policy holds |
| Waits, timers, and slow failure paths | Real wall-clock `sleep` timers in tests, coarse 1 s health/render polls, Playwright `networkidle` waits, worker pools waiting out siblings after a fatal failure, full-pipeline reruns to inspect 1 case | Fake/fast clocks, 25–100 ms backoff or readiness signals (`waitForSelector`, log marker, health probe), track and terminate sibling workers immediately on fatal error, single-target diagnostic flags |
| Query/decode scoping and bloat | Loading full archives/tables/XML DOMs before filtering or limiting, scanning all workspace repos when only one project is selected, concurrent duplicate git/forge lookups, bloated MCP list responses | Push filters/limits/projections into SQL or streaming parsers, inspect only selected repo, deduplicate in-flight read promises (never caching rejections), compact opt-in MCP payloads |
| Compute and memory hygiene | Headless WebGL/Blender stuck on CPU SwiftShader while GPU is idle, nested BLAS/CAD threads (`N × M` oversubscription inside workers), fp32 weights where bf16/fp16 fits, idle GPU servers holding >4 GiB RAM, idle worker pools staying open, >1 GB build scratch written to RAM-backed `/tmp` or leaked temp dirs | Serialize GPU access + use Vulkan with SwiftShader fallback, set `OPENBLAS_NUM_THREADS=1` and kernel thread caps, bf16/fp16 load, release idle server RAM, close pools once queued, move >1 GB scratch to `~/.cache` or disk and clean up temp dirs (keep tiny fast tmpfs test fixtures when cleaned up) |

## 3. Benchmarking and verification contract

Never ship a performance claim without controlled measurement on current `main`:

1. **Paired runs + realistic load:** Run alternating pairs (`A/B/B/A`) on fixed
   or load-noted cores **and** include at least one verification run under
   realistic host load inside a memory-capped scope (for example
   `systemd-run --user --scope -p MemoryMax=...` on Linux; an isolated
   quiet-machine run misses load-average starvation and tight test timeouts).
2. **Re-measure earlier wins:** Do not blindly assume an earlier perf PR still
   works under current host load; check live behavior when transcripts show
   continued waits.
3. **Report all four axes separately:** CPU-seconds, peak RSS, elapsed wall
   time, and output bytes/chars. Explicitly label cold-cache vs warm-cache
   numbers and state any trade-off (such as a slower first build or higher peak
   RAM).
4. **Equivalence and induced-failure proof:** Compare outputs against the
   baseline on real data (byte-identical or bounded numeric tolerance) AND
   verify that at least one deliberately induced failure is still caught (an
   optimization must never gain speed by skipping checks).
5. **Check-selector replay:** Any change that narrows affected test/CI
   selection must replay the selector across real historical commits plus a
   planted failing edit to prove zero coverage loss.
