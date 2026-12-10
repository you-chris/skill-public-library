---
name: transcript-note
description: "Use when the user has a conversation/meeting transcript already in hand — pasted into chat, or a file (.vtt/.docx/.txt/.md export from Teams, Zoom, Otter, etc.) — and wants either (a) a light Obsidian note for themselves: broad-summary points up top, specifics collapsed underneath, takeaways ONLY if there are real ones, or (b) a condensed one-page .docx brief for someone who was not in the room: short summary, key points, next steps only. Full-note mode files into the right type folder under the meetings folder (1-1s, team, talks, a project, or a new type as needed); brief mode files to a briefs folder. Always reports back the exact path(s). Trigger (full note): /transcript-note, \"summarize this transcript\", \"here's a meeting transcript\", \"transcript to note\", \"turn this transcript into a note\". Trigger (brief): \"director brief\", \"one-pager for my director\", \"faculty brief\", \"brief for <name>\", a --brief flag."
allowed-tools: Bash, Read, Write, Edit, Grep, Glob, Skill
metadata:
  created: "2026-08-21"
  updated: "2026-12-10"
model: sonnet
---

# transcript-note — transcript → light note → filed in the vault

Standalone skill (lives in `~/.claude/skills/`, not tied to any plugin). Edit its files directly; a new session picks up the change.

## Settings

If `personal.md` exists in this skill's folder, read it first: it sets the values below and may add rules of its own. Where nothing is set, use these defaults (and say which you used in the report):

| Setting | Default |
|---|---|
| Meetings folder | `Meetings/` in the vault |
| Type folders | the existing subfolders of the meetings folder, routed by what fits (Step 3) |
| Briefs folder | `<meetings folder>/Briefs/` |
| Clean-transcript folder | `<meetings folder>/Transcripts/` (add it to `.gitignore` if the vault is in git) |
| Raw transcripts folder | `~/Documents/Raw Transcripts` (outside the vault; the archive script reads `RAW_TRANSCRIPTS_DIR`) |
| People list | none: spell speaker names the way the meeting title and the user's notes do |

## Recording consent

