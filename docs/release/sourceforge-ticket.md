# SourceForge plug-ins tracker ticket

Attach `Sunroom-0.9.1.sh3p`.

## Title

GPU Photo (Sunroom): photo rendering on NVIDIA graphics cards

## Text

GPU Photo is a plug-in that makes photos of a home on an NVIDIA graphics card, using LuxCoreRender. It adds
"GPU Photo..." and "GPU photos at points of view..." to the Tools menu, with a live preview, four quality settings,
a brightness slider, PNG or JPEG output and Open in viewer. The plug-in installs its renderer itself on first use
(about 168 MB to download and 360 MB on disk on Windows, 231 MB and 560 MB on Linux; no administrator rights).
Rendering happens on your own computer.

Needs:
- an NVIDIA graphics card, with driver 570.65 or later (Windows) or 570.26 or later (Linux);
- Windows 10 or 11 x64, or Linux x86-64;
- Sweet Home 3D 7.4 or later (tested on 7.6.1 on Windows).

Known limits: the Fisheye lens is rendered as the Default lens; there is no CPU rendering; the plug-in's windows have
not been seen on Linux (the install and a render were tested there without a window); macOS is not supported.

Licences: the plug-in is GPL-2.0-or-later, the renderer Apache-2.0. The renderer download carries its third-party
notices, including NVIDIA's terms for the NVIDIA part.

Download and source: https://github.com/ksuhiyp/sunroom/releases/tag/v0.9.1

Contact: suhaybapps@gmail.com. Problems can be reported at https://github.com/ksuhiyp/sunroom/issues (public).
