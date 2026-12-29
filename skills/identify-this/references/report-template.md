# Report template

Use this layout for both `<CASE_DIR>/README.md` (with relative links when inside a repo) and the final thread response (with inline embedded comparison images `![caption](/abs/path.png)` and clickable file links). Keep prose plain, active, and concrete. Omit empty sections only if genuinely inapplicable.

```markdown
# <CASE_ID> | <Concise verdict headline>

**Verdict:** <Exact Make, Model, Variant/SKU/Revision, Era — or sharpest defensible identification if partial.>

## Confidence breakdown

| Level | Identification | Confidence | Basis |
| --- | --- | ---: | --- |
| Category | <item class> | <NN>% | <key observed cue> |
| Make | <brand / OEM> | <NN>% | <key observed cue + source> |
| Model | <exact model> | <NN>% | <key observed cue + source> |
| Variant / Era | <sub-model / gen / pack / colorway / year range> | <NN>% | <decisive tell or remaining occlusion> |

## Hypothesis evolution

| Stage | Leading hypothesis | Confidence (Cat / Make / Model / Var) | What changed and why |
| --- | --- | --- | --- |
| First impression (unresearched) | <initial read> | <C / M / Mo / V>% | Raw visual cues before metadata or web search |
| Round 1 (blind triad) | <post-R1 leader> | <C / M / Mo / V>% | <convergence/divergence + pivot reason if changed> |
| Round 2 (verification & skeptic) | <final leader> | <C / M / Mo / V>% | <spec confirmation, lookalike elimination, or unresolved gap> |

## Finite details inventory

| Attribute | Observation / Value | Status (`Observed` / `Verified from spec` / `Inferred` / `Occluded`) | Evidence |
| --- | --- | --- | --- |
| Make, model & SKU / IDs | ... | ... | ... |
| Production era / origin | ... | ... | ... |
| Colorway & finish | ... | ... | ... |
| Materials & machining | ... | ... | ... |
| Markings, codes & typography | ... | ... | ... |
| Controls, ports & fasteners | ... | ... | ... |
| Optics / mechanical / electrical internals | ... | ... | ... |
| Proportions & approximate dimensions | ... | ... | ... |
| Condition & modifications | ... | ... | ... |

## Feature-by-feature evidence matrix

| Feature | Observed in photo(s) (image & grid coord / crop) | Leading candidate | Runner-up / Lookalike | Verdict |
| --- | --- | --- | --- | --- |
| <feature 1> | ... | MATCH | MISMATCH | Decisive |
| <feature 2> | ... | MATCH | MATCH | Consistent |

## Eliminated candidates and lookalikes

- **<Rival model / revision / clone>:** Ruled out by <exact physical discrepancy at image/crop/ref>.

## Cross-agent summary

| Lane | Model | Blind / Role | Top candidate(s) | Key contribution |
| --- | --- | --- | --- | --- |
| Lane A | <Model A (e.g. Claude)> | Round 1 blind holistic | ... | ... |
| Lane B | <Model B (e.g. GPT)> | Round 1 blind structural | ... | ... |
| Lane C | <Model C (e.g. Gemini)> | Round 1 blind markings/web | ... | ... |
| Lane S | <different family> | Round 2 adversarial skeptic | ... | ... |
| Lane V | <flagship w/ web> | Round 2 primary verifier | ... | ... |

## Evidence, forensics, and sources

- **Input image(s):** paste exact verified `evidence_markdown` from `forensics.py finalize`.
- **Key crops & comparison plates:** link local outputs.
- **Primary sources:** canonical clickable URLs to manufacturer specs, manuals, catalogs, FCC/patent filings, or collector guides.
- **Remaining ambiguity (if any):** exact angle, close-up, or marking that would raise any sub-100% tier to certainty.
```