This skill turns transcripts into notes; it does not record anyone. If the transcript came from a recording you or a tool made, make sure everyone in the conversation knew and agreed to be recorded. Laws differ by place (some require every party's consent), and workplaces, schools and clinics often have their own rules. Check before you record, and don't file or share a transcript of a conversation that shouldn't have been recorded. If the user mentions recording something sensitive, remind them once.

## What this skill does

You already have a transcript (pasted, or exported from somewhere). This skill archives it verbatim, then produces one of two very different outputs depending on mode, and always tells you exactly where the result landed.

**Full note mode** (default) is for the user: a light Obsidian note filed into the vault, written in their own working shorthand, with the full transcript preserved alongside it.

**Brief mode** is for someone else: a director or colleague who wasn't in the room, has a minute to read, and needs the headline and the action items, not working notes. Output is a one-page `.docx`, not a vault markdown note.

Full note mode is **not** a rigid three-section template generator. Summary / Key Details / Takeaways are the *default shape*, not a contract. Skip a section that has nothing real to say, especially Takeaways. A five-minute check-in might just be two sentences with no headers at all. Match the vault's real voice: look at two or three existing meeting notes first. If they have no YAML frontmatter and no `# Title` line (the filename is the title), don't invent structure the vault doesn't already use.

## Step -1 — determine mode

Default is **full note mode**. Switch to **brief mode** only on an explicit cue: a `--brief` flag, or phrasing like "director brief," "one-pager for [name]," "faculty brief," "brief for [name]." If it's ambiguous whether the user wants the personal note or the brief, ask rather than guessing: the two outputs serve different audiences.

The two modes share Step 0 (get the transcript) and Step 1 (archive verbatim). They diverge at Step 2 (draft) and Step 3 (file it).

## Step 0 — get the transcript

1. **Pasted in chat.** Use the text as-is.
2. **A file path.** Read it, then normalize by extension:
   - `.vtt` → run `scripts/clean-vtt.py <file>` to strip cue timestamps/indices and merge consecutive same-speaker turns into plain `Speaker: text` dialogue.
   - `.docx` → use the `anthropic-skills:docx` skill to extract the text first, then treat it like plain text.
   - `.txt` / `.md` → use as-is.
   - **Recorder output** with one line per speech segment and generic speaker labels (`SPEAKER_01`): merge consecutive same-speaker lines into `Speaker: text` turns and map each label to a real name wherever the conversation makes it clear (people addressing each other, titles). Leave a label as-is, or mark it "(ASR)", when you can't tell. Names in the meeting title (the filename) and any attendees the user lists in their notes were in the meeting, so use them as candidates. Spell every name the way the people list in `personal.md` does, if there is one, never from the transcript's spelling. A first name alone is fine for regulars. If `personal.md` describes a specific recorder's format, follow that.

     A transcript can end with appended sections that are not dialogue (the user's typed notes, questions they asked Claude live). Split them off before cleaning. Neither goes into the cleaned transcript or helps identify speakers. The user's own notes are the most reliable record of what mattered: pull the relevant parts into the note's "My notes" callout (Step 2). Questions asked of Claude show what the user cared about, so let them steer the note's coverage; never copy the Q&A in, and never treat Claude's live answers as a source.

Either way, end this step with one block of clean transcript text and a short slug (2–4 lowercase hyphenated words for the topic/participants, e.g. `advisor-1-1`, `onboarding-sam`).

## Step 1 — archive the raw transcript verbatim

Always archive before summarizing, in case the summary misses something.

**Raw transcripts live outside the vault**, in the raw transcripts folder from Settings. That folder is not in git, and nothing indexes it. Never write a raw transcript into the vault.

If `personal.md` says a recorder already saves transcripts straight into that folder, a transcript you were handed from there **is** the raw archive: use it as-is and don't run the script, which would write a second copy. Mention the raw file in the note as plain text (its filename without `.md`), never as a `[[wikilink]]`: it isn't in the vault, so a wikilink would be dead and clicking it would create an empty note.

Everything else (pasted text, Teams/Zoom exports) goes through the archive script:

```bash
RAW_TRANSCRIPTS_DIR="<raw transcripts folder>" "<skill folder>/scripts/archive-transcript.sh" <slug> < transcript.txt
# or, from a file you already have on disk:
RAW_TRANSCRIPTS_DIR="<raw transcripts folder>" "<skill folder>/scripts/archive-transcript.sh" <slug> <path/to/exported-transcript> --source-name teams-export.vtt
```

It writes `<raw folder>/<YYYY-MM-DD>-<HHMM>-<slug>-raw.md` and prints the path on its last line. Keep that path: you'll name it in the note (full note mode) or cite it in your report (brief mode), and report it in Step 4.

**Skip re-archiving if you already have a raw archive for this exact transcript from earlier in the same session** (for example you ran full note mode first and are now also asked for a brief): reuse that path.

## Step 2 — draft the output

Full note mode and brief mode produce genuinely different documents. Pick the subsection for your mode.

### Step 2, full note mode — draft the note

Broad-summary/collapsed-detail shape, used flexibly, not as a rigid contract:

```markdown
## Summary
- 2-4 bullets, the highest-level view: what this was, what happened, where
  it landed. This is the part that stays visible without a click — it should
  be readable as the whole story at a skim.

> [!note]- <Theme 1 — e.g. the topic/person's name, or a natural section of
> the conversation>
> - Specifics: decisions, numbers, names, dates, concrete detail. Bullets,
>   not prose. This is where the length lives, collapsed by default.

> [!note]- <Theme 2, if the conversation genuinely had a second distinct
> topic — don't force a split that isn't there>
> - ...

> [!note]- My notes
> Only when the transcript came with the user's own typed notes. The relevant
> parts, not a copy: keep links, names, numbers and dates exactly as typed,
> and summarize long pasted text (a document, an email) to its key points.
> Drop what's already said better in the themes above, and drop stray or
> half-typed lines. Skip the callout if nothing relevant is left.

> [!todo]- Takeaways / follow-ups
> Only if there's something genuinely worth flagging back to yourself later —
> a decision that changes a plan, an open question, a follow-up. If nothing
> qualifies, drop this whole callout. Don't manufacture a takeaway to fill it.

---
Raw transcript: `<raw archive filename, no path>`

*Full cleaned transcript (local only; open it when more detail is needed):* [[<clean-transcript folder>/<the note's type folder>/<note filename, no .md>|Full transcript]]
```

Style rules (match the real vault, not a generic template):
- No YAML frontmatter, no `# Title` heading if the vault's notes have none: the filename carries the title.
- Short and scannable, like the user's own notes read (look at any existing meeting note for tone).
- **Summary stays flat and visible; everything else collapses.** Use one `[!note]-` callout per natural theme rather than a single catch-all "Key Details": group by theme, not arbitrary chunking. A short check-in doesn't need this at all: two plain sentences and no callouts is still correct when there's nothing to collapse. The trailing `-` on `[!note]-` / `[!todo]-` is what makes a callout start collapsed. Don't drop it.
- The `Raw transcript:` line at the bottom is the one constant. Always include it (plain text, no wikilink) so the source file is easy to find.
- **The cleaned transcript never goes in the note.** A full dialogue bloats it and, in a git-backed vault, would be pushed. Instead write the plain `Speaker: text` dialogue (Step 0 output, after `clean-vtt.py` or docx extraction, before summarizing) to a sidecar file at `<clean-transcript folder>/<the note's folder under the meetings folder>/<the note's filename>`. A note outside the meetings folder uses its own folder name there. The sidecar sits inside the vault so the user can open it in Obsidian and the note's wikilink resolves, but it should be gitignored and excluded from any vault search index. Shape:

  ```
  ---
  source_note: "<vault-relative note path>"
  extracted: <YYYY-MM-DD>
  ---

  ## Full transcript (cleaned)

  Speaker: text

  Speaker: text
  ```

  Then end the note with the one-line pointer from the template above. Skip the sidecar only if there's no real dialogue to keep (for example a pasted handful of bullet notes, not turn-by-turn speech).

### Notes-first ordering when a prep/agenda already exists

If the target file already has content when this step starts (most often a pre-meeting agenda drafted earlier the same day), the transcript-derived notes are the point of the file now. They go **at the top**, in the shape above. Move the pre-existing content to the very bottom of the file, below the raw-transcript line and the transcript pointer, wrapped in its own collapsed callout:

```
> [!todo]- Agenda: <original heading text>
> <original agenda content, each line prefixed with `> `>
```

Never discard the pre-existing content: it's a real record of what was planned, useful in hindsight. The rule is general: notes on top, plan collapsed below, whatever the pre-existing content is.

### Step 2, brief mode — draft the one-pager

The audience is someone who wasn't in the room and has about a minute. That reframes almost every choice full note mode makes:

- **No collapsed callouts, no raw transcript, no theme-by-theme breakdown.** This is a Word document read top to bottom in one pass, not an Obsidian note to skim and expand.
- **One page, full stop.** If the draft is running long, cut detail; don't shrink margins or font to force a fit. When in doubt, cut a Key Point before you cut anything from Next Steps.
- **Three sections only, always in this order, always fully visible:**

  1. **Summary**: 2–4 sentences of prose (not bullets): what the meeting was, what was discussed, where it landed. The entire "if you read nothing else" version.
  2. **Key Points**: 3–6 bullets max. Only what the reader needs: decisions made, numbers that matter, anything that changes a plan or needs their awareness. Drop process color, side conversation, and anything discussed-but-not-resolved unless it's a genuine decision point they need to weigh in on. **State the fact, not the resulting action**: if a fact directly implies a decision or follow-up that already appears in Next Steps, stop at the fact here and let Next Steps carry the ask. The same thing spelled out in both sections is duplication, not reinforcement.
  3. **Next Steps**: action items only, bulleted, each with an owner where the transcript makes one clear, and a date or timeframe if one was given. Skip this section entirely if there were no real action items; never manufacture one. (No separate "Takeaways" section in brief mode: Next Steps covers that ground.) An "action item" includes a genuinely open design or direction question someone raised about what they'll do next, not just scheduling and admin commitments. Three rules for building and ordering them:
     - **Owner attribution: trace who actually acts, not who was talking.** When the transcript has someone else on the hook (they missed an email, dropped a ball, own the follow-up by role), attribute the item to them, even if a different person is narrating it. Don't default to the person whose voice carries the passage.
     - **Order by audience, not by chronology.** The reader's own commitments go first, then everyone else's, then the user's own items last, grouped together as their own cluster.
     - **The user's own cluster stays tight.** Compress harder here than for someone else's single ask. Prefer fewer, denser bullets over one bullet per small action if several items are really one thread.

- Give the document a clear title matching the meeting's topic (for example "Vaccination Project — Update for the Directors"), styled as plain professional formatting: a bold heading per section, no title page, no elaborate theming.
- Build the actual file with the `anthropic-skills:docx` skill: hand it this three-section content and the title; don't hand-roll `.docx` XML. If `require('docx')` fails, run `npm install docx` in the working directory and retry. On Windows the skill's `soffice.py` render-verification helper can fail (`AttributeError: module 'socket' has no attribute 'AF_UNIX'`). If it does, skip visual verification, sanity-check the content with `pandoc -t markdown`, and say explicitly in your report that the one-page fit wasn't visually confirmed.

## Step 3 — decide destination folder + filename

Full note mode and brief mode file to different places. Pick the subsection for your mode.

### Step 3, full note mode

The meetings folder is organized into subfolders **by type**, not one flat pile. Route into the one that fits, using the vault's real folders (`personal.md` may give a table). Typical types: 1:1s, a project's meetings, talks or seminars attended, whole-team meetings; admin, HR and onboarding meetings go wherever the vault keeps logistics. When a meeting doesn't fit an existing type but is clearly research-related, create a new type subfolder rather than forcing a poor fit; the taxonomy is meant to grow. Never park a note directly in the meetings folder, unsorted. If it's genuinely unclear, use the vault root.

Before creating a new file, **`Glob` the target subfolder** for an existing running note for this person or series (a standing `Meeting with <Person>.md` log is an ongoing thread, not a one-off). If one exists, **append** a new dated entry to it instead of creating a duplicate. If none exists, create a new file and match that subfolder's own filename convention by checking a sibling file rather than assuming one global format (commonly `(YYYY-MM-DD) Meeting with <Person>.md` or `(YYYY-MM-DD) <Topic>.md`; look before naming).

### Step 3, brief mode

Always files to the briefs folder from Settings: no type routing, since every brief has the same audience and shape. Create the folder on first use.

Filename: `(YYYY-MM-DD) <Topic> - Brief.docx`, where `<Topic>` matches how you'd name the equivalent full note. Unlike full note mode, **never append to an existing file**: each brief is a point-in-time leave-behind, so a second brief for the same series is a new dated file.

## Step 4 — report back

Always end with the relevant paths, vault-relative, so the user can jump straight there.

Full note mode:
```
✓ filed: Meetings/1-1s/Meeting with Sam.md (appended)
  raw:   Raw Transcripts/2026-08-21-1512-advisor-1-1-raw.md
  clean: Meetings/Transcripts/1-1s/Meeting with Sam.md
```

Brief mode:
```
✓ brief: Meetings/Briefs/(2026-09-09) Vaccination Project - Brief.docx
  raw:   Raw Transcripts/2026-09-09-1044-vaccination-workflow-meeting-raw.md
```

## Step 5 — no hand-off

Don't chain into another skill. If `personal.md` describes a nightly job that picks up changed notes, that is how project state gets updated.

## Unattended runs

When nothing is watching (a headless run started by a recorder or a script):
- Always use full note mode. Make the routing call yourself and never stop to ask. If it's genuinely ambiguous, pick the best-fit folder and say so in the report.
- Use Write/Edit for files and python for scripts. If Bash is restricted, the archive script may not be available; write the raw archive with Write.
- Don't commit or push.

## Files

```
scripts/clean-vtt.py           WEBVTT → plain "Speaker: text" dialogue
scripts/archive-transcript.sh  raw archive writer (slug-validated, atomic write)
```
