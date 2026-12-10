# Setting up the Meeting Recorder

Copy `config.example.json` to `personal-config.json` (never shared) and fill in only what you want. Paths may
start with `~`. Everything is optional.

| Key | What it does |
|---|---|
| `userName` | Your name in the companion prompt, the notes heading and the in-person transcript note. Empty = "the user". |
| `mentionNames` | Words that count as someone saying your name, for the highlight (list the spellings Whisper produces, e.g. `["sam", "sammy"]`). |
| `vaultRoot` | A notes folder (an Obsidian vault, say) the companion may read and the auto note runs in. Empty = none. |
| `rawTranscriptsDir` | Where finished transcripts are copied. Empty = they stay in `recordings\`. Keep it outside any git repo. |
| `autoNote` | `true` starts `claude -p "/transcript-note <file>"` after each copy. Needs `vaultRoot`, `rawTranscriptsDir`, Claude Code and the `transcript-note` skill. |
| `autoNoteExtraDirs` | Extra folders that run may read (defaults to `rawTranscriptsDir`). |
| `contextsFolder` | Folder inside `vaultRoot` with one note per project; the first question also gets the key sections of the project the meeting name points at. |
| `projectAliases` | `{"<note name>": ["words in a meeting title", ...]}` so a meeting title finds its project note. |
| `preloadSections` | Which `## headings` of those notes to preload. |
| `jargonHint` | Names Whisper tends to mishear, told to the companion, e.g. `"ProjectX, TeamY"`. |
| `peopleFile`, `rosterFile` | A note (people under a `## People` heading, names in bold) and a table (first column) whose names are passed to Whisper. `peopleFile` is relative to `vaultRoot`. |
| `notesTag` | XML tag the companion sees your notes in. |
| `companionPromptFile` | The companion's system prompt (placeholders `{{NAME}}`, `{{JARGON}}`, `{{NOTES_TAG}}`, `{{VAULT_HELP}}`). |

Personal word lists: copy `vocab.example.txt`, `vocab_exclude.example.txt` and `fixes.example.txt` to
`personal-vocab.txt`, `personal-vocab_exclude.txt` and `personal-fixes.txt`. Files starting with `personal` are
yours and are never published with this repo. `hf_token.txt` and `recordings\` should stay out of git too.
