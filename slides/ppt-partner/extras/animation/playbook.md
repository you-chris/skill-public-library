# Animation playbook

Each theme is a **deck-wide motion language**: one core move that repeats across slide types, so the motion reads as the deck's identity rather than a pile of effects. A deck uses at most one theme. Themes adapted from Buck PPT's PowerPoint tutorials on YouTube.

## What we've learned
- **Rare beats frequent.** A cinematic move used on every section stops feeling cinematic. One reviewer's verdict on a ring on every section: "we way overused the circle animation."
- **Plan motion from the pitch.** Adding motion to a finished, white, diagram-heavy deck didn't give the feel of the tutorials. Those depend on full-bleed images, a dark palette and slides designed around the move. Ask the user what "cinematic" should look like before building.
- **Checking:** a PNG render shows only each slide's end state. Check the slide XML and the end states, then play it once in PowerPoint. Export a video only if the user asks.

## The engine
Every theme runs on one move. Build the finished slide and duplicate it. On the first copy, move the pieces off-frame or into their "before" state. Put a Morph transition on the second copy. In code: the same shape names on both slides (`named()`; a `!!` prefix forces Morph to pair them) plus `add_morph()`.

## Themes, best first
| Theme | Core move | Best for |
|---|---|---|
| Split reveal | A solid slide tears open along a brush-stroke seam and an image shows through the gap (`seam`, `split_pieces`) | Title and section breaks |
| Spotlight ring | A dimming donut covers one figure; its hole steps from item to item while the caption swaps (`spotlight`, `spotlight_open`) | Stepping through one overview figure, at most 6-8 stops |
| Lens push-through | The scene seen through a round window scales past the camera until it fills the slide | Title into the first content slide; one "zoom into the system" moment |
| Text behind the subject | A big word rises and settles behind a foreground object; layer order is the trick | Section dividers with one hero object |
| Camera across one map | One big world, each slide a camera position; the leg just travelled draws itself (`polyline`, `bezier`, `wipe_in`, `curve`) | Data paths, patient journeys, agent pipelines |
| Word window | A black slide with one word cut out, a picture panning inside the letters (`path`, `animate`) | One opening slide |

**Smaller moves:** a soft gradient scrim keeps text readable over a busy image (`gradient`); captions slide in from off-frame instead of popping (pick one direction per deck); scaling a photo 10-20% under Morph makes a static scene breathe.

## Gotchas
- **Morph between unrelated slides warps look-alike shapes into each other, even with unique names.** Use Morph only between slides that share content. Into or out of a different slide, use `add_fade()` plus a scale animation (`scale_about`, `grow`).
- Morph between two text boxes with the same name but different text crossfades the words. Use `mode="byWord"` or `"byChar"` when the words should travel.
- Hyperlinks draw in the theme's link blue and ignore the run color; `link()` fixes that.
- Arch text warps ride above the box and shrink the word; `warp()` uses `textInflateTop` and turns auto-fit off.
- Drifts and pans should run at constant speed: `path(..., smooth=False)` is the default.
- A shape with an entrance effect stays hidden during the Morph into its slide, then plays, so an arc can wipe in after the camera arrives with no flash.
- Photo cutouts (a person without their background) can't be made in code; the user supplies the PNG. Never use real patient photos.
