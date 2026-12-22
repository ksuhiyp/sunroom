// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import com.eteks.sweethome3d.model.AspectRatio;
import com.eteks.sweethome3d.model.Camera;
import com.eteks.sweethome3d.model.Home;
import com.eteks.sweethome3d.model.HomeEnvironment;
import com.eteks.sweethome3d.viewcontroller.HomeController;
import com.eteks.sweethome3d.viewcontroller.View;
import java.awt.BorderLayout;
import java.awt.Color;
import java.awt.Component;
import java.awt.Dimension;
import java.awt.EventQueue;
import java.awt.GraphicsConfiguration;
import java.awt.GridBagConstraints;
import java.awt.GridBagLayout;
import java.awt.Insets;
import java.awt.Rectangle;
import java.awt.Window;
import java.awt.event.ComponentAdapter;
import java.awt.event.ComponentEvent;
import java.awt.event.ComponentListener;
import java.awt.event.ItemEvent;
import java.awt.event.KeyEvent;
import java.awt.event.WindowAdapter;
import java.awt.event.WindowEvent;
import java.awt.image.BufferedImage;
import java.beans.PropertyChangeListener;
import java.io.File;
import java.io.IOException;
import java.nio.file.Path;
import java.text.DateFormat;
import java.text.MessageFormat;
import java.text.ParseException;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Calendar;
import java.util.Collections;
import java.util.Date;
import java.util.GregorianCalendar;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Objects;
import java.util.ResourceBundle;
import java.util.TimeZone;
import java.util.concurrent.CompletableFuture;
import java.util.function.Function;
import javax.swing.Box;
import javax.swing.BoxLayout;
import javax.swing.ButtonGroup;
import javax.swing.DefaultComboBoxModel;
import javax.swing.DefaultListCellRenderer;
import javax.swing.JButton;
import javax.swing.JCheckBox;
import javax.swing.JComboBox;
import javax.swing.JComponent;
import javax.swing.JDialog;
import javax.swing.JFileChooser;
import javax.swing.JFormattedTextField;
import javax.swing.JLabel;
import javax.swing.JList;
import javax.swing.JOptionPane;
import javax.swing.JPanel;
import javax.swing.JProgressBar;
import javax.swing.JRadioButton;
import javax.swing.JSlider;
import javax.swing.JSpinner;
import javax.swing.JTextArea;
import javax.swing.KeyStroke;
import javax.swing.SpinnerDateModel;
import javax.swing.SpinnerNumberModel;
import javax.swing.Timer;
import javax.swing.UIManager;
import javax.swing.border.EmptyBorder;
import javax.swing.filechooser.FileNameExtensionFilter;
import javax.swing.text.DefaultFormatter;
import sh3dgpu.exporter.ExportConfig;
import sh3dgpu.exporter.ExportOptions;
import sh3dgpu.sidecar.PluginLog;
import sh3dgpu.sidecar.SunroomFolders;
import sh3dgpu.support.SupportFile;

/**
 * The GPU Photo dialog (spec section 6.1): a thin Swing view of one home's {@link GpuPhotoController}, which decides
 * what it shows ({@link #show(ViewState)}). Non-modal, one per home (GPU Photo… keeps it), titled
 * "GPU Photo — Sunroom". From top to bottom: the device line, with Support file… at its right (R7: it opens a
 * {@link SupportWindow}, which writes the support zip; always on, as it is most wanted when the renderer is not); the
 * size, the Proportions list and, when the camera's lens changes it, the size the image gets; a line saying so when
 * the lens is the Fisheye, the one lens not rendered yet (the view is rendered with the Default lens); the date and
 * time; Draft, Standard, High, Custom (a time in minutes, 1 to 120, in a spinner that is on only with Custom) and
 * Ceiling lights; the preview, scaled to fit; Brightness: a slider from -3 to +3 EV in thirds, its value and Auto (back
 * to 0), on while a job runs or a finished image is shown (AC-31-2); the status line; the progress bar with the
 * percentage, the elapsed time and the samples; a message (in an error colour for a failure); Render, Stop, Save…, Use
 * SH3D photo… and Close.
 *
 * <p>The quality starts as the {@link QualityMemory} says: Standard and 20 minutes for a new user, then the last
 * quality and minutes a Render used (BL-031, AC-21-1), kept in a small file of Sunroom's, never in the home.
 *
 * <p>Ceiling lights (T3, AC-19-1) starts from the home's setting, a ceiling light colour above 0, as SH3D's photo panel
 * reads it (vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/swing/PhotoPanel.java:440), and goes with each
 * Render ({@link GpuPhotoController#render}); unlike SH3D's box, it never writes the home's ceiling light colour.
 *
 * <p>The proportions, the size and the date and time are the home's, shown and written as SH3D's Create photo shows
 * and writes them ({@link PhotoSettings}, BL-080): the dialog opens on the stored proportions and width, the height
 * those proportions give the width ({@link PhotoSettings#heightFor}: the 3D view's shape for "3D view", none for Free),
 * and the current camera's time in the machine's zone (PhotoPanel:295-343). Opening writes nothing. What the user
 * changes is written into the home at once: the size, with its other side following the proportions; the proportions,
 * with the height they give; the current camera's time, only when a date or time field the user can see differs from
 * what was shown. The dialog follows the home's photo size, proportions, both cameras' time and lens and the camera the
 * home looks through, so a change in an open Create photo shows here; its own writes are not shown back, as Create
 * photo's are not (PhotoController:172-176). The 3D view's resizing moves the height of "3D view" without writing it.
 * A Fisheye or Spherical lens fixes the image's shape: the list is then off and shows the stored proportions, which the
 * dialog never replaces by the lens's own (it has no lens picker; Create photo would, PhotoController:194-198).
 * Quality and Ceiling lights are never written. Save… asks for a PNG or JPEG file and writes it
 * with {@link ImageSaver} on a thread of its own; a failure is shown as a plain message. Use SH3D photo… opens SH3D's
 * own photo dialog (SunFlow). A {@link Timer} calls {@link GpuPhotoController#tick()} each second. Closing the dialog
 * (Close, Escape, the window's close box, its owner closing, or {@link #close()} when the home closes) closes the
 * controller, which stops a running job (Review Focus 1).
 *
 * <p>Swing event thread only, like SH3D's own views: the home, its camera and the 3D view are read here.
 */
