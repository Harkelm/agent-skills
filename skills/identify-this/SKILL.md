---
name: identify-this
description: >-
  Identify the exact item, make, model, variant, era, and finite physical details
  from one or more images using an unanchored first impression, deterministic
  forensic plates/crops, blind cross-family multi-agent fan-out, live hypothesis
  updates, and adversarial falsification. Trigger when the user invokes
  `/identify-this` (even with just an attached photo) or sends images asking to
  identify an object, product, device, tool, part, vehicle, or collectible in
  detail.
---

# Identify this (multi-agent forensic visual ID)

Resolve relative paths below from this skill's real directory (`realpath` on the
installed `SKILL.md` first).

## Toolkit command resolution

Use the bundled forensic CLI (`scripts/forensics.py`, requires Python 3 with
`pillow` and `numpy`; optional `exiftool`, `zbarimg`, and ImageMagick `magick`
extend metadata, barcode, and HEIC/AVIF support):

- If `pillow` and `numpy` are installed in your Python environment:
  `FORENSICS="python3 <skill_dir>/scripts/forensics.py"`
- With `uv` (zero global install):
  `FORENSICS="uv run --with pillow --with numpy python3 <skill_dir>/scripts/forensics.py"`

By default it writes working artifacts to `/tmp/identify-this/<case_id>/` (never
polluting the active repo); pass `--cases-dir <dir>` to archive elsewhere.

## Core rules

1. **First impression before research:** Inspect the raw image(s) at high resolution first, with zero web search, zero metadata lookup, and zero subagents. Post a committed **First impression** to the user immediately before starting Phase 1.
2. **Zero anchoring in Round 1:** Never include the coordinator's first impression, guessed brand, or suspected model in any Round 1 subagent brief. Round 1 lanes inspect the evidence blind and independently.
3. **Cross-family independence:** Spread Round 1 and Round 2 across distinct model families (Claude, GPT/Codex, Gemini) whenever your harness supports multi-model delegation so correlated model priors do not pass as independent confirmation. If only one model family is available, still run three isolated blind subagents with distinct focus lenses and note the single-family correlation in the final report.
4. **Live hypothesis updates:** Emit a short progress update whenever a phase completes, a decisive clue is decoded, or your hypothesis narrows or changes. State explicitly when you change your mind and cite the exact pixel or source evidence that caused the pivot.
5. **Decomposed, calibrated confidence:** Report separate percentages for `Category`, `Make`, `Model`, and `Variant / Era / Edition`. Never inflate exact-model confidence when a discriminating tell is occluded, blurry, or unverified against a primary source.
6. **Falsification over confirmation:** One unexplained physical contradiction outweighs five surface similarities.
7. **Same-object ratios over cross-object scale:** Treat same-object dimensionless ratios (`head / barrel`, `L / W`, feature pitch ratios) as primary geometric evidence. Treat absolute millimeter estimates scaled from an adjacent object (battery, coin, hand) as `±10–15%` perspective-bounded unless coplanar with a ruler.

## Workflow phases

### Phase 0: Unanchored first impression

1. View each supplied image at high resolution (if HEIC/AVIF cannot be read directly, convert a viewing PNG first via `magick <in> -auto-orient /tmp/view.png` without inspecting metadata yet).
2. Immediately output a concise **First impression** block to the user alongside kicking off Phase 1:
   - **Initial read:** Best unresearched guess (category, probable make/model/era, or honest "unknown specific model").
   - **Raw visual cues:** 3 to 5 concrete observable details driving that read.
   - **Initial confidence:** `Category: X% | Make: Y% | Model: Z% | Variant/Era: W%`.
3. Do not retroactively alter the first impression; log it verbatim in `timeline.jsonl` once intake creates the case directory.

### Phase 1: Deterministic forensic intake and initial crops

1. Choose a short case slug (for example `IMG_0787_0788` or `CASE_YYYYMMDD_01`) and run intake. Use `CleanName.jpg=/path/to/uuid.jpg` directly when input attachments have UUID filenames (no manual `cp` needed):

   ```sh
   $FORENSICS intake <case_id> IMG_01.jpg=/abs/path/a.jpg [IMG_02.jpg=/abs/path/b.jpg ...]
   ```

   `intake` prints a compact summary (exact SHA-256, bytes, oriented dimensions, trailing bytes, non-boilerplate EXIF, barcodes, plate paths) and writes full details to `<CASE_DIR>/output/intake.json`.
2. Record the Phase 0 first impression:

   ```sh
   $FORENSICS log <case_id> \
     --phase first_impression \
     --hypothesis "<initial guess>" \
     --confidence-json '{"category": 80, "make": 30, "model": 10, "variant": 5}' \
     --summary "<1-2 sentence raw visual rationale>"
   ```

3. Inspect `*_grid.png`, `*_shadow_lift.png`, and `*_detail_boost.png` plates (and high-res `*_tiles/` when generated).
4. Slice high-resolution ROI crops of every legible or semi-legible marking, logo, badge, label, port cluster, fastener pattern, dial/control layout, emitter/optic, or distinctive contour from `*_clean.png` (1:1 coordinate match with `*_grid.png`). Always pass `--channels` on low-contrast colored text, faded ink, or glossy surfaces:

   ```sh
   $FORENSICS crop \
     <CASE_DIR>/output/plates/<stem>_clean.png \
     <CASE_DIR>/output/crops/<label> \
     --box X,Y,W,H [--rotate DEG] [--channels]
   ```

### Phase 2: Round 1 — Blind cross-family fan-out

Dispatch three independent read-only subagent lanes **in parallel** using [subagent-briefs.md](./references/subagent-briefs.md):

