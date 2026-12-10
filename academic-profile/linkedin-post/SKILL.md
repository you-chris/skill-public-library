---
name: linkedin-post
description: "Draft a LinkedIn post announcing something the user just added to their website: a talk, a new paper, a news milestone, a project. Reads what changed on the site (or a source the user names: a deck, a paper, a note), pulls concrete specifics from it, picks a photo or two (a slide, a demo still), writes the post in the user's voice, runs the stop-slop pass, saves the draft, and shows it in a mock LinkedIn feed (Web / Mobile toggle, photo slideshow). Never posts. Trigger: /linkedin-post, \"write a LinkedIn post\", \"LinkedIn post for this\", \"announce this on LinkedIn\", or right after site-sync publishes a news item."
allowed-tools: Bash, Read, Write, Grep, Glob, Skill
created: 2026-10-05
updated: 2026-12-10
---

# linkedin-post: website update to LinkedIn draft

Needs the `stop-slop` plugin skill for the writing pass (Step 4), and Pillow for the slideshow PDF (`pip install -r requirements.txt`). First time: follow `SETUP.md`.

## Settings

If `personal.md` exists in this skill's folder, read it first: it gives the user's voice, the site repo, where drafts go and extra guardrails. `bin/preview.py` reads the name, headline, headshot and notes folder from `personal-config.json` (else `config.example.json`). Where nothing is set:

| Setting | Default |
|---|---|
| Site repo | the user's website repo (see `site-sync`); ask if unknown |
| Drafts folder | `LinkedIn Posts/` in the user's notes folder: `<drafts folder>/<YYYY-MM-DD> <slug>.md` |
| Voice | first person, plain, the user talking to colleagues |

## 1. Find what to announce

In order, use the first that applies:
1. The user names a source (deck, paper, PDF, note, URL). Use it.
2. The site's latest change: `git -C <site> log -3 --stat` and `git -C <site> diff HEAD~1 -- data/`. A new `[[news]]` item, a new project in `data/projects.toml`, or a new bib entry is the thing to announce.
3. Neither is clear: ask with a short multiple-choice list of the last few site changes.

The post links to the site page that holds it (`news.html`, `publications.html`, `projects.html`). If the thing isn't on the site yet, say so and offer `site-sync` first; draft anyway with a `[link]` placeholder.

## 2. Pull specifics

A post lives on two or three concrete details. Get them from the source, not from memory:
- **Talk / deck:** find the newest version first (sort by modified time; versioned names like `deck v25.pptx`), then read the slide text and speaker notes with python-pptx (`PYTHONIOENCODING=utf-8`). Take the one-sentence thesis, one or two numbers, and one memorable image or demo.
- **Paper:** the bib entry (title, venue, coauthors) plus the abstract or the user's own note on the paper. Take the finding in plain words.
- **Milestone / project:** the news item text plus the note behind it.

Every number or claim in the post must trace to the source. Don't invent results, audience size, or reactions.

**Photos.** Posts with an image get far more reach, so pick one or two by default (the user may name them):
- **Deck:** the most striking slide, usually the title slide if it has a big visual, or a demo slide. Export it from the final deck at LinkedIn's size (on Windows, PowerPoint COM: `$p.Slides.Item(N).Export("<path>", "PNG", 2400, 1350)`, `New-Object -ComObject PowerPoint.Application`, open read-only; elsewhere export with LibreOffice or the user's tool). Look at the export before using it.
- **Video / demo:** a still from the talk folder's assets (an app screenshot), or a frame grabbed from the video.
- Save each into the drafts folder as `<draft name> - photo.png`, `... - photo 2.png`. Put them in the draft's frontmatter as `photos:` (a list of `[[notes-folder-relative links]]`, in post order).
- Check every image for what the guardrails rule out (internal deadlines, budgets, patient data, colleague details). Flag it in Notes and in chat; the user decides. When the post has two or more photos, say which picture is which in the text ("The first picture is...").

## 3. Draft

Default style is LinkedIn-native: emoji-led lines, short paragraphs with blank lines between, plain text since LinkedIn shows no markdown. About 150 to 250 words. Go plain (no emoji) only if the user asks.

