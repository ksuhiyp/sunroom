# Golden scenes

Homes rendered at every phase gate (SunFlow vs GPU) and, once references exist, by the
regression check (AC-24-1). `scenes.json` is the manifest: URL, SHA-256, size, what each
scene covers (rule and AC ids) and a measured profile (levels, lights, textures…).

```bash
python3 golden/fetch.py          # 4 required scenes, ~55 MB, into golden/scenes/
python3 golden/fetch.py --all    # plus 3 optional ones, ~60 MB more
```

| Id | Role | Required |
| --- | --- | --- |
| `example7` | Reference of the 2018 benchmark (UC-01, AC-21-2) | yes |
| `modern-flat` | Ceiling-light option on; mixed point and mesh lights; glass | yes |
| `tiny-flat-35m2` | Daylight through a sky texture; ground texture; mesh lights | yes |
| `alps-hotel` | Top camera, 4 levels, 927 pieces, 98 lights: aerial and scale | yes |
| `bedroom` | 206 point sources in one room | optional |
| `factory-house` | 118 textures, sky and ground textures, 4 levels | optional |
| `modern-office` | Mesh lights only | optional |

The three gallery homes stand in for the “3 of Suhayb's homes” in AC-01-1 until real ones
are added; add your own by appending to `scenes.json`.

**Licence.** `example7` comes from sweethome3d.com/examples; the others from the
[sweethome3d.com gallery](https://www.sweethome3d.com/gallery.jsp), which states no licence
for them (site footer: © Space Mushrooms, all rights reserved; some are by community
authors). They are downloaded for local testing only: **do not commit or redistribute** the
`.sh3d` files (`golden/scenes/` is git-ignored). Reference renders made from them stay
internal too.
