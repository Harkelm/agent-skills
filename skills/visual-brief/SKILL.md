---
name: visual-brief
description: >-
  Present multi-metric comparisons, before/after benchmarks, audit rankings,
  visual diffs, or system architecture walkthroughs as compact embedded charts
  and interactive HTML cards (`scripts/visual_card.py` -> inline HTML preview
  or standalone HTML file). Use when the user asks to show or visualize
  results, chart performance or metrics, compare options visually, break up a
  dense report, or explain what was built; skip for short plain-text answers or
  tiny 2x2 Markdown tables.
---

# Visual brief

Resolve `<skill_dir>` from this skill's real directory (`realpath` on the
installed `SKILL.md` first).

Turn dense numeric results, comparisons, or multi-file architecture changes
into scannable, mobile-safe responsive HTML cards without spending thousands of
output tokens hand-coding HTML and CSS.

## When to use (and when not to)

- **Use `visual_card.py`:** Performance before/after metrics, audit rankings,
  multi-option comparisons, pipeline/architecture walkthroughs ("explain what we
  built"), or side-by-side local image/render proofs.
- **Skip it:** Simple 1–3 sentence answers, single-file diffs, or a 2–3 row
  Markdown table that is already instant to read on a phone.

## Low-token card workflow

1. **Generate HTML from compact JSON** using the bundled stdlib-only Python CLI
   `<skill_dir>/scripts/visual_card.py` (writes self-contained HTML with
   dark/light `:root` theme variables, built-in fallback colors, zero `vh` or
   `height: 100%`, and responsive CSS Grid for desktop `728px` and mobile
   `390px`):

   ```sh
   python3 -B <skill_dir>/scripts/visual_card.py --out /tmp/brief.html <<'EOF'
   {
     "sections": [
       {"type": "kpis", "items": [{"label": "CPU", "value": "34.1 s", "delta": "-20.3%", "tone": "good"}]},
       {"type": "before_after", "title": "Measured savings", "rows": [{"label": "Full check", "before": 42.86, "after": 34.14, "unit": "s"}]}
     ]
   }
   EOF
   ```

   Supported section types:
   - `kpis`: 2–4 compact metric tiles (`label`, `value`, `delta`, `tone`: `good|warn|bad|info|accent|neutral`, optional `sub`).
   - `before_after`: paired horizontal bars with auto-computed `%` or `Nx faster/smaller` badges (`rows`: `{label, before, after, unit, note?}`, optional `lower_is_better`).
   - `bars`: ranked horizontal bar chart (`rows`: `{label, value, unit, sub?, tone?}`).
   - `ranked_table`: compact table with status/risk pills (`columns`, `pill_columns`, `mono_columns`, `rows`: `{cells, detail?}` where clicking a row toggles `detail`).
   - `flow`: clickable numbered stage cards with a shared detail drawer (`nodes`: `{role, title, badge?, tone?, detail}`).
   - `images`: side-by-side local `.png`/`.jpg` paths (`items`: `{path, caption, badge?}`).

2. **Preview and deliver:**
   - **In T3 Code (`html_preview` / `html_render` available):**
     1. Verify desktop (`width: 728`) and mobile (`width: 390`) in `html_preview`.
        Inspect both PNGs and `consoleMessages` (must be empty). Keep cards
        tight (typically 2–3 sections, desktop `contentHeight <= 900`) so mobile
        readers do not scroll inside a tall frame.
     2. Render inline with `html_render`, passing `height` equal to the desktop
        `contentHeight` (clamped to `80..2000`) and a concise `title`.
     3. Delete temporary `/tmp/*.html` scratch once rendered.
   - **In other harnesses or editors:**
     Pass the generated HTML to your harness's inline HTML/artifact viewer, or
     save it to a clear path so the user can open it directly in any browser
     (all styling and interactions are self-contained with zero external
     network requests).
   - **Keep prose crisp:** Do not restate every number from the card in prose;
     follow the card with 2–5 lines highlighting decisions, caveats, or next
     actions.

## Optional audio summary

If the user explicitly asks for a spoken debrief and a local TTS CLI is
available on the machine, synthesize a 60–90 second summary from the key
takeaways and link or embed the resulting audio file.
