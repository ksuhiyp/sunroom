# Phase 3 Plan 7 (P3-7): Ready to announce — design

Date: 29 Dec 2026. Status: **approved by Suhayb on 29 Dec 2026** (the donation address still to be confirmed, §4). Roadmap plan P3-7, size S to M, added to Phase 3's
budget by Suhayb on 29 Dec 2026 ("before": 0.9.1 comes before the announcement). Backlog: BL-154, BL-263.

## 1. Intent

Sunroom 0.9.0 is public but not announced. Before the SH3D community is sent to it, the public page should show what it
does, LuxCoreRender should be credited where people see the renders, and a finished image should open in the system's
viewer without saving it first. Suhayb's notes, 29 Dec 2026:

1. Credit LuxCore in the render window and the README.
2. A README that markets the features, with renders of the golden homes and GitHub badges, a donation badge included.
3. View the image in the native image viewer, without Save… (first asked on 7 Dec 2026, BL-154).
4. The history of the community's requests for GPU rendering, and why it was not done for so long.
5. Sweet Home 3D's own installation links in the user guide.

**Non-goals:** the announcement itself and a GitHub Pages site (BL-231), CI, any renderer or look change, new renders, an
Open button in the points-of-view window (it has Open folder).

**Anti-goals:** a claim or a date in the README with no source; a render of a home eTeks' approval does not cover
(`rent-A9` stays out); wording that blames eTeks or SunFlow; a changed file under the published v0.9.0.

## 2. Approaches

| Question | Options | Choice |
| --- | --- | --- |
| When | **0.9.1 before the announcement**: newcomers get everything, the install checks run on 0.9.1. After it: sooner, but the first users miss the button and the credit | Before (Suhayb, 29 Dec 2026) |
| Where the viewed copy lives | **The job's own folder**: already temporary, already pruned, already held while shown. `%TEMP%`: needs its own clean-up. Opening `final.png` itself: a later Brightness move rewrites it while the viewer has it open, and a panorama lacks its 360° tags | The job folder (my call) |
| The renderer in 0.9.1 | **The same 0.15.1 zips, uploaded to v0.9.1 too**, the pin's addresses moved to v0.9.1: the release stays complete and the release check stays as it is. Leaving the pin at v0.9.0: less to upload, but the check would have to change | Same zips, both releases (my call) |
| The README's images | **The 15 Dec gate run's**, 1024 × 768 Standard, renderer 0.12.0; no later renderer changed the image of a home that fits. New High renders: larger, but GPU runs on this PC have crashed it (BL-256) | The gate run's (my call) |

## 3. The plugin, 0.9.1

**Open in viewer.** A button after Save…, on whenever Save… is:

```
[Render] [Stop] [Save…] [Open in viewer]              [Use SH3D photo…] [Close]
```

- It writes the image as shown, at full size, with `ImageSaver.saveFile` (PNG; a Spherical image gets its 360° tags) to
  the shown job's folder, under a new name for each click, so a viewer that still holds an earlier copy is no obstacle.
  Then `Desktop.open`, on a thread of its own as Open folder does it.
- Save…, Open in viewer and the Brightness row are off while the copy is written.
- No viewer, or a failed copy: a plain message that suggests Save…, and a line in `plugin.log`.
- The copy goes when its job folder is pruned. The user guide says it is temporary.

**Credit.** "Rendered with LuxCoreRender" as a link to <https://luxcorerender.org>, in GPU Photo and in GPU photos at
points of view, always shown (today the name appears only in the device line, after the renderer has started). Where the
system cannot open a browser, the address is in the tooltip.

**Tests.** Unit tests for the copy (name, tags, failure), when the button is on, and the texts; the dialog's Windows test
for both windows' layout. Rendering code is unchanged, so no GPU suite.

## 4. The README

In this order:

1. Name, one sentence, badges, one large render (Example7 by day).
2. **Features**: live preview; Draft, Standard, High and Custom minutes; brightness after rendering, without rendering
   again; day, dusk and night from the home's date and time; lamps that glow; depth of field and 360° panoramas; one image
   per saved point of view; its own renderer installer, no admin rights; everything stays on the user's computer. One
   measured time, with its card and size: High at 1024 × 1024 in 37 s on an RTX 3070 Ti (`docs/phase3-log.md`).
3. **Gallery**: Example7 by day and by night, Modern Flat, Tiny Flat 35 m², the Alps hotel outside and its dining room,
   depth of field. Each caption names the home and credits sweethome3d.com, and a community author where one is recorded.
   About seven JPEGs in `docs/images/`, 2 MB at most in all, with their own `REUSE.toml` entry, because the homes are not ours.
4. What you need, Install (Sweet Home 3D first, with its download link), Help: as today.
5. **Why this exists**: the history, §5.
6. **Credits**: LuxCoreRender first, then Intel Open Image Denoise, and Sweet Home 3D by Emmanuel Puybaret / eTeks. It says
   that Sunroom is an independent project, not endorsed by them.
7. **Support the project**: the donation, below.
8. Licences, Known limits, For developers: as today. The NVRTC terms block stays byte for byte (the release check reads it).

**Badges** (shields.io): latest release, downloads, licences, Windows and Linux, Sweet Home 3D 7.4+, NVIDIA, open issues,
donate. No build badge: the repo has no CI, so it would claim something untrue.

**Donation.** Address `0x2cd3aee006eaa534e5c5b87126903936cbfb51ae`, labelled "BTCB (Bitcoin on BNB Smart Chain, BEP20)",
with the warning that native Bitcoin must not be sent to it. The badge links to the section, where the address is text to
copy. **It is not published until Suhayb has compared it with his wallet**: it is all lowercase, so it carries no checksum,
and a typo could not be noticed.

## 5. The history

About 150 words, each fact linked:

- 13 Apr 2011: a user asks on SH3D's forum why the graphics card sits at 0 % (thread 2286). Emmanuel Puybaret answers that
  the best two qualities are computed by the CPU only.
- 25 Oct 2013: feature request #593, "GPU rendering support", still open; #936 asks for RTX on 2 Sep 2019.
- 24 Aug 2018: eTeks publishes a test of other engines. SunFlow is no longer maintained and cannot use the GPU; OpenCL
  failed in every case, LuxRender's runs included. YafaRay came of it in 2020, on the CPU too.
- 20 Feb 2022: Puybaret does not intend to invest that time again, and invites a plug-in that uses another engine.
- Dec 2023: asked again (thread 12635): "If it was simple, it would have been avalaible for a long time."

Sunroom is presented as an answer to the 2022 invitation, made possible by what has changed since: LuxCore's CUDA and OptiX
rendering and a fast denoiser. Each link is opened and each date read again when the text is written.

## 6. The user guide

A first section, **Get Sweet Home 3D**: the official download page (<https://www.sweethome3d.com/download/>), the version
needed (7.4 or later), and to open it once before installing the plugin. Then Open in viewer under "Make a photo".

## 7. Release and order

1. README and user guide, on the branch. What describes 0.9.1 becomes public only with 0.9.1.
2. The plugin's two changes; version 0.9.1; the pin to v0.9.1; release notes, SourceForge ticket text and version checks.
3. Suhayb looks at the README and both windows, and confirms the donation address.
4. The merge, the push and the publishing of v0.9.1, each on Suhayb's OK. v0.9.0's notes then point at v0.9.1.
5. The real download test and Suhayb's install checklist run on 0.9.1, in place of 0.9.0. Then the Phase 3 gate.

**Done when:** the five notes are met in the published v0.9.1, the release check passes, and the checklist is answered.
