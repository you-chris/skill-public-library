---
name: academic-update
description: "One command to bring the user's CV, resume, and website up to date together: runs cv-update (refs.bib, other CV sections, OpenAlex check for new papers, rebuild PDFs) and then site-sync (copy PDFs + bib to the website, propose news, rebuild, preview), with a single review before committing and pushing both repos. Trigger: /academic-update, \"update my CV and website\", \"I have a new paper, update everything\", \"sync CV and site\"."
allowed-tools: Bash, Read, Write, Edit, Grep, Glob, Skill
created: 2026-09-27
updated: 2026-12-10
model: opus
---

# academic-update: CV → website in one pass

Runs the two skills in order. Each keeps its own rules; this skill only sequences them and
merges the review step so the user approves once. Repo paths and the site URL come from the `personal.md` files of `cv-update` and `site-sync` (read both first).

1. **cv-update**: follow `~/.claude/skills/cv-update/SKILL.md` steps 1–5.
   - Include the OpenAlex `check` unless the user said exactly what changed and asked to skip it.
   - Confirm any new or updated publications with the user before editing `refs.bib`.
2. **site-sync**: follow `~/.claude/skills/site-sync/SKILL.md` steps 1–5.
   - Propose news items for whatever step 1 added (published/accepted papers, talks, awards) and confirm them.
3. **One combined review.** Show:
   - LaTeX repo: `git -C <CV repo> status --short` + a summary of CV/resume changes (page counts).
   - Website repo: `git -C <site repo> status --short` + desktop and phone screenshots of changed pages.
   Ask: commit and push both? (Yes / only CV / only site / not yet.)
4. **On approval**, commit and push the LaTeX repo first, then the website:
   ```bash
   cd <CV repo> && git add -A CV && git commit -m "CV: <summary>" && git push
   cd <site repo> && git add -A && git commit -m "Site: <summary>" && git push
   ```
   Then check the site serves the update (`curl -s <site URL> | grep -c "<new title fragment>"`).

If the user only mentions the website (news, a project, a page) with no CV change, run site-sync alone.
If they only mention the CV and don't want the site touched, run cv-update alone.
