#!/usr/bin/env bash
# archive-transcript.sh — atomically write a raw transcript verbatim into a
# raw-transcripts folder (outside the vault, not in git) before Claude drafts a
# summary note from it.
#
# Usage:
#   archive-transcript.sh <slug>                 < transcript-content
#   archive-transcript.sh <slug> <source-file>   [--source-name <label>]
#
# Behavior:
#   1. validate slug (2-6 lowercase hyphenated tokens)
#   2. resolve today's date + this-moment HHMM (for a chronological filename)
#   3. write content to
#      $RAW_TRANSCRIPTS_DIR/<YYYY-MM-DD>-<HHMM>-<slug>-raw.md
#      with a tiny frontmatter block (captured, source)
#   4. print the absolute path on the last line
#
# No git commit/push here, and nothing is written inside the vault. This
# script only ever writes inside the raw-transcripts folder.
#
# Folder: $RAW_TRANSCRIPTS_DIR, else $OBSIDIAN_RESOURCES/Raw Transcripts (older
# setups), else ~/Documents/Raw Transcripts.

set -euo pipefail

if [ -n "${RAW_TRANSCRIPTS_DIR:-}" ]; then
    RAW_ROOT="$RAW_TRANSCRIPTS_DIR"
elif [ -n "${OBSIDIAN_RESOURCES:-}" ]; then
    RAW_ROOT="$OBSIDIAN_RESOURCES/Raw Transcripts"
else
    RAW_ROOT="$HOME/Documents/Raw Transcripts"
fi

usage() {
    echo "Usage: $0 <slug> [source-file] [--source-name <label>]   (or pipe content via stdin)" >&2
    exit 2
}

[ $# -ge 1 ] || usage
SLUG="$1"; shift || true

SRC_FILE=""
SOURCE_NAME=""
if [ $# -gt 0 ] && [ "$1" != "--source-name" ]; then
    SRC_FILE="$1"
    SOURCE_NAME="$(basename -- "$1")"
    shift
fi
if [ "${1:-}" = "--source-name" ]; then
    SOURCE_NAME="${2:?--source-name needs a value}"
    shift 2
fi

if ! [[ "$SLUG" =~ ^[a-z0-9]+(-[a-z0-9]+){1,5}$ ]]; then
    echo "✗ slug must be 2-6 hyphenated lowercase tokens, got: $SLUG" >&2
    exit 2
fi

DATE=$(date +%Y-%m-%d)
HHMM=$(date +%H%M)
CAPTURED=$(date +%Y-%m-%dT%H:%M)

mkdir -p "$RAW_ROOT"
OUT="$RAW_ROOT/${DATE}-${HHMM}-${SLUG}-raw.md"

if [ -e "$OUT" ]; then
    echo "✗ $OUT already exists. Pick a different slug or retry a minute later." >&2
    exit 1
fi

TMP="$OUT.tmp.$$"
{
    echo "---"
    echo "captured: $CAPTURED"
    if [ -n "$SOURCE_NAME" ]; then
        echo "source: $SOURCE_NAME"
    fi
    echo "---"
    echo
    if [ -n "$SRC_FILE" ]; then cat "$SRC_FILE"; else cat; fi
} > "$TMP"
mv "$TMP" "$OUT"

echo "✓ archived raw transcript ($(wc -l <"$OUT" | tr -d ' ') lines)"
echo "$OUT"
