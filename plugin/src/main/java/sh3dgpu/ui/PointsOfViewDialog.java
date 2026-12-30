// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import com.eteks.sweethome3d.model.AspectRatio;
import com.eteks.sweethome3d.model.Camera;
import com.eteks.sweethome3d.model.Home;
import com.eteks.sweethome3d.viewcontroller.HomeController;
import com.eteks.sweethome3d.viewcontroller.View;
import java.awt.Color;
import java.awt.Component;
import java.awt.Desktop;
import java.awt.Dimension;
import java.awt.EventQueue;
import java.awt.GraphicsConfiguration;
import java.awt.GridBagConstraints;
import java.awt.GridBagLayout;
import java.awt.Insets;
import java.awt.Rectangle;
import java.awt.Window;
import java.awt.event.ActionEvent;
import java.awt.event.KeyEvent;
import java.awt.event.MouseAdapter;
import java.awt.event.MouseEvent;
import java.awt.event.WindowAdapter;
import java.awt.event.WindowEvent;
import java.beans.PropertyChangeListener;
import java.io.File;
import java.nio.file.InvalidPathException;
import java.nio.file.Path;
import java.text.MessageFormat;
import java.text.ParseException;
import java.util.ArrayList;
import java.util.Collections;
import java.util.IdentityHashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Objects;
import java.util.ResourceBundle;
import java.util.Set;
import javax.swing.AbstractAction;
import javax.swing.Box;
import javax.swing.BoxLayout;
import javax.swing.ButtonGroup;
import javax.swing.DefaultListCellRenderer;
import javax.swing.DefaultListModel;
import javax.swing.JButton;
import javax.swing.JCheckBox;
import javax.swing.JComboBox;
import javax.swing.JComponent;
import javax.swing.JDialog;
import javax.swing.JFileChooser;
import javax.swing.JLabel;
import javax.swing.JList;
import javax.swing.JOptionPane;
import javax.swing.JPanel;
import javax.swing.JProgressBar;
import javax.swing.JRadioButton;
import javax.swing.JScrollPane;
import javax.swing.JSlider;
import javax.swing.JSpinner;
import javax.swing.JTextArea;
import javax.swing.KeyStroke;
import javax.swing.ListCellRenderer;
import javax.swing.ListSelectionModel;
import javax.swing.Timer;
import javax.swing.UIManager;
import javax.swing.border.EmptyBorder;
import sh3dgpu.exporter.ExportConfig;
import sh3dgpu.exporter.ExportOptions;
import sh3dgpu.exporter.HomeSnapshot;
import sh3dgpu.sidecar.PluginLog;

/**
 * The GPU photos at points of view window (design P3-2 section 5.2, BL-082): a thin Swing view of one home's
 * {@link PointsOfViewController}, which decides what it shows ({@link #show(BatchState)}). Non-modal, one per home,
 * titled "GPU photos at points of view — home". From top to bottom: the device line, GPU Photo's; the home's saved
 * points of view, each with a tick box; a line when a ticked view uses the Fisheye lens, which is rendered with the
 * Default lens at a square image ({@link PhotoSize#rendersAsDefault}, BL-084); the size and the Proportions list, a
 * {@link PhotoSizeRow} as GPU Photo's (the list is never off here: each view's image takes its own lens's shape); a
 * line when a ticked view cannot fit on the GPU at this size, naming it and a size that does, with Render… off
 * meanwhile (AC-09-3);
 * Draft, Standard, High, Custom (its minutes count per view) and Ceiling lights; the format, PNG or JPEG; Brightness:
 * a slider from -3 to +3 EV in thirds, its value and Auto; the preview; the status line; the progress bar with the
 * percentage, the elapsed time and the samples; a message (in an error colour for a failure); Render…, Stop, Open
 * folder and Close; and under them, at the line's end, GPU Photo's "Rendered with LuxCoreRender" link
 * ({@link CreditLink}), always shown (BL-263).
 *
 * <p><b>The views</b> are the home's ({@code Home.getStoredCameras()}), in its order, all ticked when the window
 * opens, as SH3D's own batch window ticks them (vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/
 * viewcontroller/PhotosController.java:128-135). A click or Space toggles the view, as in SH3D's
 * (vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/swing/PhotosPanel.java:197-239). While no batch runs the
 * list follows the home ({@code Home.Property.STORED_CAMERAS}): a view keeps its tick by identity (SH3D's camera has
 * no equality of its own), a new view comes ticked, a deleted one goes; a change during a batch shows when it ends.
 * Render… is off while no view is ticked.
 *
 * <p><b>The settings.</b> The size and proportions are the home's and are written into it only when the user changes
 * them here, as GPU Photo writes them ({@link PhotoSettings}); opening writes nothing. The quality, Custom's minutes
 * and the format start as the {@link QualityMemory} says, the one GPU Photo opens on, and Render… keeps them there.
 * Ceiling lights starts from the home's ceiling light colour, as GPU Photo's, and is never written. Brightness starts
 * at GPU Photo's value for this home in this session ({@link ExposureMemory}) and each move is kept there; neither
 * window follows the other while both are open; the batch takes the value at Render…, and nothing is re-toned after a
 * batch. While a batch runs every setting is locked, as SH3D's batch locks its own (PhotosPanel:604-606), so every
 * image of a batch is made the same way.
 *
 * <p><b>Render…</b> asks for a folder (the one chosen last in this session, else the home file's folder, else the
 * user's home folder), asks once whether to replace the images of this batch already there
 * (PhotosPanel:589-597), then keeps the choices and starts the batch ({@link PointsOfViewController#render}) with the
 * ticked views in the home's order. <b>Open folder</b> opens the last batch's folder in the system's file browser;
 * when it cannot, the message says so with the path.
 *
 * <p>Closing the window (Close, Escape, its close box, the home's window closing, or {@link #close()} when the home
 * closes) closes the controller, which stops a running batch (design section 5.4). A {@link Timer} calls
 * {@link PointsOfViewController#tick()} each second, as GPU Photo's does.
 *
 * <p>Swing event thread only, like SH3D's own views: the home and the 3D view are read here.
 *
 * <p>When there is no usable renderer the state's offer makes the main button Install renderer… or Reinstall renderer…,
 * which opens {@link InstallWindow}.
 */
public final class PointsOfViewDialog extends JDialog implements PointsOfViewView {
  /**
   * Every key of package.properties this window reads, its size row's ({@code PhotoSizeRow.LABEL_KEYS}) included, for
   * the plugin's loading test (ruling R-T4c).
   */
  public static final List<String> LABEL_KEYS = Collections.unmodifiableList(labelKeys());

