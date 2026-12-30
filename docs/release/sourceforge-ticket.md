# SourceForge plug-ins tracker ticket

Posted by Suhayb on 30 Dec 2026: https://sourceforge.net/p/sweethome3d/plug-ins/72/, with `Sunroom-0.9.1.sh3p` attached.
The title and text below are as posted.

## Title

GPU Photo (Sunroom): photo rendering on NVIDIA graphics cards

## Text

Hello everyone,

GPU Photo is a free, open-source plug-in that renders photos of your home on your NVIDIA graphics card, with LuxCoreRender. You choose a view, a size and a quality, and watch the image appear.

As an example, Sweet Home 3D's Example 7 at High quality, 1024 × 1024, took about 37 seconds on a GeForce RTX 3070 Ti (measured with an earlier version of the renderer).

**Features**

- Live preview: stop at any time and keep the image made so far
- Draft, Standard and High quality, or a render time you choose (1 to 120 minutes)
- Brightness you can change during or after the render, without rendering again
- Day, dusk or night from your home's date and time, and lamps that glow
- Depth of field and 360° panoramas
- One image per saved point of view, in one batch
- PNG or JPEG output

Rendering happens on your own computer, and your home file is never sent anywhere.

**What you need**

- An NVIDIA graphics card, with driver 570.65 or later (Windows) or 570.26 or later (Linux)
- Windows 10 or 11 x64, or Linux x86-64
- Sweet Home 3D 7.4 or later (tested on 7.6.1 on Windows)

**How to use it**

1. Download the attached `Sunroom-0.9.1.sh3p`, open it with Sweet Home 3D, then restart Sweet Home 3D.
2. Open a home and choose **Tools > GPU Photo...**
3. Click **Install renderer...** the first time. It downloads about 168 MB on Windows (360 MB on disk) or 231 MB on Linux (560 MB on disk). No administrator rights are needed.
4. Click **Render**.

**Known limits**

- No CPU rendering, and no macOS version.
- Images look different from Sweet Home 3D's own photos.
- The Fisheye lens is rendered as the Default lens.
- Very large images need a lot of memory, and Draft quality can end without an image at 4096 × 3072 and above.
- On Linux, installing and rendering were tested, but only without a window. If you try it there, please tell me how it goes.

**Links**

- Pictures and source code: https://github.com/ksuhiyp/sunroom
- User guide: https://github.com/ksuhiyp/sunroom/blob/v0.9.1/docs/user-guide.md
- Problems: https://github.com/ksuhiyp/sunroom/issues (public), or suhaybapps@gmail.com

The plug-in is GPL-2.0-or-later and the renderer Apache-2.0. The renderer download carries its third-party notices, including NVIDIA's terms for the NVIDIA part.

Thank you to Emmanuel Puybaret for Sweet Home 3D, and to the LuxCoreRender and Intel Open Image Denoise projects. Sunroom is an independent project, not made or endorsed by them.

This is an early version, so your feedback is very welcome.
