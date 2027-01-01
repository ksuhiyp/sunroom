# Golden scenes

Homes rendered at every phase gate (SunFlow vs GPU) and, once references exist, by the
regression check (AC-24-1). `scenes.json` is the manifest: URL, SHA-256, size, what each
scene covers (rule and AC ids) and a measured profile (levels, lights, textures…).

```bash
python3 golden/fetch.py          # 4 required scenes, ~55 MB, into golden/scenes/
python3 golden/fetch.py --all    # plus 4 optional ones, ~135 MB more
```

| Id | Role | Required |
| --- | --- | --- |
| `example7` | Reference of the 2018 benchmark (UC-01, AC-21-2) | yes |
| `modern-flat` | Ceiling-light option on; mixed point and mesh lights; glass | yes |
| `tiny-flat-35m2` | Daylight through a sky texture; ground texture; mesh lights | yes |
| `alps-hotel` | Top camera, 4 levels, 927 pieces, 98 lights: aerial and scale | yes |
| `bedroom` | 206 point sources in one room | optional (review home) |
| `factory-house` | 118 textures, sky and ground textures, 4 levels | optional (review home) |
| `modern-office` | Mesh lights only | optional (review home) |
| `georgia` | 3 levels, 509 pieces, 85 lights; sky and ground textures | optional (README comparison) |

`bedroom`, `factory-house` and `modern-office` are the review homes of Phase 2 Plan 9 (BL-135): outside the gate's
pack, never in `ComparisonCases.all()`, each compared by day and by night from its own camera and
from a second camera set by a fixed rule (`ReviewView`, spec §5.3), with no SunFlow or YafaRay
reference: `plugin/tools/windows_test.sh --select ComparisonWinTest -Dsunroom.compare.review=true`
(`ComparisonCases.review()`: twelve cases, `bedroom`, `bedroom-night`, `bedroom-view2`,
`bedroom-view2-night`, and the same four for the other two).

`georgia` (Villas, by @AeowynFraser) joined on 30 Dec 2026 for the README's comparison of YafaRay and Sunroom, with
`factory-house`, `modern-flat` and `modern-office`: never in `ComparisonCases.all()` either, each home by day and by
night from one saved camera at 1920 × 1080 (`ComparisonCases.readme()`, `README_CAMERAS`):
`plugin/tools/windows_test.sh --select ComparisonWinTest -Dsunroom.compare.readme=true`. The cameras are picked
from Draft previews of every camera each home saves (`ComparisonCases.candidates()`, 640 × 360, no reference):
`-Dsunroom.compare.readme=candidates`, then `compare.py --preset draft`.

The three gallery homes stand in for the “3 of Suhayb's homes” in AC-01-1 until real ones
are added; add your own by appending to `scenes.json`.

**Licence.** `example7` comes from sweethome3d.com/examples; the others from the
[sweethome3d.com gallery](https://www.sweethome3d.com/gallery.jsp), which states no licence
for them (site footer: © Space Mushrooms, all rights reserved; some are by community
authors). They are downloaded for local testing only: **do not commit or redistribute** the
`.sh3d` files (`golden/scenes/` is git-ignored). Renders of all seven homes may be
published: eTeks approved it on 25 Dec 2026, the homes by community authors included
(`docs/decisions.md`; the announcement's gallery, BL-231). Until then they stayed internal. `georgia`, added
later, is covered by the same permission (Suhayb, 30 Dec 2026).

## Local homes

Suhayb's own homes join the SunFlow comparison (`ComparisonWinTest`) through
`golden/local-scenes.json`, which is git-ignored: **never commit it**, nor the homes it names. It
has the shape of `scenes.json` (a `scenes` list), and every entry in it is compared (but see `"review"` below). An entry
needs `id`, `file` (the home's absolute Windows path) and `sha256` (of the file now: the test
refuses a home that has changed since); `required`, `bytes` and `role` are kept as in
`scenes.json`:

```json
{
  "scenes": [
    {"id": "rent-A9", "file": "C:\\Users\\...\\rent-A9.sh3d", "sha256": "<64 hex digits>",
     "bytes": 316344901, "required": true, "role": "..."}
  ]
}
```

An entry with `"review": true` is a review home instead: it is left out of the gate's cases
(`ComparisonCases.all()`) and joins the review's (`ComparisonCases.review()`), as four cases of its
own (`<id>`, `<id>-night`, `<id>-view2`, `<id>-view2-night`, no reference render).

`plugin/tools/windows_test.sh` stages the list next to `scenes.json`; the homes are read in
place, never copied or written. After saving a home again, put its new SHA-256 in the list
(`sha256sum /mnt/c/Users/.../rent-A9.sh3d`).
