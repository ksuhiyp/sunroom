# Sunroom: GPU Photo for Sweet Home 3D

GPU Photo makes photos of your [Sweet Home 3D](https://www.sweethome3d.com) home on your NVIDIA graphics card. It is a
Sweet Home 3D plugin: you choose a view, a size and a quality, watch the image appear, and save it as PNG or JPEG.
The rendering is done by a separate program, the renderer, which the plugin downloads and installs for you. It runs
on your own computer, and your home file is never sent anywhere.

## What you need

- An NVIDIA graphics card, with driver 570.65 or later on Windows, or 570.26 or later on Linux.
- Windows 10 or 11 (x64), or Linux (x86-64).
- Sweet Home 3D 7.4 or later. Tested on 7.6.1 on Windows, and on 7.5's Linux bundle (see Known limits).
- For the renderer, about 168 MB to download and 360 MB on disk on Windows, 231 MB and 560 MB on Linux.
- No administrator rights.

## Install

1. Download `Sunroom-0.9.0.sh3p` from the [release page](https://github.com/ksuhiyp/sunroom/releases/tag/v0.9.0).
2. Open the file with Sweet Home 3D (on Windows, double-click it), then restart Sweet Home 3D.
3. Open a home and choose **Tools → GPU Photo…**.
4. Click **Install renderer…** and wait until it says "The renderer is installed."
5. Click **Render**.

The [user guide](docs/user-guide.md) has every step, the settings, what each message means, and how to uninstall.

## Help

- Report a problem on the [Issues page](https://github.com/ksuhiyp/sunroom/issues). Issues are public: anyone can read
  your report and download what you attach.
- To keep your support file private, or for anything else, email suhaybapps@gmail.com.
- In GPU Photo, **Support file…** saves a zip that helps to find the problem. Nothing is sent by itself.
- Security problems: see [SECURITY.md](SECURITY.md).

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
