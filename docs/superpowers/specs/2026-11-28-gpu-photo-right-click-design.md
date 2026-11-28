# GPU Photo in the 3D view's right-click menu — short design

Date: 28 Nov 2026. Status: approved by Suhayb (28 Nov), backlogged for Phase 3 as **BL-079** (P3, S). Not in Phase 2's
budget; it starts only when Phase 3's design and budget are approved.

## Intent

Suhayb wants GPU Photo reachable from a right-click, as its own entry, next to SH3D's own photo items. **Tools → GPU
Photo…** stays where it is.

## Approaches considered

1. **Move Sunroom into SH3D's own Create photo window** (a third entry in its Renderer dropdown, with Sunroom's options
   added to that window). Dropped by Suhayb on 28 Nov ("lets keep it in tools then"). Why it was hard: SH3D builds the
   dropdown from the system property `com.eteks.sweethome3d.j3d.rendererClassNames`
   (`vendor/.../j3d/AbstractPhotoRenderer.java:104`), but loads each class with `Class.forName` from its own class
   loader (`AbstractPhotoRenderer.java:85`), which cannot see plugin classes, so the entry is dropped silently; the
   workaround (defining a bridge class in SH3D's loader through `MethodHandles.privateLookupIn` on its Java 11) was
   unproven. The window has no way to add controls, the dropdown shows only at the top two quality levels, which map to
   LOW and HIGH only (`vendor/.../swing/PhotoPanel.java:821-825`), and the same list feeds the Video window and Create
   photos at points of view (`VideoPanel.java:784`, `PhotosPanel.java:646`).
2. **A separate entry in the 3D view's right-click menu** (chosen). Small, leaves SH3D's window untouched.

## Design

- **Where:** the 3D view's right-click menu, which holds SH3D's Create photo…, Create photos at points of view… and
  Create video… (`vendor/.../swing/HomePane.java`, the `view3DPopup` block). The plan's right-click menu has no photo
  items, so nothing goes there. GPU Photo… gets its own group between separators, under the photo and video group and
  above Export to OBJ format…:

  ```
  Create photo…
  Create photos at points of view…
  Create video…
  ──────────────
  GPU Photo…
  ──────────────
  Export to OBJ format…
  ```

- **How:** SH3D's plugin API places actions only in the menu bar and the toolbar (`PluginAction.Property`: `MENU`,
  `TOOL_BAR`; no popup property), and HomePane's Swing wrapper for a plugin action (`ActionAdapter`) is private. So the
  plugin adds the item itself once the home's window is built (after `getActions()`, e.g. on a later event-thread turn):
  the 3D view is `getHomeController().getHomeController3D().getView()`, its menu `getComponentPopupMenu()`. The item
  runs the same `GpuPhotoAction` as the Tools entry (one GPU Photo dialog per home) and follows its enabled state and its
  name from the plugin's bundle.
- **Fallback:** no 3D view, no right-click menu, or a menu laid out differently (a later SH3D) → the item is not added,
  nothing fails, the Tools entry stays. If the Export to OBJ format… item cannot be found, append the group at the end.
- **Test:** a `windowsTest` that opens a home through SH3D's plugin machinery (as the existing tests do, jobs under
  `sunroom.jobs`), checks the item is in the 3D view's menu in its group and that it opens GPU Photo.

## Left to the builder

The exact insertion lookup (matching Export to OBJ format… by its action's name or by position), whether the item shows
an icon (SH3D's own popup items use `ResourceAction.PopupMenuItemAction`), the timing hook, and the plugin version bump.
