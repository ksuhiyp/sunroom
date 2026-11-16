# Audit: SH3D extension points

> Draft written in the claude.ai planning chat from `SweetHome3D-7.6.1-src.zip` on 5 Nov 2026.
> **Verified against `vendor/SweetHome3D-7.6.1-src` on 16 Nov 2026** (Phase 0, step 1). Every
> `file:line` was opened and checked; wrong lines were fixed in place and a **Verified** column
> added (Yes / Corrected / Wrong; “External” = the claim rests on a web source, not on `vendor/`).
>
> Abbreviations (under `vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/`):
> PR = `j3d/PhotoRenderer.java`, APR = `j3d/AbstractPhotoRenderer.java`,
> YR = `j3d/YafarayRenderer.java`, PM = `plugin/PluginManager.java`.

A cloud render button and even a local GPU renderer can ship as a plugin, with no fork. A fork is only needed to put the GPU engine inside SH3D's built-in photo dialog.

| Hook | What it gives | Use it for | Verified |
| --- | --- | --- | --- |
| Plugin API: subclass `Plugin`, return `PluginAction[]` from `getActions()` ([plug-in guide](https://www.sweethome3d.com/?p=4964)) | Menu items and toolbar buttons; `getHome()` for walls, rooms, furniture, cameras; `getUndoableEditSupport()` | “Render in cloud” menu item, own render dialog, job status | Yes (`plugin/Plugin.java`:192, 222, 246) |
| Packaging: a `.sh3p` JAR with `ApplicationPlugin.properties` (**required:** `name`, `class`, `description`, `version`, `license`, `provider`, `applicationMinimumVersion`, `javaMinimumVersion`; optional `id`) | Installed by double-click or dropped in the user's plugins folder; loaded at launch | Distribution without touching the user's SH3D install | Corrected (PM:76–82, 185–209) |
| Renderer subclasses inside a plugin | The Photo-video rendering plug-in already ships its own `AdvancedYafarayRenderer` / `AdvancedAbstractPhotoRenderer` classes ([forum](https://www.sweethome3d.com/support/forum/printpost_post,55856)) | Proof a plugin can carry an `AbstractPhotoRenderer` subclass and the Java 3D export code | External; consistent with PM:155 (see below) |
| `.sh3d` file | A ZIP holding `Home.xml` (DTD-defined, since 5.3) plus model and texture entries ([5.3 notes](https://sweethome3d.com/blog/2016/11/18/sweet_home_3d_5_3.html)) | Upload the raw project as an archive for re-export or support | Yes (`io/DefaultHomeOutputStream.java`:167–168) |
| Fork | Needed only to change the photo panel UI itself; its renderer list can be extended without a fork (see below) | Later, if the GPU engine should replace SunFlow in the stock UI | Yes (APR:103–114) |

Constraints to respect: the guide supports only the `plugin`, `model`, `tools` and `viewcontroller` packages as stable; the scene export needs `j3d` classes too, so pin the plugin to tested SH3D versions with `applicationMinimumVersion`. Model objects are not thread-safe: read the home on the Swing event thread, then export off it.

Scene export runs on the user's machine for v1. Building geometry from `Home.xml` on the server would mean running SH3D's Java 3D code headless there, which is unproven; keep it as a later option once raw `.sh3d` uploads are archived.

> **Tested 16 Nov 2026 (Phase 0 benchmark):** Java 3D 1.6 **refuses headless mode**. Creating the
> first scene-graph node runs `VirtualUniverse`'s static initialiser, and
> `MasterControl.loadLibraries` throws `HeadlessException` under `-Djava.awt.headless=true`.
> On Linux without a desktop it also needs X11 client libraries (`libXtst`). A server-side
> exporter would therefore need a virtual display (e.g. Xvfb) plus those libraries. The plugin is
> unaffected: it runs inside SH3D's desktop JVM.

## Verified in the 7.6.1 source

| Claim | Where | Verified | Note |
| --- | --- | --- | --- |
| **Renderer list is a system property.** The photo dialog's renderer combo box reads `com.eteks.sweethome3d.j3d.rendererClassNames` (default: SunFlow, YafaRay). The choice is saved per camera and in preferences. | APR:103–114; `viewcontroller/PhotoController.java`:156–160, 217–225 | Yes | `getAvailableRenderers()` keeps a class only if `createInstance` does not fall back to `PhotoRenderer` (APR:108–110), i.e. it must load **and** report `isAvailable()`. |
| **But a plugin cannot fill it.** Renderer classes are loaded with `Class.forName` from SH3D's own class loader, while each plugin gets its own `URLClassLoader`. Two no-fork routes remain: the plugin opens its own “GPU photo” dialog (recommended for v1), or an installer puts the renderer JAR on SH3D's classpath and sets the property in the launcher options. | APR:85; PM:155 | Yes | The plugin loader's **parent is SH3D's loader** (PM:155), so plugin code sees every public SH3D class; the reverse lookup from APR:85 cannot see plugin classes. |
| **Version gotcha.** `applicationMinimumVersion` is compared with `Home.CURRENT_VERSION`, which is 7400 in 7.6.1. A plugin declaring “7.6” is silently ignored on 7.6.1; declare “7.4”. | `model/Home.java`:49; PM:239–257 | Yes | Check is major = 7400/1000 and minor = (7400/100) % 10 = 4 (PM:244, 251). “Silently” = only a `System.err` line (PM:196–199), nothing in the UI. |
| **Helpers are package-private.** `AbstractPhotoRenderer`'s export helpers (vertex, normal and UV export, triangle de-duplication, sun direction) are not reachable from another class loader, so the exporter copies them; the plugin's GPL-compatible license allows that. | APR:278–505 (draft cited no lines) | Yes | No access modifier on `getSunDirection` (278), `generateTextureCoordinates` (291), `exportVertex` (323), `exportNormal` (336), `exportTextureCoordinates` (353), `exportIndexedTriangle` (382), `exportTriangle` (433), `Triangle` (459), `PhotoObject3DFactory` (534). `getRenderingParameterValue` is `protected` (172). |
| **Plugin API surface:** `getHome()`, `getHomeController()`, `getUserPreferences()`, `getPluginClassLoader()`, `getUndoableEditSupport()`. | `plugin/Plugin.java`:94–246 | Yes | 94, 178, 192, 208, 222; `getActions()` is the abstract method at 246; `init()` / `destroy()` hooks at 231, 238. |
| **Threading pattern to copy:** the photo dialog renders a clone of the home on a single-thread executor. | `swing/PhotoPanel.java`:796–806 | Corrected (was 803–811) | Clone at 798, selection cleared at 799–800, executor at 801–806. Clearing the selection matters: it hides `sweethome3d_light…` marker shapes in the render (`j3d/HomePieceOfFurniture3D.java`:1045–1054). |
| **Quality levels:** values 2 and 3 use the ray tracer with the LOW and HIGH profiles; 0 and 1 use the Java 3D off-screen view. | `swing/PhotoPanel.java`:820–825, 851–859 | Corrected (was 819–824) | Values are slider − 1 (`swing/PhotoSizeAndQualityPanel.java`:229, 277): dialog levels 1–4 map to 0–3. |

## Missed by the draft

- **Required plugin keys.** `description`, `license` and `provider` are mandatory, as are the
  five the draft listed; a missing key logs to `System.err` and the plugin is skipped
  (PM:216–217). Only `id` is optional (PM:205).
- **Properties may live in a package folder.** `ApplicationPlugin.properties` can sit at any
  path inside the JAR; the path becomes the resource-bundle family, so it can be localised
  (`ApplicationPlugin_fr.properties`) (PM:145–159).
- **Duplicate names: first loaded wins.** A second plugin with the same `name` is ignored
  (PM:212–215). An upgrade must replace the old `.sh3p`, not sit next to it.
- **Java check uses `javaMinimumVersion`** via `OperatingSystem.isJavaVersionGreaterOrEqual`
  (PM:188–193). Bundled runtimes per `build.xml`: Windows Zulu 11 (52), macOS Zulu 15 (53–54),
  **Linux JRE 8u202** (58, copied at 1479–1482). A plugin that must load on stock Linux SH3D
  has to declare `1.8` and compile for Java 8 (flagged in `docs/decisions.md` P-001).
- **Plugins folder name** is `plugins` under the application folder (`SweetHome3D.java`:170);
  CLAUDE.md's per-OS paths are the user-level locations.
- **G2 is reproducible from the plugin.** `PhotoObject3DFactory` is package-private, but it only
  subclasses the public `Object3DBranchFactory` (`j3d/Object3DBranchFactory.java`:37) and calls
  the public `Room3D(Room, Home, boolean, boolean)` constructor (`j3d/Room3D.java`:74).

## Flags on decisions (not changed)

- The decision “v1 ships its own GPU Photo dialog … plugins get a separate `URLClassLoader`”
  stands, but its reason is narrower than written: the plugin **can** load and subclass public
  `j3d` classes (parent-first loader); what it cannot do is get its class named in
  `rendererClassNames`, and it cannot call package-private helpers.
