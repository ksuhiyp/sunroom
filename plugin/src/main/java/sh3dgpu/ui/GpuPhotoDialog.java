// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import com.eteks.sweethome3d.model.AspectRatio;
import com.eteks.sweethome3d.model.Camera;
import com.eteks.sweethome3d.model.Home;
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
import java.awt.event.KeyEvent;
import java.awt.event.WindowAdapter;
import java.awt.event.WindowEvent;
import java.awt.image.BufferedImage;
import java.beans.PropertyChangeListener;
import java.io.File;
import java.io.IOException;
import java.nio.file.Path;
import java.text.MessageFormat;
import java.text.ParseException;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.Date;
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
import javax.swing.JButton;
import javax.swing.JCheckBox;
import javax.swing.JComboBox;
import javax.swing.JComponent;
import javax.swing.JDialog;
import javax.swing.JFileChooser;
import javax.swing.JLabel;
import javax.swing.JOptionPane;
import javax.swing.JPanel;
import javax.swing.JProgressBar;
import javax.swing.JRadioButton;
import javax.swing.JSlider;
import javax.swing.JSpinner;
import javax.swing.JTextArea;
import javax.swing.KeyStroke;
import javax.swing.SpinnerDateModel;
import javax.swing.Timer;
import javax.swing.UIManager;
import javax.swing.border.EmptyBorder;
import javax.swing.filechooser.FileNameExtensionFilter;
import sh3dgpu.exporter.ExportConfig;
import sh3dgpu.exporter.ExportOptions;
import sh3dgpu.exporter.HomeSnapshot;
import sh3dgpu.sidecar.PluginLog;
import sh3dgpu.sidecar.SunroomFolders;
import sh3dgpu.support.SupportFile;

/**
 * The GPU Photo dialog (spec section 6.1): a thin Swing view of one home's {@link GpuPhotoController}, which decides
 * what it shows ({@link #show(ViewState)}). Non-modal, one per home (GPU Photo… keeps it), titled
 * "GPU Photo — Sunroom". From top to bottom: the device line, with Support file… at its right (R7: it opens a
 * {@link SupportWindow}, which writes the support zip; always on, as it is most wanted when the renderer is not); the
 * size, the Proportions list and, when the camera's lens changes it, the size the image gets; a line saying so when
 * the size cannot fit on the GPU, naming one that does, with Render off meanwhile (AC-09-3); a line saying so when
 * the lens is the Fisheye, the one lens not rendered yet (the view is rendered with the Default lens); the date and
 * time; Draft, Standard, High, Custom (a time in minutes, 1 to 120, in a spinner that is on only with Custom) and
 * Ceiling lights; the preview, scaled to fit; Brightness: a slider from -3 to +3 EV in thirds, its value and Auto (back
 * to 0), on while a job runs or a finished image is shown (AC-31-2); the status line; the progress bar with the
 * percentage, the elapsed time and the samples; a message (in an error colour for a failure); Render, Stop, Save…, Open
 * in viewer, Use SH3D photo… and Close; and under them, at the line's end, "Rendered with LuxCoreRender", a
 * {@link CreditLink} to LuxCoreRender's site, always shown (BL-263).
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
 * dialog never replaces by the lens's own (it has no lens picker; Create photo would, PhotoController:194-198). The
 * size and the Proportions list are a {@link PhotoSizeRow}, which the batch window shares; the date and time, the lens
 * and the cameras are the dialog's own. Quality and Ceiling lights are never written. Save… asks for a PNG or JPEG
 * file and writes the renderer's full-size file of the image shown ({@link GpuPhotoController#savedImage},
 * {@link ImageSaver#saveFile}) on a thread of its own; Open in viewer (BL-154) writes a temporary copy of the same
 * image into the job's folder and hands it to the system's viewer, on such a thread too. While either writes, both
 * buttons and the Brightness row are off; a failure is shown as a plain message. The preview gives the controller its
 * size, which images are held at (BL-030). Use SH3D photo… opens SH3D's own photo dialog (SunFlow). A {@link Timer}
 * calls {@link GpuPhotoController#tick()} each second.
 * Closing the dialog (Close, Escape, the window's close box, its owner closing, or {@link #close()} when the home
 * closes) closes the controller, which stops a running job (Review Focus 1).
 *
 * <p>Swing event thread only, like SH3D's own views: the home, its camera and the 3D view are read here.
 *
 * <p>When there is no usable renderer the state's offer makes the main button Install renderer… or Reinstall renderer…,
 * which opens {@link InstallWindow}.
 */