public final class GpuPhotoDialog extends JDialog implements GpuPhotoView {
  /** Every key of package.properties this dialog reads, for the plugin's loading test (ruling R-T4c). */
  public static final List<String> LABEL_KEYS = Collections.unmodifiableList(new ArrayList<String>(Key.ALL));

  private static final Color ERROR_COLOR = new Color(0xB0, 0x00, 0x20);
  private static final int TICK_MS = 1000;
  private static final Dimension PREVIEW_SIZE = new Dimension(480, 360);
  private static final int GAP = 6;
  private static final int BORDER = 10;
  /**
   * A device line as a typical machine shows it, for the width the dialog opens with, so that Support file… beside the
   * line leaves it room (a longer line is cut with an ellipsis, its tooltip holds it all). Never shown.
   */
  private static final String TYPICAL_DEVICE_LINE =
      "NVIDIA GeForce RTX 3070 Ti \u00b7 8 GB \u00b7 driver 621.47 \u00b7 LuxCore 2.10.1 \u00b7 OptiX";
  private static final int BRIGHTNESS_STEPS =
      GpuPhotoController.MAX_EXPOSURE_EV * GpuPhotoController.EXPOSURE_STEPS_PER_EV;
  /** How far right of the home's window the dialog opens, in pixels (SH3D's photo dialog: PhotoPanel:732). */
  private static final int OWNER_GAP = 5;
  private static final String PNG = ".png";
  private static final String JPG = ".jpg";
  private static final String JPEG = ".jpeg";
  /** The home's photo settings the dialog shows and follows. */
  private static final HomeEnvironment.Property[] PHOTO_PROPERTIES = {HomeEnvironment.Property.PHOTO_WIDTH,
      HomeEnvironment.Property.PHOTO_HEIGHT, HomeEnvironment.Property.PHOTO_ASPECT_RATIO};
  /** What the dialog follows of each camera: the time it shows and the lens that locks the proportions. */
  private static final Camera.Property[] CAMERA_PROPERTIES = {Camera.Property.TIME, Camera.Property.LENS};
  /**
   * Where English is read with a 12-hour clock: Create photo's list, sorted for a binary search
   * (vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/swing/PhotoPanel.java:312-330).
   */
  private static final String[] TWELVE_HOUR_COUNTRIES = {"AU", "BD", "CA", "CO", "EG", "HN", "JO", "MX", "MY", "NI",
      "NZ", "PH", "PK", "SA", "SV", "US", "VE"};
  /** The folder of this session's last Save…, where the next one starts; null before the first. */
  private static volatile File lastSaveFolder;

  private final Home home;
  private final HomeController homeController;
  private final ExportConfig config;
  private final ResourceBundle labels;
  /** The quality the dialog opened on and the one each Render keeps for the next dialog. */
  private final QualityMemory memory;
  /** SH3D's 3D view, whose shape the "3D view" proportions follow; null if SH3D has none (no Java 3D). */
  private final Component view3D;
  private final ComponentListener view3DListener = new ComponentAdapter() {
    @Override
    public void componentResized(ComponentEvent event) {
      view3DResized();
    }
  };
  /** The two cameras whose time and lens the dialog follows: the aerial view's and the virtual visitor's. */
  private final Camera[] cameras;
  /** Shows the home's photo settings again when they change elsewhere (Create photo, the 3D view's camera). */
  private final PropertyChangeListener homeListener = event -> homeChanged();
  private final Timer ticker;

  private final JLabel deviceLine = new JLabel(" ");
  private final JSpinner widthSpinner;
  private final JSpinner heightSpinner;
  /** {@link PhotoSettings#CHOICES}, and a proportions value of a later SH3D's the home holds, once shown. */
  private final DefaultComboBoxModel<AspectRatio> proportionChoices =
      new DefaultComboBoxModel<AspectRatio>(PhotoSettings.CHOICES.toArray(new AspectRatio[0]));
  private final JComboBox<AspectRatio> proportionsList = new JComboBox<AspectRatio>(proportionChoices);
  private final JLabel lensSize = new JLabel(" ");
  private final JLabel lensNotYet = new JLabel(" ");
  private final JSpinner dateSpinner;
  private final JSpinner timeSpinner;
  /** Whether the time field shows seconds (Create photo's short time patterns do not): only fields shown are edited. */
  private final boolean secondsShown;
  private final Map<String, JRadioButton> qualityButtons = new LinkedHashMap<String, JRadioButton>();
  /** Custom's time budget in minutes; on only while Custom is the quality. */
  private final JSpinner minutesSpinner;
  private final JCheckBox ceilingLightsBox;
  private final PreviewPanel preview = new PreviewPanel(PREVIEW_SIZE);
  /** The brightness in steps of a third of an EV: the value is EV x 3, -9 to 9. */
  private final JSlider brightness = new JSlider(-BRIGHTNESS_STEPS, BRIGHTNESS_STEPS, 0);
  private final JLabel brightnessValue = new JLabel(" ");
  private final JButton autoButton;
  private final JLabel statusLine = new JLabel(" ");
  private final JProgressBar progressBar = new JProgressBar(0, 100);
  private final JLabel percent = new JLabel(" ");
  private final JLabel elapsed = new JLabel(" ");
  private final JLabel samples = new JLabel(" ");
  private final JTextArea message = new JTextArea(2, 40);
  private final Color messageColor;
  private final JButton renderButton;
  private final JButton stopButton;
  private final JButton saveButton;
  private final JButton useSh3dPhotoButton;
  private final JButton closeButton;
  /** On the device row, always enabled: the support file is most wanted when the renderer is not there. */
  private final JButton supportButton;

  private GpuPhotoController controller;
  private boolean closed;
  /** Whether the controller offers Save (no job runs and there is an image). */
  private boolean saveOffered;
  /** A save runs on its thread: Save is off until it ends. */
  private boolean saving;
  /** The state {@link #show} was given last, for the support file's lines; null before the first. */
  private ViewState lastState;
  /** Asks where the support zip goes; the production file chooser, or a test's. */
  private Function<Component, Path> supportChooser;
  /** The open Support file window, or null. */
  private SupportWindow supportWindow;
  /** {@link #show} is moving the slider: its change is the controller's own value, not the user's. */
  private boolean showingBrightness;
  /** The controls are being set from the home: their listeners must not write the values back. */
  private boolean updatingFromHome;
  /** One side of the size is being set from the other, or from the 3D view: the spinners' listeners write nothing. */
  private boolean adjustingSize;
  /** The dialog is writing the user's change into the home: the home's listeners do not show it back. */
  private boolean writingToHome;
  /**
   * The date and time fields the spinners were last set to from the home, or last written: {year, month 1-12, day,
   * hour, minute, second} in the machine's zone. An edit counts when a field shown differs from these.
   */
  private int[] shownDateTime;

