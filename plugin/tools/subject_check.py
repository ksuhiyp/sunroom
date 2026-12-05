# Copyright (C) 2026 Suhayb. Licence to be chosen before first distribution (docs/decisions.md).
"""The subject kinds of the eye-verdict bank's boxes (AC-41-2; Phase 2 Plan 9 spec §4.1). A box's subject is what the
question asks the viewer to look at: a MEASURED kind is checked against the case's own layers, a LOOKED kind is left to
Claude's look at the box crop (Task 2 adds the checks; this module holds the kinds for now)."""

MEASURED = ("window-view", "lamp-lit", "wall-white", "sun-patch")
LOOKED = ("wall", "floor", "glass", "mirror", "metal", "wood", "fabric", "sheer-curtain", "lamp-unlit", "shade", "plant",
          "brick", "shadow-contact", "ceiling-join", "dark-corner", "whole-frame")
KINDS = MEASURED + LOOKED