public final class GpuPhotoDialog extends JDialog implements GpuPhotoView {
  /**
   * Every key of package.properties this dialog reads, its size row's ({@code PhotoSizeRow.LABEL_KEYS}) included, for
   * the plugin's loading test (ruling R-T4c).
   */
  public static final List<String> LABEL_KEYS = Collections.unmodifiableList(labelKeys());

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
  /** What the dialog follows of each camera: the time it shows and the lens that locks the proportions. */
  private static final Camera.Property[] CAMERA_PROPERTIES = {Camera.Property.TIME, Camera.Property.LENS};
  /** The folder of this session's last Save…, where the next one starts; null before the first. */
  private static volatile File lastSaveFolder;

  private final Home home;
  private final HomeController homeController;
  private final ExportConfig config;
  private final ResourceBundle labels;
  /** The quality the dialog opened on and the one each Render keeps for the next dialog. */
  private final QualityMemory memory;
  /** The two cameras whose time and lens the dialog follows: the aerial view's and the virtual visitor's. */
  private final Camera[] cameras;
  /**
   * Shows the home's settings again when a camera's time or lens, or the camera the home looks through, changes
   * elsewhere (Create photo, the 3D view's camera); the size row follows the home's photo size itself.
   */
  private final PropertyChangeListener cameraListener = event -> homeChanged();
  private final Timer ticker;

  private final JLabel deviceLine = new JLabel(" ");
  /** The width, the height and the Proportions list, with their home and 3D view listeners and their writes. */
  private final PhotoSizeRow sizeRow;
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
  private final JButton openButton;
  private final JButton useSh3dPhotoButton;
  private final JButton closeButton;
  private final CreditLink creditLink;
  /** On the device row, always enabled: the support file is most wanted when the renderer is not there. */
  private final JButton supportButton;

  private GpuPhotoController controller;
  private boolean closed;
  /** The last state offered Render (a usable renderer, free, no job). */
  private boolean renderOffered;
  /** What the last state offered about the renderer: when not NONE, the main button installs it. */
  private RendererReadiness.Offer offer = RendererReadiness.Offer.NONE;
  /** Whether the controller offers Save (no job runs and there is an image). */
  private boolean saveOffered;
  /** An image is being saved or opened on its thread: Save, Open in viewer and Brightness are off until it ends. */
  private boolean saving;
  /** Opens the copy of the image; the system's, or a test's. */
  private SystemOpener opener = SystemOpener.DESKTOP;
  /** The state {@link #show} was given last, for the support file's lines; null before the first. */
  private ViewState lastState;
  /** Asks where the support zip goes; the production file chooser, or a test's. */
  private Function<Component, Path> supportChooser;
  /** The open Support file window, or null. */
  private SupportWindow supportWindow;
  /** {@link #show} is moving the slider: its change is the controller's own value, not the user's. */
  private boolean showingBrightness;
  /** The date and time are being set from the home: their listeners must not write the values back. */
  private boolean updatingFromHome;
  /** The dialog is writing the user's change of the time into the home: the cameras' listeners do not show it back. */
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
    this.cameras = new Camera[] {home.getTopCamera(), home.getObserverCamera()};