  /** The dialog with a quality that is not kept ({@link QualityMemory#inMemory()}): Standard, 20 minutes. */
  public GpuPhotoDialog(Window owner, Home home, HomeController homeController, ExportConfig config,
                        ResourceBundle labels) {
    this(owner, home, homeController, config, labels, QualityMemory.inMemory());
  }

  /**
   * Builds the dialog without showing it. Then {@link #attach} its controller, {@link GpuPhotoController#open()} it
   * and {@link #setVisible show} the dialog.
   *
   * @param owner the home's window, or null
   * @param home the open home: its photo size and proportions, its name and its current camera's time and lens are
   *     read; the size, the proportions and the camera's time are written when the user changes them
   * @param homeController SH3D's controller of the home: its 3D view and Use SH3D photo…
   * @param config the packed configuration (the lens's image shape, the JPEG quality)
   * @param labels the plugin's package.properties, holding {@link #LABEL_KEYS}
   * @param memory the quality (and Custom's minutes) the dialog opens on; each Render writes its choice back
   */
  public GpuPhotoDialog(Window owner, Home home, HomeController homeController, ExportConfig config,
                        ResourceBundle labels, QualityMemory memory) {
    super(owner, Objects.requireNonNull(labels, "labels").getString(Key.TITLE), ModalityType.MODELESS);
    this.memory = Objects.requireNonNull(memory, "memory");
    this.home = Objects.requireNonNull(home, "home");
    this.homeController = Objects.requireNonNull(homeController, "homeController");
    this.config = Objects.requireNonNull(config, "config");
    this.labels = labels;
    View view = homeController.getHomeController3D().getView();
    this.view3D = view instanceof Component ? (Component) view : null;
    this.cameras = new Camera[] {home.getTopCamera(), home.getObserverCamera()};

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
    String timePattern = timePattern();
    dateSpinner = dateTimeSpinner(datePattern());
    timeSpinner = dateTimeSpinner(timePattern);
    secondsShown = timePattern.indexOf('s') >= 0;
    ButtonGroup quality = new ButtonGroup();
    for (Map.Entry<String, String> preset : Key.QUALITIES.entrySet()) {
      JRadioButton button = new JRadioButton(text(preset.getValue()), preset.getKey().equals(memory.preset()));
      quality.add(button);
      qualityButtons.put(preset.getKey(), button);
    }
    minutesSpinner = numberSpinner(memory.minutes(), ExportOptions.MIN_CUSTOM_MINUTES,
        ExportOptions.MAX_CUSTOM_MINUTES, 3);
    minutesSpinner.setEnabled(ExportOptions.CUSTOM.equals(memory.preset()));
    ceilingLightsBox = new JCheckBox(text(Key.CEILING_LIGHTS), home.getEnvironment().getCeillingLightColor() > 0);
    renderButton = new JButton(text(Key.RENDER_ON_CPU));
    Dimension widestRender = renderButton.getPreferredSize();   // the button keeps its width when its label changes
    renderButton.setText(text(Key.RENDER));
    renderButton.setPreferredSize(new Dimension(Math.max(widestRender.width, renderButton.getPreferredSize().width),
        widestRender.height));
    stopButton = new JButton(text(Key.STOP));
    saveButton = new JButton(text(Key.SAVE));
    useSh3dPhotoButton = new JButton(text(Key.USE_SH3D_PHOTO));
    closeButton = new JButton(text(Key.CLOSE));
    supportButton = new JButton(text(Key.SUPPORT_FILE));
    supportChooser = SupportWindow.fileChooser(labels);
    autoButton = new JButton(text(Key.AUTO));
    for (JButton waiting : new JButton[] {renderButton, stopButton, saveButton, autoButton}) {
      waiting.setEnabled(false);   // until the controller's first state
    }
    brightness.setEnabled(false);
    brightness.setMajorTickSpacing(GpuPhotoController.EXPOSURE_STEPS_PER_EV);   // a tick per EV, a minor one per third
    brightness.setMinorTickSpacing(1);
    brightness.setPaintTicks(true);
    brightness.setSnapToTicks(true);
    fixWidth(brightnessValue, text(Key.BRIGHTNESS_VALUE, signedEv(GpuPhotoController.MAX_EXPOSURE_EV)));
    brightnessValue.setText(text(Key.BRIGHTNESS_VALUE, signedEv(0)));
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
    String widestSide = String.valueOf(ExportOptions.MAX_IMAGE_SIDE);
    fixWidth(lensSize, text(Key.LENS_SIZE, widestSide, widestSide));
    stretchOnly(deviceLine, TYPICAL_DEVICE_LINE);
    stretchOnly(statusLine);
    stretchOnly(lensNotYet);
    ticker = new Timer(TICK_MS, event -> {
      if (controller != null) {
        controller.tick();
      }
    });

    setContentPane(layOut());
    listen();
    showHomeSettings();
    pack();
    placeNextToOwner();
  }

  /** Connects the dialog to its controller and starts the one-second tick. Once. */
  public void attach(GpuPhotoController attached) {
    if (controller != null) {
      throw new IllegalStateException("The dialog already has its controller");
    }
    controller = Objects.requireNonNull(attached, "controller");
    if (!closed) {
      ticker.start();
    }
  }

  /** Shows the controller's state; on the event thread. */
  @Override
  public void show(ViewState state) {
    if (closed) {
      return;
    }
    lastState = state;
    deviceLine.setText(state.deviceLine());
    deviceLine.setToolTipText(state.deviceLine());
    renderButton.setText(state.renderLabel());
    renderButton.setEnabled(state.renderEnabled());
    renderButton.setToolTipText(state.busyElsewhere() != null ? state.statusLine() : null);
    stopButton.setEnabled(state.stopEnabled());
    saveOffered = state.saveEnabled();
    saveButton.setEnabled(saveOffered && !saving);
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
    showingBrightness = true;
    try {
      brightness.setValue((int) Math.round(state.exposureEv() * GpuPhotoController.EXPOSURE_STEPS_PER_EV));
    } finally {
      showingBrightness = false;
    }
    brightness.setEnabled(state.exposureEnabled());
    autoButton.setEnabled(state.exposureEnabled());
    brightnessValue.setText(text(Key.BRIGHTNESS_VALUE, signedEv(state.exposureEv())));
    String said = state.message() != null ? state.message() : "";
    if (!said.equals(message.getText())) {   // unlike a label, a text area replaces its text even when it is the same
      message.setText(said);
    }
    message.setForeground(state.error() ? ERROR_COLOR : messageColor);
  }

