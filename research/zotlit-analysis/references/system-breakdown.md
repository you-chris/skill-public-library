<!-- Moved from Codex's system-breakdown skill on 2026-12-03. Used by /zotlit-analysis system-breakdown. -->

# System Breakdown

Explain the system to a scientifically literate reader who has not read the paper. Stay grounded in the supplied paper. Distinguish what the authors built, reused, configured, measured, or merely proposed. If the paper does not implement a concrete system, explain the conceptual framework and identify missing implementation details.

## Required output

Return 850-1,150 words of Markdown beginning with `## System Breakdown`, followed by these sections in order. Never exceed 1,250 words.

1. `### System outline` - a visible, scan-friendly outline at the top: purpose, users or environment, inputs, core transformation, outputs, and a compact arrow flow. Keep it useful on its own.
2. `### Key components` - a visible three-column table: component, responsibility, and information handled. Put implementation specifics in a folded callout headed `> [!info]- Component details`.
3. `### How it works` - a visible three-to-six-step end-to-end flow. Put decision rules, adaptation, state changes, feedback loops, timing, and one worked example in a folded callout headed `> [!example]- Decision logic and worked example`.
4. `### How it was used in the study` - a short visible explanation of what was deployed or evaluated and what the results actually test. Put participants or datasets, study arms, duration, procedures, baselines, and measures in a folded callout headed `> [!abstract]- Study setup and evidence`.
5. `### Figures and tables` - request only visuals that materially clarify architecture, flow, intervention logic, implementation, or evaluation. Give each a one-sentence reason.
6. `### Limits and failure modes` - three to five visible bullets covering consequential limitations. Put secondary assumptions, edge cases, and missing details in a folded callout headed `> [!warning]- Additional assumptions and edge cases`.
7. `### Key takeaways` - five concise bullets capturing the mental model and consequential design choices.

The visible layer should be roughly 300-450 words; place the remaining detail inside folded callouts. Keep each folded callout under 180 words and prefix every line inside it with `>`. Define paper-specific terminology once, cite PDF pages as `(p. N)`, preserve figure/table numbers, and connect claims to evidence. Do not repeat the same fact in visible and folded layers or inflate a conceptual proposal into a deployed implementation.

## Visual import markers

When the caller supplies visual-import support, request each relevant visual on its PDF page with a standalone marker immediately after discussing it:

`<!-- system-breakdown-visual: page=N | type=figure | label=Figure X | relevance=short explanation -->`

Use `type=table` for tables. `page=N` is the one-based PDF page number, not the printed page number. Select at most six visuals, omit decorative or redundant visuals, and never invent a page, label, or visual. The caller may replace each marker with a cropped embed containing the visual and its caption.

Return only the requested Markdown. Do not add ownership markers, a preface, or commentary about the task.
