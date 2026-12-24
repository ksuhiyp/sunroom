// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import com.eteks.sweethome3d.model.AspectRatio;
import com.eteks.sweethome3d.model.Home;
import com.eteks.sweethome3d.model.HomeEnvironment;
import java.awt.Color;
import java.awt.Component;
import java.awt.Dimension;
import java.awt.event.ComponentAdapter;
import java.awt.event.ComponentEvent;
import java.awt.event.ComponentListener;
import java.awt.event.ItemEvent;
import java.beans.PropertyChangeListener;
import java.text.MessageFormat;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.ResourceBundle;
import javax.swing.DefaultComboBoxModel;
import javax.swing.DefaultListCellRenderer;
import javax.swing.JComboBox;
import javax.swing.JFormattedTextField;
import javax.swing.JList;
import javax.swing.JSpinner;
import javax.swing.JTextArea;
import javax.swing.SpinnerNumberModel;
import javax.swing.UIManager;
import javax.swing.text.DefaultFormatter;
import sh3dgpu.exporter.ExportOptions;

/**
 * The photo's size and proportions, shown and written as SH3D's Create photo shows and writes them
 * ({@link PhotoSettings}, BL-080): a width spinner, a height spinner and the Proportions list (3D view, Square, 4:3,
 * 3:2, 16:9, 2:1, 2.40:1, Free). GPU Photo and the batch window each build one and lay its three controls out (BL-082).
 *
 * <p>The controls open on the home's stored proportions and width, and the height those proportions give the width
 * ({@link PhotoSettings#heightFor}: the 3D view's shape for "3D view", none for Free). Building the row writes nothing.
 * What the user changes is written into the home at once: the size, with its other side following the proportions;
 * the proportions, with the height they give. The row follows the home's photo width, height and proportions, so a
 * change in an open Create photo shows here; its own writes are not shown back, as Create photo's are not
 * (PhotoController:172-176). The 3D view's resizing moves the height of "3D view" without writing it. A change the
 * home makes, or the 3D view's, never writes anything: the quiet flags keep the spinners' and the list's listeners
 * from writing a value the row sets itself.
 *
 * <p>Swing event thread only, like SH3D's own views: the home and the 3D view are read here.
 */
final class PhotoSizeRow {
  /** Every key of package.properties the row reads: the names of the proportions. */
  static final List<String> LABEL_KEYS = Collections.unmodifiableList(new ArrayList<String>(Key.ALL));

  private static final Color PROBLEM_COLOR = new Color(0xB0, 0x00, 0x20);
  /** The home's photo settings the row shows and follows. */
  private static final HomeEnvironment.Property[] PHOTO_PROPERTIES = {HomeEnvironment.Property.PHOTO_WIDTH,
      HomeEnvironment.Property.PHOTO_HEIGHT, HomeEnvironment.Property.PHOTO_ASPECT_RATIO};

  private final Home home;
  private final ResourceBundle labels;
  /** SH3D's 3D view, whose shape the "3D view" proportions follow; null if SH3D has none (no Java 3D). */
  private final Component view3D;
  private final ComponentListener view3DListener = new ComponentAdapter() {
    @Override
    public void componentResized(ComponentEvent event) {
      view3DResized();
    }
  };
  /** Shows the home's photo settings again when they change elsewhere (Create photo). */
  private final PropertyChangeListener homeListener = event -> homeChanged();
  private final JSpinner widthSpinner;
  private final JSpinner heightSpinner;
  /** {@link PhotoSettings#CHOICES}, and a proportions value of a later SH3D's the home holds, once shown. */
  private final DefaultComboBoxModel<AspectRatio> proportionChoices =
      new DefaultComboBoxModel<AspectRatio>(PhotoSettings.CHOICES.toArray(new AspectRatio[0]));
  private final JComboBox<AspectRatio> proportionsList = new JComboBox<AspectRatio>(proportionChoices);
  /** Why the size cannot be rendered, under the row; hidden while there is no reason. */
  private final JTextArea problemLine = new JTextArea(2, 40);
  /** Run after each change of the width or the height shown. */
  private final List<Runnable> changeListeners = new ArrayList<Runnable>();

