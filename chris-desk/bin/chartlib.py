"""Draws the result chart that sits in the at-a-glance strip. Every chart is the same 400 x 112 slot.

spec = {"type": ..., "rows": [...], optional "axis": {"min", "max"}, optional "bracket": {"a", "b", "stars"}}

  dot_ci        rows: label, est, lo, hi, [stars], [color]     effect sizes with intervals (null line at 0)
  ratio         rows: label, est, lo, hi, [stars]              odds / hazard / risk ratios on a log scale (null line at 1)
  lollipop      rows: label, value, [stars]                    effect sizes with no interval reported (null line at 0)
  bars          rows: label, value                             rates, accuracy, counts; optional bracket
  before_after  rows: label, before, after, [stars]            mean change per group
  box           rows: label, min, q1, med, q3, max             only when the paper reports quartiles; optional bracket
  ranked        rows: label, value                             benchmark scores, best first

Significance marks: a dot is filled when the interval excludes the null value and hollow when it crosses it.
Stars are only ever the paper's own p-values (*, **, ***, or ns). Nothing is estimated.
"""
import html
import math

X0, X1 = 170, 370
TOP, BOT = 8, 92
MAX_ROWS = 5
CH = 'style="stroke:var(--chill);fill:var(--chill)"'
SUN = 'style="stroke:var(--sun);fill:var(--sun)"'
HOLLOW = 'style="stroke:var(--chill);fill:var(--navy)" stroke-width="2.2"'


def _fmt(v):
    if abs(v) >= 100:
        return f"{v:.0f}"
    if abs(v) >= 10:
        return f"{v:.1f}".rstrip("0").rstrip(".")
    return f"{v:.2f}".rstrip("0").rstrip(".") if v != int(v) else f"{int(v)}"


def _nice_ceiling(x):
    if x <= 0:
        return 1
    exp = 10 ** math.floor(math.log10(x))
    for m in (1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10):
        if m * exp >= x:
            return m * exp
    return 10 * exp


def _axis(spec, lows, highs, null=0.0):
    ax = spec.get("axis") or {}
    lo = ax.get("min", min(null, min(lows)))
    hi = ax.get("max")
    if hi is None:
        top = max(highs)
        hi = _nice_ceiling(top + 0.32 * (top - lo))        # leave room for the value label after the interval
    if lo < 0:
        lo = -_nice_ceiling(-lo * 1.15)
    return lo, hi


def _lin(v, lo, hi, x1=X1):
    return X0 + (v - lo) / (hi - lo) * (x1 - X0)


def _ys(n):
    pitch = (BOT - TOP) / n
    return [TOP + pitch * (i + .5) for i in range(n)], pitch


def _label(y, text):
    t = text if len(text) <= 26 else text[:25] + "…"
    return f'<text x="0" y="{y + 4:.1f}">{html.escape(t)}</text>'


def _frame(ticks, strong_x=None):
    g = ""
    for x, t in ticks:
        op = ".4" if (strong_x is not None and abs(x - strong_x) < .5) else ".15"
        g += f'<line x1="{x:.1f}" y1="{TOP - 2}" x2="{x:.1f}" y2="{BOT + 2}" stroke="currentColor" stroke-opacity="{op}"/>'
        g += f'<text x="{x:.1f}" y="108" text-anchor="middle" class="mut">{html.escape(t)}</text>'
    return g


def _dot(x, y, filled, style=CH):
    return f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5" {style if filled else HOLLOW}/>'


def _bracket(ya, yb, stars):
    x = 384
    return (f'<path d="M{x - 6} {ya:.1f} H{x} V{yb:.1f} H{x - 6}" fill="none" stroke="currentColor" stroke-opacity=".75" stroke-width="1.5"/>'
            f'<text x="{x - 3}" y="{(ya + yb) / 2 + 5:.1f}" text-anchor="end" style="font-size:13px">{html.escape(stars)}</text>')


def _ticks_linear(lo, hi, null=None, x1=X1):
    mid = (lo + hi) / 2
    vals = sorted({lo, mid, hi} | ({null} if null is not None and lo <= null <= hi else set()))
    return [(_lin(v, lo, hi, x1), _fmt(v)) for v in vals]


