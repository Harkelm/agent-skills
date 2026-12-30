---
name: brain-dump
description: >-
  Turn a free-form or voice-dictated multi-topic brain dump into clean
  execution without losing side ideas or muddying the current change. Splits
  sprawling thoughts into one immediate executable slice with explicit locked
  assumptions, parks tangents and cross-repo ideas in your issue tracker or
  backlog, and optionally runs a quick cross-family spec check on new
  subsystems. Use when the user says "brain dump", "just riffing", "split this
  out", "triage these thoughts", "file the rest", or sends a long dictated
  message mixing multiple goals or repos; skip for focused single-task prompts.
---

# Brain dump

Convert stream-of-consciousness or voice-dictated notes into immediate
end-to-end execution while preserving every side thought cleanly in your issue
tracker or backlog.

**Execute by default.** Never stop at a triage list, plan, or option menu
unless the user explicitly asked only to brainstorm or file issues without
making changes.

## 1. Decode dictation cleanly

- Resolve obvious transcription errors from repository and tool context without
  commenting on typos (for example "clawed" -> Claude, "code ex" -> Codex,
  "pie test" -> pytest, "tail scale" -> Tailscale).
- Respect verbal intent cues:
  - **"Hard constraint / must have"** -> non-negotiable requirement in the
    active slice.
  - **"Just riffing / maybe later / big design"** -> park as an issue or
    backlog item instead of expanding the current diff.
  - **"File the rest"** -> execute only the main thread and capture every
    secondary thought as deduplicated follow-up issues.

## 2. Partition before touching code

Divide the dump into three explicit buckets:

1. **Execute now (coherent active slice):** The primary concrete task (and any
   tightly coupled small items in the current repository that belong together)
   that can finish cleanly end-to-end. Never use slicing as an excuse to leave
   half of the requested active task unfinished.
2. **Parked (issue tracker / backlog):** Secondary features, large cross-model
   designs, or tangents belonging to other repositories. File them in the
   configured tracker (GitHub Issues via `gh issue create`, Linear, Jira, or a
   local backlog/TODO file if no tracker is configured) with crisp deliverables,
   checking open items first to avoid duplicates. Keep any mentioned reference
   links attached to the relevant item.
3. **Locked assumptions (3–5 bullets max):** State the concrete choices you
   locked in (scope boundary, architecture choice, what was deferred) at the
   top of your progress note or reply. Avoid pausing with a blocking question
   menu unless a destructive action, missing credential, or irreversible choice
   genuinely requires user confirmation.

## 3. Optional cross-family spec check

Skip for routine fixes, small features, or docs. Run one fast read-only review
using a strong model from a different family than the coordinator (for example
GPT/Codex vs Claude vs Gemini) **only** when the `Execute now` slice introduces
a new persistent schema, security boundary, or multi-component architecture.

## 4. Execute and report cleanly

Carry the `Execute now` slice to finished, verified work. In the final reply,
separate:

- **Done now:** what changed and how it was verified.
- **Parked for later:** clickable links or IDs for every filed issue/backlog
  item (with one-line scope) so nothing from the dictation is lost.
- **Assumptions locked:** brief list so the user can steer with a 1-line
  follow-up if any choice differed from intent.