  private static final Color ERROR_COLOR = new Color(0xB0, 0x00, 0x20);
  private static final int TICK_MS = 1000;
  private static final Dimension PREVIEW_SIZE = new Dimension(480, 360);
  private static final int GAP = 6;
  private static final int BORDER = 10;
  /** The rows the list of views shows before it scrolls. */
  private static final int VISIBLE_VIEWS = 5;
  /** A device line as a typical machine shows it, for the width the window opens with. Never shown. */
  private static final String TYPICAL_DEVICE_LINE =
      "NVIDIA GeForce RTX 3070 Ti \u00b7 8 GB \u00b7 driver 621.47 \u00b7 LuxCore 2.10.1 \u00b7 OptiX";
  private static final int BRIGHTNESS_STEPS =
      GpuPhotoController.MAX_EXPOSURE_EV * GpuPhotoController.EXPOSURE_STEPS_PER_EV;
  /** How far right of the home's window the window opens, in pixels (SH3D's photo dialog: PhotoPanel:732). */
  private static final int OWNER_GAP = 5;
  /** The list's action for Space, as SH3D's batch names it (PhotosPanel:227). */
  private static final String TOGGLE = "toggleSelection";
  /** Between the names of the Fisheye views. */
  private static final String NAME_SEPARATOR = ", ";
  /** The folder of this session's last batch, where the next Render… starts; null before the first. */
  private static volatile File lastFolder;

  private final Home home;
  private final ResourceBundle labels;
  /** The quality, minutes and format the window opened on, and where Render… keeps them. */
  private final QualityMemory quality;
  /** Follows the home's saved points of view. */
  private final PropertyChangeListener viewsListener = event -> viewsChanged();
  /** Follows the home's file name, which the title shows (a Save as… while the window is open). */
  private final PropertyChangeListener nameListener = event -> showTitle();
  private final Timer ticker;

  private final JLabel deviceLine = new JLabel(" ");
  /** The home's saved points of view, in its order; each ticked unless {@link #unticked}. */
  private final DefaultListModel<Camera> views = new DefaultListModel<Camera>();
  private final JList<Camera> viewList = new JList<Camera>(views);
  /** The views the user unticked, by identity; a view not in it is ticked, so a new one comes ticked. */
  private final Set<Camera> unticked = Collections.newSetFromMap(new IdentityHashMap<Camera, Boolean>());
  private final JLabel fisheyeLine = new JLabel(" ");
  /** The width, the height and the Proportions list, with their home and 3D view listeners and their writes. */
  private final PhotoSizeRow sizeRow;
  private final Map<String, JRadioButton> qualityButtons = new LinkedHashMap<String, JRadioButton>();
  /** Custom's time budget per view, in minutes; on only while Custom is the quality and no batch runs. */
  private final JSpinner minutesSpinner;
  private final JCheckBox ceilingLightsBox;
  /** {@code png} or {@code jpg}, shown as PNG and JPEG. */
  private final JComboBox<String> formatList = new JComboBox<String>(BatchSettings.FORMATS.toArray(new String[0]));
  /** The brightness in steps of a third of an EV: the value is EV x 3, -9 to 9. */
  private final JSlider brightness = new JSlider(-BRIGHTNESS_STEPS, BRIGHTNESS_STEPS, 0);
  private final JLabel brightnessValue = new JLabel(" ");
  private final JButton autoButton;
  private final PreviewPanel preview = new PreviewPanel(PREVIEW_SIZE);
  private final JLabel statusLine = new JLabel(" ");
  private final JProgressBar progressBar = new JProgressBar(0, 100);
  private final JLabel percent = new JLabel(" ");
  private final JLabel elapsed = new JLabel(" ");
  private final JLabel samples = new JLabel(" ");
  private final JTextArea message = new JTextArea(2, 40);
  private final Color messageColor;
  private final JButton renderButton;
  private final JButton stopButton;
  private final JButton openFolderButton;
  private final JButton closeButton;
  private final CreditLink creditLink;

  private PointsOfViewController controller;
  private boolean closed;
  /** The last state said a batch runs: the settings are locked and the list waits. */
  private boolean running;
  /** The last state offered Render… (a usable renderer, free, no batch). */
  private boolean renderOffered;
  /** What the last state offered about the renderer: when not NONE, the main button installs it. */
  private RendererReadiness.Offer offer = RendererReadiness.Offer.NONE;
  /** The last batch's folder, for Open folder; null before the first. */
  private Path folder;
  /** The home's views changed while a batch ran: the list follows when it ends. */
  private boolean viewsChangedMeanwhile;
  /** The controller's message and whether it tells of a failure, as last shown. */
  private String stateMessage;
  private boolean stateError;
  /**
   * Why Open folder failed, shown under the controller's message until the next Render… or an Open folder that
   * succeeds; null when it did not.
   */
  private String openFolderFailure;
  /** Counts Open folder's clicks and Render…: only the newest click's outcome changes the message. */
  private int openFolderAttempt;
  /** The slider is being set by the window itself: the value is not a move of the user's, and is not kept. */
  private boolean settingBrightness;

