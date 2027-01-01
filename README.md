# Sunroom: GPU Photo for Sweet Home 3D

GPU Photo makes photos of your [Sweet Home 3D](https://www.sweethome3d.com) home on your NVIDIA graphics card.

[![Release](https://img.shields.io/github/v/release/ksuhiyp/sunroom?include_prereleases)](https://github.com/ksuhiyp/sunroom/releases)
[![Downloads](https://img.shields.io/github/downloads/ksuhiyp/sunroom/total)](https://github.com/ksuhiyp/sunroom/releases)
[![Issues](https://img.shields.io/github/issues/ksuhiyp/sunroom)](https://github.com/ksuhiyp/sunroom/issues)
[![Licences](https://img.shields.io/badge/licences-GPL--2.0--or--later%20%7C%20Apache--2.0-blue)](LICENSE)
[![Platforms](https://img.shields.io/badge/platforms-Windows%20%7C%20Linux-informational)](#what-you-need)
[![Sweet Home 3D](https://img.shields.io/badge/Sweet%20Home%203D-7.4%2B-orange)](https://www.sweethome3d.com/download/)
[![GPU](https://img.shields.io/badge/GPU-NVIDIA-76B900)](#what-you-need)
[![Donate](https://img.shields.io/badge/donate-BTCB%20(BEP20)-F7931A)](#support-the-project)

![A living and dining room by day, with a glass wall onto a garden and a pool](docs/images/example7-day.jpg)

*Example 7, one of Sweet Home 3D's example homes, by day.
Home: [sweethome3d.com](https://www.sweethome3d.com/examples/).*

## Features

GPU Photo is a Sweet Home 3D plugin. You choose a view, a size and a quality, and watch the image appear.

- **Live preview.** The image gets cleaner as it renders. **Stop** ends it early and keeps the image made so far.
- **Four qualities.** Draft, Standard and High, or Custom: render for the minutes you choose, from 1 to 120.
- **Brightness after rendering.** Make the image brighter or darker while it renders or after, without rendering
  again.
- **Day, dusk or night from your home's date and time**, the same setting Sweet Home 3D's own photo uses.
- **Lamps that glow.** A lamp that is switched on in your home glows in the image and lights the room.
- **Depth of field and 360° panoramas**, from the lens you choose in Sweet Home 3D's Create photo window.
- **One image per saved point of view**, in one batch, each with its own camera, date and time.
- **Save or view.** Save as PNG or JPEG, or open the image in your image viewer without saving it first.
- **Its own renderer.** The image is made by a separate program, the renderer. GPU Photo downloads, checks and
  installs it for you, with no administrator rights.
- **Everything stays on your computer.** The renderer runs on your own computer, and your home file is never sent
  anywhere.

On an NVIDIA GeForce RTX 3070 Ti, Example 7 at High quality and 1024 × 1024 pixels took 37.4 seconds from **Render**
to the finished image (the median of three runs, measured on 22 Dec 2026 with an earlier version of the renderer:
[record](docs/phase3-log.md#p3-1-preset-timing)).

## Gallery

<table>
<tr>
<td width="50%"><img src="docs/images/example7-night.jpg" alt="The same living and dining room at night, lit by its lamps"><br>Example 7 by night. Home: <a href="https://www.sweethome3d.com/examples/">sweethome3d.com</a>.</td>
<td width="50%"><img src="docs/images/example7-dof.jpg" alt="The dining table in front, sharp, and the living room behind it, blurred"><br>Example 7 with the Depth of field lens. Home: <a href="https://www.sweethome3d.com/examples/">sweethome3d.com</a>.</td>
</tr>
<tr>
<td width="50%"><img src="docs/images/modern-flat.jpg" alt="A modern flat's living room, dining table and kitchen in one open space"><br>Modern flat. Home: <a href="https://www.sweethome3d.com/gallery/">sweethome3d.com gallery</a>.</td>
<td width="50%"><img src="docs/images/tiny-flat.jpg" alt="A bed with shelves, a dressing table and a chair in a small flat"><br>Tiny flat in 35 m². Home: <a href="https://www.sweethome3d.com/gallery/">sweethome3d.com gallery</a>.</td>
</tr>
<tr>
<td width="50%"><img src="docs/images/alps-hotel.jpg" alt="A wooden hotel with red shutters in the snow, seen from above with its roof off"><br>Alps Hotel, from above. Home: <a href="https://www.sweethome3d.com/gallery/">sweethome3d.com gallery</a>.</td>
<td width="50%"><img src="docs/images/alps-hotel-dining-room.jpg" alt="A wooden dining room at night, lit by pendant lamps over its tables"><br>Alps Hotel, the dining room at night. Home: <a href="https://www.sweethome3d.com/gallery/">sweethome3d.com gallery</a>.</td>
</tr>
</table>

All seven images above were rendered with Sunroom at Standard quality, 1024 × 768 pixels. The homes are from
sweethome3d.com, and the images are shown with eTeks' permission. They are not under this repository's licences: see
[LICENSES/LicenseRef-Golden-Renders.txt](LICENSES/LicenseRef-Golden-Renders.txt).

## Compared with YafaRay

Each image below is one home seen from the same camera, at 1920 × 1080 pixels (Full HD). On the left is Sweet Home
3D's own YafaRay renderer at its best photo quality (Sweet Home 3D 7.6.1, on the CPU), on the right Sunroom at High (on the
GPU). The strip on each half names the renderer, its quality, its samples per pixel and its time.

**House based on a factory**, by @margauxda7. Home: [sweethome3d.com gallery](https://www.sweethome3d.com/gallery/).

<img src="docs/images/compare/factory-house-day.jpg" width="100%" alt="A living room with a sofa, stairs, a wall clock and glass doors to a terrace, by day: YafaRay on the left, Sunroom on the right">

<img src="docs/images/compare/factory-house-night.jpg" width="100%" alt="The same living room at night, with its ceiling light on: YafaRay on the left, Sunroom on the right">

**Georgia**, by @AeowynFraser. Home: [sweethome3d.com gallery](https://www.sweethome3d.com/gallery/).

<img src="docs/images/compare/georgia-day.jpg" width="100%" alt="A back patio with a wooden pergola, glass doors into the house and dark blue walls, by day: YafaRay on the left, Sunroom on the right">

<img src="docs/images/compare/georgia-night.jpg" width="100%" alt="The same patio at night, with light behind the glass doors and windows: YafaRay on the left, Sunroom on the right">

**Modern flat**. Home: [sweethome3d.com gallery](https://www.sweethome3d.com/gallery/).

<img src="docs/images/compare/modern-flat-day.jpg" width="100%" alt="A dining table with four chairs, a kitchen behind it and a potted palm, by day: YafaRay on the left, Sunroom on the right">

<img src="docs/images/compare/modern-flat-night.jpg" width="100%" alt="The same dining table and kitchen at night, with the ceiling light on: YafaRay on the left, Sunroom on the right">

**Modern Office**. Home: [sweethome3d.com gallery](https://www.sweethome3d.com/gallery/).

<img src="docs/images/compare/modern-office-day.jpg" width="100%" alt="An open office with rows of desks and chairs, tall windows and hanging lamps, by day: YafaRay on the left, Sunroom on the right">

<img src="docs/images/compare/modern-office-night.jpg" width="100%" alt="The same office at night, lit by its lamps and ceiling light: YafaRay on the left, Sunroom on the right">

| Home | Light | YafaRay | Sunroom | Sunroom is |
| --- | --- | --- | --- | --- |
| House based on a factory | Day | 32.3 s | 1 min 9 s | 2.1× slower |
| House based on a factory | Night | 44.8 s | 1 min 5 s | 1.4× slower |
| Georgia | Day | 3 min 56 s | 1 min 14 s | 3.2× faster |
| Georgia | Night | 4 min 34 s | 1 min 6 s | 4.1× faster |
| Modern flat | Day | 9 min 37 s | 1 min 3 s | 9.1× faster |
| Modern flat | Night | 9 min 26 s | 1 min 5 s | 8.7× faster |
| Modern Office | Day | 5 min 56 s | 52.7 s | 6.8× faster |
| Modern Office | Night | 5 min 53 s | 50.7 s | 7.0× faster |

YafaRay's time runs from Sweet Home 3D building its scene to the written image. Sunroom's runs from exporting the
scene out of Sweet Home 3D to the written image (scene load, render, denoise), with a new renderer process for each
image. The PC has an AMD Ryzen 9 5900X (12 cores, 24 threads) and an NVIDIA RTX 3070 Ti, and no other render or
build was running. At Sweet Home 3D's best photo quality, YafaRay does not trace light bouncing between surfaces: its
lighting method is direct lighting, though it still follows light through glass and in mirrors. Sunroom traces light
as it bounces from surface to surface.

- By day, each image has the camera's own date and time if the sun is then at least 15° up, else 14:00 that day.
  Each home keeps its own ceiling light setting (Modern flat's is on).
- By night, it is 23:00 on the camera's date, with the ceiling light on.

Where a sky picture shows through a window or behind the home (the factory house, Georgia, Modern Office), YafaRay draws
it at full brightness at night, so it looks like day. Sunroom darkens the sky seen through windows, but not yet a sky
picture seen directly, as on Georgia's patio ([backlog](docs/backlog.html) item BL-268).

The homes are from sweethome3d.com, and the images are shown with eTeks' permission. They are not under this
repository's licences: see [LICENSES/LicenseRef-Golden-Renders.txt](LICENSES/LicenseRef-Golden-Renders.txt).

## What you need

- An NVIDIA graphics card, with driver 570.65 or later on Windows, or 570.26 or later on Linux.
- Windows 10 or 11 (x64), or Linux (x86-64).
- Sweet Home 3D 7.4 or later. Tested on 7.6.1 on Windows, and on 7.5's Linux bundle (see Known limits).
- For the renderer, about 168 MB to download and 360 MB on disk on Windows, 231 MB and 560 MB on Linux.
- No administrator rights.

## Install

1. Install Sweet Home 3D 7.4 or later from its [download page](https://www.sweethome3d.com/download/), and start it
   once.
2. Download `Sunroom-0.9.1.sh3p` from the [release page](https://github.com/ksuhiyp/sunroom/releases/tag/v0.9.1).
3. Open the file with Sweet Home 3D (on Windows, double-click it), then restart Sweet Home 3D.
4. Open a home and choose **Tools → GPU Photo…**.
5. Click **Install renderer…** and wait until it says "The renderer is installed."
6. Click **Render**.

Upgrading? First delete the older `Sunroom-….sh3p` from Sweet Home 3D's plugins folder
(`%APPDATA%\eTeks\Sweet Home 3D\plugins` on Windows, `~/.eteks/sweethome3d/plugins` on Linux).

The [user guide](docs/user-guide.md) has every step, the settings, what each message means, and how to uninstall.

## Help

- Report a problem on the [Issues page](https://github.com/ksuhiyp/sunroom/issues). Issues are public: anyone can read
  your report and download what you attach.
- To keep your support file private, or for anything else, email suhaybapps@gmail.com.
- In GPU Photo, **Support file…** saves a zip that helps to find the problem. Nothing is sent by itself.
- Security problems: see [SECURITY.md](SECURITY.md).

## Why this exists

Users have asked for GPU rendering in Sweet Home 3D since at least
[2011](https://www.sweethome3d.com/support/forum/viewthread_thread,2286), when Emmanuel Puybaret, its creator,
explained: "Images rendered at the two best quality settings are computed only by the CPU." Feature requests for GPU
rendering ([2013](https://sourceforge.net/p/sweethome3d/feature-requests/593/)) and for NVIDIA RTX
([2019](https://sourceforge.net/p/sweethome3d/feature-requests/936/)) are still open.

A [2018 test](https://www.sweethome3d.com/blog/2018/08/24/photo_rendering_engines_performance_test.html) of four other
engines explains that SunFlow, Sweet Home 3D's excellent engine, is no longer maintained and cannot use the graphics
card. In it, "Use of the OpenCL API failed in all cases." Puybaret's
[YafaRay plug-in](https://www.sweethome3d.com/blog/2020/01/31/yafaray_rendering_plug_in.html) followed, and showed
that a plug-in can bring in an engine not written in Java. In
[2022](https://www.sweethome3d.com/support/forum/viewthread_thread,11612) he noted that YafaRay "still doesn’t use
GPU" and invited others: "If you have the capabilities to program a plug-in able to use another rendering engine, feel
free to contribute". In [2023](https://www.sweethome3d.com/support/forum/viewthread_thread,12635) he wrote: "If it was
simple, it would have been avalaible for a long time."

Sunroom is an answer to that invitation, made possible by LuxCoreRender's CUDA and
[OptiX](https://github.com/LuxCoreRender/LuxCore/releases/tag/luxcorerender_v2.5) rendering and a fast denoiser, Intel
Open Image Denoise.

## Credits

- [LuxCoreRender](https://luxcorerender.org) makes every image. It is a free, open-source, physically based renderer,
  and GPU Photo's renderer is built on it.
- [Intel Open Image Denoise](https://www.openimagedenoise.org) removes the grain from the finished image.
- [Sweet Home 3D](https://www.sweethome3d.com), the free interior design software by Emmanuel Puybaret / eTeks, is
  what GPU Photo plugs into. GPU Photo takes the home's 3D scene from Sweet Home 3D itself, and the homes in the
  pictures above come from sweethome3d.com.

Sunroom is an independent project. It is not made or endorsed by LuxCoreRender, Intel or eTeks.

## Support the project

Sunroom is free. If it helps you, you can send BTCB (Bitcoin on BNB Smart Chain, BEP20) to:

    0x2cd3aee006eaa534e5c5b87126903936cbfb51ae

Use the BNB Smart Chain (BEP20) network only. Do not send native Bitcoin (BTC) to this address: it would be lost.

## Licences

- The plugin (`plugin/`) is under the GNU General Public License, version 2 or later
  ([text](LICENSES/GPL-2.0-or-later.txt)).
- Everything else, the renderer included, is under the Apache License 2.0 ([text](LICENSES/Apache-2.0.txt)),
  except where [LICENSE](LICENSE) says otherwise.
- [LICENSE](LICENSE) says which files are under which.
- The renderer download contains other people's software. Its licences are in `renderer/LICENSE` and
  `renderer/THIRD-PARTY-NOTICES.txt` inside each renderer zip.

The renderer's pyluxcore library contains code under the GPL 2.0 or later and, on Linux, the LGPL 2.1. Its complete
source is offered for at least three years: see "Source code offer" in the zip's THIRD-PARTY-NOTICES.txt, or write to
suhaybapps@gmail.com.

One part of the renderer has its own terms:

```
Terms for NVRTC

This renderer includes NVIDIA's CUDA runtime compiler (NVRTC), version 12.8, unmodified. NVRTC is NVIDIA's
software. It is licensed under the NVIDIA CUDA Toolkit End User License Agreement, whose full text is the
License.txt file in the nvidia_cuda_nvrtc_cu12-12.8.93.dist-info folder of the renderer's site-packages, and not under the Apache
License 2.0 that covers the rest of the renderer. Using NVRTC means accepting these terms:

- Use NVRTC only as part of this renderer, on a system with an NVIDIA GPU.
- Do not copy NVRTC out of this renderer to distribute it on its own, and do not sublicense it.
- Do not reverse engineer, decompile or disassemble NVRTC, and do not remove NVIDIA's copyright or other notices.
- Do not use NVRTC in a system whose failure could cause injury, death or catastrophic loss.
- NVRTC is subject to U.S. export control and sanctions laws: do not export it or use it where those laws forbid.
- NVIDIA provides NVRTC "as is", without warranty. NVIDIA does not sponsor or endorse this project.
```

## Known limits

- The look of the images ships as it is. It is physically based, so images differ from Sweet Home 3D's own photos.
- The Fisheye lens is not rendered yet: such a view is rendered with the Default lens.
- There is no CPU rendering. Without a suitable NVIDIA card, use Sweet Home 3D's own photo.
- Linux: installing the renderer, the graphics card check, preparing the card and one render were tested without a
  window, with the Java of Sweet Home 3D 7.5's Linux bundle. The plugin's windows have not been seen on Linux.
- macOS is not supported.

## For developers

Start with [CLAUDE.md](CLAUDE.md) (decisions, rules and commands), the [roadmap](docs/roadmap.html), the
[backlog](docs/backlog.html) and the rest of [docs/](docs/).
