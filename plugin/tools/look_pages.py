# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The look pages (UC-41, AC-41-1, AC-41-2; spec §5.6): rule pages, a teaching page and the AgX-vs-PBR-Neutral round,
built from a comparison run folder (plugin/tools/compare.py) so that Suhayb judges the GPU image against the rules of
docs/look-rules.md, with SunFlow and YafaRay beside it for comparison only.

Every GPU column is re-toned from the same render, `<run>/<case>/gpu/final.npz` (no re-render):

- **GPU new**: `auto` as the renderer ships it (white balance, the incident meter, PBR Neutral since Suhayb's curve
  round of 23 Nov 2026);
- **GPU before** (Plan 4): the last image Suhayb judged, toned as `new` is. It is `<previous>/<case>/gpu/final.npz`, the
  previous run's file, with the white point and meter reading it stored (they are not measured again); its caption
  names that run by its date (its folder's name) and, when given, its renderer (`--previous-renderer`, see below);
  for a case the previous run lacks, its own `<case>/gpu-noglow/final.npz`, the render with the lamps not glowing
  (compare.NO_GLOW); for neither, "not available". A lamp case the previous run holds shows the previous run's render
  (with the glow: that is what Suhayb judged). The rule pages show it beside GPU new;
- **GPU glow off** (`noglow`, teaching page only): always `<case>/gpu-noglow/final.npz`, the case's own render with
  the lamps not glowing, toned as `new` is, whatever previous run is given; "not available" when the case has none.
  MT10's fail lesson is a lamp drawn dark, which only this column shows;
- **GPU today**: GPU Photo 0.3.0's look, the `filmic` curve at today's reflected automatic exposure, unbalanced. The
  `filmic` tonemap applies no automatic exposure, so the tool computes it with TODAY_TONE, the tone block frozen here
  because it leaves config/tunables.json with Plan 3; without it the column is a white frame. Since Plan 4 only the
  teaching page shows it;
- **the other curve** (`other`: AgX while PBR Neutral ships, and the other way round): `auto` with the curve that does
  not ship, shown on the colour rules. The curve round (curve-round.html) showed AgX and PBR Neutral exposed so that
  scene mid-grey landed on AgX's code (tone.neutral_matching_ev), since the brighter image tends to win an A/B;
- **GPU new at D = 0**: `auto` without white balance, for CW5 and LuxCore's warm turbidity-6 sun, which white balance
  would hide.

The pages' toggle shows each column at its automatic exposure (as GPU Photo shows it) or at one fixed exposure that
matches SunFlow's mean (compare.matched_ev; comparison only). Crops come from look_crops.json.

**The verdicts page** (`7-lenses.html`, "Verdicts: lenses, the pendant, the ceiling light"; UC-41, AC-41-2; Plan 7, titled
anew in Plan 8): the verdicts
of look_crops.json's `verdicts` block (`pendant`, `dof`, `panorama`; each with its text, what you should see and what you
should not), each followed by the crops that carry `"verdict": <its id>` (no rules: a verdict crop is on no rule page), a
row per crop with the columns GPU new, GPU before, GPU glow off (the pendant's only: the lens cases have no glow-off render),
SunFlow and YafaRay, and a whole frame at scale 1 beside the detail crops. It is written only when the crops file has
`verdicts`; a verdict none of whose crops' cases is in a run says "no crop yet" (and the crops are named as skipped).

**Rules with no crop** (Plan 8, spec §6.6): look_crops.json's `wholeFrames` (`[{"rule", "cases", "look"}]`) gives a rule
page's crop-less rule a row of whole frames at 1× per case under "Whole frames: <look>"; `notInPack`
(`[{"rule", "passed", "why"}]`) says "Not in the pack: <why>. Passed on 23 Nov 2026; not asked."; "no crop yet" is left
for a rule in none of the three lists. A crop box with x0 < 0 wraps round a panorama's left and right edges (BL-096).

Usage: `look_pages.py RUN [--previous PREV] [--also RUN]...`. A crop's `case` is looked up in RUN, then in each `--also`
run, in the order given: the lamp crops of the bulbs come from the calibration run's homes (`calib-lamp-*`), so Plan 4's
rebuild is `look_pages.py <comparison run> --previous <previous run> --also <calibration run>` (Plan 4's previous run
was the 23 Nov one, renderer 0.4.0; Plan 5's is Plan 4's of 25 Nov, 0.5.0). No run folder records the renderer that made
it, so its version is left out of the caption unless `--previous-renderer VERSION` says it. A crop whose case folder
(`<case>/gpu/final.npz` and `sunflow.png`) is in none of them is left out of the pages and named on stderr, and the
command exits 1 (the other pages are still written); a lamp case not yet rendered is such a case.
"""
import json
import random
import sys
from dataclasses import replace
from datetime import datetime
from pathlib import Path

import numpy as np

from sunroom_render import tone
from sunroom_render.linear_image import LinearImage

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compare  # noqa: E402

# Today's tone block (config/tunables.json before Plan 3: the look fixes' fix wave), frozen for the GPU today column
TODAY_TONE = {"key": 0.1275, "adaptation": 0.82, "referenceLuminance": 208.13, "luminanceFloor": 0.0001}
COLUMNS = ("new", "before", "noglow", "today", "other", "unbalanced")  # the re-toned GPU columns
OTHER_CURVE = "agx" if tone.PRODUCT_CURVE == "neutral" else "neutral"  # the curve that does not ship
CURVE_ROUND_RULES = ("CW7", "CW8", "TM3", "EX2")  # the colour rules the curve round's crops come from (spec §5.4)
CURVE_ROUND_MAX = 8  # crops in the curve round
CROP_SCALE = 2  # crops are shown at twice their size, nearest neighbour (pixels stay pixels)


def _auto(image: LinearImage) -> LinearImage:
    return image if image.tonemap == "auto" else replace(image, tonemap="auto")


def _unbalanced(tunables: dict) -> dict:
    return {**tunables, "tone": {**tunables["tone"], "whiteBalanceDegree": 0.0}}


def today_image(image: LinearImage, tunables: dict) -> np.ndarray:
    """GPU Photo 0.3.0's look of `image`: filmic at today's reflected automatic exposure (TODAY_TONE), unbalanced,
    dithered as every image now is."""
    ev = tone.auto_ev(image.radiance, {"tone": TODAY_TONE}, tone.left_out(image))
    return tone.display(replace(image, tonemap="filmic"), ev, tunables)[0]


def new_image(image: LinearImage, tunables: dict) -> np.ndarray:
    """`image` as the renderer ships it: `auto` with white balance, the incident meter and PBR Neutral
    (tone.PRODUCT_CURVE)."""
    return tone.display(_auto(image), 0.0, tunables)[0]


def neutral_image(image: LinearImage, tunables: dict, matched: bool) -> np.ndarray:
    """`auto` with PBR Neutral; `matched` adds tone.neutral_matching_ev, so mid-grey reads as under AgX."""
    return tone.display(_auto(image), tone.neutral_matching_ev() if matched else 0.0, tunables, curve="neutral")[0]


def other_image(image: LinearImage, tunables: dict) -> np.ndarray:
    """`auto` with OTHER_CURVE, the curve that does not ship, at its own automatic exposure."""
    return tone.display(_auto(image), 0.0, tunables, curve=OTHER_CURVE)[0]


def unbalanced_image(image: LinearImage, tunables: dict) -> np.ndarray:
    """`auto` at white balance degree 0: the light's own colour, for CW5 and LuxCore's sun colour."""
    return tone.display(_auto(image), 0.0, _unbalanced(tunables))[0]


def matched_image(image: LinearImage, tunables: dict, column: str, ev: float) -> np.ndarray:
    """`column` (one of COLUMNS) of `image` with its automatic EV replaced by `ev`: the radiance scaled by 2^ev whatever
    the column's own exposure. For the toggle, `ev` is compare.matched_ev against SunFlow's mean (comparison only)."""
    if column == "today":
        return tone.display(replace(image, tonemap="filmic"), ev, tunables)[0]
    if column not in COLUMNS:
        raise ValueError(f"unknown column {column!r}")
    own = _unbalanced(tunables) if column == "unbalanced" else tunables
    curve = OTHER_CURVE if column == "other" else None
    auto = tone.display(_auto(image), 0.0, own, curve=curve)[1]
    return tone.display(_auto(image), ev - auto, own, curve=curve)[0]


def column_image(image: LinearImage, tunables: dict, column: str) -> np.ndarray:
    """`column` of `image` at its own automatic exposure. For `before`, `image` is the previous run's (or the glow-off
    render's), and for `noglow` the glow-off render, toned as `new` is: its stored white point and meter reading, with today's curve and tone block, not the
    curve and reference luminance in its own tone_record (AgX and 208.13 on 23 Nov; PBR Neutral and 159.71 shipped
    after the curve round; 124.09 from renderer 0.9.0, 163.38 from 0.11.2). So a difference from GPU new is the render's, not the curve's."""
    if column in ("new", "before", "noglow"):
        return new_image(image, tunables)
    if column == "today":
        return today_image(image, tunables)
    if column == "other":
        return other_image(image, tunables)
    if column == "unbalanced":
        return unbalanced_image(image, tunables)
    raise ValueError(f"unknown column {column!r}")


def crop(rgb8: np.ndarray, box, scale: int = CROP_SCALE) -> np.ndarray:
    """The (x0, y0, x1, y1) box of an 8-bit image, enlarged `scale` times by repeating pixels (nearest neighbour). A box
    with x0 < 0 wraps round a panorama's edge (BL-096): columns x0 … -1 from the right edge, then 0 … x1."""
    x0, y0, x1, y1 = box
    part = (np.concatenate([rgb8[y0:y1, x0:], rgb8[y0:y1, :x1]], axis=1) if x0 < 0 else rgb8[y0:y1, x0:x1])
    return part.repeat(scale, axis=0).repeat(scale, axis=1)


def curve_pairs(crop_ids: list[str], seed: int) -> tuple[list[tuple[str, str, str]], dict]:
    """The curve round's pairs: for each crop, (id, left, right) with AgX and Neutral on the two sides, half of the
    crops each way, in an order a seeded generator shuffles (so the same seed gives the same round, and both orders
    occur whenever there are two crops or more). The key says, per crop, which side is AgX: `left` or `right`."""
    sides = ["left"] * (len(crop_ids) // 2) + ["right"] * (len(crop_ids) - len(crop_ids) // 2)
    random.Random(seed).shuffle(sides)
    pairs, key = [], {}
    for crop_id, side in zip(crop_ids, sides):
        pairs.append((crop_id, "agx", "neutral") if side == "left" else (crop_id, "neutral", "agx"))
        key[crop_id] = side
    return pairs, key


def load_crops(path: Path) -> dict:
    """look_crops.json: {"crops": [{"id", "case", "box": [x0, y0, x1, y1], "rules", "curveRound", "teach": [{"rule",
    "column", "verdict", "caption"}], "scale" (optional, CROP_SCALE when absent: 1 for a whole-frame view), "verdict"
    (optional: one of the `verdicts` ids, for a crop of Plan 7's page; its `rules` may be empty)}], "verdicts" (optional,
    Plan 7): [{"id", "title", "see", "notSee"}]} (boxes in the case's own image: 1024 x 768, a panorama's 1024 x 512)."""
    return json.loads(Path(path).read_text(encoding="utf-8"))


# ---- the rulebook (docs/look-rules.md) ----

import argparse  # noqa: E402
import html  # noqa: E402
import re  # noqa: E402
from collections.abc import Callable  # noqa: E402
from dataclasses import dataclass  # noqa: E402

from PIL import Image  # noqa: E402

from sunroom_render import colorimetry  # noqa: E402

_FIELDS = {"You should see": "see", "You should not see": "not_see", "Why": "why", "Numbers": "numbers",
           "Owner": "owner", "Check": "check", "Source": "source"}
_REQUIRED = ("see", "not_see", "why", "owner", "check", "source")
_RULE = re.compile(r"^### ([A-Z]{2}\d+) (.+?)\s*$")
_LINE = re.compile(r"^- \*\*(.+?):\*\* ?(.*)$")


@dataclass
class Rule:
    """One rule of docs/look-rules.md: its ID and title, its section heading, the lines of the fixed format (Plan 3
    Task 12) and whether the eye judges it (its Check names EYE)."""
    id: str
    title: str
    section: str
    see: str
    not_see: str
    why: str
    numbers: str | None
    owner: str
    check: str
    source: str = ""

    @property
    def eye(self) -> bool:
        return "EYE" in self.check


def parse_rules(markdown: str) -> list[Rule]:
    """The rules of a rulebook in the fixed format: `## <letter>. <section>`, then per rule `### <ID> <title>` and the
    lines `- **You should see:**`, `**You should not see:**`, `**Why:**`, `**Numbers:**` (optional), `**Owner:**`,
    `**Check:**` and `**Source:**`. A rule missing a required line raises ValueError naming the rule. Text outside
    rules (the opening sections, the changes list) is ignored."""
    rules, section, current = [], "", None

    def finish():
        if current is not None:
            missing = [name for name in _REQUIRED if not current["fields"].get(name)]
            if missing:
                raise ValueError(f"rule {current['id']} lacks {', '.join(missing)}")
            fields = current["fields"]
            rules.append(Rule(current["id"], current["title"], current["section"], fields["see"], fields["not_see"],
                              fields["why"], fields.get("numbers"), fields["owner"], fields["check"],
                              fields["source"]))

    for line in markdown.splitlines():
        if line.startswith("## "):
            finish()
            current, section = None, line[3:].strip()
        elif _RULE.match(line):
            finish()
            rule_id, title = _RULE.match(line).groups()
            current = {"id": rule_id, "title": title, "section": section, "fields": {}}
        elif current is not None and _LINE.match(line):
            label, text = _LINE.match(line).groups()
            if label in _FIELDS:
                current["fields"][_FIELDS[label]] = text.strip()
    finish()
    return rules


# ---- the pages ----

SECTION_PAGES = {"A": ("1-colour", "Colour and white balance"), "B": ("2-tone", "Tone mapping"),
                 "C": ("3-exposure", "Exposure"), "D": ("4-materials", "Materials"), "E": ("5-light", "Light"),
                 "F": ("6-quality", "Image quality")}
OTHER_CURVE_RULES = ("CW7", "CW8", "TM3", "EX2")  # also shown with the other curve (spec §5.6)
UNBALANCED_RULES = ("CW5",)  # also shown at D = 0, with W and its colour temperature (spec §5.6)
LABELS = {"new": "GPU new", "before": "GPU before", "noglow": "GPU glow off", "today": "GPU today", "sunflow": "SunFlow", "yafaray": "YafaRay",
          "other": {"agx": "AgX", "neutral": "PBR Neutral"}[OTHER_CURVE], "unbalanced": "GPU new at D = 0"}
AUTO_LABEL = "automatic (as GPU Photo shows it)"
FIXED_LABEL = "matched to SunFlow's brightness (comparison only)"
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")  # not the locale's
BEFORE_NO_GLOW = "lamps not glowing"  # and when it is a new lamp case's own glow-off render
NOGLOW_NOTE = "the case's own render with the lamps not glowing, today's curve"  # GPU glow off's caption
KEY_FILE = "curve-round-key.json"
PLAN_7_PAGE = "7-lenses.html"
PLAN_7_TITLE = "Verdicts: lenses, the pendant, the ceiling light"
PLAN_7_COLUMNS = ("new", "before", "sunflow", "yafaray")  # a verdict's columns, "noglow" after "before" for the pendant
GLOW_OFF_VERDICT = "pendant"  # the verdict whose rows show the lamp not glowing: it is about a glow
DEFAULT_SEED = 1122
E = html.escape


def previous_label(previous: Path, renderer: str | None = None) -> str:
    """The previous run as GPU before's caption names it: its date, read from its folder's name (a comparison run's is
    `yyyyMMdd-HHmmss`: `20261125-024031` is "25 Nov"; a name that is no such date, a calibration run's with its suffix
    for one, is shown as it is) and, when it is known, "(renderer X.Y.Z)". Nothing is inferred: no run folder records
    its renderer's version, so it comes from the person who knows it (`--previous-renderer`) or is left out."""
    name = Path(previous).resolve().name  # `--previous .` names its folder, not nothing
    try:
        day = datetime.strptime(name, "%Y%m%d-%H%M%S")
        label = f"{day.day} {MONTHS[day.month - 1]}"
    except ValueError:
        label = name
    return f"{label} (renderer {renderer})" if renderer else label

CSS = """
:root{--bg:#262626;--fg:#e8e8e8;--muted:#a8a8a8;--line:#444;--accent:#ffd24a;--pass:#7bd88f;--fail:#ff7a7a}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.45 Segoe UI,system-ui,sans-serif}
header{position:sticky;top:0;z-index:5;background:#1c1c1c;border-bottom:1px solid var(--line);padding:10px 16px}
header h1{font-size:19px;margin:0 0 4px}header p{margin:2px 0;color:var(--muted)}.path{font-family:Consolas,monospace;font-size:13px}
.bar{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-top:6px}
button{font:inherit;background:#3a3a3a;color:var(--fg);border:1px solid #666;border-radius:4px;padding:5px 12px;cursor:pointer}
button.on{background:var(--accent);color:#111;border-color:var(--accent)}
main{padding:8px 16px 40px}section{border-top:1px solid var(--line);padding-top:6px;margin-top:18px}
h2{font-size:18px;margin:6px 0}h3{font-size:16px;margin:16px 0 4px;color:var(--accent)}
.row{display:flex;flex-wrap:nowrap;gap:8px;overflow-x:auto}.row figure{flex:0 1 auto;min-width:0}
.row img{display:block;max-width:100%;height:auto}figure{margin:0}figcaption{font-size:13px;padding:3px 0}
.mode{color:var(--muted)}.na{display:flex;align-items:center;justify-content:center;min-width:160px;min-height:120px;
border:1px dashed #666;color:var(--muted);padding:8px;font-size:13px}
dl{margin:4px 0}dt{color:var(--muted);font-size:13px}dd{margin:0 0 4px 0}
.pass{color:var(--pass)}.fail{color:var(--fail)}nav a{color:var(--accent);margin-right:12px}
table{border-collapse:collapse;font-size:13px}td,th{border:1px solid var(--line);padding:3px 8px;text-align:left}
"""
JS = """<script>
(function(){
  var mode='auto';
  function set(m){mode=m;
    document.querySelectorAll('[data-auto]').forEach(function(e){
      var v=e.getAttribute('data-'+m); if(e.tagName==='IMG'){e.src=v;}else{e.href=v;}});
    document.querySelectorAll('.mode').forEach(function(s){s.textContent = m==='auto' ? '· %s' : '· %s';});
    var a=document.getElementById('b-auto'), f=document.getElementById('b-fixed');
    if(a){a.className = m==='auto'?'on':'';} if(f){f.className = m==='fixed'?'on':'';}}
  var a=document.getElementById('b-auto'), f=document.getElementById('b-fixed');
  if(a){a.onclick=function(){set('auto');};} if(f){f.onclick=function(){set('fixed');};}
  document.addEventListener('keydown',function(e){if(e.key==='f'){set(mode==='auto'?'fixed':'auto');}});
})();
</script>""" % (AUTO_LABEL, FIXED_LABEL)


class _Case:
    """One case of the run: its image, its SunFlow and YafaRay pictures, its matched EV and toned columns (cached)."""

    def __init__(self, run: Path, case: str, tunables: dict, notes: dict, previous: Path | None = None,
                 previous_caption: str | None = None):
        self.id = case
        folder = run / case
        self.image = LinearImage.load(folder / "gpu" / "final.npz")
        sunflow = folder / "sunflow.png"  # a case rendered without a SunFlow reference has none (BL-006)
        self.sunflow = np.asarray(Image.open(sunflow).convert("RGB")) if sunflow.is_file() else None
        yafaray = folder / "yafaray.png"
        self.yafaray = np.asarray(Image.open(yafaray).convert("RGB")) if yafaray.is_file() else None
        reason = next((note[len("YafaRay: not available ("):-1] for note in notes.get(case, [])
                       if note.startswith("YafaRay: not available (")), None)
        self.yafaray_reason = reason or "no yafaray.png in the run folder"
        self.ev = self._matched(self.image)
        self.before, self.before_note, self.before_reason = self._before(folder, previous, previous_caption)
        self.before_ev = None if self.before is None else self._matched(self.before)
        self.noglow, self.noglow_reason = self._noglow(folder)
        self.noglow_ev = None if self.noglow is None else self._matched(self.noglow)
        self.tunables = tunables
        self._columns = {}
        measure = folder / "gpu" / compare.MEASURE
        self.sensitivity = None
        if self.image.white_point is not None and measure.is_file():
            with np.load(measure, allow_pickle=False) as layers:
                direct, albedo, emission = layers["direct"], layers["albedo"], layers["emission"]
                glass = layers["glass"] if "glass" in layers.files else None  # renderer 0.10.0 (BL-157)
            from sunroom_render import white_point
            mask = white_point.light_mask(direct, albedo, emission, self.image.sky_mask, self.image.unlit_mask,
                                          tunables, glass_mask=white_point.white_glass(glass, tunables))
            self.sensitivity = compare.white_point_sensitivity(direct, albedo, mask, tunables)

    def _matched(self, image: LinearImage) -> float | None:
        """The EV matching `image` to SunFlow's mean, or None without a SunFlow reference."""
        return None if self.sunflow is None else compare.matched_ev(image.radiance, self.sunflow)

    def _before(self, folder: Path, previous: Path | None, previous_caption: str | None
                ) -> tuple[LinearImage | None, str | None, str | None]:
        """GPU before's source: (its image, its caption, None), or (None, None, why there is none). The previous run's
        image (captioned `previous_caption`) when it has this case, else the case's own glow-off render, else nothing."""
        if previous is not None and (Path(previous) / self.id / "gpu" / "final.npz").is_file():
            image, note = LinearImage.load(Path(previous) / self.id / "gpu" / "final.npz"), previous_caption
        elif (folder / compare.NO_GLOW / "final.npz").is_file():
            image, note = LinearImage.load(folder / compare.NO_GLOW / "final.npz"), BEFORE_NO_GLOW
        else:
            return None, None, "new case" if previous is not None else "no previous run was given"
        if image.radiance.shape != self.image.radiance.shape:
            return None, None, "the previous run's image is another size"
        return image, note, None

    def _noglow(self, folder: Path) -> tuple[LinearImage | None, str | None]:
        """GPU glow off's source: (the case's own `<case>/gpu-noglow/final.npz`, None), or (None, why there is none).
        Never the previous run's: the lesson that shows a lamp drawn dark must not depend on which run is given."""
        path = folder / compare.NO_GLOW / "final.npz"
        if not path.is_file():
            return None, "no glow-off render of this case"
        image = LinearImage.load(path)
        if image.radiance.shape != self.image.radiance.shape:
            return None, "the glow-off render is another size"
        return image, None

    def column(self, name: str, mode: str) -> np.ndarray:
        """The full image of column `name` in `mode` (`auto`, or `fixed` at the matched EV; SunFlow and YafaRay have
        one picture). `before` and `noglow` need `self.before` and `self.noglow` (check them first); each is matched
        with its own radiance."""
        if name == "sunflow":
            return self.sunflow
        if name == "yafaray":
            return self.yafaray
        image, ev = {"before": (self.before, self.before_ev), "noglow": (self.noglow, self.noglow_ev)}.get(
            name, (self.image, self.ev))
        if ev is None:  # no SunFlow reference to match: the fixed exposure is the automatic one
            mode = "auto"
        if (name, mode) not in self._columns:
            self._columns[(name, mode)] = (column_image(image, self.tunables, name) if mode == "auto"
                                           else matched_image(image, self.tunables, name, ev))
        return self._columns[(name, mode)]

    def unavailable(self, column: str) -> str | None:
        """Why `column` has no picture for this case, or None. Only SunFlow (a case rendered without its reference),
        YafaRay, GPU before and GPU glow off can lack one."""
        if column == "sunflow" and self.sunflow is None:
            return "no SunFlow reference"
        if column == "yafaray" and self.yafaray is None:
            return self.yafaray_reason
        if column == "before" and self.before is None:
            return self.before_reason
        if column == "noglow" and self.noglow is None:
            return self.noglow_reason
        return None

    def label(self, column: str) -> str:
        """`column`'s name for a caption: GPU before and GPU glow off say which image they are."""
        if column == "before" and self.before is not None:
            return f"{LABELS[column]} · {self.before_note}"
        return f"{LABELS[column]} · {NOGLOW_NOTE}" if column == "noglow" and self.noglow is not None else LABELS[column]

    def white_text(self) -> str:
        w = self.image.white_point
        if w is None:
            return "no white point (reflected meter)"
        text = f"W ({w[0]:.3f}, {w[1]:.3f}, {w[2]:.3f}), {colorimetry.cct(w):.0f} K"
        if self.sensitivity and self.sensitivity["maxDeltaUv"] is not None:
            text += (f"; across half frames Δuv up to {self.sensitivity['maxDeltaUv']:.4f}, "
                     f"{self.sensitivity['cctRange_K']:.0f} K range")
        return text


class _Writer:
    """Writes the crop images under out/img and the pages, each with its complete Windows path."""

    def __init__(self, out: Path, windows: Callable[[Path], str]):
        self.out, self.windows = out, windows
        (out / "img").mkdir(parents=True, exist_ok=True)
        self.pages: list[Path] = []

    def image(self, rgb8: np.ndarray, name: str) -> str:
        Image.fromarray(np.ascontiguousarray(rgb8)).save(self.out / "img" / name)
        return f"img/{name}"

    def page(self, name: str, title: str, lines: list[str], body: str, toggle: bool) -> None:
        path = self.out / name
        bar = (f'<div class="bar"><span>GPU images:</span><button id="b-auto" class="on">{E(AUTO_LABEL)}</button>'
               f'<button id="b-fixed">{E(FIXED_LABEL)}</button><span class="mode">(key F toggles)</span></div>'
               if toggle else "")
        nav = ('<nav><a href="index.html">Index</a>' + "".join(f'<a href="{page}.html">{E(label)}</a>'
                                                              for page, label in SECTION_PAGES.values())
               + '<a href="look-rules.html">How each rule looks</a></nav>')
        doc = (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
               f'<meta name="viewport" content="width=device-width,initial-scale=1"><title>{E(title)}</title>'
               f'<style>{CSS}</style></head><body><header><h1>{E(title)}</h1>'
               f'<p class="path">{E(self.windows(path))}</p>' + "".join(f"<p>{line}</p>" for line in lines)
               + f"{bar}{nav}</header><main>{body}</main>{JS if toggle else ''}</body></html>")
        path.write_text(doc, encoding="utf-8")
        self.pages.append(path)


def _figure(writer: _Writer, case: _Case, crop_entry: dict, column: str) -> str:
    box, label = crop_entry["box"], LABELS[column]
    if case.unavailable(column):
        return (f'<figure><div class="na">not available: {E(case.unavailable(column))}</div>'
                f'<figcaption>{E(label)}</figcaption></figure>')
    stem, scale = f"{crop_entry['id']}-{column}", crop_entry.get("scale", CROP_SCALE)
    auto = writer.image(crop(case.column(column, "auto"), box, scale), f"{stem}-a.png")
    if column in ("sunflow", "yafaray"):
        return (f'<figure><a href="{auto}"><img src="{auto}" alt="{E(label)}"></a>'
                f'<figcaption>{E(label)}</figcaption></figure>')
    fixed = writer.image(crop(case.column(column, "fixed"), box, scale), f"{stem}-f.png")
    extra = f" · {E(case.white_text())}" if column == "unbalanced" else ""
    return (f'<figure><a href="{auto}" data-auto="{auto}" data-fixed="{fixed}"><img src="{auto}" data-auto="{auto}" '
            f'data-fixed="{fixed}" alt="{E(label)}"></a><figcaption>{E(case.label(column))}{extra} '
            f'<span class="mode">· {E(AUTO_LABEL)}</span></figcaption></figure>')


def _teach_figure(writer: _Writer, case: _Case, entry: dict, rule: Rule, lesson: dict) -> str:
    """A teaching crop: the lesson's column of the crop, labelled with the rule and its verdict; a GPU before or GPU
    glow off lesson on a case with no such image says why there is none."""
    column = lesson["column"]
    verdict = E(lesson["verdict"])
    caption = (f'<span class="{verdict}">{E(rule.id)} {verdict}</span>: {E(lesson["caption"])} '
               f'<span class="mode">({E(case.label(column))}, {E(entry["case"])})</span>')
    if case.unavailable(column):
        return (f'<figure><div class="na">not available: {E(case.unavailable(column))}</div>'
                f"<figcaption>{caption}</figcaption></figure>")
    src = writer.image(crop(case.column(column, "auto"), entry["box"]),
                       f"teach-{entry['id']}-{rule.id}-{column}.png")
    return (f'<figure><a href="{src}"><img src="{src}" alt="{E(rule.id)}"></a><figcaption>{caption}</figcaption>'
            "</figure>")


def _verdict_text(verdict: dict) -> str:
    return ("<dl>" + "".join(f"<dt>{name}</dt><dd>{E(verdict[key])}</dd>"
                             for name, key in (("You should see", "see"), ("You should not see", "notSee"))) + "</dl>")


def _plan_7_page(writer: _Writer, crops: dict, cases: dict) -> None:
    """`7-lenses.html`: per verdict of `crops["verdicts"]`, its text and a row for each crop that names it (the cases a run
    lacks are left out: "no crop yet"). ValueError for a crop whose verdict the block does not describe."""
    ids = [verdict["id"] for verdict in crops["verdicts"]]
    for entry in crops["crops"]:
        if entry.get("verdict") is not None and entry["verdict"] not in ids:
            raise ValueError(f"crop {entry['id']} names the verdict {entry['verdict']!r}, which is not one of {ids}")
    body = []
    for verdict in crops["verdicts"]:
        columns = list(PLAN_7_COLUMNS)
        if verdict["id"] == GLOW_OFF_VERDICT:
            columns.insert(columns.index("before") + 1, "noglow")
        rows = [f'<h3>{E(entry["title"])} <span class="mode">({E(entry["case"])})</span></h3><div class="row">'
                + "".join(_figure(writer, cases[entry["case"]], entry, column) for column in columns) + "</div>"
                for entry in crops["crops"] if entry.get("verdict") == verdict["id"] and entry["case"] in cases]
        body.append(f'<section class="verdict" id="{E(verdict["id"])}"><h2>{E(verdict["title"])}</h2>'
                    f'{_verdict_text(verdict)}' + ("".join(rows) or "<p>no crop yet</p>") + "</section>")
    writer.page(PLAN_7_PAGE, PLAN_7_TITLE, ["Detail crops at 2×, whole frames at 1×; click one for its full size."],
                "".join(body), toggle=True)


def _whole_frames(writer: _Writer, cases: dict, entry: dict | None, columns: list[str]) -> str:
    """A crop-less rule's whole frames (`look_crops.json`'s `wholeFrames`, spec §6.6): a line "Whole frames: <look>",
    then a row per case of the entry that a run holds, each column the case's whole image at 1×. "" without one."""
    if entry is None:
        return ""
    rows = []
    for case_id in entry["cases"]:
        if case_id not in cases:
            continue
        height, width = cases[case_id].column("new", "auto").shape[:2]
        frame = {"id": f"whole-{entry['rule']}-{case_id}", "box": [0, 0, width, height], "scale": 1}
        rows.append(f'<h3>Whole frame <span class="mode">({E(case_id)})</span></h3><div class="row">'
                    + "".join(_figure(writer, cases[case_id], frame, column) for column in columns) + "</div>")
    return f'<p class="look">Whole frames: {E(entry["look"])}</p>' + "".join(rows) if rows else ""


def _not_in_pack(entry: dict | None) -> str:
    """A rule no case of the pack shows (`notInPack`): it says why and when it last passed; it is not asked."""
    if entry is None:
        return ""
    passed = datetime.strptime(entry["passed"], "%Y-%m-%d")
    return (f'<p class="not-in-pack">Not in the pack: {E(entry["why"])}. Passed on {passed.day} '
            f'{passed.strftime("%b")} {passed.year}; not asked.</p>')


def _rule_text(rule: Rule) -> str:
    parts = [("You should see", rule.see), ("You should not see", rule.not_see), ("Why", rule.why)]
    if rule.numbers:
        parts.append(("Numbers", rule.numbers))
    parts += [("Owner", rule.owner), ("Check", rule.check)]
    return "<dl>" + "".join(f"<dt>{E(name)}</dt><dd>{E(text)}</dd>" for name, text in parts) + "</dl>"


def build_pages(run: Path, rules: list[Rule], crops: dict, tunables: dict, out: Path, seed: int, *,
                windows: Callable[[Path], str] | None = None, previous: Path | None = None,
                previous_renderer: str | None = None, also: list[Path] | None = None) -> dict:
    """The look pages of a comparison run, written into `out` (`<run>/look/`): index.html, one page per rule section
    (1-colour.html to 6-quality.html: each rule's text and its crops across the cases where it applies, columns GPU new
    | GPU before | SunFlow | YafaRay, plus the other curve on CW7, CW8, TM3 and EX2 and GPU new at D = 0 on CW5, the
    automatic/matched toggle and click-to-enlarge), look-rules.html (the teaching page: every EYE rule with its
    labelled pass and fail crops, from any column including GPU today, or "no crop yet"), curve-round.html (the curve
    round's crops as unlabelled Left/Right pairs), when `crops` has `verdicts` 7-lenses.html (Plan 7's verdicts and the crops
    that name them; the module docstring) and, outside `out`, `<run>/curve-round-key.json`. Images go under
    `out/img`, so every page opens offline;
    every page shows its complete Windows path (`windows`, default compare.windows_path). `previous` is the run folder
    GPU before comes from, for the cases it has, named in its caption and on the index by its date (`previous_label`)
    and `previous_renderer`, the renderer that made it (None: left out); a case it lacks shows its own glow-off render
    when `<run>/<case>/gpu-noglow/` has one (a lamp case it holds shows its render, with the glow). The teaching page's
    lessons may use the column `noglow`, always the case's own glow-off render, whatever `previous` is. `also` lists more run folders (the calibration run) whose case folders a crop
    may name: each case is taken from `run` first, then from `also` in order. Returns {"pages": [their Windows paths],
    "key": the key's, "skipped": [one message per crop whose case folder is in no run]}."""
    run, out = Path(run), Path(out)
    windows = windows or compare.windows_path
    writer = _Writer(out, windows)
    folders = [run, *(Path(folder) for folder in also or [])]
    notes: dict[str, list[str]] = {}
    for folder in reversed(folders):  # a case's notes come from the run its images come from
        report = folder / "report.json"
        if report.is_file():
            notes.update({case: entry.get("notes", []) for case, entry in json.loads(report.read_text(encoding="utf-8"))
                          .get("cases", {}).items()})
    needed = {entry["case"] for entry in crops["crops"]} | {case for entry in crops.get("wholeFrames", [])
                                                            for case in entry["cases"]}
    previous = None if previous is None else Path(previous)
    previous_name = None if previous is None else previous_label(previous, previous_renderer)
    previous_caption = None if previous is None else f"{previous_name}, today's curve"
    homes = {case: next((folder for folder in folders if (folder / case / "gpu" / "final.npz").is_file()), None)
             for case in sorted(needed)}
    cases = {case: _Case(home, case, tunables, notes, previous, previous_caption) for case, home in homes.items() if home is not None}
    skipped = [f"crop {entry['id']}: case {entry['case']} has no folder with gpu/final.npz in "
               + ", ".join(str(folder) for folder in folders) for entry in crops["crops"] if entry["case"] not in cases]
    by_rule: dict[str, list[dict]] = {}
    for entry in crops["crops"]:
        if entry["case"] in cases:
            for rule_id in entry["rules"]:
                by_rule.setdefault(rule_id, []).append(entry)

    whole = {entry["rule"]: entry for entry in crops.get("wholeFrames", [])}
    absent = {entry["rule"]: entry for entry in crops.get("notInPack", [])}
    sections: dict[str, list[Rule]] = {}
    for rule in rules:
        sections.setdefault(rule.section[:1], []).append(rule)
    for letter, (page, label) in SECTION_PAGES.items():
        body = []
        for rule in sections.get(letter, []):
            columns = ["new", "before", "sunflow", "yafaray"] + (["other"] if rule.id in OTHER_CURVE_RULES else []) \
                + (["unbalanced"] if rule.id in UNBALANCED_RULES else [])
            rows = [f'<h3>{E(entry["title"])} <span class="mode">({E(entry["case"])})</span></h3><div class="row">'
                    + "".join(_figure(writer, cases[entry["case"]], entry, column) for column in columns) + "</div>"
                    for entry in by_rule.get(rule.id, [])]
            shown = "".join(rows) or _whole_frames(writer, cases, whole.get(rule.id), columns) \
                or _not_in_pack(absent.get(rule.id)) or "<p>no crop yet</p>"
            body.append(f'<section class="rule" id="{E(rule.id)}"><h2>{E(rule.id)} {E(rule.title)}</h2>'
                        f"{_rule_text(rule)}" + shown + "</section>")
        writer.page(f"{page}.html", f"{letter}. {label}", ["Crops at 2×; click one for its full size."],
                    "".join(body) or "<p>No rules in this section.</p>", toggle=True)

    if crops.get("verdicts"):
        _plan_7_page(writer, crops, cases)

    teach = []
    for rule in rules:
        if not rule.eye:
            continue
        lessons = [(entry, lesson) for entry in crops["crops"] if entry["case"] in cases
                   for lesson in entry.get("teach", []) if lesson["rule"] == rule.id]
        figures = "".join(_teach_figure(writer, cases[entry["case"]], entry, rule, lesson) for entry, lesson in lessons)
        teach.append(f'<section class="rule" id="{E(rule.id)}"><h2>{E(rule.id)} {E(rule.title)}</h2>'
                     f"{_rule_text(rule)}" + (f'<div class="row">{figures}</div>' if figures else "<p>no crop yet</p>")
                     + "</section>")
    writer.page("look-rules.html", "How each rule looks", ["Each crop is labelled with its rule and whether it passes or "
                                                           "fails; SunFlow and YafaRay are for comparison only."],
                "".join(teach), toggle=False)

    round_crops = [entry for entry in crops["crops"] if entry.get("curveRound") and entry["case"] in cases]
    pairs, key = curve_pairs([entry["id"] for entry in round_crops], seed)
    by_id = {entry["id"]: entry for entry in round_crops}
    pair_html, key_pairs = [], []
    for number, (crop_id, left, right) in enumerate(pairs, start=1):
        entry, case = by_id[crop_id], cases[by_id[crop_id]["case"]]
        sides = []
        for side, curve in (("Left", left), ("Right", right)):
            image = (new_image(case.image, case.tunables) if curve == "agx"
                     else neutral_image(case.image, case.tunables, matched=True))
            src = writer.image(crop(image, entry["box"]), f"round-{number}-{side.lower()}.png")
            sides.append(f'<figure><a href="{src}"><img src="{src}" alt="{side}"></a><figcaption>{side}</figcaption>'
                         "</figure>")
        rule_ids = [rule_id for rule_id in entry["rules"] if rule_id in CURVE_ROUND_RULES]
        pair_html.append(f'<section><h2>{number}. {E(entry["title"])} <span class="mode">(rule '
                         f'{E(", ".join(rule_ids))})</span></h2><div class="row">{"".join(sides)}</div></section>')
        key_pairs.append({"n": number, "crop": crop_id, "case": entry["case"], "left": left, "right": right})
    writer.page("curve-round.html", "Which side looks more like the real room?",
                ["Two renderings of the same crop, side by side; the order changes from pair to pair. "
                 "Answer by the pair's number."], "".join(pair_html), toggle=False)
    key_path = run / KEY_FILE
    key_path.write_text(json.dumps({"seed": seed, "pairs": key_pairs, "agx": key}, indent=1), encoding="utf-8")

    index_rows = "".join(f"<tr><td>{E(case.id)}</td><td>{E(case.white_text())}</td></tr>" for case in cases.values())
    links = "".join(f'<li><a href="{path.name}">{E(path.name)}</a></li>' for path in writer.pages)
    before_line = (f"GPU before: the render of the previous run, {E(previous_name)}, in {E(windows(previous))}, toned "
                   "with today's curve (PBR Neutral) so that only the render differs from GPU new, not the curve it "
                   "was first toned with; a case the previous run lacks shows its own render with the lamps not "
                   "glowing, and a lamp case the previous run holds shows the previous run's render, glow included "
                   "(the teaching page's dark-lamp lesson uses the glow-off render itself)." if previous is not None else
                   "No previous run was given, so GPU before is only a lamp case's own render with the lamps not "
                   "glowing, toned with today's curve (PBR Neutral) like GPU new.")
    writer.page("index.html", "Plan 3 look pages", ["SunFlow and YafaRay are shown for comparison only; a difference "
                                                    "from them is not a fault by itself (docs/look-rules.md).",
                                                    before_line],
                f"<ul>{links}</ul><h2>White point per case</h2><table><tr><th>Case</th><th>White point</th></tr>"
                f"{index_rows}</table>", toggle=False)
    return {"pages": [windows(path) for path in writer.pages], "key": windows(key_path), "skipped": skipped}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("run", help="the comparison run folder (WSL or Windows path)")
    parser.add_argument("--rules", default=str(compare.REPO / "docs" / "look-rules.md"))
    parser.add_argument("--crops", default=str(Path(__file__).with_name("look_crops.json")))
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED, help="the curve round's order")
    parser.add_argument("--previous", help="the run folder GPU before comes from (WSL or Windows path): the previous "
                                           "run, named in the caption by its date, read from the folder's name")
    parser.add_argument("--previous-renderer", metavar="VERSION", help="the renderer that made the previous run, for "
                        "GPU before's caption, e.g. 0.5.0 (no run folder records it; left out when not given)")
    parser.add_argument("--also", action="append", default=[], help="another run folder (WSL or Windows path) whose "
                        "case folders the crops may name, e.g. the calibration run's calib-lamp-* homes; repeatable")
    args = parser.parse_args(argv)

    def folder_of(path: str) -> Path:
        return compare.wsl_path(path) if ":" in path else Path(path)

    run = folder_of(args.run)
    previous = None if args.previous is None else folder_of(args.previous)
    tunables = json.loads(compare.TUNABLES.read_text(encoding="utf-8"))
    rules = parse_rules(Path(args.rules).read_text(encoding="utf-8"))
    result = build_pages(run, rules, load_crops(Path(args.crops)), tunables, run / "look", args.seed,
                         previous=previous, previous_renderer=args.previous_renderer,
                         also=[folder_of(path) for path in args.also])
    print(json.dumps(result, indent=2, ensure_ascii=False))
    for message in result["skipped"]:
        print(f"look_pages: skipped {message}", file=sys.stderr)
    return 1 if result["skipped"] else 0


if __name__ == "__main__":
    sys.exit(main())