  /**
   * Builds the window without showing it; writes nothing. Then {@link #attach} its controller,
   * {@link PointsOfViewController#open()} it and {@link #setVisible show} the window.
   *
   * @param owner the home's window, or null
   * @param home the open home: its saved points of view, photo size and proportions, ceiling light and name are read;
   *     the size and proportions are written when the user changes them here
   * @param homeController SH3D's controller of the home: its 3D view, whose shape "3D view" follows
   * @param config the packed configuration; nothing here reads it today (each view's image shape is the exporter's),
   *     kept for the signature GPU Photo's dialog has
   * @param labels the plugin's package.properties, holding {@link #LABEL_KEYS}
   * @param quality the quality, Custom's minutes and the format the window opens on; Render… keeps the choice there
   */
  public PointsOfViewDialog(Window owner, Home home, HomeController homeController, ExportConfig config,
                            ResourceBundle labels, QualityMemory quality) {
    super(owner, "", ModalityType.MODELESS);
    this.home = Objects.requireNonNull(home, "home");
    this.labels = Objects.requireNonNull(labels, "labels");
    this.quality = Objects.requireNonNull(quality, "quality");
    Objects.requireNonNull(homeController, "homeController");
    Objects.requireNonNull(config, "config");
    showTitle();
    View view = homeController.getHomeController3D().getView();

    // SH3D's 3D view, whose shape the "3D view" proportions follow; null if SH3D has none (no Java 3D)
    sizeRow = new PhotoSizeRow(home, view instanceof Component ? (Component) view : null, labels);
    try {
      ButtonGroup presets = new ButtonGroup();
      for (Map.Entry<String, String> preset : Key.QUALITIES.entrySet()) {
        JRadioButton button = new JRadioButton(text(preset.getValue()), preset.getKey().equals(quality.preset()));
        presets.add(button);
        qualityButtons.put(preset.getKey(), button);
      }
      minutesSpinner = PhotoSizeRow.numberSpinner(quality.minutes(), ExportOptions.MIN_CUSTOM_MINUTES,
          ExportOptions.MAX_CUSTOM_MINUTES, 3);
      minutesSpinner.setEnabled(ExportOptions.CUSTOM.equals(quality.preset()));
      ceilingLightsBox = new JCheckBox(text(Key.CEILING_LIGHTS), home.getEnvironment().getCeillingLightColor() > 0);
      formatList.setSelectedItem(quality.format());
      formatList.setRenderer(new DefaultListCellRenderer() {
        @Override
        public Component getListCellRendererComponent(JList<?> list, Object value, int index, boolean selected,
                                                      boolean focused) {
          String name = value != null ? text(Key.FORMAT_NAMES.get(value)) : "";
          return super.getListCellRendererComponent(list, name, index, selected, focused);
        }
      });
      formatList.setMaximumSize(formatList.getPreferredSize());
      renderButton = new JButton(text(Key.RENDER));
      GpuPhotoDialog.fitWidest(renderButton, labels, text(Key.RENDER));
      stopButton = new JButton(text(Key.STOP));
      openFolderButton = new JButton(text(Key.OPEN_FOLDER));
      closeButton = new JButton(text(Key.CLOSE));
      creditLink = new CreditLink(text(Key.RENDERED_WITH), CreditLink.LUXCORE, SystemOpener.DESKTOP);
      autoButton = new JButton(text(Key.AUTO));
      for (JButton waiting : new JButton[] {renderButton, stopButton, openFolderButton}) {
        waiting.setEnabled(false);   // until the controller's first state
      }
      brightness.setMajorTickSpacing(GpuPhotoController.EXPOSURE_STEPS_PER_EV);   // a tick per EV, a minor per third
      brightness.setMinorTickSpacing(1);
      brightness.setPaintTicks(true);
      brightness.setSnapToTicks(true);
      fixWidth(brightnessValue, text(Key.BRIGHTNESS_VALUE, signedEv(GpuPhotoController.MAX_EXPOSURE_EV)));
      setBrightness(ExposureMemory.get(home));
      viewList.setCellRenderer(new TickBoxRenderer());
      viewList.setSelectionMode(ListSelectionModel.SINGLE_SELECTION);
      viewList.setVisibleRowCount(VISIBLE_VIEWS);
      message.setEditable(false);
      message.setLineWrap(true);
      message.setWrapStyleWord(true);
      message.setOpaque(false);
      message.setBorder(null);
      message.setFont(UIManager.getFont("Label.font"));
      messageColor = message.getForeground();
      fixWidth(percent, text(Key.PERCENT, "100"));
      fixWidth(elapsed, text(Key.ELAPSED, "00:00"));
      fixWidth(samples, text(Key.SAMPLES, "8888/8888"));
      stretchOnly(deviceLine, TYPICAL_DEVICE_LINE);
      stretchOnly(statusLine, "");
      stretchOnly(fisheyeLine, "");
      ticker = new Timer(TICK_MS, event -> {
        if (controller != null) {
          controller.tick();
        }
      });

      setContentPane(layOut());
      listen();
      showViews();   // also selects the first view, so Space has one to toggle (PhotosPanel:239)
      pack();
      placeNextToOwner();
    } catch (RuntimeException | Error failure) {   // the row and the home's listeners must not outlive the window
      sizeRow.close();
      home.removePropertyChangeListener(Home.Property.STORED_CAMERAS, viewsListener);
      home.removePropertyChangeListener(Home.Property.NAME, nameListener);
      dispose();
      throw failure;
    }
  }

  /** Connects the window to its controller and starts the one-second tick. Once. */
  public void attach(PointsOfViewController attached) {
    if (controller != null) {
      throw new IllegalStateException("The window already has its controller");
    }
    controller = Objects.requireNonNull(attached, "controller");
    preview.onDisplaySize(controller::setDisplaySize);   // images are decoded for the preview's size (BL-030)
    if (!closed) {
      ticker.start();
    }
  }

  /** Shows the controller's state; on the event thread. */
  @Override
  public void show(BatchState state) {
    if (closed) {
      return;
    }
    running = state.running();
    renderOffered = state.renderEnabled();
    offer = state.offer();
    renderButton.setText(offer == RendererReadiness.Offer.NONE
        ? text(Key.RENDER) : new RenderTexts(labels).offerLabel(offer));
    folder = state.folder();
    deviceLine.setText(state.deviceLine());
    deviceLine.setToolTipText(state.deviceLine());
    stopButton.setEnabled(state.stopEnabled());
    openFolderButton.setEnabled(folder != null);
    statusLine.setText(orBlank(state.statusLine()));
    statusLine.setToolTipText(state.statusLine().isEmpty() ? null : state.statusLine());
    int progress = state.progress();
    progressBar.setIndeterminate(progress < 0);
    progressBar.setValue(Math.max(0, progress));
    boolean ran = !state.elapsed().isEmpty();
    percent.setText(ran && progress >= 0 ? text(Key.PERCENT, String.valueOf(progress)) : " ");
    elapsed.setText(ran ? text(Key.ELAPSED, state.elapsed()) : " ");
    samples.setText(state.samples().isEmpty() ? " " : text(Key.SAMPLES, state.samples()));
    preview.setImage(state.image());
    stateMessage = state.message();
    stateError = state.error();
    showMessage();
    lockSettings(running);
    if (!running && viewsChangedMeanwhile) {
      showViews();   // what the home did to its views during the batch
    }
    updateRenderButton();
  }

  /**
   * Closes the window: the tick stops, the home and the 3D view are no longer followed, the controller closes (a
   * running batch is stopped) and the window is disposed. Idempotent; on the event thread. The action then opens a
   * new window with a new controller.
   */
  public void close() {
    if (closed) {
      return;
    }
    closed = true;
    ticker.stop();
    sizeRow.close();
    home.removePropertyChangeListener(Home.Property.STORED_CAMERAS, viewsListener);
    home.removePropertyChangeListener(Home.Property.NAME, nameListener);
    if (controller != null) {
      controller.close();
    }
    dispose();
  }