  private boolean closed;
  /** Whether the controls are on: {@link #setEnabled}, off while a batch runs. */
  private boolean enabled = true;
  /** Whether the list is on as far as the lens goes: {@link #setProportionsEnabled}, off for a Fisheye or Spherical. */
  private boolean proportionsEnabled = true;
  /** The controls are being set from the home: their listeners must not write the values back. */
  private boolean updatingFromHome;
  /** One side of the size is being set from the other, or from the 3D view: the spinners' listeners write nothing. */
  private boolean adjustingSize;
  /** The row is writing the user's change into the home: the home's listener does not show it back. */
  private boolean writingToHome;

  /**
   * Builds the controls on the home's settings ({@link #showHomeSettings()}) and starts following the home and the 3D
   * view; writes nothing.
   *
   * @param home the open home: its photo size and proportions are read, and written when the user changes them
   * @param view3D SH3D's 3D view, whose shape "3D view" follows; null if SH3D has none
   * @param labels the plugin's package.properties, holding {@link #LABEL_KEYS}
   */
  PhotoSizeRow(Home home, Component view3D, ResourceBundle labels) {
    this.home = Objects.requireNonNull(home, "home");
    this.labels = Objects.requireNonNull(labels, "labels");
    this.view3D = view3D;
    widthSpinner = sizeSpinner(1);   // the home's values come with showHomeSettings(), once the listeners are on
    heightSpinner = sizeSpinner(1);
    proportionsList.setRenderer(new DefaultListCellRenderer() {
      @Override
      public Component getListCellRendererComponent(JList<?> list, Object value, int index, boolean selected,
                                                    boolean focused) {
        return super.getListCellRendererComponent(list, proportionsName((AspectRatio) value), index, selected,
            focused);
      }
    });
    proportionsList.setMaximumSize(proportionsList.getPreferredSize());
    problemLine.setEditable(false);
    problemLine.setFocusable(false);
    problemLine.setLineWrap(true);
    problemLine.setWrapStyleWord(true);
    problemLine.setOpaque(false);
    problemLine.setBorder(null);
    problemLine.setFont(UIManager.getFont("Label.font"));
    problemLine.setForeground(PROBLEM_COLOR);
    problemLine.setVisible(false);
    listen();
    showHomeSettings();
  }

  JSpinner widthSpinner() {
    return widthSpinner;
  }

  JSpinner heightSpinner() {
    return heightSpinner;
  }

  JComboBox<AspectRatio> proportionsList() {
    return proportionsList;
  }

  /**
   * The line the window places under the row: a label that wraps (a text area), so that the size it names at the end
   * is never cut off.
   */
  JTextArea problemLine() {
    return problemLine;
  }

  /** Shows {@code text} under the row, or hides the line when it is null; a hidden line takes no height. */
  void showProblem(String text) {
    String said = text != null ? text : "";
    if (!said.equals(problemLine.getText())) {
      problemLine.setText(said);
    }
    problemLine.setVisible(text != null);
  }

  int width() {
    return ((Number) widthSpinner.getValue()).intValue();
  }

  int height() {
    return ((Number) heightSpinner.getValue()).intValue();
  }

  AspectRatio proportions() {
    return (AspectRatio) proportionsList.getSelectedItem();
  }

  /**
   * Turns the Proportions list on or off for the lens: GPU Photo turns it off for a Fisheye or Spherical lens, whose
   * image has the lens's shape, and the list then shows the stored proportions, never the lens's own (it has no lens
   * picker; Create photo would, PhotoController:194-198). The list is on only when the row is on too.
   */
  void setProportionsEnabled(boolean enabled) {
    proportionsEnabled = enabled;
    proportionsList.setEnabled(this.enabled && enabled);
  }

