# Audit: SH3D extension points

> Draft written in the claude.ai planning chat from `SweetHome3D-7.6.1-src.zip` on 5 Nov 2026.
> Phase 0 task: re-verify every `file:line` against `vendor/` and correct anything that moved.
> Abbreviations: PR = `j3d/PhotoRenderer.java`, APR = `j3d/AbstractPhotoRenderer.java`, YR = `j3d/YafarayRenderer.java`.

A cloud render button and even a local GPU renderer can ship as a plugin, with no fork. A fork is only needed to put the GPU engine inside SH3D's built-in photo dialog.

| Hook | What it gives | Use it for |
| --- | --- | --- |
| Plugin API: subclass `Plugin`, return `PluginAction[]` from `getActions()` ([plug-in guide](https://www.sweethome3d.com/?p=4964)) | Menu items and toolbar buttons; `getHome()` for walls, rooms, furniture, cameras; `getUndoableEditSupport()` | “Render in cloud” menu item, own render dialog, job status |
| Packaging: a `.sh3p` JAR with `ApplicationPlugin.properties` (`name`, `class`, `version`, `applicationMinimumVersion`, `javaMinimumVersion`) | Installed by double-click or dropped in the user's plugins folder; loaded at launch | Distribution without touching the user's SH3D install |
| Renderer subclasses inside a plugin | The Photo-video rendering plug-in already ships its own `AdvancedYafarayRenderer` / `AdvancedAbstractPhotoRenderer` classes ([forum](https://www.sweethome3d.com/support/forum/printpost_post,55856)) | Proof a plugin can carry an `AbstractPhotoRenderer` subclass and the Java 3D export code |
| `.sh3d` file | A ZIP holding `Home.xml` (DTD-defined, since 5.3) plus model and texture entries ([5.3 notes](https://sweethome3d.com/blog/2016/11/18/sweet_home_3d_5_3.html)) | Upload the raw project as an archive for re-export or support |
| Fork | Needed only to change the photo panel UI itself; its renderer list can be extended without a fork (see below) | Later, if the GPU engine should replace SunFlow in the stock UI |

Constraints to respect: the guide supports only the `plugin`, `model`, `tools` and `viewcontroller` packages as stable; the scene export needs `j3d` classes too, so pin the plugin to tested SH3D versions with `applicationMinimumVersion`. Model objects are not thread-safe: read the home on the Swing event thread, then export off it.

Scene export runs on the user's machine for v1. Building geometry from `Home.xml` on the server would mean running SH3D's Java 3D code headless there, which is unproven; keep it as a later option once raw `.sh3d` uploads are archived.

**Verified in the 7.6.1 source:**

- **Renderer list is a system property.** The photo dialog's renderer combo box reads `com.eteks.sweethome3d.j3d.rendererClassNames` (default: SunFlow, YafaRay) (APR:103–114). The choice is saved per camera and in preferences (`PhotoController.java`:156–160, 217–225).
- **But a plugin cannot fill it.** Renderer classes are loaded with `Class.forName` from SH3D's own class loader (APR:85), while each plugin gets its own `URLClassLoader` (`PluginManager.java`:155). Two no-fork routes remain: the plugin opens its own “GPU photo” dialog (recommended for v1), or an installer puts the renderer JAR on SH3D's classpath and sets the property in the launcher options.
- **Version gotcha.** `applicationMinimumVersion` is compared with `Home.CURRENT_VERSION`, which is 7400 in 7.6.1 (`Home.java`:49; `PluginManager.java`:239–257). A plugin declaring “7.6” is silently ignored on 7.6.1; declare “7.4”.
- **Helpers are package-private.** `AbstractPhotoRenderer`'s export helpers (vertex, normal and UV export, triangle de-duplication, sun direction) are not reachable from another class loader, so the exporter copies them; the plugin's GPL-compatible license allows that.
- **Plugin API surface:** `getHome()`, `getHomeController()`, `getUserPreferences()`, `getPluginClassLoader()`, `getUndoableEditSupport()` (`Plugin.java`:94–246).
- **Threading pattern to copy:** the photo dialog renders a clone of the home on a single-thread executor (`PhotoPanel.java`:803–811).
- **Quality levels:** values 2 and 3 use the ray tracer with the LOW and HIGH profiles; 0 and 1 use the Java 3D off-screen view (`PhotoPanel.java`:819–824, 851–859).