    // SH3D's 3D view, whose shape the "3D view" proportions follow; null if SH3D has none (no Java 3D)
    sizeRow = new PhotoSizeRow(home, view instanceof Component ? (Component) view : null, labels);
    Locale format = Locale.getDefault(Locale.Category.FORMAT);
    String timePattern = PhotoDateTime.timePattern(format);
    dateSpinner = dateTimeSpinner(PhotoDateTime.datePattern(format));
    timeSpinner = dateTimeSpinner(timePattern);
    secondsShown = PhotoDateTime.showsSeconds(timePattern);
    ButtonGroup quality = new ButtonGroup();
    for (Map.Entry<String, String> preset : Key.QUALITIES.entrySet()) {
      JRadioButton button = new JRadioButton(text(preset.getValue()), preset.getKey().equals(memory.preset()));
      quality.add(button);
      qualityButtons.put(preset.getKey(), button);
    }
    minutesSpinner = PhotoSizeRow.numberSpinner(memory.minutes(), ExportOptions.MIN_CUSTOM_MINUTES,
        ExportOptions.MAX_CUSTOM_MINUTES, 3);
    minutesSpinner.setEnabled(ExportOptions.CUSTOM.equals(memory.preset()));
    ceilingLightsBox = new JCheckBox(text(Key.CEILING_LIGHTS), home.getEnvironment().getCeillingLightColor() > 0);
    renderButton = new JButton(text(Key.RENDER));
    fitWidest(renderButton, labels, text(Key.RENDER));   // the button keeps its width whatever it shows
    stopButton = new JButton(text(Key.STOP));
    saveButton = new JButton(text(Key.SAVE));
    openButton = new JButton(text(Key.OPEN_IN_VIEWER));
    openButton.setToolTipText(text(Key.OPEN_IN_VIEWER_TIP));
    useSh3dPhotoButton = new JButton(text(Key.USE_SH3D_PHOTO));
    closeButton = new JButton(text(Key.CLOSE));
    creditLink = new CreditLink(text(Key.RENDERED_WITH), CreditLink.LUXCORE, SystemOpener.DESKTOP);
    supportButton = new JButton(text(Key.SUPPORT_FILE));
    supportChooser = SupportWindow.fileChooser(labels);
    autoButton = new JButton(text(Key.AUTO));
    for (JButton waiting : new JButton[] {renderButton, stopButton, saveButton, openButton, autoButton}) {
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
    preview.onDisplaySize(controller::setDisplaySize);   // images are decoded for the preview's size (BL-030)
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
    offer = state.offer();
    renderButton.setText(offer == RendererReadiness.Offer.NONE
        ? state.renderLabel() : new RenderTexts(labels).offerLabel(offer));
    renderOffered = state.renderEnabled();
    showSizeProblem();
    renderButton.setToolTipText(state.busyElsewhere() != null ? state.statusLine() : null);
    stopButton.setEnabled(state.stopEnabled());
    saveOffered = state.saveEnabled();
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
    enableImageControls();
    brightnessValue.setText(text(Key.BRIGHTNESS_VALUE, signedEv(state.exposureEv())));
    String said = state.message() != null ? state.message() : "";
    if (!said.equals(message.getText())) {   // unlike a label, a text area replaces its text even when it is the same
      message.setText(said);
    }
    message.setForeground(state.error() ? ERROR_COLOR : messageColor);
  }