  // ---- layout ----

  private JPanel layOut() {
    JPanel content = new JPanel(new GridBagLayout());
    content.setBorder(new EmptyBorder(BORDER, BORDER, BORDER, BORDER));
    addRow(content, 0, new JLabel(text(Key.DEVICE_LABEL)), deviceLine);
    JLabel viewsLabel = new JLabel(text(Key.VIEWS_LABEL));
    viewsLabel.setLabelFor(viewList);
    addRow(content, 1, viewsLabel, new JScrollPane(viewList), GridBagConstraints.FIRST_LINE_START);
    addWide(content, 2, fisheyeLine, GridBagConstraints.HORIZONTAL, 0);
    JLabel sizeLabel = new JLabel(text(Key.SIZE_LABEL));
    sizeLabel.setLabelFor(sizeRow.widthSpinner());
    JLabel proportionsLabel = new JLabel(text(Key.PROPORTIONS_LABEL));
    proportionsLabel.setLabelFor(sizeRow.proportionsList());
    addRow(content, 3, sizeLabel, row(sizeRow.widthSpinner(), new JLabel(text(Key.SIZE_TIMES)),
        sizeRow.heightSpinner(), new JLabel(text(Key.SIZE_UNIT)), Box.createHorizontalStrut(GAP), proportionsLabel,
        sizeRow.proportionsList()));
    addWide(content, 4, sizeRow.problemLine(), GridBagConstraints.HORIZONTAL, 0);
    JLabel minutesLabel = new JLabel(text(Key.CUSTOM_MINUTES));
    minutesLabel.setLabelFor(minutesSpinner);
    List<Component> qualityRow = new ArrayList<Component>(qualityButtons.values());
    qualityRow.add(minutesSpinner);
    qualityRow.add(minutesLabel);
    qualityRow.add(Box.createHorizontalStrut(3 * GAP));   // the box apart from the presets, as in the design's sketch
    qualityRow.add(ceilingLightsBox);
    addRow(content, 5, new JLabel(text(Key.QUALITY_LABEL)), row(qualityRow.toArray(new Component[0])));
    JLabel formatLabel = new JLabel(text(Key.FORMAT_LABEL));
    formatLabel.setLabelFor(formatList);
    addRow(content, 6, formatLabel, row(formatList));
    JLabel brightnessLabel = new JLabel(text(Key.BRIGHTNESS_LABEL));
    brightnessLabel.setLabelFor(brightness);
    addRow(content, 7, brightnessLabel, row(brightness, brightnessValue, autoButton));
    addWide(content, 8, preview, GridBagConstraints.BOTH, 1);
    addWide(content, 9, statusLine, GridBagConstraints.HORIZONTAL, 0);
    JPanel progressRow = new JPanel(new GridBagLayout());
    GridBagConstraints bar = new GridBagConstraints();
    bar.weightx = 1;
    bar.fill = GridBagConstraints.HORIZONTAL;
    progressRow.add(progressBar, bar);
    for (JLabel figure : new JLabel[] {percent, elapsed, samples}) {
      GridBagConstraints next = new GridBagConstraints();
      next.insets = new Insets(0, 2 * GAP, 0, 0);
      progressRow.add(figure, next);
    }
    addWide(content, 10, progressRow, GridBagConstraints.HORIZONTAL, 0);
    addWide(content, 11, message, GridBagConstraints.HORIZONTAL, 0);
    JPanel buttons = new JPanel();
    buttons.setLayout(new BoxLayout(buttons, BoxLayout.X_AXIS));
    buttons.add(renderButton);
    buttons.add(Box.createHorizontalStrut(GAP));
    buttons.add(stopButton);
    buttons.add(Box.createHorizontalGlue());
    buttons.add(Box.createHorizontalStrut(4 * GAP));
    buttons.add(openFolderButton);
    buttons.add(Box.createHorizontalStrut(GAP));
    buttons.add(closeButton);
    addWide(content, 12, buttons, GridBagConstraints.HORIZONTAL, 0);
    GpuPhotoDialog.addCredit(content, 13, creditLink);
    return content;
  }

  /** A label in the first column and its component across the rest. */
  private static void addRow(JPanel content, int y, JLabel label, Component component) {
    addRow(content, y, label, component, GridBagConstraints.LINE_START);
  }

  /** As above, the label placed by {@code labelAnchor}: at the top beside the list of views. */
  private static void addRow(JPanel content, int y, JLabel label, Component component, int labelAnchor) {
    GridBagConstraints left = new GridBagConstraints();
    left.gridy = y;
    left.anchor = labelAnchor;
    left.insets = new Insets(0, 0, GAP, GAP);
    content.add(label, left);
    GridBagConstraints right = new GridBagConstraints();
    right.gridy = y;
    right.gridx = 1;
    right.weightx = 1;
    right.fill = GridBagConstraints.HORIZONTAL;
    right.anchor = GridBagConstraints.LINE_START;
    right.insets = new Insets(0, 0, GAP, 0);
    content.add(component, right);
  }

  /** A component across both columns. */
  private static void addWide(JPanel content, int y, Component component, int fill, double weighty) {
    GridBagConstraints wide = new GridBagConstraints();
    wide.gridy = y;
    wide.gridwidth = 2;
    wide.weightx = 1;
    wide.weighty = weighty;
    wide.fill = fill;
    wide.insets = new Insets(0, 0, GAP, 0);
    content.add(component, wide);
  }

  /** Components side by side, flush left. */
  private static JPanel row(Component... components) {
    JPanel row = new JPanel();
    row.setLayout(new BoxLayout(row, BoxLayout.X_AXIS));
    for (int i = 0; i < components.length; i++) {
      if (i > 0) {
        row.add(Box.createHorizontalStrut(GAP));
      }
      row.add(components[i]);
    }
    row.add(Box.createHorizontalGlue());
    return row;
  }

  /** Keeps a label as wide as {@code widest}, so the progress bar does not twitch as its numbers change. */
  private static void fixWidth(JLabel label, String widest) {
    label.setText(widest);
    Dimension size = label.getPreferredSize();
    label.setPreferredSize(size);
    label.setMinimumSize(size);
    label.setText(" ");
  }