def _wrap(inner, aria):
    return f'<svg class="rchart" viewBox="0 0 400 112" role="img" aria-label="{html.escape(aria)}">{inner}</svg>'


def render(spec):
    rows = spec["rows"][:MAX_ROWS]
    kind = spec["type"]
    y, _ = _ys(len(rows))
    g = ""
    if kind in ("dot_ci", "lollipop"):
        if kind == "dot_ci":
            lo, hi = _axis(spec, [r["lo"] for r in rows], [r["hi"] for r in rows], 0)
        else:
            lo, hi = _axis(spec, [r["value"] for r in rows], [r["value"] for r in rows], 0)
        g += _frame(_ticks_linear(lo, hi, 0), strong_x=_lin(0, lo, hi))
        for yy, r in zip(y, rows):
            st = SUN if r.get("color") == "sun" else CH
            if kind == "dot_ci":
                a, b, e = _lin(r["lo"], lo, hi), _lin(r["hi"], lo, hi), _lin(r["est"], lo, hi)
                filled = r["lo"] > 0 or r["hi"] < 0
                val = r["est"]
            else:
                a, b, e = _lin(0, lo, hi), _lin(r["value"], lo, hi), _lin(r["value"], lo, hi)
                filled, val = True, r["value"]
                a, b = min(a, b), max(a, b)
            g += _label(yy, r["label"])
            g += f'<line x1="{a:.1f}" y1="{yy:.1f}" x2="{b:.1f}" y2="{yy:.1f}" {st} stroke-width="3" stroke-linecap="round"/>'
            g += _dot(e, yy, filled, st)
            g += f'<text x="{max(a, b, e) + 8:.1f}" y="{yy + 4:.1f}" class="mut">{_fmt(val)} {html.escape(r.get("stars", ""))}</text>'
    elif kind == "ratio":
        m = max(abs(math.log2(max(v, 1e-6))) for r in rows for v in (r["est"], r["lo"], r["hi"])) * 1.25 + 0.2
        f = lambda v: _lin(math.log2(max(v, 1e-6)), -m, m)
        powers = [p for p in (0.125, 0.25, 0.5, 1, 2, 4, 8) if abs(math.log2(p)) <= m]
        g += _frame([(f(p), _fmt(p)) for p in powers[:: max(1, len(powers) // 4)] if True] or [(f(1), "1")], strong_x=f(1))
        for yy, r in zip(y, rows):
            filled = r["hi"] < 1 or r["lo"] > 1
            g += _label(yy, r["label"])
            g += f'<line x1="{f(r["lo"]):.1f}" y1="{yy:.1f}" x2="{f(r["hi"]):.1f}" y2="{yy:.1f}" {CH} stroke-width="3" stroke-linecap="round"/>'
            g += _dot(f(r["est"]), yy, filled)
            g += f'<text x="{f(r["hi"]) + 8:.1f}" y="{yy + 4:.1f}" class="mut">{_fmt(r["est"])} {html.escape(r.get("stars", ""))}</text>'
    elif kind in ("bars", "ranked"):
        hi_v = max(r["value"] for r in rows)
        lo, hi = 0, (spec.get("axis") or {}).get("max") or _nice_ceiling(hi_v * 1.18)
        unit = spec.get("unit", "")
        XB = 332                                  # leaves room for the value label after the longest bar
        g += _frame(_ticks_linear(lo, hi, x1=XB))
        h = min(12, (BOT - TOP) / len(rows) * .62)
        for i, (yy, r) in enumerate(zip(y, rows)):
            st = SUN if (kind == "ranked" and i == 0) else (CH if kind == "bars" else 'style="fill:var(--chill);fill-opacity:.55"')
            w = _lin(r["value"], lo, hi, XB) - X0
            g += _label(yy, r["label"]) + f'<rect x="{X0}" y="{yy - h / 2:.1f}" width="{w:.1f}" height="{h:.1f}" rx="2" {st}/>'
            g += f'<text x="{X0 + w + 6:.1f}" y="{yy + 4:.1f}" class="mut">{_fmt(r["value"])}{html.escape(unit)}</text>'
        if spec.get("bracket"):
            b = spec["bracket"]; g += _bracket(y[b["a"]], y[b["b"]], b["stars"])
    elif kind == "before_after":
        vals = [v for r in rows for v in (r["before"], r["after"])]
        lo, hi = _axis(spec, vals, vals, min(vals))
        lo = (spec.get("axis") or {}).get("min", min(0, min(vals)))
        g += _frame(_ticks_linear(lo, hi))
        for yy, r in zip(y, rows):
            a, b = _lin(r["before"], lo, hi), _lin(r["after"], lo, hi)
            g += _label(yy, r["label"]) + f'<line x1="{a:.1f}" y1="{yy:.1f}" x2="{b:.1f}" y2="{yy:.1f}" stroke="currentColor" stroke-opacity=".5" stroke-width="2"/>'
            g += f'<circle cx="{a:.1f}" cy="{yy:.1f}" r="5" fill="none" stroke="currentColor" stroke-width="2"/>' + _dot(b, yy, True)
            g += f'<text x="{max(a, b) + 9:.1f}" y="{yy + 4:.1f}" class="mut">{html.escape(r.get("stars", ""))}</text>'
    elif kind == "box":
        lo = (spec.get("axis") or {}).get("min", 0)
        hi = (spec.get("axis") or {}).get("max") or _nice_ceiling(max(r["max"] for r in rows) * 1.12)
        g += _frame(_ticks_linear(lo, hi))
        for yy, r in zip(y, rows):
            f = lambda v: _lin(v, lo, hi)
            g += _label(yy, r["label"])
            g += f'<line x1="{f(r["min"]):.1f}" y1="{yy:.1f}" x2="{f(r["max"]):.1f}" y2="{yy:.1f}" stroke="currentColor" stroke-opacity=".6" stroke-width="1.6"/>'
            for w in (r["min"], r["max"]):
                g += f'<line x1="{f(w):.1f}" y1="{yy - 4:.1f}" x2="{f(w):.1f}" y2="{yy + 4:.1f}" stroke="currentColor" stroke-opacity=".6" stroke-width="1.6"/>'
            g += f'<rect x="{f(r["q1"]):.1f}" y="{yy - 6:.1f}" width="{f(r["q3"]) - f(r["q1"]):.1f}" height="12" rx="2" style="fill:var(--chill);fill-opacity:.35;stroke:var(--chill)" stroke-width="1.6"/>'
            g += f'<line x1="{f(r["med"]):.1f}" y1="{yy - 6:.1f}" x2="{f(r["med"]):.1f}" y2="{yy + 6:.1f}" style="stroke:var(--sun)" stroke-width="2.6"/>'
        if spec.get("bracket"):
            b = spec["bracket"]; g += _bracket(y[b["a"]], y[b["b"]], b["stars"])
    else:
        raise ValueError(f"unknown chart type: {kind}")
    return _wrap(g, spec.get("aria") or f"{kind} chart")


def validate(spec):
    """Returns a list of problems. Empty means the spec is drawable."""
    errs = []
    t = spec.get("type")
    need = {"dot_ci": ("label", "est", "lo", "hi"), "ratio": ("label", "est", "lo", "hi"), "lollipop": ("label", "value"),
            "bars": ("label", "value"), "ranked": ("label", "value"), "before_after": ("label", "before", "after"),
            "box": ("label", "min", "q1", "med", "q3", "max")}
    if t not in need:
        return [f"unknown chart type {t!r}"]
    rows = spec.get("rows") or []
    if not rows:
        errs.append("chart has no rows")
    for i, r in enumerate(rows[:MAX_ROWS]):
        for k in need[t]:
            if k not in r:
                errs.append(f"row {i}: missing {k}")
        if t in ("dot_ci", "ratio") and all(k in r for k in ("est", "lo", "hi")) and not (r["lo"] <= r["est"] <= r["hi"]):
            errs.append(f"row {i}: estimate outside its interval")
        if t == "box" and all(k in r for k in need[t][1:]) and not (r["min"] <= r["q1"] <= r["med"] <= r["q3"] <= r["max"]):
            errs.append(f"row {i}: box values are not in order")
    return errs
