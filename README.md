# sh3d-gpu

GPU photo rendering for Sweet Home 3D: an SH3D plugin plus a native LuxCoreRender
sidecar that later becomes a cloud render worker.

| Read | For |
| --- | --- |
| `CLAUDE.md` | Rules and decisions every Claude Code session follows |
| `docs/rnd.md` | Full R&D (snapshot of the claude.ai doc, 16 Nov 2026) |
| `docs/audit/` | What SH3D's renderer does, with `file:line` in 7.6.1 |
| `docs/requirements/` | Use cases, acceptance criteria, thresholds (`.xlsx` is master; `.md` is generated) |
| `docs/decisions.md` | Decision log |
| `KICKOFF.md` | First prompt for Claude Code |

## First-time setup

```bash
# from the folder that contains this README
unzip ~/Downloads/SweetHome3D-7_6_1-src.zip -d vendor/
git init && git add -A && git commit -m "Scaffold from planning chat"
claude          # then paste KICKOFF.md
```

Regenerate the Markdown view after editing the workbook:

```bash
.venv/bin/python docs/requirements/xlsx_to_md.py   # setup: CLAUDE.md, Commands
```
