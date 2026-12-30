# GPU Photo user guide

GPU Photo makes photos of your Sweet Home 3D home on your NVIDIA graphics card. This guide is for plugin 0.9.1.
For what you need, see the [README](../README.md#what-you-need).

## Get Sweet Home 3D

GPU Photo is a plugin for Sweet Home 3D 7.4 or later. If you do not have it, download it for Windows or Linux from
Sweet Home 3D's official [download page](https://www.sweethome3d.com/download/) and install it. Then start it once
before you install the plugin.

## Install the plugin

1. Download `Sunroom-0.9.1.sh3p` from the [release page](https://github.com/ksuhiyp/sunroom/releases/tag/v0.9.1).
2. Open the file with Sweet Home 3D. On Windows, double-click it. In the Linux bundle, run
   `./SweetHome3D /path/to/Sunroom-0.9.1.sh3p` from Sweet Home 3D's folder.
3. Sweet Home 3D says that the plug-in was imported. Close it completely and start it again.
4. Open a home. **GPU Photo…** is now in the **Tools** menu, and in the menu you get by right-clicking the 3D view.

If opening the file does not work, copy it into Sweet Home 3D's plugins folder yourself, then start Sweet Home 3D:

- Windows: `%APPDATA%\eTeks\Sweet Home 3D\plugins`
- Linux: `~/.eteks/sweethome3d/plugins`

When you install a newer version, delete the older `Sunroom-…sh3p` file from that folder. Sweet Home 3D loads every
plugin file it finds there.

## Install the renderer

The renderer is the program that makes the image. Open **Tools → GPU Photo…**. The window first checks your graphics
card, then offers **Install renderer…**. Click it.

The install window downloads the renderer, checks the download, unpacks it and prepares your graphics card. It takes
about 168 MB to download and 360 MB on disk on Windows, 231 MB and 560 MB on Linux. Preparing takes a few minutes. No
administrator rights are needed. When it says "The renderer is installed.", close it and click **Render** in GPU Photo. You do not need to restart Sweet Home 3D.

GPU Photo renders on your own computer and sends nothing: not your home, not your images. The only download it starts
itself is its renderer, from the project's release page on GitHub, when you install it.

The renderer goes here:

- Windows: `%LOCALAPPDATA%\Sunroom\renderer`
- Linux: `~/.local/share/Sunroom/renderer` (or `$XDG_DATA_HOME/Sunroom/renderer` if you set `XDG_DATA_HOME`)

**Stop** ends the install. What was downloaded is kept, so **Try again** goes on from there. If you stop while the
graphics card is being prepared, the renderer stays installed and your first render prepares the card.

**Install from a file…** is for a computer behind a proxy or without a network. Download the zip for your system from
the release page in a browser, on this computer or another one, then choose it:

- Windows: `sunroom-renderer-0.15.1-windows-x64.zip`
- Linux: `sunroom-renderer-0.15.1-linux-x86_64.zip`

Do not unpack it yourself. The plugin accepts only the zip made for its version.

If the renderer is installed but does not start, GPU Photo offers **Reinstall renderer…**. If it is older than the
plugin needs, install it again from the same window.

## Make a photo

Open a home, set up the view in the 3D view as for any photo, and choose **Tools → GPU Photo…**. The top line names
your graphics card, its memory and its driver.

**Size, Proportions, Date and time.** Set the width and height in pixels. **Proportions** can be 3D view, Square, 4:3,
3:2, 16:9, 2:1, 2.40:1 or Free. **Date, time** sets where the sun is, and so whether
the image is by day, at dusk or at night. These are the same settings Sweet Home 3D's own photo uses: they are kept in
your home only when you change them, and you save the home yourself as usual.

The lens is the one you choose in Sweet Home 3D's **Create photo** window. Depth of field and Spherical (a 360°
panorama) are rendered. Fisheye is not: it is rendered with the Default lens.

**Quality.** **Draft** is the quickest, **Standard** is the usual choice, **High** takes longer for a cleaner image.
**Custom** renders for the number of minutes you set, from 1 to 120. The window remembers your last choice.

**Ceiling lights.** Adds a light under each visible ceiling, as Sweet Home 3D's photos do. It starts as your home is
set, and changing it here does not change your home.

**Lamps.** A lamp that is switched on in your home glows in the image: its glass, or a small bulb where the light is
seen directly, shows its light, while the lamp still lights the room. By day the glowing glass looks evenly lit, and
an opaque shade stays dark outside. There is nothing to set.

**Render and Stop.** **Render** shows a preview that gets cleaner as it goes. **Stop** ends it early and keeps the image
made so far, which is grainier than a finished one. A second render of an unchanged home starts much sooner.

**Brightness.** Move the slider from -3 to +3 EV while rendering or after. It does not render again. **Auto** puts it
back to 0.

**Save…** saves the image as PNG or JPEG. Save the images you want to keep: GPU Photo's own working folders are
temporary. A Spherical image is tagged as a 360° panorama.

**Open in viewer** opens the image in your computer's image viewer without saving it first. It writes a copy of the
image as shown, a PNG at full size, into GPU Photo's working folder for that render, under a new name each time you
click. A Spherical image's copy keeps its 360° tags. The copy is temporary: it is deleted with that folder when GPU
Photo clears its older working folders. Use **Save…** to keep an image. If no viewer can open the copy, a message
says so: save the image with **Save…** and open the file yourself.

**Use SH3D photo…** opens Sweet Home 3D's own photo window.

(**Tools → Export Render Scene…** is for developers: it writes the files the renderer reads.)

## GPU photos at points of view

This makes one image for each saved point of view. First save the views in Sweet Home 3D with
**3D view → Store point of view…**. Then choose **Tools → GPU photos at points of view…** (it is greyed out in a home
with no saved views).

1. Tick the views you want.
2. Choose the size, proportions, quality, Ceiling lights, **Format** (PNG or JPEG) and brightness. They apply to all
   views. With Custom, the minutes count for each view.
3. Click **Render…** and choose a folder.

Each view uses its own camera, date and time and lens. The files are named after the home and the view. A view that
fails is skipped and named; **Stop** saves nothing more. **Open folder** shows the images.

## Messages and what to do

Words such as `<N>` stand for a figure or a name on your screen.

### No graphics card found

> GPU Photo needs an NVIDIA graphics card, and none was found (<reason>).

GPU Photo cannot run on this computer. Use **Use SH3D photo…** instead. If you do have an NVIDIA card, install or
update its driver from nvidia.com and restart the computer.

### Old driver

> The NVIDIA driver <found> is too old: GPU Photo needs <needed> or later. Update the driver from nvidia.com.

Update the driver, restart the computer and open GPU Photo again.

### Size too large

> Too large for this GPU: this size needs about <N> GB of GPU memory and the GPU has <N> GB. <W> × <H> or smaller fits.

Choose the size it names, or a smaller one.

### Not enough free graphics memory

> Not enough free GPU memory for this size: it needs about <N> GB and <N> GB is free (other programs are using <N> GB). Close programs that use the GPU, or try <W> × <H> or smaller.

> Not enough free GPU memory for this home, even with its textures shrunk: it needs about <N> GB and <N> GB is free (other programs are using <N> GB). Close programs that use the GPU.

Close games, video editors, other 3D programs or many browser tabs, then render again. For the first message you can
also choose a smaller size.

### Textures shrunk

> Some textures were shrunk to fit in GPU memory (<N> of <N>; the largest from <N> to <N> px).

The image was made. Some surface pictures are less sharp than in your home. To avoid this, close programs that use the
graphics card or choose a smaller size.

### Ran out of memory

> The GPU ran out of memory. Close programs that use the GPU, or try a smaller size.

> This PC ran out of memory for this render. Close other programs, or try a smaller size.

> Sweet Home 3D ran out of memory while preparing this render. Your home is unchanged. Close other homes, or try a smaller size.

Do what the message says, then render again.

### The renderer stopped

> The renderer stopped unexpectedly. Your home is unchanged, and you can render again.

Render again. If it keeps happening, send a support file.

## Support file and where to send it

In GPU Photo, click **Support file…**. The window lists what the zip will hold: version and graphics card details,
the logs, and the log of your last render. Tick **Add the last scene** to include your home as it was rendered
(shapes, materials and textures), or **Add the last images** to include the pictures. Both are off unless you tick them.
Then click **Save…**.

Nothing is sent: you send the file yourself.

- Publicly, on the [Issues page](https://github.com/ksuhiyp/sunroom/issues). Anyone can read the report and download
  the file.
- Privately, by email to suhaybapps@gmail.com.

The text files in the zip write your user folder as `~` and hide your user name, unless it is shorter than 3 letters.
The names of your homes and of other folders are not hidden. A scene or an image you add shows your home.

## Uninstall

Close Sweet Home 3D, then delete:

1. The plugin file `Sunroom-0.9.1.sh3p` from the plugins folder:
   `%APPDATA%\eTeks\Sweet Home 3D\plugins` on Windows, `~/.eteks/sweethome3d/plugins` on Linux.
2. Sunroom's folder, which holds the renderer, its settings, logs and working files:
   `%LOCALAPPDATA%\Sunroom` on Windows, `~/.local/share/Sunroom` on Linux.
3. On Linux only, the prepared graphics card files in `~/.config/luxcorerender.org`. Keep this folder if another
   program of yours uses LuxCoreRender.

Your homes are not touched.

<!-- How SH3D 7.6.1 installs a .sh3p, read from its source: opening the file calls importPlugin
(vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/SweetHome3D.java:862), which copies it into the first
plugins folder for the next start (vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/plugin/PluginManager.java:418). -->