| Lane | Focus | Recommended model family | Inputs given |
| --- | --- | --- | --- |
| **Lane A** | Holistic visual & catalog ID | Model Family A (e.g., Claude flagship, high effort) | Clean image(s), grid plate(s), **all** initial ROI crops + strips + `--channels` strips. **No first impression.** |
| **Lane B** | Industrial, mechanical & geometric ID | Model Family B (e.g., GPT/Codex flagship, high reasoning) | Clean image(s), grid plate(s), shadow-lift/detail plates, **all** initial ROI crops + `--channels` strips. **No first impression.** |
| **Lane C** | Micro-markings, typography, codes & web scout | Model Family C (e.g., Gemini flagship with web search + shell access) | Clean image(s), detail/shadow-lift plates, **all** initial ROI crops + `--channels` strips, `intake.json`. **No first impression.** |

Dispatch rules:
- Pass any `--channels` crop of low-contrast markings to **all three** Round 1 lanes so every model family starts with equal visual signal.
- Tell Lane C not to re-crop regions already supplied; crop only unseen areas or rotations (for example de-rotating tilted labels).
- Ensure web-search lanes actually have network/web access (avoid offline read-only subagent presets for Lane C and Lane V).
- Require canonical source URLs and direct product-image CDN URLs (`m.media-amazon.com`, `i.ytimg.com`, manufacturer PDFs/images) in Round 1 returns so Round 2 does not waste time resolving redirect URLs.
- If a cross-provider model is unavailable, state that explicitly rather than substituting silently, and keep remaining lanes blind and orthogonal.

### Phase 3: Synthesis, live update, and targeted discrimination

1. Save each Round 1 lane's frozen output under `<CASE_DIR>/output/reports/r1_lane_{a,b,c}.md`.
2. Download the leading candidate's reference photos surfaced in Round 1 directly into `<CASE_DIR>/output/refs/` and build initial side-by-side comparison plates (`compare`) **before** launching Round 2, so both Round 2 lanes inspect the same verified local images without independently hitting 403/429 blocks.
3. Slice any new discriminating micro-crops (`crop`) and compute same-object dimensionless ratios (`measure`) separating the top candidates:

   ```sh
   $FORENSICS measure <CASE_DIR>/output/plates/<stem>_clean.png \
     --segment "head:1578,285,1592,613" \
     --segment "barrel:799,362,810,606" \
     --out <CASE_DIR>/output/crops/measurements.png
   ```

4. **Emit a live update to the user** summarizing independent convergence/divergence, explicitly stating whether your hypothesis held, narrowed, or pivoted, giving updated decomposed confidence %, and naming the exact discriminating features Round 2 will test. Log the milestone via `$FORENSICS log` (`--pivot` if the leader changed).

### Phase 4: Round 2 — Primary verification and adversarial falsification

Skip Round 2 only if a directly readable, verified part/model number or barcode plus visual match already resolves every finite detail with zero contradictions. Otherwise launch two parallel lanes using [subagent-briefs.md](./references/subagent-briefs.md):

| Lane | Focus | Model rule | Guardrails |
| --- | --- | --- | --- |
| **Lane V** | Primary-source spec & visual verification | Flagship model with web search + shell access | **CDN-first & early-exit disproof:** prefer direct image CDNs/PDFs over retrying 403 retailer HTML; cap rival downloads at **1–2 images per rival** and stop downloading a rival's gallery the moment 1 photo shows a hard structural mismatch. Build side-by-side `compare` plates (`--max-width 2400`). |
| **Lane S** | Adversarial skeptic & lookalike hunter | **Different model family** from the lane that proposed Candidate 1 | Inspects evidence, targeted crops, and shared `<CASE_DIR>/output/refs/` comparison plates directly. Assumes Candidate 1 is wrong (wrong rev/gen, sibling SKU, OEM rebadge, clone, mod) and hunts for physical contradictions and near-twins. |

Inspect every newly created comparison plate directly before accepting a match claim.

**Stopping rule (information-gain termination):**
- Emit a live update if Round 2 flips or materially refines the verdict (`log --pivot`).
- Run a narrow Round 3 check only if Round 2 uncovered a brand-new candidate that has not been stress-tested. Never exceed 3 rounds; stop once remaining ambiguity requires evidence absent from the pixels.

### Phase 5: Final report and archival

1. Audit observable details against [finite-details-checklist.md](./references/finite-details-checklist.md) without inventing occluded specs.
2. Save frozen Round 2 outputs under `<CASE_DIR>/output/reports/r2_lane_{v,s}.md`.
3. Finalize `case.json` and `timeline.jsonl` deterministically from `intake.json` (eliminating manual SHA-256/byte transcription errors):

   ```sh
   $FORENSICS finalize <case_id> \
     --status resolved \
     --verdict-json '{"make": "...", "model": "...", "sku": "..."}' \
     --confidence-json '{"category": 99, "make": 98, "model": 96, "variant": 86}' \
     --summary "<concise final summary>"
   ```

4. Write `<CASE_DIR>/README.md` using [report-template.md](./references/report-template.md) and the exact `evidence_markdown` returned by `finalize`.
5. Deliver the final report in the thread with inline embedded key comparison plates (`![caption](/abs/path.png)`), clickable file links, and direct canonical source URLs.

## References

- [subagent-briefs.md](./references/subagent-briefs.md): Copy-ready Round 1 and Round 2 briefs with anti-anchoring, CDN-first, and early-exit disproof rules.
- [finite-details-checklist.md](./references/finite-details-checklist.md): Domain-specific finite physical details to extract and verify.
- [report-template.md](./references/report-template.md): Final report and `README.md` layout.