  /**
   * Save, Open in viewer and the Brightness row, as the state shown last offers them: all off while an image is being
   * saved or opened. Brightness too, because a re-tone could not replace final.png while it is read (protocol section
   * 7).
   */
  private void enableImageControls() {
    boolean image = !closed && saveOffered && !saving;
    saveButton.setEnabled(image);
    openButton.setEnabled(image);
    boolean exposure = !closed && !saving && lastState != null && lastState.exposureEnabled();
    brightness.setEnabled(exposure);
    autoButton.setEnabled(exposure);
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
    sizeRow.close();
    for (Camera camera : cameras) {
      for (Camera.Property property : CAMERA_PROPERTIES) {
        camera.removePropertyChangeListener(property.name(), cameraListener);
      }
    }
    home.removePropertyChangeListener(Home.Property.CAMERA, cameraListener);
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
    sizeLabel.setLabelFor(sizeRow.widthSpinner());
    JLabel proportionsLabel = new JLabel(text(Key.PROPORTIONS_LABEL));
    proportionsLabel.setLabelFor(sizeRow.proportionsList());
    JPanel deviceRow = new JPanel(new BorderLayout(2 * GAP, 0));
    deviceRow.add(deviceLine, BorderLayout.CENTER);
    deviceRow.add(supportButton, BorderLayout.LINE_END);
    addRow(content, 0, new JLabel(text(Key.DEVICE_LABEL)), deviceRow);
    addRow(content, 1, sizeLabel, row(sizeRow.widthSpinner(), new JLabel(text(Key.SIZE_TIMES)),
        sizeRow.heightSpinner(), new JLabel(text(Key.SIZE_UNIT)), Box.createHorizontalStrut(GAP), proportionsLabel,
        sizeRow.proportionsList(), lensSize));
    addWide(content, 2, sizeRow.problemLine(), GridBagConstraints.HORIZONTAL, 0);
    addWide(content, 3, lensNotYet, GridBagConstraints.HORIZONTAL, 0);
    JLabel dateTimeLabel = new JLabel(text(Key.DATE_TIME_LABEL));
    dateTimeLabel.setLabelFor(dateSpinner);
    addRow(content, 4, dateTimeLabel, row(dateSpinner, timeSpinner));
    JLabel minutesLabel = new JLabel(text(Key.CUSTOM_MINUTES));
    minutesLabel.setLabelFor(minutesSpinner);
    List<Component> qualityRow = new ArrayList<Component>(qualityButtons.values());
    qualityRow.add(minutesSpinner);
    qualityRow.add(minutesLabel);
    qualityRow.add(Box.createHorizontalStrut(3 * GAP));   // the box apart from the presets, as in the spec's mock
    qualityRow.add(ceilingLightsBox);
    addRow(content, 5, new JLabel(text(Key.QUALITY_LABEL)), row(qualityRow.toArray(new Component[0])));
    addWide(content, 6, preview, GridBagConstraints.BOTH, 1);
    JLabel brightnessLabel = new JLabel(text(Key.BRIGHTNESS_LABEL));
    brightnessLabel.setLabelFor(brightness);
    addRow(content, 7, brightnessLabel, row(brightness, brightnessValue, autoButton));
    addWide(content, 8, statusLine, GridBagConstraints.HORIZONTAL, 0);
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
    addWide(content, 9, progressRow, GridBagConstraints.HORIZONTAL, 0);
    addWide(content, 10, message, GridBagConstraints.HORIZONTAL, 0);
    JPanel buttons = new JPanel();
    buttons.setLayout(new BoxLayout(buttons, BoxLayout.X_AXIS));
    buttons.add(renderButton);
    buttons.add(Box.createHorizontalStrut(GAP));
    buttons.add(stopButton);
    buttons.add(Box.createHorizontalStrut(GAP));
    buttons.add(saveButton);
    buttons.add(Box.createHorizontalStrut(GAP));
    buttons.add(openButton);
    buttons.add(Box.createHorizontalGlue());
    buttons.add(Box.createHorizontalStrut(4 * GAP));
    buttons.add(useSh3dPhotoButton);
    buttons.add(Box.createHorizontalStrut(GAP));
    buttons.add(closeButton);
    addWide(content, 11, buttons, GridBagConstraints.HORIZONTAL, 0);
    addCredit(content, 12, creditLink);
    return content;
  }

  /**
   * Sizes a window's main button for the widest of the labels it can show, {@code renderLabels} and the two offers of
   * the renderer, so the layout does not move when it changes.
   */
  static void fitWidest(JButton button, ResourceBundle labels, String... renderLabels) {
    RenderTexts texts = new RenderTexts(labels);
    List<String> shown = new ArrayList<String>(Arrays.asList(renderLabels));
    shown.add(texts.offerLabel(RendererReadiness.Offer.INSTALL));
    shown.add(texts.offerLabel(RendererReadiness.Offer.REINSTALL));
    String first = button.getText();
    Dimension widest = button.getPreferredSize();
    for (String label : shown) {
      button.setText(label);
      Dimension size = button.getPreferredSize();
      widest = new Dimension(Math.max(widest.width, size.width), Math.max(widest.height, size.height));
    }
    button.setText(first);
    button.setPreferredSize(widest);
  }