  /**
   * Lets a one-line label take the width its row gives it and no more, asking for the width of {@code typical} to
   * start with: a long text is cut with an ellipsis (its tooltip holds it all) instead of pushing the layout out of
   * shape.
   */
  private static void stretchOnly(JLabel label, String typical) {
    int height = label.getPreferredSize().height;
    int width = Math.max(1, label.getFontMetrics(label.getFont()).stringWidth(typical));
    label.setPreferredSize(new Dimension(width, height));
    label.setMinimumSize(new Dimension(1, height));
  }

  /** Right of the home's window if there is room, else over it: the place SH3D gives its photo dialogs. */
  private void placeNextToOwner() {
    Window owner = getOwner();
    if (owner == null || !owner.isShowing()) {
      setLocationRelativeTo(owner);
      return;
    }
    // PhotoPanel:704-734: right of the window when at least half the window fits there, kept on the screen.
    GraphicsConfiguration screen = owner.getGraphicsConfiguration();
    Rectangle bounds = screen.getBounds();
    Insets insets = getToolkit().getScreenInsets(screen);
    int screenRight = bounds.x + bounds.width - insets.right;
    int screenTop = bounds.y + insets.top;
    int screenBottom = bounds.y + bounds.height - insets.bottom;
    int ownerRight = owner.getX() + owner.getWidth();
    if (screenRight - ownerRight > getWidth() / 2) {
      setLocation(Math.min(ownerRight + OWNER_GAP, screenRight - getWidth()),
          Math.max(Math.min(owner.getY(), screenBottom - getHeight()), screenTop));
    } else {
      setLocationRelativeTo(owner);
    }
  }

  // ---- what the user does ----

  private void listen() {
    home.addPropertyChangeListener(Home.Property.STORED_CAMERAS, viewsListener);
    home.addPropertyChangeListener(Home.Property.NAME, nameListener);
    // A click on a view or Space toggles it, as SH3D's batch list does (PhotosPanel:216-237).
    viewList.addMouseListener(new MouseAdapter() {
      @Override
      public void mouseClicked(MouseEvent event) {
        int index = viewList.locationToIndex(event.getPoint());
        Rectangle cell = index >= 0 ? viewList.getCellBounds(index, index) : null;
        if (cell != null && cell.contains(event.getPoint())) {   // not the empty space under the last view
          toggle(index);
        }
      }
    });
    sizeRow.onChange(this::updateRenderButton);   // each size shown is checked against the GPU's memory
    viewList.getInputMap(JComponent.WHEN_FOCUSED).put(KeyStroke.getKeyStroke("pressed SPACE"), TOGGLE);
    viewList.getActionMap().put(TOGGLE, new AbstractAction() {
      @Override
      public void actionPerformed(ActionEvent event) {
        toggle(viewList.getSelectedIndex());
      }
    });
    JRadioButton custom = qualityButtons.get(ExportOptions.CUSTOM);
    custom.addItemListener(event -> minutesSpinner.setEnabled(!running && !closed && custom.isSelected()));
    brightness.addChangeListener(event -> brightnessMoved());
    autoButton.addActionListener(event -> {
      setBrightness(0);
      ExposureMemory.put(home, 0);
    });
    renderButton.addActionListener(event -> render());
    stopButton.addActionListener(event -> {
      if (controller != null) {
        controller.stop();
      }
    });
    openFolderButton.addActionListener(event -> openFolder());
    closeButton.addActionListener(event -> close());
    getRootPane().setDefaultButton(renderButton);
    getRootPane().registerKeyboardAction(event -> close(), KeyStroke.getKeyStroke(KeyEvent.VK_ESCAPE, 0),
        JComponent.WHEN_IN_FOCUSED_WINDOW);
    setDefaultCloseOperation(DO_NOTHING_ON_CLOSE);
    addWindowListener(new WindowAdapter() {
      @Override
      public void windowClosing(WindowEvent event) {
        close();
      }

      @Override
      public void windowClosed(WindowEvent event) {
        close();   // disposed by its owner: the home's window closed
      }
    });
  }

  /** The user ticked or unticked the view at {@code index}; nothing while a batch runs or the list is empty. */
  private void toggle(int index) {
    if (closed || !viewList.isEnabled() || index < 0 || index >= views.size()) {
      return;
    }
    Camera view = views.get(index);
    if (!unticked.remove(view)) {
      unticked.add(view);
    }
    viewsShown();
  }

  /** The home's saved points of view changed: the list follows now, or when the running batch ends. */
  private void viewsChanged() {
    if (closed) {
      return;
    }
    if (running) {
      viewsChangedMeanwhile = true;
    } else {
      showViews();
    }
  }

  /**
   * Shows the home's saved points of view in its order: a view keeps its tick, a new one comes ticked, the marks of
   * views no longer there are dropped. The selected view stays selected while it is there.
   */
  private void showViews() {
    viewsChangedMeanwhile = false;
    List<Camera> stored = home.getStoredCameras();
    Set<Camera> present = Collections.newSetFromMap(new IdentityHashMap<Camera, Boolean>());
    present.addAll(stored);
    unticked.retainAll(present);
    Camera selected = viewList.getSelectedValue();
    views.clear();
    for (Camera view : stored) {
      views.addElement(view);
    }
    int stillThere = selected != null ? views.indexOf(selected) : -1;   // identity: a camera has no equals
    if (stillThere >= 0) {
      viewList.setSelectedIndex(stillThere);
    } else if (!views.isEmpty()) {
      viewList.setSelectedIndex(0);
    }
    viewsShown();
  }

  /** The views or their ticks changed: the ticks are drawn again, the Fisheye line and Render… follow them. */
  private void viewsShown() {
    viewList.repaint();
    showFisheyeLine();
    updateRenderButton();
  }

  /**
   * Says, when a ticked view uses a lens rendered with the Default lens for now (the Fisheye, BL-084), which views do,
   * as GPU Photo's line says it of the current camera; hidden otherwise, so its row takes no height.
   */
  private void showFisheyeLine() {
    List<String> lines = new ArrayList<String>();
    for (Map.Entry<Camera.Lens, String> lens : Key.LENS_NAMES.entrySet()) {
      List<String> names = new ArrayList<String>();
      for (Camera view : tickedViews()) {
        if (view.getLens() == lens.getKey()) {
          names.add(viewName(view));
        }
      }
      if (!names.isEmpty()) {
        lines.add(text(Key.LENS_NOT_YET, text(lens.getValue()), String.join(NAME_SEPARATOR, names)));
      }
    }
    String line = String.join(" ", lines);
    fisheyeLine.setText(orBlank(line));
    fisheyeLine.setToolTipText(line.isEmpty() ? null : line);   // cut with an ellipsis in a narrow window
    if (fisheyeLine.isVisible() == line.isEmpty()) {
      fisheyeLine.setVisible(!line.isEmpty());   // hidden, its row has no height: no blank gap under the list
      getRootPane().revalidate();
    }
  }

