#!/usr/bin/env python3
"""clean-vtt.py — turn a WEBVTT transcript export (Teams/Zoom/Otter, etc.)
into plain "Speaker: text" dialogue on stdout.

Usage:
    clean-vtt.py <file.vtt>
    cat file.vtt | clean-vtt.py -

Strips the WEBVTT header, cue-index lines, and timestamp lines
(00:00:01.000 --> 00:00:04.000 ...). Unwraps Teams-style <v Speaker>text</v>
cue text, or a leading "Speaker: text" line, into one line per turn. Merges
consecutive cues from the same speaker into a single line so the output
reads as dialogue, not a cue-by-cue transcript.
"""

import re
import sys

TIMESTAMP_RE = re.compile(r"^\d{2}:\d{2}:\d{2}[.,]\d{3}\s*-->\s*\d{2}:\d{2}:\d{2}[.,]\d{3}")
VOICE_TAG_RE = re.compile(r"<v\s+([^>]+)>(.*?)(</v>)?$", re.IGNORECASE)
SPEAKER_PREFIX_RE = re.compile(r"^([A-Za-z][\w .'-]{0,60}):\s+(.*)$")
TAG_RE = re.compile(r"</?[a-zA-Z][^>]*>")


def parse_cues(lines):
    """Yield (speaker_or_None, text) for each cue block.

    Cue identifiers vary by exporter — plain integers, or Teams-style
    "<meeting-guid>/<n>-<m>" — so rather than pattern-match the id, track
    position: any non-blank line seen before that block's timestamp line is
    the identifier (and possibly a NOTE line) and is always discarded.
    """
    speaker, text_parts = None, []
    seen_timestamp = False

    def flush():
        if text_parts:
            text = " ".join(t for t in text_parts if t).strip()
            if text:
                yield (speaker, text)

    for raw in lines:
        line = raw.rstrip("\n")
        if not line.strip():
            if text_parts:
                yield from flush()
            speaker, text_parts = None, []
            seen_timestamp = False
            continue
        if line.strip().upper().startswith("WEBVTT"):
            continue
        if TIMESTAMP_RE.match(line.strip()):
            seen_timestamp = True
            continue
        if not seen_timestamp:
            continue  # cue identifier / NOTE line before the timestamp — discard

        content = line.strip()
        m = VOICE_TAG_RE.match(content)
        if m:
            speaker = m.group(1).strip()
            content = TAG_RE.sub("", m.group(2)).strip()
        else:
            content = TAG_RE.sub("", content).strip()
            m2 = SPEAKER_PREFIX_RE.match(content)
            if m2:
                speaker = m2.group(1).strip()
                content = m2.group(2).strip()

        if content:
            text_parts.append(content)

    yield from flush()


def merge_consecutive(cues):
    merged = []
    for speaker, text in cues:
        if merged and merged[-1][0] == speaker:
            merged[-1] = (speaker, merged[-1][1] + " " + text)
        else:
            merged.append((speaker, text))
    return merged


def main():
    if len(sys.argv) != 2:
        print("Usage: clean-vtt.py <file.vtt|->", file=sys.stderr)
        return 2

    src = sys.argv[1]
    if src == "-":
        cues = list(parse_cues(sys.stdin))
    else:
        with open(src, encoding="utf-8", errors="replace") as fh:
            cues = list(parse_cues(fh))

    if not cues:
        print("✗ no dialogue found — is this really a .vtt transcript?", file=sys.stderr)
        return 1

    for speaker, text in merge_consecutive(cues):
        if speaker:
            print(f"{speaker}: {text}")
        else:
            print(text)

    return 0


if __name__ == "__main__":
    sys.exit(main())
