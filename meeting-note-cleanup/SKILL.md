---
name: meeting-note-cleanup
description: "Rewrite a raw, stream-of-consciousness meeting/seminar note into a clean, organized version in place — restructures headings and bullets, turns [Thought]-style personal asides into a distinct callout, links related material already in the vault (and any explicitly cited papers that have a note in the vault's paper folder), adds a closing Ideas & Connections section, and preserves the untouched original verbatim in a collapsed callout at the bottom. Idempotent — re-running re-derives from the preserved original, never double-wraps. Trigger: /meeting-note-cleanup <path>, \"clean up this meeting note\", \"reformat/tidy up these notes\", \"neaten up my seminar notes\"."
allowed-tools: Read, Grep, Glob, Edit, Write, Skill
created: 2026-08-26
updated: 2026-09-02
model: sonnet
---

# meeting-note-cleanup — raw notes → organized note, original preserved

Standalone skill (lives in `~/.claude/skills/`, not tied to any plugin). Edit its files directly.

If `personal.md` exists in this skill's folder, read it first: it names the vault folders used below. Without it, ask the user once where their paper notes live (or skip paper linking), and search the whole vault for related notes.

Runs two ways: manually via `/meeting-note-cleanup <path>` (or natural language) in a chat session, and headlessly (for example from an Obsidian command that runs `claude -p`). Same recipe either way. When invoked headlessly you will not get a chance to ask clarifying questions; make reasonable calls and proceed.

## Input

A path to a note (relative to the vault root, or absolute). If no path is
given and the surrounding conversation clearly names one note, use that one.
If it's ambiguous, ask.

## Idempotency guard — check this first

Read the target file. If it already contains a line matching
`> [!note]- Original Notes` (a collapsed Obsidian callout), the note has
already been cleaned once:

- Treat the content **inside that callout** as the authoritative raw source
  to re-derive the cleaned section from (it may have been hand-edited since
  the last run — that's fine, re-derive from what's there now).
- Discard/replace everything above the callout; do not create a second
  callout or nest one inside another.
- Everything below applies the same way, just sourced from the callout
  instead of the whole file.

## What "clean" means here

This is **not** a rigid template. The shape should follow whatever structure
the raw notes already imply (they usually have their own headers/sections
from the talk itself) — don't force an unrelated structure onto them.

1. **Restructure, don't paraphrase away meaning.** Tidy bullet hierarchy,
   fix fragment/shorthand phrasing where the meaning is unambiguous from
   context, keep headings that mirror the talk's actual flow. Never invent
   a claim, number, citation, or attribution that isn't implied by the
   source text — if something is genuinely illegible/ambiguous, leave it
   as-is rather than guessing at content.
2. **Isolate the user's own commentary.** Raw notes mark the user's own
   asides with a literal `[Thought]` tag mixed into the speaker's content.
   Pull each of these out into its own callout so they read as clearly the
   user's voice, not the speaker's, e.g.:
   ```
   > [!quote]+ My thought
   > How can an agent forecast the outcome gain/pain before executing?
   ```
   Keep the callout right next to the point it was reacting to, not
   relocated elsewhere.
3. **Fill small, genuine gaps only.** A dangling clause or abbreviation
   that's obviously inferable from the surrounding sentence can be lightly
   completed. Do not add outside knowledge about the topic, the speaker, or
   the papers mentioned — you're clarifying what was written, not
   supplementing it with research.

## Linking related material

- **Citations/papers**: if the notes name an author+year (e.g. "Reverberi
  et al. 2022") or an explicit paper title, `Glob` the vault's paper-notes
  folder for a filename matching that author/year/title (a citekey-style
  name such as `wolczynski2024valueaiadvice.md`). If found, turn the mention
  into a `[[wikilink]]` to that file (link text can stay the natural
  in-sentence phrasing, e.g. `[[wolczynski2024valueaiadvice|Wolczynski et al. 2024]]`).
  Do **not** otherwise browse or topic-match against this folder: papers
  in the vault are things the user has read, not necessarily active work,
  so don't link one in just because it's thematically similar.
- **Everything else** in the vault (projects, research notes, resources,
  inbox, logistics): `Grep`/`Glob` for notes that are genuinely
  related to what's discussed — an ongoing project this connects to, a prior
  meeting on the same thread, a research idea it bears on. Link with
  `[[wikilinks]]` inline where it's natural, or in the closing section
  below. Be selective — a handful of real connections beats a wall of
  tenuous ones.

## Closing section

End the cleaned portion (before the original-notes callout) with:

```
## Ideas & Connections
```

List: open questions worth thinking about further (these can draw on the
`[Thought]` asides), and links to related ongoing research/projects/ideas
elsewhere in the vault that this connects to. Skip it entirely if there's
truly nothing — don't pad it.

## Preserving the original

At the very bottom of the file, append the complete original note content
verbatim (unedited, not even whitespace-normalized), blockquoted inside a
collapsed callout:

```
> [!note]- Original Notes
> <original line 1>
> <original line 2>
> ...
```

Blank lines in the original still need the `>` prefix (just `>` alone) to
stay inside the callout.

## Output

No frontmatter, no `# Title` line if the vault's meeting notes use the
filename as the title (the transcript-note skill's convention too). Write the
result back to the same file with `Edit`/`Write`. Don't create a new file
or rename the original.

When done, state in one line what changed (structure, notable links added,
whether an Ideas & Connections section was added) — no need to reproduce
the whole note back in chat.

## No hand-off

Don't chain into another skill. If `personal.md` describes a nightly job that picks up changed notes, that is how project state gets updated.