  /**
   * Shows why the ticked views cannot be rendered at this size on this GPU, if they cannot (AC-09-3). Render… is on
   * when the controller offers it, no batch runs, a view is ticked and there is no such reason.
   */
  private void updateRenderButton() {
    List<Camera> ticked = tickedViews();
    String problem = !closed && controller != null
        ? controller.sizeProblem(sizeRow.width(), sizeRow.height(), ticked) : null;
    sizeRow.showProblem(problem);
    renderButton.setEnabled(!closed && controller != null && !running
        && (offer != RendererReadiness.Offer.NONE || renderOffered && !ticked.isEmpty() && problem == null));
  }

  /** Locks every setting while a batch runs (PhotosPanel:604-606), and unlocks them when it ended. */
  private void lockSettings(boolean locked) {
    boolean on = !locked && !closed;
    viewList.setEnabled(on);
    viewList.repaint();   // the tick boxes are drawn on or off with the list
    sizeRow.setEnabled(on);
    for (JRadioButton button : qualityButtons.values()) {
      button.setEnabled(on);
    }
    minutesSpinner.setEnabled(on && qualityButtons.get(ExportOptions.CUSTOM).isSelected());
    ceilingLightsBox.setEnabled(on);
    formatList.setEnabled(on);
    brightness.setEnabled(on);
    autoButton.setEnabled(on);
  }

  /** The user moved the slider: the value is shown and kept for the home, for GPU Photo too. */
  private void brightnessMoved() {
    double ev = brightnessEv();
    brightnessValue.setText(text(Key.BRIGHTNESS_VALUE, signedEv(ev)));
    if (!settingBrightness && !closed) {
      ExposureMemory.put(home, ev);
    }
  }

  /** Puts the slider at {@code ev}, rounded to a third and kept in range, without keeping it for the home. */
  private void setBrightness(double ev) {
    int steps = (int) Math.round(ev * GpuPhotoController.EXPOSURE_STEPS_PER_EV);
    settingBrightness = true;
    try {
      brightness.setValue(Math.max(-BRIGHTNESS_STEPS, Math.min(BRIGHTNESS_STEPS, steps)));
    } finally {
      settingBrightness = false;
    }
    brightnessValue.setText(text(Key.BRIGHTNESS_VALUE, signedEv(brightnessEv())));
  }

  /**
   * Render…: asks for the folder and, when images of this batch are there already, whether to replace them; then
   * keeps the quality, the minutes and the format, and starts the batch with the ticked views in the home's order.
   * The modal questions let the home change meanwhile: the controller leaves out a view no longer in it, and does
   * nothing when Render… is no longer offered.
   */
  private void render() {
    if (closed || controller == null || !renderButton.isEnabled()) {
      return;
    }
    if (offer != RendererReadiness.Offer.NONE) {
      InstallWindow.open(this, controller.setup(), offer == RendererReadiness.Offer.REINSTALL);
      return;
    }
    for (JSpinner field : new JSpinner[] {sizeRow.widthSpinner(), sizeRow.heightSpinner(), minutesSpinner}) {
      try {
        field.commitEdit();
      } catch (ParseException invalid) {
        // the spinner keeps its last valid value, which is rendered
      }
    }
    List<Camera> ticked = tickedViews();
    String format = selectedFormat();
    Path target = chooseFolder();
    if (target == null || closed) {   // cancelled, or the home closed while the chooser was open
      return;
    }
    if (!ViewFiles.canWrite(target)) {   // found now, not when the first view is saved after its render
      JOptionPane.showMessageDialog(this, text(Key.NOT_WRITABLE, target.toString()), getTitle(),
          JOptionPane.ERROR_MESSAGE);
      return;
    }
    List<String> names = new ArrayList<String>();
    for (Camera view : ticked) {
      names.add(viewName(view));
    }
    if (anyExists(target, ViewFiles.names(HomeSnapshot.displayName(home.getName()), names, format))) {
      int answer = JOptionPane.showConfirmDialog(this, text(Key.REPLACE, target.toString()), getTitle(),
          JOptionPane.YES_NO_OPTION, JOptionPane.WARNING_MESSAGE);
      if (answer != JOptionPane.YES_OPTION || closed) {   // No, or the home closed while the question was open
        return;
      }
    }
    String preset = selectedPreset();
    int minutes = ((Number) minutesSpinner.getValue()).intValue();
    quality.remember(preset, minutes);
    quality.rememberFormat(format);
    openFolderAttempt++;   // an earlier click's late outcome is about the last batch's folder: it is not shown
    openFolderFailure = null;
    showMessage();
    controller.render(new BatchSettings(ticked, sizeRow.width(), sizeRow.height(), preset, minutes,
        ceilingLightsBox.isSelected(), brightnessEv(), format), target);
  }

  /**
   * Asks for the folder the images go into: a folder chooser that starts in the folder chosen last in this session,
   * else the home file's folder, else the user's home folder. A name typed that is not a folder is said, and nothing
   * is rendered.
   *
   * @return the folder, or null when the user cancelled or it is not a folder
   */
  private Path chooseFolder() {
    JFileChooser chooser = new JFileChooser();
    chooser.setFileSelectionMode(JFileChooser.DIRECTORIES_ONLY);
    chooser.setDialogTitle(text(Key.FOLDER_TITLE));
    chooser.setCurrentDirectory(startFolder());
    if (chooser.showDialog(this, text(Key.FOLDER_CHOOSE)) != JFileChooser.APPROVE_OPTION) {
      return null;
    }
    File chosen = chooser.getSelectedFile() != null ? chooser.getSelectedFile() : chooser.getCurrentDirectory();
    if (chosen == null || !chosen.isDirectory()) {
      JOptionPane.showMessageDialog(this, text(Key.NOT_A_FOLDER, String.valueOf(chosen)), getTitle(),
          JOptionPane.ERROR_MESSAGE);
      return null;
    }
    try {
      Path target = chosen.getAbsoluteFile().toPath();
      lastFolder = target.toFile();
      return target;
    } catch (InvalidPathException invalid) {   // a name no path of this file system can hold
      JOptionPane.showMessageDialog(this, text(Key.NOT_A_FOLDER, chosen.getPath()), getTitle(),
          JOptionPane.ERROR_MESSAGE);
      return null;
    }
  }