  /** Turns the three controls on or off: the batch window locks them while a batch runs. */
  void setEnabled(boolean enabled) {
    this.enabled = enabled;
    widthSpinner.setEnabled(enabled);
    heightSpinner.setEnabled(enabled);
    proportionsList.setEnabled(enabled && proportionsEnabled);
  }

  /**
   * Runs {@code listener} after each change of the width or the height shown, whoever made it (the user, the home or
   * the 3D view): GPU Photo updates the size its lens gives the image.
   */
  void onChange(Runnable listener) {
    changeListeners.add(Objects.requireNonNull(listener, "listener"));
  }

  /**
   * Shows the home's proportions and size, as Create photo shows them, writing nothing: on building the row, when the
   * home changes elsewhere, and when the window asks.
   */
  void showHomeSettings() {
    HomeEnvironment environment = home.getEnvironment();
    AspectRatio stored = environment.getPhotoAspectRatio();
    updatingFromHome = true;
    try {
      if (proportionChoices.getIndexOf(stored) < 0) {
        proportionChoices.addElement(stored);   // a later SH3D's proportions, shown by its name and not replaced
      }
      proportionsList.setSelectedItem(stored);
      int width = side(environment.getPhotoWidth());
      widthSpinner.setValue(width);
      heightSpinner.setValue(side(PhotoSettings.heightFor(stored, width, environment.getPhotoHeight(),
          view3DSize())));
    } finally {
      updatingFromHome = false;
    }
  }

  /**
   * Stops following the home and the 3D view: their listeners are removed, and the controls' own write nothing more.
   * Idempotent; on the event thread.
   */
  void close() {
    if (closed) {
      return;
    }
    closed = true;
    if (view3D != null) {
      view3D.removeComponentListener(view3DListener);
    }
    for (HomeEnvironment.Property property : PHOTO_PROPERTIES) {
      home.getEnvironment().removePropertyChangeListener(property, homeListener);
    }
  }

  /** A spinner of whole numbers from {@code min} to {@code max}, {@code columns} wide; typed digits count at once. */
  static JSpinner numberSpinner(int value, int min, int max, int columns) {
    JSpinner spinner = new JSpinner(new SpinnerNumberModel(value, min, max, 1));
    JSpinner.NumberEditor editor = new JSpinner.NumberEditor(spinner, "#");   // 1024, not 1,024
    JFormattedTextField field = editor.getTextField();
    field.setColumns(columns);
    if (field.getFormatter() instanceof DefaultFormatter) {
      ((DefaultFormatter) field.getFormatter()).setCommitsOnValidEdit(true);   // typed digits count at once
    }
    spinner.setEditor(editor);
    spinner.setMaximumSize(spinner.getPreferredSize());
    return spinner;
  }

  private static JSpinner sizeSpinner(int value) {
    return numberSpinner(side(value), 1, ExportOptions.MAX_IMAGE_SIDE, 5);
  }

  private void listen() {
    widthSpinner.addChangeListener(event -> widthEdited());
    heightSpinner.addChangeListener(event -> heightEdited());
    proportionsList.addItemListener(event -> {
      if (event.getStateChange() == ItemEvent.SELECTED) {
        proportionsPicked((AspectRatio) event.getItem());
      }
    });
    if (view3D != null) {
      view3D.addComponentListener(view3DListener);
    }
    for (HomeEnvironment.Property property : PHOTO_PROPERTIES) {
      home.getEnvironment().addPropertyChangeListener(property, homeListener);
    }
  }

  /** The user changed the width: the height follows the proportions, and both go into the home. */
  private void widthEdited() {
    if (!quiet()) {
      setHeightQuietly(PhotoSettings.heightFor(proportions(), width(), height(), view3DSize()));
      writeSize();
    }
    changed();
  }