  /**
   * Closes the dialog: the tick stops, the controller closes (a running job is stopped) and the window is disposed.
   * Idempotent; on the event thread. GPU Photo… then opens a new dialog with a new controller.
   */
  public void close() {
    if (closed) {
      return;
    }
    closed = true;
    ticker.stop();
    if (view3D != null) {
      view3D.removeComponentListener(view3DListener);
    }
    for (HomeEnvironment.Property property : PHOTO_PROPERTIES) {
      home.getEnvironment().removePropertyChangeListener(property, homeListener);
    }
    for (Camera camera : cameras) {
      for (Camera.Property property : CAMERA_PROPERTIES) {
        camera.removePropertyChangeListener(property.name(), homeListener);
      }
    }
    home.removePropertyChangeListener(Home.Property.CAMERA, homeListener);
    if (controller != null) {
      controller.close();
    }
    dispose();
  }

  // ---- layout ----

  private JPanel layOut() {
    JPanel content = new JPanel(new GridBagLayout());
    content.setBorder(new EmptyBorder(BORDER, BORDER, BORDER, BORDER));
    JLabel sizeLabel = new JLabel(text(Key.SIZE_LABEL));
    sizeLabel.setLabelFor(widthSpinner);
    JLabel proportionsLabel = new JLabel(text(Key.PROPORTIONS_LABEL));
    proportionsLabel.setLabelFor(proportionsList);
    JPanel deviceRow = new JPanel(new BorderLayout(2 * GAP, 0));
    deviceRow.add(deviceLine, BorderLayout.CENTER);
    deviceRow.add(supportButton, BorderLayout.LINE_END);
    addRow(content, 0, new JLabel(text(Key.DEVICE_LABEL)), deviceRow);
    addRow(content, 1, sizeLabel, row(widthSpinner, new JLabel(text(Key.SIZE_TIMES)), heightSpinner,
        new JLabel(text(Key.SIZE_UNIT)), Box.createHorizontalStrut(GAP), proportionsLabel, proportionsList, lensSize));
    addWide(content, 2, lensNotYet, GridBagConstraints.HORIZONTAL, 0);
    JLabel dateTimeLabel = new JLabel(text(Key.DATE_TIME_LABEL));
    dateTimeLabel.setLabelFor(dateSpinner);
    addRow(content, 3, dateTimeLabel, row(dateSpinner, timeSpinner));
    JLabel minutesLabel = new JLabel(text(Key.CUSTOM_MINUTES));
    minutesLabel.setLabelFor(minutesSpinner);
    List<Component> qualityRow = new ArrayList<Component>(qualityButtons.values());
    qualityRow.add(minutesSpinner);
    qualityRow.add(minutesLabel);
    qualityRow.add(Box.createHorizontalStrut(3 * GAP));   // the box apart from the presets, as in the spec's mock
    qualityRow.add(ceilingLightsBox);
    addRow(content, 4, new JLabel(text(Key.QUALITY_LABEL)), row(qualityRow.toArray(new Component[0])));
    addWide(content, 5, preview, GridBagConstraints.BOTH, 1);
    JLabel brightnessLabel = new JLabel(text(Key.BRIGHTNESS_LABEL));
    brightnessLabel.setLabelFor(brightness);
    addRow(content, 6, brightnessLabel, row(brightness, brightnessValue, autoButton));
    addWide(content, 7, statusLine, GridBagConstraints.HORIZONTAL, 0);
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
    addWide(content, 8, progressRow, GridBagConstraints.HORIZONTAL, 0);
    addWide(content, 9, message, GridBagConstraints.HORIZONTAL, 0);
    JPanel buttons = new JPanel();
    buttons.setLayout(new BoxLayout(buttons, BoxLayout.X_AXIS));
    buttons.add(renderButton);
    buttons.add(Box.createHorizontalStrut(GAP));
    buttons.add(stopButton);
    buttons.add(Box.createHorizontalStrut(GAP));
    buttons.add(saveButton);
    buttons.add(Box.createHorizontalGlue());
    buttons.add(Box.createHorizontalStrut(4 * GAP));
    buttons.add(useSh3dPhotoButton);
    buttons.add(Box.createHorizontalStrut(GAP));
    buttons.add(closeButton);
    addWide(content, 10, buttons, GridBagConstraints.HORIZONTAL, 0);
    return content;
  }

