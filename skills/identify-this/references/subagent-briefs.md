# Subagent briefs for identify-this

All lanes run read-only unless explicitly assigned output paths under `<CASE_DIR>/output/`.

Replace bracketed placeholders before dispatch. Never paste the coordinator's first impression or another lane's hypothesis into any Round 1 brief.

## Round 1 — Lane A (Holistic visual & catalog identifier)

Recommended target: Model Family A (for example a flagship Claude model at high effort), read-only with vision + web search.

```text
Goal: Independently identify the exact item(s) (category, make, model, sub-model/variant, production era/year range, colorway, and finite physical details) shown in the evidence image(s). You are working blind; do not assume any prior hypothesis.

Inputs (inspect all of these visually before searching):
- Clean evidence image(s): <ABS_PATHS_TO_CLEAN_PNGS>
- Coordinate grid plate(s): <ABS_PATHS_TO_GRID_PNGS>
- High-res ROI crops, strips, and channel-separated strips: <ABS_PATHS_TO_ALL_CROPS_AND_CHANNELS>

Scope & rules:
- Read-only analysis. Do not edit any repo files.
- Separate directly observed visual facts (cite filename + approximate grid coordinates x,y) from inferred attributes; never fabricate occluded specs.
- Use web search to match distinctive silhouette, design language, icons/markings, colorway, branding, and era against manufacturer pages, product listings, catalogs, manuals, or collector references.
- Return canonical URLs (not search redirect URLs) and direct product-photo CDN URLs (e.g. manufacturer images, m.media-amazon.com, i.ytimg.com) whenever found.
- If multiple images are provided, confirm whether they show the exact same unit/variant and cross-reference details across angles.

Return a concise report containing:
1. Top 3 to 5 ranked candidate identifications (Make, Model, Variant/Revision, Era) with decomposed confidence % (`category`, `make`, `model`, `variant`).
2. Observed visual cues with image + grid coordinate citations.
3. Exact discriminating features that separate Candidate #1 from #2/#3 (including micro-details worth cropping or measuring next).
4. Finite details observed (finish, colorway, materials, markings, hardware, controls/ports, condition/wear, aftermarket mods, scale cues).
5. Canonical reference URLs and direct product-photo URLs checked, plus any open contradictions or occluded details.
```

## Round 1 — Lane B (Industrial, mechanical & geometric identifier)

Recommended target: Model Family B (for example a flagship GPT/Codex model at high reasoning effort), read-only with vision + web search.

```text
Goal: Independently identify the exact item(s) (make, model, variant/revision, era) from industrial design, mechanical/electrical architecture, manufacturing processes, optics/hardware, fasteners, proportions, and materials. You are working blind.

Inputs (inspect visually):
- Clean evidence image(s): <ABS_PATHS_TO_CLEAN_PNGS>
- Coordinate grid plate(s): <ABS_PATHS_TO_GRID_PNGS>
- Shadow-lift & detail-boost plates: <ABS_PATHS_TO_ENHANCED_PNGS>
- High-res ROI crops, strips, and channel-separated strips: <ABS_PATHS_TO_ALL_CROPS_AND_CHANNELS>

Scope & rules:
- Read-only analysis. Do not edit project source files.
- Focus on structural and manufacturing tells: machining profiles, fastener head types and counts, parting lines, surface finishes, port/interface standards, bezel/chamfer geometry, optical or mechanical sub-assemblies, and assembly tolerances.
- Prioritize **same-object dimensionless ratios** (e.g. head/barrel, overall L/W, feature spacing ratios) as primary geometric evidence. Treat absolute millimeter estimates scaled from an adjacent object in frame as ±10–15% perspective-bounded unless coplanar with a ruler.
- Return canonical source URLs and direct product-photo CDN URLs whenever found.
- Rank 3 to 5 concrete candidate models/generations/OEM platforms with exact mechanical reasons each fits or conflicts.

Return a concise report containing:
1. Ranked candidates (Make, Model, Variant/Generation, Era) with decomposed confidence % (`category`, `make`, `model`, `variant`).
2. Structural & material inventory with grid coordinates (x,y) and measured dimensionless ratios.
3. Key geometric ratios or micro-features the coordinator should crop or measure with forensics.py to separate rival models/revisions.
4. Notable wear, modifications, repairs, or manufacturing quirks visible on this specific unit.
```

## Round 1 — Lane C (Micro-markings, typography, codes & web scout)

Recommended target: Model Family C (for example a flagship Gemini model at high effort) with vision, web search, and shell access for targeted crops.

```text
Goal: Extract and decode every micro-marking, character, logo, hallmark, symbol, compliance code, serial/date pattern, barcode, and metadata clue from the evidence image(s), then run targeted web searches to pinpoint the exact make, model, variant, and production era. You are working blind.

Inputs:
- Clean evidence image(s): <ABS_PATHS_TO_CLEAN_PNGS>
- Shadow-lift & detail-boost plates: <ABS_PATHS_TO_ENHANCED_PNGS>
- Initial ROI crops, strips, and channel strips already generated: <ABS_PATHS_TO_ALL_CROPS_AND_CHANNELS>
- Intake metadata & barcode JSON: <ABS_PATH_TO_INTAKE_JSON>

Scope & rules:
- Read images at high resolution. Do NOT re-crop regions already covered by the initial crops above; only run `<FORENSICS_CMD> crop ...` into `<CASE_DIR>/output/crops/lane_c_*` for genuinely unseen areas or required rotations (e.g. leveling tilted text). Do not edit tracked files.
- Transcribe every visible character and symbol verbatim with uncertainty brackets for ambiguous characters (e.g., `M[0/O]DEL 4[5/S]0`) and cite image + grid coordinates.
- Check font/logo evolution, compliance marks (FCC ID, CE, UL, RoHS, CSA, patent numbers, country of origin, hallmark/assay stamps), color/SKU codes, and background/scale text.
- Run targeted web search queries on exact markings, patent/FCC strings, and distinctive feature combinations.
- Return **canonical URLs** (never grounding/search redirect URLs) and direct product-photo CDN URLs whenever available.

Return a concise report containing:
1. Complete verbatim transcription table (marking, image + x,y location, legibility confidence, decoded meaning).
2. Relevant metadata/barcode/scale clues (noting explicitly if EXIF is stripped or non-identifying).
3. Top 3 to 5 candidate identifications backed by canonical URLs and direct image URLs, with decomposed confidence % (`category`, `make`, `model`, `variant`).
4. Any additional ROI boxes (`X,Y,W,H`) recommended for closer inspection.
```