  /**
   * Whether any of {@code files} exists in {@code folder}. A name this file system cannot take exists nowhere: the
   * controller then says why it cannot save there, before anything is rendered.
   */
  private static boolean anyExists(Path folder, List<String> files) {
    try {
      return !ViewFiles.existing(folder, files).isEmpty();
    } catch (InvalidPathException invalid) {
      return false;
    }
  }

  /** Where the folder chooser starts: this session's last folder, the home file's folder, or the user's home. */
  private File startFolder() {
    File last = lastFolder;
    if (last != null && last.isDirectory()) {
      return last;
    }
    String name = home.getName();
    File homeFolder = name != null ? new File(name).getAbsoluteFile().getParentFile() : null;
    if (homeFolder != null && homeFolder.isDirectory()) {
      return homeFolder;
    }
    return new File(System.getProperty("user.home"));
  }

  /**
   * Opens the last batch's folder in the system's file browser, on a thread of its own (the system may take a moment);
   * when it cannot, the message says so with the path, and when a later click opens it, that message goes.
   */
  private void openFolder() {
    Path shown = folder;
    if (shown == null) {
      return;
    }
    int attempt = ++openFolderAttempt;
    Thread thread = new Thread(() -> {
      String failed;
      try {
        if (!Desktop.isDesktopSupported() || !Desktop.getDesktop().isSupported(Desktop.Action.OPEN)) {
          PluginLog.session().line("GPU photos at points of view could not open " + shown
              + ": Java cannot open a folder on this system (java.awt.Desktop, Action.OPEN)");
          failed = text(Key.OPEN_FOLDER_UNSUPPORTED, shown.toString());
        } else {
          Desktop.getDesktop().open(shown.toFile());
          failed = null;
        }
      } catch (Throwable failure) {   // no such folder any more, no file browser, a refusal: the user is told
        PluginLog.session().line("GPU photos at points of view could not open " + shown + ": "
            + PluginLog.describe(failure));
        failed = text(Key.OPEN_FOLDER_FAILED, shown.toString(), PluginLog.describe(failure));
      }
      String outcome = failed;
      EventQueue.invokeLater(() -> openFolderEnded(attempt, outcome));
    }, "Sunroom open folder");
    thread.setDaemon(true);
    thread.start();
  }

  /** An Open folder click ended: its failure is shown, or, when it opened the folder, an earlier failure goes. */
  private void openFolderEnded(int attempt, String failure) {
    if (closed || attempt != openFolderAttempt) {   // a newer click or a Render… came since
      return;
    }
    openFolderFailure = failure;
    showMessage();
  }

  /** The controller's message, then why Open folder failed when it did; in the error colour when either is one. */
  private void showMessage() {
    List<String> parts = new ArrayList<String>();
    if (stateMessage != null && !stateMessage.isEmpty()) {
      parts.add(stateMessage);
    }
    if (openFolderFailure != null) {
      parts.add(openFolderFailure);
    }
    String said = String.join("\n", parts);
    if (!said.equals(message.getText())) {   // unlike a label, a text area replaces its text even when it is the same
      message.setText(said);
    }
    message.setForeground(stateError || openFolderFailure != null ? ERROR_COLOR : messageColor);
  }

  /** The title: the window's name and the home's, or GPU Photo's name of a home never saved. */
  private void showTitle() {
    String name = HomeSnapshot.displayName(home.getName());
    setTitle(text(Key.TITLE, name != null ? name : text(Key.UNSAVED_HOME)));
  }

  // ---- values ----

  /** The ticked views, in the list's order, which is the home's ({@code Home.getStoredCameras()}). */
  List<Camera> tickedViews() {
    List<Camera> ticked = new ArrayList<Camera>();
    for (int i = 0; i < views.size(); i++) {
      if (!unticked.contains(views.get(i))) {
        ticked.add(views.get(i));
      }
    }
    return ticked;
  }

  private String selectedPreset() {
    for (Map.Entry<String, JRadioButton> preset : qualityButtons.entrySet()) {
      if (preset.getValue().isSelected()) {
        return preset.getKey();
      }
    }
    return QualityMemory.DEFAULT_PRESET;
  }

  private String selectedFormat() {
    Object selected = formatList.getSelectedItem();
    return selected != null ? selected.toString() : QualityMemory.DEFAULT_FORMAT;
  }

  private double brightnessEv() {
    return brightness.getValue() / (double) GpuPhotoController.EXPOSURE_STEPS_PER_EV;
  }

  private static String orBlank(String text) {
    return text.isEmpty() ? " " : text;   // an empty label would collapse its row
  }

  /** An exposure as the brightness row shows it: signed, one decimal ({@code +0.3}, {@code -1.0}), 0 as {@code 0.0}. */
  private static String signedEv(double ev) {
    return ev == 0 ? String.format(Locale.ROOT, "%.1f", 0.0) : String.format(Locale.ROOT, "%+.1f", ev);
  }

  /** The view's name as the batch names it, by its place in the list, which is the home's. */
  private String viewName(Camera view) {
    return PointsOfViewController.viewName(view, views.indexOf(view), labels);
  }

  private String text(String key, Object... arguments) {
    return MessageFormat.format(labels.getString(key), arguments);
  }

  /** Draws each view as a tick box with its name, as SH3D's batch list does (PhotosPanel:197-215). */
  private final class TickBoxRenderer implements ListCellRenderer<Camera> {
    private final JCheckBox box = new JCheckBox();

    @Override
    public Component getListCellRendererComponent(JList<? extends Camera> list, Camera view, int index,
                                                  boolean selected, boolean focused) {
      box.setText(view != null ? viewName(view) : " ");
      box.setSelected(view != null && !unticked.contains(view));
      box.setEnabled(list.isEnabled());
      box.setOpaque(true);
      boolean highlighted = selected && list.hasFocus();
      box.setBackground(highlighted ? list.getSelectionBackground() : list.getBackground());
      box.setForeground(highlighted ? list.getSelectionForeground() : list.getForeground());
      return box;
    }
  }

  // ---- for the Windows test (same package) ----

  PointsOfViewController controller() {
    return controller;
  }

  String deviceLineText() {
    return deviceLine.getText();
  }

  JList<Camera> viewList() {
    return viewList;
  }

  /** The line under the list when a ticked view uses the Fisheye lens; hidden otherwise. */
  JLabel fisheyeLine() {
    return fisheyeLine;
  }