1. **Hook line** with an emoji: the most surprising specific, usually a number or a contrast in the source (for example "🧠 My research notes went from 74 to 620 in six weeks. Claude wrote most of them."). It's the only line people see before "see more", so it leads with the special thing, not the event.
2. **What happened**, with the venue or journal named, ending with 👇 when a list follows.
3. **The point** in one or two sentences, in plain language.
4. **An emoji bullet list** (one emoji per line, 3 to 5 lines) of concrete specifics: what it does, numbers, what the audience saw.
5. **✨ The special part**: one short paragraph on what makes this different from similar work. Find it in the source (a number that surprises, a design choice, a result); say what it is in the draft's Notes so the user can swap it.
6. **🎮/🎉 A human touch** if the source has one (a demo, a fun example, a thank-you), then **🏛️ what's next** if there is a next step.
7. **Credit** to coauthors or colleagues by name for papers; for talks, credit by name only if the user confirms they're fine being named publicly. Offer @-tags as a list for the user to add themselves.
8. **Link** (`Slides 👉`, `Paper 👉`, ...), then a **💬 closing question** inviting replies.
9. **Four or five hashtags**, at the end.

Voice: first person, the user talking to colleagues (`personal.md` may say more). No "excited to share" or "thrilled to announce"; the hook carries the energy.

## 4. Stop-slop pass

Invoke the `stop-slop` skill (a plugin skill: install the stop-slop plugin) and apply it to the prose lines (emoji, bullets and hashtags are the format, leave them): no em dashes, no adverbs, no "not X, it's Y" contrasts, no "here's" openers, no Wh- sentence starters, two-item lists over three, active voice. Score it on stop-slop's five dimensions; below 35/50, revise before showing. Don't narrate the pass.

## 5. Save and show

Write the draft to `<drafts folder>/<date> <slug>.md` with frontmatter (`source:`, `site_link:`, `photos:`, `status: draft`), the post in a fenced block, then a short `## Notes` section: the photos and where each came from, suggested tags, and any claim the user should double-check. Show the post in chat in a plain code block so they can copy it.

Then render the LinkedIn preview and show it:
```bash
python "<skill folder>/bin/preview.py" "<draft.md>"
```
It writes `<temp>/linkedin-preview/<draft>.html`, a mock LinkedIn page with the post placed in the feed, the photos and headshot built in so the file opens on its own:
- **Web:** LinkedIn's top nav, then three centered columns (profile card, the feed, LinkedIn News), a "Start a post" box above the post and blurred filler posts below it.
- **Mobile:** a phone frame with status bar, search bar, the post, blurred filler posts and the bottom tab bar.
- A pill at the bottom toggles Web / Mobile and shows the character count against the 3,000 limit. The post is collapsed at LinkedIn's 3-line "…more" cutoff (click to expand); two or more photos show as a slideshow with arrows and a "1 / 2" counter. Add `#mobile` to the URL to open in the phone view.

Open it by serving that folder (`python -m http.server 8766 --bind 127.0.0.1`, background) and navigating to it in a browser pane, or open the file in the default browser. If a pane can't draw, screenshot it with headless Edge or Chrome (`--headless=new --window-size=1300,850 --screenshot=<png> <url>`, and `<url>#mobile` at 1000x980). Check the collapsed view in both: the hook must make sense on its own before "…more". Stop the server when done.

With two or more photos, also build the slideshow PDF:
```bash
python "<skill folder>/bin/carousel.py" "<draft.md>"
```
It writes `<draft> - carousel.pdf` beside the draft, one 16:9 page per photo. Tell the user to post it with LinkedIn's **Add a document** (it asks for a title) to get the swipeable slideshow; uploading the PNGs with **Add media** gives a side-by-side grid instead. Give them links to the PDF and the photos.

Offer one alternative only if asked (shorter, or a different opening).

## Guardrails
- Never post, schedule, or open LinkedIn. The user posts it themselves.
- No patient data, unpublished results, internal budgets, or colleague details beyond name and role.
- Only commit the drafts folder when the user asks.
