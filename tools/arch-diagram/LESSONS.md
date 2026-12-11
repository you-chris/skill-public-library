# arch-diagram: lessons

Read before writing a spec. Add one line when a diagram cost an extra round, with the fix.

- **Measure with the font that renders.** The first build measured Aptos but the browser fell back to a wider font, so labels spilled. The HTML now loads the exact font file the checker measures with.
- **One set of line breaks.** Browser and PowerPoint each wrapped text their own way and disagreed with the checker. The layout now decides every break and both outputs use those lines with wrapping off.
- **A label plus a loop note is three lines.** A two-line label with a loop note overflowed the box; the checker now requires a one-line label when there is a loop.
- **Long file names break after `_`.** `audit_packet.py` is wider than a 7-stage column; it breaks as `audit_` / `packet.py` instead of being renamed.
- **The legend follows the last row**, so a 3-row diagram has no empty band above it.
- **Draw from a written plan.** A diagram drawn from memory drifts from the plan it illustrates; list the stages from the document first.
- **A pipeline isn't an architecture.** Reviewers wanted to see what each part is and what it needs, not only the order. The system layout puts both on one page: stages across, workers inside each stage, bands for who and where.
- **Plain words on the box, file names in the detail.** Boxes titled `route.py` or `audit_packet.py` told the reader nothing; "Pick the review level" with the script named on click reads at a glance.
- **Don't stack helpers in one column, and don't fan arrows out of one box.** A tall helper column with elbow wires to each stage read as clutter. Helpers now live inside the stage that uses them, with no wires.
- **Check coverage against the requirements.** Trimming for looks dropped half the requirements (review level, cold read, revise, close-out records). Walk the requirements list and make every item a row, a pill or a "must support" card.
- **Each elbow gets its own height and hugs the side facing its target.** Two elbows on one line made their labels collide, and an elbow reaching across another arrow made a crossing.
- **An architecture diagram shows parts, not a grid of cards.** Stage cards of equal height with step badges in the corners read as a slide. The architecture layout makes each part a node sized to what it is, groups them in tagged containers, and puts the step numbers and a plain example on the arrows.
- **Arrow labels need a gap to sit in.** Labels that land on a container's border or a part are the most common clash; leave about 60 px between containers, and give a label `at` when the automatic spot is crowded.