  /** A label in the first column and its component across the rest. */
  private static void addRow(JPanel content, int y, JLabel label, Component component) {
    GridBagConstraints left = new GridBagConstraints();
    left.gridy = y;
    left.anchor = GridBagConstraints.LINE_START;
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

  private static JSpinner sizeSpinner(int value) {
    return numberSpinner(side(value), 1, ExportOptions.MAX_IMAGE_SIDE, 5);
  }

  /** A spinner of whole numbers from {@code min} to {@code max}, {@code columns} wide; typed digits count at once. */
  private static JSpinner numberSpinner(int value, int min, int max, int columns) {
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

  /**
   * A date or time spinner as Create photo builds it (PhotoPanel:297-305, :309-342): a {@link SpinnerDateModel} edited
   * with {@code pattern}, as many columns wide as the pattern has letters, so the field keeps its width.
   */
  private static JSpinner dateTimeSpinner(String pattern) {
    JSpinner spinner = new JSpinner(new SpinnerDateModel());
    JSpinner.DateEditor editor = new JSpinner.DateEditor(spinner, pattern);
    editor.getTextField().setColumns(pattern.length());
    spinner.setEditor(editor);
    spinner.setMaximumSize(spinner.getPreferredSize());
    return spinner;
  }

  /** Create photo's date pattern: the machine's short date with a four-digit year (PhotoPanel:300-303). */
  private static String datePattern() {
    String pattern = ((SimpleDateFormat) DateFormat.getDateInstance(DateFormat.SHORT)).toPattern();
    return pattern.indexOf("yyyy") == -1 ? pattern.replace("yy", "yyyy") : pattern;
  }

  /**
   * Create photo's time pattern: the machine's short time, except that English takes the United States' 12-hour clock
   * in {@link #TWELVE_HOUR_COUNTRIES} and the United Kingdom's 24-hour clock elsewhere (PhotoPanel:331-341).
   */
  private static String timePattern() {
    Locale locale = Locale.getDefault();
    DateFormat format = !"en".equals(locale.getLanguage()) ? DateFormat.getTimeInstance(DateFormat.SHORT)
        : DateFormat.getTimeInstance(DateFormat.SHORT,
            Arrays.binarySearch(TWELVE_HOUR_COUNTRIES, locale.getCountry()) >= 0 ? Locale.US : Locale.UK);
    return ((SimpleDateFormat) format).toPattern();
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
   * Lets a one-line label take the width its row gives it and no more: a long device line or status is cut with an
   * ellipsis (its tooltip holds it all) instead of pushing the layout out of shape.
   */
  private static void stretchOnly(JLabel label) {
    stretchOnly(label, "");
  }

  /** As {@link #stretchOnly(JLabel)}, but the label asks for the width of {@code typical} to start with. */
  private static void stretchOnly(JLabel label, String typical) {
    int height = label.getPreferredSize().height;
    int width = Math.max(1, label.getFontMetrics(label.getFont()).stringWidth(typical));
    label.setPreferredSize(new Dimension(width, height));
    label.setMinimumSize(new Dimension(1, height));
  }

  /** Right of the home's window if there is room, else over it: the place SH3D gives its photo dialog. */
  private void placeNextToOwner() {
    Window owner = getOwner();
    if (owner == null || !owner.isShowing()) {
      setLocationRelativeTo(owner);
      return;
    }
    // PhotoPanel:704-734: right of the window when at least half the dialog fits there, kept on the screen.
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
    widthSpinner.addChangeListener(event -> widthEdited());
    heightSpinner.addChangeListener(event -> heightEdited());
    proportionsList.addItemListener(event -> {
      if (event.getStateChange() == ItemEvent.SELECTED) {
        proportionsPicked((AspectRatio) event.getItem());
      }
    });
    dateSpinner.addChangeListener(event -> dateTimeEdited());
    timeSpinner.addChangeListener(event -> dateTimeEdited());
    if (view3D != null) {
      view3D.addComponentListener(view3DListener);
    }
    for (HomeEnvironment.Property property : PHOTO_PROPERTIES) {
      home.getEnvironment().addPropertyChangeListener(property, homeListener);
    }
    for (Camera camera : cameras) {
      for (Camera.Property property : CAMERA_PROPERTIES) {
        camera.addPropertyChangeListener(property.name(), homeListener);
      }
    }
    home.addPropertyChangeListener(Home.Property.CAMERA, homeListener);
    qualityButtons.get(ExportOptions.CUSTOM).addItemListener(
        event -> minutesSpinner.setEnabled(qualityButtons.get(ExportOptions.CUSTOM).isSelected()));
    renderButton.addActionListener(event -> render());
    stopButton.addActionListener(event -> {
      if (controller != null) {
        controller.stop();
      }
    });
    saveButton.addActionListener(event -> chooseAndSave());
    brightness.addChangeListener(event -> {
      if (controller != null && !showingBrightness) {
        // Each step of a drag goes: the controller sends it to the running job, or re-tones one at a time.
        controller.setExposure(brightness.getValue() / (double) GpuPhotoController.EXPOSURE_STEPS_PER_EV);
      }
    });
    autoButton.addActionListener(event -> {
      if (controller != null) {
        controller.setExposure(0);
      }
    });
    supportButton.addActionListener(event -> openSupportWindow());
    useSh3dPhotoButton.addActionListener(event -> homeController.createPhoto());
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

      @Override
      public void windowActivated(WindowEvent event) {
        updateLensSize();   // the camera's lens may have been changed in SH3D meanwhile
      }
    });
  }

  private void render() {
    if (controller == null) {
      return;
    }
    // A typed time goes into the home before the export reads it; a field the user did not change writes nothing.
    for (JSpinner field : new JSpinner[] {widthSpinner, heightSpinner, minutesSpinner, dateSpinner, timeSpinner}) {
      try {
        field.commitEdit();
      } catch (ParseException invalid) {
        // the spinner keeps its last valid value, which is rendered
      }
    }
    updateLensSize();
    String preset = selectedPreset();
    int minutes = minutes();
    controller.render(width(), height(), preset, ExportOptions.CUSTOM.equals(preset) ? minutes : 0,
        ceilingLightsBox.isSelected());
    memory.remember(preset, minutes);
  }

  /** The user changed the width: the height follows the proportions, and both go into the home. */
  private void widthEdited() {
    if (!quiet()) {
      setHeightQuietly(PhotoSettings.heightFor(proportions(), width(), height(), view3DSize()));
      writeSize();
    }
    updateLensSize();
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
    updateLensSize();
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

  /**
   * The user changed the date or the time: the current camera's time becomes the fields shown, merged as Create photo
   * merges them (PhotoPanel:353-369), when a field the user can see differs from what was shown. A field that only
   * committed its own text again (focus moving on, Render) differs in what it does not show (the other field's half,
   * the seconds, the milliseconds) and writes nothing.
   */
  private void dateTimeEdited() {
    if (quiet()) {
      return;
    }
    int[] edited = spinnerDateTime();
    if (sameShownFields(edited, shownDateTime)) {
      return;
    }
    writeToHome(() -> PhotoSettings.writeTime(home, PhotoSettings.cameraTime(edited[0], edited[1], edited[2], edited[3],
        edited[4], edited[5])));
    shownDateTime = edited;
  }

  /** The 3D view changed its shape: the height of "3D view" follows it, written only with the user's next change. */
  private void view3DResized() {
    if (proportions() == AspectRatio.VIEW_3D_RATIO) {
      setHeightQuietly(PhotoSettings.heightFor(AspectRatio.VIEW_3D_RATIO, width(), height(), view3DSize()));
    }
  }

  /** The home's photo settings, a camera's time or lens, or the camera the home looks through changed. */
  private void homeChanged() {
    if (!closed && !writingToHome) {
      showHomeSettings();
    }
  }

  /**
   * Shows the home's proportions, size and current camera's date, time and lens, as Create photo shows them, writing
   * nothing: on opening and when the home changes elsewhere.
   */
  private void showHomeSettings() {
    HomeEnvironment environment = home.getEnvironment();
    AspectRatio stored = environment.getPhotoAspectRatio();
    Camera camera = home.getCamera();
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
      // PhotoPanel:295 and :347: the camera's UTC fields, read in the machine's zone
      Date shown = new Date(Camera.convertTimeToTimeZone(camera.getTime(), TimeZone.getDefault().getID()));
      dateSpinner.setValue(shown);
      timeSpinner.setValue(shown);
      shownDateTime = spinnerDateTime();
    } finally {
      updatingFromHome = false;
    }
    proportionsList.setEnabled(!PhotoSettings.proportionsLocked(camera.getLens()));
    updateLensSize();
  }

  /** Whether the controls' listeners must leave the home alone: the dialog is closed or sets its controls itself. */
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

  /**
   * Shows the size the camera's lens gives the image when it is not the size asked for (AC-05-1), and says so when
   * the lens is the Fisheye, which the renderer does not make yet, and the view is rendered with the Default lens
   * instead.
   */
  private void updateLensSize() {
    int width = width();
    int height = height();
    Camera.Lens lens = home.getCamera().getLens();
    int[] rendered = PhotoSize.rendered(lens, width, height, config);
    lensSize.setText(rendered[0] != width || rendered[1] != height
        ? text(Key.LENS_SIZE, String.valueOf(rendered[0]), String.valueOf(rendered[1])) : " ");
    String notYet = PhotoSize.rendersAsDefault(lens) ? text(Key.LENS_NOT_YET, text(Key.LENS_NAMES.get(lens))) : "";
    lensNotYet.setText(orBlank(notYet));
    lensNotYet.setToolTipText(notYet.isEmpty() ? null : notYet);   // cut with an ellipsis in a narrow dialog
    if (lensNotYet.isVisible() == notYet.isEmpty()) {
      lensNotYet.setVisible(!notYet.isEmpty());   // hidden, its row has no height: no blank gap under Size (F2)
      getRootPane().revalidate();
    }
  }

  private void chooseAndSave() {
    if (controller == null || controller.image() == null || saving) {
      return;
    }
    JFileChooser chooser = new JFileChooser(lastSaveFolder);
    chooser.setDialogTitle(text(Key.SAVE_TITLE));
    FileNameExtensionFilter png = new FileNameExtensionFilter(text(Key.PNG_FILES), "png");
    FileNameExtensionFilter jpeg = new FileNameExtensionFilter(text(Key.JPEG_FILES), "jpg", "jpeg");
    chooser.setAcceptAllFileFilterUsed(false);
    chooser.addChoosableFileFilter(png);
    chooser.addChoosableFileFilter(jpeg);
    chooser.setFileFilter(png);
    // No extension: the chosen filter's is added, unless the name typed has one of its own.
    chooser.setSelectedFile(new File(chooser.getCurrentDirectory(), defaultFileName()));
    if (chooser.showSaveDialog(this) != JFileChooser.APPROVE_OPTION || chooser.getSelectedFile() == null) {
      return;
    }
    File chosen = chooser.getSelectedFile();
    File target = isImageFile(chosen.getName()) ? chosen
        : new File(chosen.getPath() + (chooser.getFileFilter() == jpeg ? JPG : PNG));
    if (target.exists() && JOptionPane.showConfirmDialog(this, text(Key.REPLACE, target.getName()), getTitle(),
        JOptionPane.YES_NO_OPTION, JOptionPane.WARNING_MESSAGE) != JOptionPane.YES_OPTION) {
      return;
    }
    lastSaveFolder = target.getAbsoluteFile().getParentFile();
    saveTo(target.toPath());
  }

  /**
   * Saves the controller's image to {@code target} on a thread of its own ({@link ImageSaver} blocks); a failure is
   * shown as a plain message. Save is off meanwhile.
   *
   * @return completes when the file is written, or with the failure
   */
  CompletableFuture<Path> saveTo(Path target) {
    CompletableFuture<Path> saved = new CompletableFuture<Path>();
    BufferedImage image = controller != null ? controller.image() : null;
    if (image == null) {
      saved.completeExceptionally(new IllegalStateException("There is no image to save"));
      return saved;
    }
    boolean panorama = controller.imageIsPanorama();   // the image's own job's lens, read with the image (AC-16-2)
    saving = true;
    saveButton.setEnabled(false);
    Thread thread = new Thread(() -> {
      Throwable failure = null;
      try {
        ImageSaver.save(image, target, config, panorama);   // the image is never drawn into once shown (ViewState)
      } catch (Throwable thrown) {   // out of memory included: it must reach the user
        failure = thrown;
        if (thrown instanceof IOException) {   // a file open elsewhere, a full disk: the user is told; one line
          PluginLog.session().line("GPU Photo could not save the image to " + target + ": "
              + PluginLog.describe(thrown));
        } else {
          PluginLog.session().failure("GPU Photo could not save the image to " + target, thrown);
        }
      }
      Throwable failed = failure;
      EventQueue.invokeLater(() -> saveEnded(target, failed));
      if (failed == null) {
        saved.complete(target);
      } else {
        saved.completeExceptionally(failed);
      }
    }, "Sunroom save");
    thread.setDaemon(true);
    thread.start();
    return saved;
  }

  private void saveEnded(Path target, Throwable failure) {
    saving = false;
    saveButton.setEnabled(!closed && saveOffered);
    if (failure != null) {
      // A file open in another program on Windows, a full disk, a folder that cannot be written: said plainly.
      JOptionPane.showMessageDialog(closed ? getOwner() : this, text(Key.SAVE_FAILED, target.toString(),
          PluginLog.describe(failure)), getTitle(), JOptionPane.ERROR_MESSAGE);
    }
  }

  /**
   * Opens the Support file window for the files, the versions and the state shown now, or brings the open one to the
   * front and lists again (a write that is running goes on). The window asks for the versions and the state again at
   * each listing and each Save ({@link #supportAbout()}), so what it writes is the state of that moment. The folders
   * are the ones GPU Photo really uses: Sunroom's {@code logs}, and the jobs folder ({@code -Dsunroom.jobs} when the
   * tests set it). A failure to open it is logged and shown, never lost.
   */
  private void openSupportWindow() {
    try {
      if (supportWindow != null && supportWindow.isDisplayable()) {
        supportWindow.refresh();
        supportWindow.setVisible(true);
        supportWindow.toFront();
        return;
      }
      String userHome = System.getProperty("user.home");
      SupportFile.Inputs inputs = new SupportFile.Inputs(SunroomFolders.logsRoot(System.getenv(), userHome),
          SunroomFolders.jobsRoot(System.getenv(), userHome, System.getProperty(SunroomFolders.JOBS_PROPERTY)),
          userHome, supportAbout(), SupportFile.systemNvidiaSmi());
      supportWindow = new SupportWindow(this, labels, inputs, this::supportAbout, supportChooser);
      supportWindow.setVisible(true);
    } catch (Throwable thrown) {   // a path no system can make, a window that cannot be built
      PluginLog.session().failure("GPU Photo could not open the Support file window", thrown);
      JOptionPane.showMessageDialog(this, text(Key.SUPPORT_OPEN_FAILED, PluginLog.describe(thrown)), getTitle(),
          JOptionPane.ERROR_MESSAGE);
    }
  }

  /** The lines of {@code about.txt} for the controller's facts and the state shown now (event thread). */
  private Map<String, String> supportAbout() {
    Map<String, String> facts = controller != null ? controller.supportFacts() : new LinkedHashMap<String, String>();
    return supportAbout(facts, lastState);
  }

  /**
   * The lines of the support file's {@code about.txt}: the controller's {@code facts}, then, when the dialog has shown
   * a state, {@code device} (the device line as shown) and, when they are not blank, {@code status} and
   * {@code message}. Each value is one line: a line break becomes a vertical bar between spaces.
   *
   * @param last the state shown last, or null
   */
  static Map<String, String> supportAbout(Map<String, String> facts, ViewState last) {
    Map<String, String> about = new LinkedHashMap<String, String>(facts);
    if (last != null) {
      about.put("device", oneLine(last.deviceLine()));
      putUnlessBlank(about, "status", last.statusLine());
      putUnlessBlank(about, "message", last.message());
    }
    return about;
  }

  private static void putUnlessBlank(Map<String, String> about, String key, String text) {
    String line = text == null ? "" : oneLine(text);
    if (!line.isEmpty()) {
      about.put(key, line);
    }
  }

  private static String oneLine(String text) {
    return text.trim().replaceAll("\\s*[\\r\\n]+\\s*", " | ");
  }

  /** The home's file name without its folder and {@code .sh3d}, or the unsaved home's label. */
  private String defaultFileName() {
    String name = home.getName();
    if (name == null || name.isEmpty()) {
      return text(Key.UNSAVED_HOME);
    }
    String file = new File(name).getName();
    return file.toLowerCase(Locale.ROOT).endsWith(".sh3d") ? file.substring(0, file.length() - 5) : file;
  }

  private static boolean isImageFile(String name) {
    String lower = name.toLowerCase(Locale.ROOT);
    return lower.endsWith(PNG) || lower.endsWith(JPG) || lower.endsWith(JPEG);
  }

  // ---- values ----

  private Dimension view3DSize() {
    return view3D != null ? view3D.getSize() : null;
  }

  private int width() {
    return ((Number) widthSpinner.getValue()).intValue();
  }

  private int height() {
    return ((Number) heightSpinner.getValue()).intValue();
  }

  private int minutes() {
    return ((Number) minutesSpinner.getValue()).intValue();
  }

  private AspectRatio proportions() {
    return (AspectRatio) proportionsList.getSelectedItem();
  }

  /**
   * The date and time the spinners hold, in the machine's zone as Create photo reads them (PhotoPanel:357-367): {year,
   * month 1-12, day} of the date spinner, {hour, minute, second} of the time spinner.
   */
  private int[] spinnerDateTime() {
    Calendar date = new GregorianCalendar();
    date.setTime((Date) dateSpinner.getValue());
    Calendar time = new GregorianCalendar();
    time.setTime((Date) timeSpinner.getValue());
    return new int[] {date.get(Calendar.YEAR), date.get(Calendar.MONTH) + 1, date.get(Calendar.DAY_OF_MONTH),
        time.get(Calendar.HOUR_OF_DAY), time.get(Calendar.MINUTE), time.get(Calendar.SECOND)};
  }

  /** Whether two {@link #spinnerDateTime} values agree on every field the spinners show. */
  private boolean sameShownFields(int[] one, int[] other) {
    int shown = secondsShown ? 6 : 5;
    return Arrays.equals(Arrays.copyOf(one, shown), Arrays.copyOf(other, shown));
  }

  /** The list's name for proportions: Create photo's, or the value's own name for a later SH3D's. */
  private String proportionsName(AspectRatio ratio) {
    if (ratio == null) {
      return "";
    }
    String key = Key.PROPORTIONS.get(ratio);
    return key != null ? text(key) : ratio.name();
  }

  private String selectedPreset() {
    for (Map.Entry<String, JRadioButton> preset : qualityButtons.entrySet()) {
      if (preset.getValue().isSelected()) {
        return preset.getKey();
      }
    }
    return QualityMemory.DEFAULT_PRESET;
  }

  /** A side the spinners and the exporter accept: 1 to {@link ExportOptions#MAX_IMAGE_SIDE}. */
  private static int side(int pixels) {
    return Math.max(1, Math.min(ExportOptions.MAX_IMAGE_SIDE, pixels));
  }

  private static String orBlank(String text) {
    return text.isEmpty() ? " " : text;   // an empty label would collapse its row
  }

  /** An exposure as the brightness row shows it: signed, one decimal ({@code +0.3}, {@code -1.0}), 0 as {@code 0.0}. */
  private static String signedEv(double ev) {
    return ev == 0 ? String.format(Locale.ROOT, "%.1f", 0.0) : String.format(Locale.ROOT, "%+.1f", ev);
  }

  private String text(String key, Object... arguments) {
    return MessageFormat.format(labels.getString(key), arguments);
  }

  // ---- for the Windows test (same package) ----

  GpuPhotoController controller() {
    return controller;
  }

  String deviceLineText() {
    return deviceLine.getText();
  }

  String statusText() {
    return statusLine.getText();
  }

  /** The line under the size row, blank (a space) when the lens is rendered as it is. */
  String lensNotYetText() {
    return lensNotYet.getText();
  }

  /** Whether the line under the size row is shown: only for a lens that is rendered as the Default one. */
  boolean lensNotYetShown() {
    return lensNotYet.isVisible();
  }

  /** Whether the lens line is wide enough for its text, that is not cut with an ellipsis. */
  boolean lensNotYetFits() {
    return lensNotYet.getWidth() >= lensNotYet.getFontMetrics(lensNotYet.getFont()).stringWidth(lensNotYet.getText());
  }

  String messageText() {
    return message.getText();
  }

  boolean messageShownAsError() {
    return ERROR_COLOR.equals(message.getForeground());
  }

  BufferedImage previewImage() {
    return preview.image();
  }

  JProgressBar progressBar() {
    return progressBar;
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

  JSpinner dateSpinner() {
    return dateSpinner;
  }

  JSpinner timeSpinner() {
    return timeSpinner;
  }

  /** The radio button of one of {@link ExportOptions#PRESETS} or of {@link ExportOptions#CUSTOM}. */
  JRadioButton qualityButton(String preset) {
    return qualityButtons.get(preset);
  }

  /** Custom's time budget, in minutes. */
  JSpinner minutesSpinner() {
    return minutesSpinner;
  }

  JCheckBox ceilingLightsBox() {
    return ceilingLightsBox;
  }

  JSlider brightnessSlider() {
    return brightness;
  }

  /** The brightness row's value as shown: {@code 0.0 EV}, {@code +1.0 EV}. */
  String brightnessText() {
    return brightnessValue.getText();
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

  JButton saveButton() {
    return saveButton;
  }

  JButton useSh3dPhotoButton() {
    return useSh3dPhotoButton;
  }

  JButton closeButton() {
    return closeButton;
  }

  /** Support file… on the device row. */
  JButton supportButton() {
    return supportButton;
  }

  /** The open Support file window; null when there is none. */
  SupportWindow supportWindow() {
    return supportWindow != null && supportWindow.isDisplayable() ? supportWindow : null;
  }

  /** Replaces the file chooser the next Support file window asks where to save (a test's: no dialog). */
  void setSupportChooser(Function<Component, Path> chooser) {
    supportChooser = Objects.requireNonNull(chooser, "chooser");
  }

  /** The keys of package.properties this dialog reads; {@link #ALL} fills as they are initialised. */
  private static final class Key {
    private static final String PREFIX = "GPU_PHOTO.";
    static final List<String> ALL = new ArrayList<String>();

    static final String TITLE = add("title");
    static final String DEVICE_LABEL = add("deviceLabel");
    static final String SIZE_LABEL = add("sizeLabel");
    static final String SIZE_TIMES = add("sizeTimes");
    static final String SIZE_UNIT = add("sizeUnit");
    static final String PROPORTIONS_LABEL = add("proportionsLabel");
    /** Each of {@link PhotoSettings#CHOICES} and its name in the list, in that order. */
    static final Map<AspectRatio, String> PROPORTIONS = proportions();
    static final String LENS_SIZE = add("lensSize");
    static final String LENS_NOT_YET = add("lensNotYet");
    /**
     * Each lens that is rendered with the Default lens for now ({@link PhotoSize#rendersAsDefault}: the Fisheye only)
     * and its name.
     */
    static final Map<Camera.Lens, String> LENS_NAMES = lensNames();
    static final String DATE_TIME_LABEL = add("dateTimeLabel");
    static final String QUALITY_LABEL = add("qualityLabel");
    /** Each of {@link ExportOptions#PRESETS}, then {@link ExportOptions#CUSTOM}, and its label, in that order. */
    static final Map<String, String> QUALITIES = qualities();
    /** The unit after Custom's minutes spinner. */
    static final String CUSTOM_MINUTES = add("customMinutes");
    static final String CEILING_LIGHTS = add("ceilingLights");
    static final String PERCENT = add("percent");
    static final String ELAPSED = add("elapsed");
    static final String SAMPLES = add("samples");
    static final String BRIGHTNESS_LABEL = add("brightnessLabel");
    static final String BRIGHTNESS_VALUE = add("brightnessValue");
    static final String AUTO = add("auto");
    /** The controller's two Render labels: the button is made as wide as the wider. */
    static final String RENDER = add("render");
    static final String RENDER_ON_CPU = add("renderOnCpu");
    static final String STOP = add("stop");
    static final String SAVE = add("save");
    static final String USE_SH3D_PHOTO = add("useSh3dPhoto");
    static final String CLOSE = add("close");
    static final String SUPPORT_FILE = add("supportFile");
    static final String SUPPORT_OPEN_FAILED = add("support.openFailed");
    static final String SAVE_TITLE = add("saveTitle");
    static final String PNG_FILES = add("pngFiles");
    static final String JPEG_FILES = add("jpegFiles");
    static final String REPLACE = add("replace");
    static final String SAVE_FAILED = add("saveFailed");
    /** The controller's name for a home never saved: the file name Save… suggests for it. */
    static final String UNSAVED_HOME = add("unsavedHome");

    private Key() {
    }

    private static Map<String, String> qualities() {
      Map<String, String> qualities = new LinkedHashMap<String, String>();
      for (String preset : ExportOptions.PRESETS) {
        qualities.put(preset, add(preset));   // GPU_PHOTO.draft, GPU_PHOTO.standard, GPU_PHOTO.high
      }
      qualities.put(ExportOptions.CUSTOM, add(ExportOptions.CUSTOM));   // GPU_PHOTO.custom
      return Collections.unmodifiableMap(qualities);
    }

    private static Map<AspectRatio, String> proportions() {
      Map<AspectRatio, String> names = new LinkedHashMap<AspectRatio, String>();
      for (AspectRatio ratio : PhotoSettings.CHOICES) {
        names.put(ratio, add("ratio." + ratio.name()));   // GPU_PHOTO.ratio.RATIO_16_9
      }
      return Collections.unmodifiableMap(names);
    }

    private static Map<Camera.Lens, String> lensNames() {
      Map<Camera.Lens, String> names = new LinkedHashMap<Camera.Lens, String>();
      for (Camera.Lens lens : Camera.Lens.values()) {
        if (PhotoSize.rendersAsDefault(lens)) {
          names.put(lens, add("lensName." + lens.name()));   // GPU_PHOTO.lensName.FISHEYE
        }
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