  /** A window's credit on its own row under the buttons, at the line's end; the points-of-view window uses it too. */
  static void addCredit(JPanel content, int y, CreditLink credit) {
    GridBagConstraints end = new GridBagConstraints();
    end.gridy = y;
    end.gridwidth = 2;
    end.anchor = GridBagConstraints.LINE_END;
    end.insets = new Insets(GAP, 0, 0, 0);
    content.add(credit, end);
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
    sizeRow.onChange(this::updateLensSize);   // each size shown, the user's, the home's or the 3D view's
    dateSpinner.addChangeListener(event -> dateTimeEdited());
    timeSpinner.addChangeListener(event -> dateTimeEdited());
    for (Camera camera : cameras) {
      for (Camera.Property property : CAMERA_PROPERTIES) {
        camera.addPropertyChangeListener(property.name(), cameraListener);
      }
    }
    home.addPropertyChangeListener(Home.Property.CAMERA, cameraListener);
    qualityButtons.get(ExportOptions.CUSTOM).addItemListener(
        event -> minutesSpinner.setEnabled(qualityButtons.get(ExportOptions.CUSTOM).isSelected()));
    renderButton.addActionListener(event -> render());
    stopButton.addActionListener(event -> {
      if (controller != null) {
        controller.stop();
      }
    });
    saveButton.addActionListener(event -> chooseAndSave());
    openButton.addActionListener(event -> openInViewer());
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
    if (offer != RendererReadiness.Offer.NONE) {
      InstallWindow.open(this, controller.setup(), offer == RendererReadiness.Offer.REINSTALL);
      return;
    }
    // A typed time goes into the home before the export reads it; a field the user did not change writes nothing.
    for (JSpinner field : new JSpinner[] {sizeRow.widthSpinner(), sizeRow.heightSpinner(), minutesSpinner,
        dateSpinner, timeSpinner}) {
      try {
        field.commitEdit();
      } catch (ParseException invalid) {
        // the spinner keeps its last valid value, which is rendered
      }
    }
    updateLensSize();
    String preset = selectedPreset();
    int minutes = minutes();
    controller.render(sizeRow.width(), sizeRow.height(), preset, ExportOptions.CUSTOM.equals(preset) ? minutes : 0,
        ceilingLightsBox.isSelected());
    memory.remember(preset, minutes);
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
    if (PhotoDateTime.sameShownFields(edited, shownDateTime, secondsShown)) {
      return;
    }
    writeToHome(() -> PhotoSettings.writeTime(home, PhotoSettings.cameraTime(edited[0], edited[1], edited[2], edited[3],
        edited[4], edited[5])));
    shownDateTime = edited;
  }

  /** A camera's time or lens, or the camera the home looks through, changed. */
  private void homeChanged() {
    if (!closed && !writingToHome) {
      showHomeSettings();
    }
  }

  /**
   * Shows the home's proportions, size and current camera's date, time and lens, as Create photo shows them, writing
   * nothing: on opening and when a camera changes elsewhere (the size row also follows the home's photo size itself).
   */
  private void showHomeSettings() {
    Camera camera = home.getCamera();
    sizeRow.showHomeSettings();
    updatingFromHome = true;
    try {
      // PhotoPanel:295 and :347: the camera's UTC fields, read in the machine's zone
      Date shown = new Date(Camera.convertTimeToTimeZone(camera.getTime(), TimeZone.getDefault().getID()));
      dateSpinner.setValue(shown);
      timeSpinner.setValue(shown);
      shownDateTime = spinnerDateTime();
    } finally {
      updatingFromHome = false;
    }
    sizeRow.setProportionsEnabled(!PhotoSettings.proportionsLocked(camera.getLens()));
    updateLensSize();
  }

  /** Whether the date and time listeners must leave the home alone: the dialog is closed or sets the fields itself. */
  private boolean quiet() {
    return closed || updatingFromHome;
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
    int width = sizeRow.width();
    int height = sizeRow.height();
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
    showSizeProblem();   // the size or the lens may have changed
  }

