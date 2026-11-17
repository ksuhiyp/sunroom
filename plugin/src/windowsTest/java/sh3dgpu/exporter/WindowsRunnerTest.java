// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.exporter;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.eteks.sweethome3d.j3d.Object3DBranchFactory;
import com.eteks.sweethome3d.model.Home;
import com.eteks.sweethome3d.model.Wall;
import java.awt.GraphicsEnvironment;
import java.util.Enumeration;
import javax.media.j3d.Group;
import javax.media.j3d.Node;
import javax.media.j3d.Shape3D;
import org.junit.jupiter.api.Test;

/**
 * Proves the Windows test runner (plugin/tools/windows_test.sh): JUnit runs in SH3D's own Java on
 * the desktop, where Java 3D can build nodes, which the headless WSL unit tests cannot.
 */
class WindowsRunnerTest {
  @Test
  void aWallBuildsJava3DShapesBecauseTheTestRunsOnTheDesktopNotHeadless() {
    assertFalse(GraphicsEnvironment.isHeadless(),
        "Java 3D refuses headless mode: windowsTest must run with the desktop, never -Djava.awt.headless=true");
    Home home = new Home();
    Wall wall = new Wall(0, 0, 500, 0, 10, 250);   // 500 cm long, 10 cm thick, 250 cm high
    home.addWall(wall);

    Object wall3D = new Object3DBranchFactory().createObject3D(home, wall, true);

    assertNotNull(wall3D, "Object3DBranchFactory builds no 3D object for a wall");
    assertTrue(wall3D instanceof Group, "a Wall3D is a branch group: " + wall3D.getClass());
    assertTrue(countShapes((Group)wall3D) >= 1, "the wall's scene graph holds no Shape3D");
  }

  private static int countShapes(Group group) {
    int shapes = 0;
    for (Enumeration<?> children = group.getAllChildren(); children.hasMoreElements(); ) {
      Node child = (Node)children.nextElement();
      if (child instanceof Shape3D) {
        shapes++;
      } else if (child instanceof Group) {
        shapes += countShapes((Group)child);
      }
    }
    return shapes;
  }
}
