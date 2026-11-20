// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import com.eteks.sweethome3d.model.Home;
import java.util.Map;
import java.util.Objects;
import java.util.WeakHashMap;

/**
 * GPU Photo's brightness of each open home, for the SH3D session (spec: "sent with the next render of that home in
 * the SH3D session; it is not stored in the home"). The home is never changed: the values live here, keyed weakly by
 * the {@link Home} object (SH3D's {@code Home} has identity equality), so a closed home's entry goes with it. The
 * map is static: the plugin's classes are loaded once per SH3D session, shared by every home's GPU Photo.
 */
public final class ExposureMemory {
  private static final Map<Home, Double> EXPOSURES = new WeakHashMap<Home, Double>();

  private ExposureMemory() {
  }

  /** The home's brightness, EV; 0 (the automatic exposure) when GPU Photo never changed it in this session. */
  public static synchronized double get(Home home) {
    Double exposureEv = EXPOSURES.get(Objects.requireNonNull(home, "home"));
    return exposureEv != null ? exposureEv : 0;
  }

  /** Remembers the home's brightness, EV, for the rest of the session. */
  public static synchronized void put(Home home, double exposureEv) {
    EXPOSURES.put(Objects.requireNonNull(home, "home"), exposureEv);
  }
}