  /** Shows why the size cannot be rendered on this GPU, if it cannot, and keeps Render off meanwhile (AC-09-3). */
  private void showSizeProblem() {
    String problem = controller != null ? controller.sizeProblem(sizeRow.width(), sizeRow.height()) : null;
    sizeRow.showProblem(problem);
    renderButton.setEnabled(offer != RendererReadiness.Offer.NONE || renderOffered && problem == null);
  }

  private void chooseAndSave() {
    if (controller == null || controller.savedImage() == null || saving) {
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
   * Saves the image shown to {@code target} on a thread of its own ({@link ImageSaver} blocks), from the renderer's
   * full-size file of it ({@link GpuPhotoController#savedImage}, BL-030); a failure is shown as a plain message. Save,
   * Open in viewer and the Brightness row are off meanwhile.
   *
   * @return completes when the file is written, or with the failure
   */
  CompletableFuture<Path> saveTo(Path target) {
    return useImage("Sunroom save", "GPU Photo could not save the image to " + target, (file, panorama) -> {
      ImageSaver.saveFile(file, target, config, panorama);
      return target;
    }, failure -> ImageSaver.outOfMemory(failure) ? text(Key.SAVE_OUT_OF_MEMORY)
        // A file open in another program on Windows, a full disk, a folder that cannot be written: said plainly; Sweet
        // Home 3D out of memory making a JPEG says to save as PNG (BL-030).
        : text(Key.SAVE_FAILED, target.toString(), PluginLog.describe(failure)));
  }

  /**
   * Opens a copy of the image shown in the system's viewer (BL-154): the copy is written beside the renderer's file
   * ({@link ViewCopy}) and opened on a thread of its own; a failure is shown as a plain message. Save, Open in viewer
   * and the Brightness row are off meanwhile.
   *
   * @return completes with the copy once the opener has taken it, or with the failure
   */
  CompletableFuture<Path> openInViewer() {
    String homeName = HomeSnapshot.displayName(home.getName());
    SystemOpener used = opener;
    return useImage("Sunroom open image", "GPU Photo could not open the image in a viewer", (file, panorama) -> {
      Path copy = ViewCopy.write(file, homeName, config, panorama);
      used.open(copy);
      return copy;
    }, failure -> failure instanceof UnsupportedOperationException ? text(Key.OPEN_UNSUPPORTED)
        : text(Key.OPEN_FAILED, PluginLog.describe(failure)));
  }

  /** What Save… and Open in viewer do with the renderer's file of the image shown, off the event thread. */
  private interface ImageUse {
    Path use(Path file, boolean panorama) throws IOException;
  }

  /**
   * Runs {@code use} on a daemon thread named {@code threadName}, one at a time: Save, Open in viewer and the
   * Brightness row are off meanwhile. A failure is logged after {@code couldNot}, and what {@code said} makes of it is
   * shown. On the event thread.
   *
   * @return completes with what {@code use} returned, or with the failure
   */
  private CompletableFuture<Path> useImage(String threadName, String couldNot, ImageUse use,
                                           Function<Throwable, String> said) {
    CompletableFuture<Path> used = new CompletableFuture<Path>();
    Path file = controller != null ? controller.savedImage() : null;
    if (file == null || saving) {
      used.completeExceptionally(new IllegalStateException(
          file == null ? "There is no image" : "The image is already being saved or opened"));
      return used;
    }
    boolean panorama = controller.imageIsPanorama();   // the image's own job's lens, read with the image (AC-16-2)
    saving = true;
    enableImageControls();
    Thread thread = new Thread(() -> {
      Path result = null;
      Throwable failure = null;
      try {
        result = use.use(file, panorama);
      } catch (Throwable thrown) {   // out of memory included: it must reach the user
        failure = thrown;
        if (thrown instanceof IOException && !ImageSaver.outOfMemory(thrown)) {   // a full disk: told; one line
          PluginLog.session().line(couldNot + ": " + PluginLog.describe(thrown));
        } else {
          PluginLog.session().failure(couldNot, thrown);
        }
      }
      Throwable failed = failure;
      EventQueue.invokeLater(() -> imageUsed(failed == null ? null : said.apply(failed)));
      if (failed == null) {
        used.complete(result);
      } else {
        used.completeExceptionally(failed);
      }
    }, threadName);
    thread.setDaemon(true);
    thread.start();
    return used;
  }

  /** The end of {@link #useImage}, on the event thread: the controls come back, then {@code failed} is shown. */
  private void imageUsed(String failed) {
    saving = false;
    enableImageControls();
    if (failed != null) {
      JOptionPane.showMessageDialog(closed ? getOwner() : this, failed, getTitle(), JOptionPane.ERROR_MESSAGE);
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
          userHome, System.getProperty("user.name"), supportAbout(), SupportFile.systemNvidiaSmi());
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

  private int minutes() {
    return ((Number) minutesSpinner.getValue()).intValue();
  }

  /**
   * The date and time the spinners hold, in the machine's zone as Create photo reads them (PhotoPanel:357-367): {year,
   * month 1-12, day} of the date spinner, {hour, minute, second} of the time spinner.
   */
  private int[] spinnerDateTime() {
    return PhotoDateTime.fields((Date) dateSpinner.getValue(), (Date) timeSpinner.getValue(), TimeZone.getDefault());
  }

  private String selectedPreset() {
    for (Map.Entry<String, JRadioButton> preset : qualityButtons.entrySet()) {
      if (preset.getValue().isSelected()) {
        return preset.getKey();
      }
    }
    return QualityMemory.DEFAULT_PRESET;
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
    return sizeRow.widthSpinner();
  }

  JSpinner heightSpinner() {
    return sizeRow.heightSpinner();
  }

  JComboBox<AspectRatio> proportionsList() {
    return sizeRow.proportionsList();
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

  JButton openButton() {
    return openButton;
  }

  JButton useSh3dPhotoButton() {
    return useSh3dPhotoButton;
  }

  JButton closeButton() {
    return closeButton;
  }

  /** "Rendered with LuxCoreRender", under the buttons. */
  CreditLink creditLink() {
    return creditLink;
  }

  /** Support file… on the device row. */
  JButton supportButton() {
    return supportButton;
  }

  /** The open Support file window; null when there is none. */
  SupportWindow supportWindow() {
    return supportWindow != null && supportWindow.isDisplayable() ? supportWindow : null;
  }

  /** Replaces what Open in viewer and the credit link open with (a test's: no viewer, no browser). */
  void setOpener(SystemOpener replacement) {
    opener = Objects.requireNonNull(replacement, "opener");
    creditLink.setOpener(replacement);
  }

  /** Replaces the file chooser the next Support file window asks where to save (a test's: no dialog). */
  void setSupportChooser(Function<Component, Path> chooser) {
    supportChooser = Objects.requireNonNull(chooser, "chooser");
  }

  /** The dialog's own keys, then its size row's. */
  private static List<String> labelKeys() {
    List<String> keys = new ArrayList<String>(Key.ALL);
    keys.addAll(PhotoSizeRow.LABEL_KEYS);
    return keys;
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
    /** The controller's Render label, and the button's before the controller's first state. */
    static final String RENDER = add("render");
    static final String STOP = add("stop");
    static final String SAVE = add("save");
    static final String OPEN_IN_VIEWER = add("openInViewer");
    static final String OPEN_IN_VIEWER_TIP = add("openInViewerTip");
    static final String OPEN_FAILED = add("openInViewerFailed");
    static final String OPEN_UNSUPPORTED = add("openUnsupported");
    static final String USE_SH3D_PHOTO = add("useSh3dPhoto");
    static final String CLOSE = add("close");
    static final String RENDERED_WITH = add("renderedWith");
    static final String SUPPORT_FILE = add("supportFile");
    static final String SUPPORT_OPEN_FAILED = add("support.openFailed");
    static final String SAVE_TITLE = add("saveTitle");
    static final String PNG_FILES = add("pngFiles");
    static final String JPEG_FILES = add("jpegFiles");
    static final String REPLACE = add("replace");
    static final String SAVE_FAILED = add("saveFailed");
    static final String SAVE_OUT_OF_MEMORY = add("saveOutOfMemory");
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