  /** The user changed the height: the width follows the proportions, and both go into the home. */
  private void heightEdited() {
    if (!quiet()) {
      int width = side(PhotoSettings.widthFor(proportions(), width(), height(), view3DSize()));
      adjustingSize = true;
      try {
        widthSpinner.setValue(width);
      } finally {
        adjustingSize = false;
      }
      writeSize();
    }
    changed();
  }

  /**
   * The user picked proportions: they go into the home, then the height they give the width
   * (AbstractPhotoController:144-157).
   */
  private void proportionsPicked(AspectRatio picked) {
    if (quiet()) {
      return;
    }
    writeToHome(() -> PhotoSettings.writeProportions(home.getEnvironment(), picked));
    setHeightQuietly(PhotoSettings.heightFor(picked, width(), height(), view3DSize()));
    writeSize();
  }

  /** The 3D view changed its shape: the height of "3D view" follows it, written only with the user's next change. */
  private void view3DResized() {
    if (proportions() == AspectRatio.VIEW_3D_RATIO) {
      setHeightQuietly(PhotoSettings.heightFor(AspectRatio.VIEW_3D_RATIO, width(), height(), view3DSize()));
    }
  }

  /** The home's photo width, height or proportions changed. */
  private void homeChanged() {
    if (!closed && !writingToHome) {
      showHomeSettings();
    }
  }

  /** Whether the controls' listeners must leave the home alone: the row is closed or sets its controls itself. */
  private boolean quiet() {
    return closed || updatingFromHome || adjustingSize;
  }

  private void setHeightQuietly(int height) {
    adjustingSize = true;
    try {
      heightSpinner.setValue(side(height));
    } finally {
      adjustingSize = false;
    }
  }

  private void writeSize() {
    writeToHome(() -> PhotoSettings.writeSize(home.getEnvironment(), width(), height()));
  }

  /** Writes the user's change into the home without showing it back (PhotoController:172-176 does the same). */
  private void writeToHome(Runnable write) {
    writingToHome = true;
    try {
      write.run();
    } finally {
      writingToHome = false;
    }
  }

  private void changed() {
    for (Runnable listener : changeListeners) {
      listener.run();
    }
  }

  private Dimension view3DSize() {
    return view3D != null ? view3D.getSize() : null;
  }

  /** The list's name for proportions: Create photo's, or the value's own name for a later SH3D's. */
  private String proportionsName(AspectRatio ratio) {
    if (ratio == null) {
      return "";
    }
    String key = Key.PROPORTIONS.get(ratio);
    return key != null ? text(key) : ratio.name();
  }

  private String text(String key, Object... arguments) {
    return MessageFormat.format(labels.getString(key), arguments);
  }

  /** A side the spinners and the exporter accept: 1 to {@link ExportOptions#MAX_IMAGE_SIDE}. */
  private static int side(int pixels) {
    return Math.max(1, Math.min(ExportOptions.MAX_IMAGE_SIDE, pixels));
  }

  /** The keys of package.properties the row reads; {@link #ALL} fills as they are initialised. */
  private static final class Key {
    private static final String PREFIX = "GPU_PHOTO.";
    static final List<String> ALL = new ArrayList<String>();

    /** Each of {@link PhotoSettings#CHOICES} and its name in the list, in that order. */
    static final Map<AspectRatio, String> PROPORTIONS = proportions();

    private Key() {
    }

    private static Map<AspectRatio, String> proportions() {
      Map<AspectRatio, String> names = new LinkedHashMap<AspectRatio, String>();
      for (AspectRatio ratio : PhotoSettings.CHOICES) {
        names.put(ratio, add("ratio." + ratio.name()));   // GPU_PHOTO.ratio.RATIO_16_9
      }
      return Collections.unmodifiableMap(names);
    }

    private static String add(String name) {
      String key = PREFIX + name;
      ALL.add(key);
      return key;
    }
  }
}