  JSpinner widthSpinner() {
    return sizeRow.widthSpinner();
  }

  JSpinner heightSpinner() {
    return sizeRow.heightSpinner();
  }

  JComboBox<AspectRatio> proportionsList() {
    return sizeRow.proportionsList();
  }

  /** The radio button of one of {@link ExportOptions#PRESETS} or of {@link ExportOptions#CUSTOM}. */
  JRadioButton qualityButton(String preset) {
    return qualityButtons.get(preset);
  }

  /** Custom's time budget per view, in minutes. */
  JSpinner minutesSpinner() {
    return minutesSpinner;
  }

  JCheckBox ceilingLightsBox() {
    return ceilingLightsBox;
  }

  /** {@code png} or {@code jpg}. */
  JComboBox<String> formatList() {
    return formatList;
  }

  JSlider brightnessSlider() {
    return brightness;
  }

  JButton autoButton() {
    return autoButton;
  }

  JButton renderButton() {
    return renderButton;
  }

  JButton stopButton() {
    return stopButton;
  }

  JButton openFolderButton() {
    return openFolderButton;
  }

  JButton closeButton() {
    return closeButton;
  }

  /** "Rendered with LuxCoreRender", under the buttons. */
  CreditLink creditLink() {
    return creditLink;
  }

  /** Replaces what the credit link opens with (a test's: no browser). */
  void setOpener(SystemOpener replacement) {
    creditLink.setOpener(replacement);
  }

  String statusText() {
    return statusLine.getText();
  }

  String messageText() {
    return message.getText();
  }

  /** The window's own keys, then its size row's. */
  private static List<String> labelKeys() {
    List<String> keys = new ArrayList<String>(Key.ALL);
    keys.addAll(PhotoSizeRow.LABEL_KEYS);
    return keys;
  }

  /**
   * The keys of package.properties this window reads, its own ({@code POINTS_OF_VIEW.*}) and GPU Photo's texts it
   * shows as they are ({@code GPU_PHOTO.*}); {@link #ALL} fills as they are initialised.
   */
  private static final class Key {
    static final List<String> ALL = new ArrayList<String>();

    static final String TITLE = own("title");
    static final String VIEWS_LABEL = own("viewsLabel");
    static final String LENS_NOT_YET = own("lensNotYet");
    /** The unit after Custom's minutes spinner: the minutes count per view. */
    static final String CUSTOM_MINUTES = own("customMinutes");
    static final String FORMAT_LABEL = own("formatLabel");
    /** Each of {@link BatchSettings#FORMATS} and its name in the list. */
    static final Map<String, String> FORMAT_NAMES = formatNames();
    static final String RENDER = own("render");
    static final String OPEN_FOLDER = own("openFolder");
    static final String FOLDER_TITLE = own("folderTitle");
    static final String FOLDER_CHOOSE = own("folderChoose");
    static final String NOT_A_FOLDER = own("notAFolder");
    static final String NOT_WRITABLE = own("notWritable");
    static final String REPLACE = own("replace");
    static final String OPEN_FOLDER_FAILED = own("openFolderFailed");
    /** Java cannot open a folder on this system at all: the window's own words, so no Details part. */
    static final String OPEN_FOLDER_UNSUPPORTED = own("openFolderUnsupported");

    static final String DEVICE_LABEL = gpuPhoto("deviceLabel");
    static final String SIZE_LABEL = gpuPhoto("sizeLabel");
    static final String SIZE_TIMES = gpuPhoto("sizeTimes");
    static final String SIZE_UNIT = gpuPhoto("sizeUnit");
    static final String PROPORTIONS_LABEL = gpuPhoto("proportionsLabel");
    static final String QUALITY_LABEL = gpuPhoto("qualityLabel");
    /** Each of {@link ExportOptions#PRESETS}, then {@link ExportOptions#CUSTOM}, and its label, in that order. */
    static final Map<String, String> QUALITIES = qualities();
    static final String CEILING_LIGHTS = gpuPhoto("ceilingLights");
    static final String BRIGHTNESS_LABEL = gpuPhoto("brightnessLabel");
    static final String BRIGHTNESS_VALUE = gpuPhoto("brightnessValue");
    static final String AUTO = gpuPhoto("auto");
    static final String PERCENT = gpuPhoto("percent");
    static final String ELAPSED = gpuPhoto("elapsed");
    static final String SAMPLES = gpuPhoto("samples");
    static final String STOP = gpuPhoto("stop");
    static final String CLOSE = gpuPhoto("close");
    static final String RENDERED_WITH = gpuPhoto("renderedWith");
    /** GPU Photo's name of a home never saved, in the title. */
    static final String UNSAVED_HOME = gpuPhoto("unsavedHome");
    /** Each lens rendered with the Default lens for now (the Fisheye only) and its name, GPU Photo's. */
    static final Map<Camera.Lens, String> LENS_NAMES = lensNames();

    private Key() {
    }

    private static Map<String, String> formatNames() {
      Map<String, String> names = new LinkedHashMap<String, String>();
      for (String format : BatchSettings.FORMATS) {
        names.put(format, own("format." + format));   // POINTS_OF_VIEW.format.png
      }
      return Collections.unmodifiableMap(names);
    }

    private static Map<String, String> qualities() {
      Map<String, String> qualities = new LinkedHashMap<String, String>();
      for (String preset : ExportOptions.PRESETS) {
        qualities.put(preset, gpuPhoto(preset));   // GPU_PHOTO.draft, GPU_PHOTO.standard, GPU_PHOTO.high
      }
      qualities.put(ExportOptions.CUSTOM, gpuPhoto(ExportOptions.CUSTOM));   // GPU_PHOTO.custom
      return Collections.unmodifiableMap(qualities);
    }

    private static Map<Camera.Lens, String> lensNames() {
      Map<Camera.Lens, String> names = new LinkedHashMap<Camera.Lens, String>();
      for (Camera.Lens lens : Camera.Lens.values()) {
        if (PhotoSize.rendersAsDefault(lens)) {
          names.put(lens, gpuPhoto("lensName." + lens.name()));   // GPU_PHOTO.lensName.FISHEYE
        }
      }
      return Collections.unmodifiableMap(names);
    }

    private static String own(String name) {
      return add("POINTS_OF_VIEW." + name);
    }

    private static String gpuPhoto(String name) {
      return add("GPU_PHOTO." + name);
    }

    private static String add(String key) {
      ALL.add(key);
      return key;
    }
  }
}
