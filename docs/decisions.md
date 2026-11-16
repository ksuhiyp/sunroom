# Decisions log

Newest first. One entry per non-obvious choice: date, decision, why, alternatives.
Entries up to 16 Nov 2026 were made in the claude.ai planning chat.

| Date | Decision | Why | Alternatives considered |
| --- | --- | --- | --- |
| 2026-11-16 | Build SH3D in a copy (`out/sh3d-build`, git-ignored), never inside `vendor/` | The default Ant target writes `build/` and `install/SweetHome3D-7.6.1.jar` into the source tree; a copy keeps `vendor/` byte-identical to upstream | Build in place (adds files under `vendor/`); Ant `-Dbasedir` (breaks relative `src` paths) |
| 2026-11-16 | JDK 11 (Temurin 11.0.33+10) and Ant 1.10.18 unpacked in `~/.local/opt`, SHA-256/512 verified | No sudo needed; Arch ships only a Java 27 runtime here; SH3D bundles Java 11 on Windows, so 11 is the runtime to match | `pacman -S jdk11-openjdk ant` (system-wide, needs sudo) |
| 2026-11-16 | Git root is `sh3d-gpu/` (branch `main`); SH3D source lives in git-ignored `vendor/SweetHome3D-7.6.1-src`; `.claude/settings.json` (Superpowers plugin) is force-added because the global gitignore excludes `.claude` | Matches CLAUDE.md layout and README setup; keeps 240 MB of upstream source out of history | Repo one level up tracking the source (first attempt, replaced with Suhayb's OK) |
| 2026-11-05 | Reference source is SH3D 7.6.1; build and test against the installed version | Newest source Suhayb supplied; 7.7 source not published | 7.5 source (older) |
| 2026-11-05 | Plugin declares `applicationMinimumVersion=7.4` | `PluginManager` compares against `Home.CURRENT_VERSION` = 7400 in 7.6.1; "7.6" is silently ignored | — |
| 2026-11-05 | v1 ships its own "GPU Photo" dialog instead of joining SH3D's renderer combo box | Renderers load via `Class.forName` from SH3D's class loader; plugins get a separate `URLClassLoader` | Installer that adds a JAR to SH3D's classpath and sets `rendererClassNames`; a fork |
| 2026-11-05 | Exporter copies `AbstractPhotoRenderer` helpers rather than calling them | Package-private, unreachable from the plugin class loader; GPL allows copying with attribution | Reflection (fragile) |
| 2026-11-05 | Exporter re-implements geometry rules G1–G13; SunFlow tuning T1–T12 is replaced | Audit of `PhotoRenderer` shows the photo path changes geometry, not only shading | Reading the 3D view's scene graph as-is (misses ground, ceilings, de-duplication) |
| 2026-11-05 | Ship as a plugin, not a fork | Plugin API reaches home, cameras and menus; no rebuild of SH3D needed | Fork SH3D |
| 2026-11-05 | Scene contract = glTF 2.0 + KHR extensions + `SH3D_render` JSON | Light, validated, toolable in Java and TypeScript; OpenPBR used as the material vocabulary | OpenUSD (heavy, no Java writer); direct LuxCore SDL |
| 2026-11-05 | Native sidecar process over stdin/stdout | Isolates GPU driver crashes and OOM; keeps JDK 11; clean GPL/Apache boundary; same binary becomes the cloud worker | In-process JNI; FFM (needs JDK 22+) |
| 2026-11-05 | LuxCoreRender 2.10.x (CUDA + OptiX) + OIDN 2.x | NVIDIA-only target; Apache-2.0; arch-viz focus | Cycles (fallback if other vendors needed), Mitsuba 3, OSPRay |
| 2026-11-05 | Scope: NVIDIA on Windows/Linux, stills only, physically based look; personal POC first, then cloud service | Suhayb's answers | Video; matching SunFlow's look |
| 2026-11-05 | GPL obligations: plugin GPL-compatible; cloud API and worker may stay closed | GPL follows distribution; SH3D is GPL v2-or-later, so GPLv3 + Apache-2.0 is possible | — (not legal advice) |