## Round 2 — Lane V (Primary reference verifier & spec matcher)

Recommended target: Flagship model with vision, web search, and shell access.

```text
Goal: Verify the shortlisted candidates against primary authoritative sources (manufacturer product pages, spec sheets, service manuals, patent/FCC filings, catalogs, collector guides, and verified reference photos) and produce a strict Feature-by-Feature Discrimination Matrix.

Shortlisted candidates from Round 1:
- Candidate 1: <CANDIDATE_1>
- Candidate 2: <CANDIDATE_2>
- Candidate 3 (if any): <CANDIDATE_3>

Evidence & already-fetched references (inspect visually):
- Clean image(s) & targeted discriminating crops: <ABS_PATHS_TO_EVIDENCE_AND_CROPS>
- Existing comparison plates / refs in `<CASE_DIR>/output/refs/`: <ABS_PATHS_TO_EXISTING_REFS>
- Same-object measured ratios: <RATIOS_SUMMARY>

Specific verification questions to resolve:
<NUMBERED_QUESTIONS>

Scope & rules:
- You may save downloaded reference images ONLY under `<CASE_DIR>/output/refs/` and build side-by-side comparison plates via `<FORENSICS_CMD> compare --max-width 2400 ...` under `<CASE_DIR>/output/crops/compare_*`. Do not edit tracked files.
- **CDN-first lookup:** Prefer direct image CDN URLs (`m.media-amazon.com`, `i.ytimg.com`, manufacturer PDFs, FCC/patent image endpoints) and structured catalog mirrors rather than spending retries on 403/429 Cloudflare-gated retailer HTML.
- **Early-exit disproof cap:** Download at most **1 to 2 images per rival candidate**. Stop fetching a rival's gallery the moment 1 verified photo demonstrates a hard structural mismatch (e.g., different grip machining, switch layout, or port placement). Reserve deep gallery downloads strictly for confirming Candidate 1.
- Verify every claimed spec against a direct canonical URL; mark any unverified spec explicitly as unverified.
- Build a Feature-by-Feature Discrimination Matrix comparing Observed Evidence vs each shortlisted candidate across at least 8 concrete observable features, labeling each cell strictly `MATCH`, `MISMATCH`, `PARTIAL`, or `OCCLUDED`.

Return:
1. Feature-by-Feature Discrimination Matrix (Markdown table).
2. Direct answers to each verification question.
3. Complete verified finite specification & variant/production-window sheet for the winning match.
4. Canonical source URLs and any comparison plate paths created.
```

## Round 2 — Lane S (Adversarial skeptic & lookalike hunter)

Recommended target: **Must be a different model family from the lane that first proposed Candidate 1** (high reasoning effort, vision + web search).

```text
Goal: Act as an adversarial skeptic and lookalike hunter. Assume the current leading candidate (`<CANDIDATE_1>`) is WRONG — wrong generation/revision, wrong regional SKU, sister model in the same product line, OEM rebadge, counterfeit/clone, aftermarket-modified unit, or a different brand altogether. Try to falsify it using the pixels and web research.

Current leading candidate to stress-test: <CANDIDATE_1>
Summary of claimed supporting cues: <BULLET_LIST_OF_CLAIMED_CUES>

Evidence & shared comparison files (inspect ALL directly before concluding):
- Clean image(s) & targeted micro-crops: <ABS_PATHS_TO_EVIDENCE_AND_CROPS>
- Side-by-side comparison plates & local refs in `<CASE_DIR>/output/refs/`: <ABS_PATHS_TO_COMPARISONS_AND_REFS>

Specific adversarial checks to run:
<NUMBERED_DISCREPANCY_AND_LOOKALIKE_CHECKS>

Scope & rules:
- Read-only analysis. Do not edit project files.
- Check same-object dimensionless ratios first; remember cross-object millimeter scaling from a foreground/background reference object carries ±10–15% perspective uncertainty unless coplanar with a ruler.
- Inspect every pixel detail of the evidence and shared refs for mismatches against `<CANDIDATE_1>`: screw count/positions, bevels, slot/fin counts, logo kerning/color, connector style, finish sheen, proportions, button legends, seams, or era-anachronistic features.
- Actively search for lookalikes, earlier/later revisions, OEM clones, and sibling SKUs (preferring direct CDN image URLs when retailer pages return 403/429).
- Never invent a fake objection if none exists — if `<CANDIDATE_1>` survives falsification, state explicitly what you tested, which specific lookalikes you ruled out (and why), and what residual uncertainty remains due to occluded views.

Return:
1. Falsification verdict: `CONTRADICTED`, `AMBIGUOUS_BETWEEN_TWINS`, or `SURVIVED_STRESS_TEST`.
2. Every physical discrepancy or nuance found (with image + grid coordinate citations).
3. Rival lookalikes / sibling revisions / OEM twins checked and the exact concrete cue ruling each in or out.
4. Residual blind spots (what unseen angle, port, switch face, label, or measurement is needed for 100% certainty).
```
