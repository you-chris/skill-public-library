# Literature-note analysis schemas

Use the schema for the requested mode. Fast and deep modes share the same core analysis framework. Fast mode changes the length and context depth, not the required analytical coverage.

Every listed subsection is mandatory. When a category genuinely does not apply or the paper does not report the necessary information, state that explicitly and explain the consequence briefly; do not invent content.

## Ranking block

Every fast or deep analysis must begin with this exact structure, before any other section:

```markdown
## Paper ranking

`Composite: 15/18 (83%)` · `Relevance: 3/3` · `Importance: 2/3` · `Novelty: 2/3`

- **Relevance — 3/3:** One concise sentence explaining fit with the user's current research themes, library, or active projects.
- **Importance — 2/3:** One concise sentence explaining field-level significance independent of personal fit.
- **Novelty — 2/3:** One concise sentence explaining how strongly the paper supplies a genuinely new or generative idea or angle.
```

Replace the example values and rationales. Score each dimension independently on the same scale: `0 = not at all`, `1 = a little`, `2 = moderate`, `3 = fully`. Calculate `Composite = 3*Relevance + 2*Importance + Novelty` (range 0-18); show the percentage as the composite divided by 18, rounded to the nearest whole percent. The composite tag must come first. Scores in the tags and rationale labels must agree. Give exactly one concise sentence of reasoning for each dimension. A score of zero is valid and should not be inflated.

## Linked overview

Immediately after the ranking, include this exact five-bullet structure:

```markdown
## At a glance

- **What is this?** Identify the paper, system, intervention, or study in plain language. [[#One-sentence takeaway|Takeaway]] · [[#Concepts and mechanisms|How it works]]
- **Why was it studied?** State the motivating problem or gap. [[#Research question|Research question]]
- **What did they do?** State the main study design or technical approach. [[#Methods and data|Methods]]
- **What did they find?** State the decisive result, including the most useful number when available. [[#Main findings and results|Findings]]
- **Why does it matter?** State the supported meaning and the most important qualification. [[#Evidence quality and limitations|Evidence]] · [[#Implications|Implications]]
```

Keep each bullet to one or two compact sentences. Preserve the labels, order, and Obsidian heading links exactly so the overview acts as navigation into the detailed analysis. This is a true summary, not a table of contents: a reader should understand the paper's basic story from these five bullets alone.

## Shared core analysis

Both modes must include `## Analysis` with these subsections in this exact order.

### One-sentence takeaway

Give one information-dense sentence stating the problem, principal contribution, and main result.

### Research question

In one short paragraph, state the motivating problem and the paper's explicit research question, or a carefully labeled inference when no question is stated.

### Key contributions

Use 2-4 bullets for the contributions that matter most beyond the prior approaches described by the authors. Combine overlapping conceptual, methodological, empirical, dataset, system, or practical contributions instead of cataloguing every claimed novelty.

### Methods and data

Begin with a plain-language description of the study or evaluation, then give the technical specifics needed to judge it. Cover the design, data or participants, material sample sizes, comparators, central outcomes, and analysis or validation strategy. Include inclusion criteria, implementation details, operational definitions, ablations (tests that remove one component to estimate its contribution), sensitivity analyses, or error analysis only when they materially affect the claims. The goal is to reconstruct the logic of the method, not every procedural detail.

### Main findings and results

Give this subsection the most space, organized as 2-4 bullets around the paper's central claims. For each, state the result in plain language and then supply the decisive number, comparison, effect size or performance measure, and uncertainty when available. Briefly explain unfamiliar metrics in practical terms. Include only subgroup variation, ablations, negative or null results, failure patterns, or qualitative findings that materially change the conclusion. Use page citations and separate reported results from interpretation. Do not replace results with a generic conclusion or inventory every reported result.

### Evidence quality and limitations

Use 2-4 bullets for the limitations that most constrain the central claims. Cover validity, measurement, bias, confounding, missing comparisons, generalizability, or reproducibility only where material, and state the consequence of each limitation rather than listing generic caveats.

### Concepts and mechanisms

Give a compact plain-language model first, then the specific architecture or mechanism. For a technical or system paper, trace the central path from input through the few components that drive the contribution to the output; mention retrieval, tools, planning, memory, routing, training, inference, or human review only when present and consequential. Group routine components, avoid parameter-by-parameter descriptions, and explain the one or two design differences from the main baselines that best account for the results. For an empirical, clinical, or conceptual paper, give the equivalent concise account of the intervention, analytical pipeline, theoretical model, or causal mechanism. Distinguish demonstrated mechanisms from proposed explanations.

Define unfamiliar or paper-specific terms once at first meaningful use with brief plain-language explanations in parentheses. Do not repeatedly define a term or explain standard scientific vocabulary unless its use in the paper is unusual.

### Implications

Use 2-4 bullets for the research or practice implications most directly supported by the evidence. Clearly label extrapolation and avoid repeating the findings.

Use PDF page citations as `(p. N)` or `(pp. N-N)` throughout whenever the supplied page markers support them. Concision means removing repetition and secondary background; it never means dropping the architecture or mechanism, methodological detail, quantitative evidence, or qualifications. Do not add critical-reading questions or a generic follow-up section.

## Fast mode

Return these top-level sections in order:

1. `## Paper ranking`
2. `## At a glance`, using the exact five-bullet linked overview
3. `## How it relates to your work`
4. `## Analysis`, containing every shared core subsection above in the specified order

Under `## How it relates to your work`, give 2-3 short bullets before the analysis:

- Connect only to supplied non-literature research notes, citing each concrete connection with its vault-relative wikilink.
- Include ideas the paper may spur now, not merely descriptions of overlap. Label speculative ideas as hypotheses.
- Prefer one bullet that combines the connection and resulting idea when that is clearer.
- If no meaningful connection exists, say so briefly rather than inventing one; a broadly relevant idea is acceptable only when identified as an inference.

Keep the prose compact, selective, and paper-focused. Target roughly 650-850 words for the entire response, including the ranking, linked overview, and personal relevance, and do not exceed roughly 900 words. Preserve the central architecture, methods, and decisive findings by cutting secondary experiments, routine details, generic caveats, and repetition first. Do not include `## Relevance to my work`, transfer-opportunity subsections, or follow-up actions in fast mode.

## Deep mode

Return these top-level sections in order:

1. `## Paper ranking`
2. `## At a glance`, using the exact five-bullet linked overview
3. `## Analysis`, containing every shared core subsection above in the specified order and with fuller treatment
4. `## Relevance to my work`, containing the subsections below

Keep the entire response roughly 900-1,200 words and do not exceed roughly 1,300 words. Do not add a generic follow-up section; useful adjacent ideas belong under `### Directions I may not have considered`.

## Relevance to my work

### Direct connections

Connect the paper to documented research interests or active work. Cite every Obsidian-derived claim with a vault-relative wikilink. Only connect to work that has real relations. If no work is related, say `No connections found across X pages`, where X is the number of pages examined.

### Productive tensions

Identify disagreements, boundary conditions, or assumptions that conflict with the supplied context. If none are evident, say so.

### Transfer opportunities

Identify methods, measures, datasets, system patterns, or evaluation approaches that could transfer to the user's work.

### Directions I may not have considered

Offer 2-5 evidence-bounded adjacent directions relevant to the user when possible, otherwise broadly relevant directions. Explain why each follows from the paper plus the supplied context, and label speculative proposals as hypotheses.
