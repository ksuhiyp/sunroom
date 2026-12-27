// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import java.awt.BorderLayout;
import java.awt.Component;
import java.awt.EventQueue;
import java.awt.Window;
import java.awt.event.KeyEvent;
import java.awt.event.WindowAdapter;
import java.awt.event.WindowEvent;
import java.io.File;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Locale;
import java.util.Objects;
import java.util.ResourceBundle;
import java.util.function.Function;
import javax.swing.Box;
import javax.swing.BoxLayout;
import javax.swing.JButton;
import javax.swing.JComponent;
import javax.swing.JDialog;
import javax.swing.JFileChooser;
import javax.swing.JLabel;
import javax.swing.JPanel;
import javax.swing.JProgressBar;
import javax.swing.JTextArea;
import javax.swing.KeyStroke;
import javax.swing.Timer;
import javax.swing.UIManager;
import javax.swing.border.EmptyBorder;
import javax.swing.filechooser.FileNameExtensionFilter;
import sh3dgpu.install.InstallFailure;
import sh3dgpu.install.RendererInstaller;
import sh3dgpu.install.RendererSetup;

/**
 * The window of Install renderer… and Reinstall renderer… (P3-5 design section 5.4), shared by GPU Photo and the
 * points-of-view window: the pinned renderer's figures, a progress bar, what the installer is doing, and Stop, Try
 * again, Install from a file… and Close. It runs the install as it opens. One per session: {@link #open} again brings
 * it to the front (a finished one is replaced by a new one, which installs again). It has no owner, so closing the
 * window it was opened from leaves the install running and in sight. Both photo windows learn of an install from the
 * setup, not from this window.
 *
 * <p>The buttons: Stop while an install runs; Try again after a failure or a Stop, which does the last install again
 * (the download, or the same file); Install from a file… when nothing runs and while the free space is checked or the
 * zip downloaded (a file chosen then stops the download, and is installed when it has ended); Close when nothing runs.
 * The title bar's X or Escape while an install runs stops it and closes the window when it has ended; a Stop in the
 * pre-warm leaves the renderer installed.
 *
 * <p>Swing event thread only. The installer's events come on its own thread and are posted here. What an install ended
 * with is shown once the installer is no longer running, so the next can be started from there.
 */
public final class InstallWindow extends JDialog {
  private static final int GAP = 6;
  private static final int BORDER = 10;
  private static final int LINE_ROWS = 6;
  private static final int COLUMNS = 48;
  private static final int TICK_MS = 1000;
  private static final String ZIP = "zip";

  /** The session's open window, or null. */
  private static InstallWindow current;

  private final RendererSetup setup;
  private final ResourceBundle labels;
  private final InstallTexts texts;
  private final JLabel header = new JLabel(" ");
  private final JProgressBar bar = new JProgressBar(0, 100);
  private final JTextArea line = new JTextArea(LINE_ROWS, COLUMNS);
  private final JButton stopButton;
  private final JButton tryAgainButton;
  private final JButton fromFileButton;
  private final JButton closeButton;
  private final Timer compiling;
  /** Told by the installer when an install begins (on this thread) or ends (on the installer's): only posts. */
  private final Runnable runningChanged = this::runningChanged;
  /** Asks for the zip of Install from a file…; null when the user cancels. */
  private Function<Component, Path> zipChooser;

  /** An install this window started has not been shown as ended. */
  private boolean running;
  private boolean stopping;
  /** The last install ended in a failure or a Stop. */
  private boolean retry;
  /** Close the window when the install has ended. */
  private boolean closeWhenEnded;
  private boolean finished;
  private boolean disposed;
  /** The picked file of the last install, or null for the download. */
  private Path source;
  /** A file picked while the download ran, installed when it has ended; or null. */
  private Path next;
  private RendererInstaller.Step step = RendererInstaller.Step.SPACE;
  /** When the pre-warm began to compile, in {@code System.nanoTime}; only while {@link #compiling} runs. */
  private long compilingSince;
  private Integer prewarmStep;
  private Integer prewarmCount;
  /** The terminal event's text and whether it was a finish, until the installer has ended. */
  private String endText;
  private boolean endFinished;

  /** Every key of package.properties this window reads, its texts' ({@code InstallTexts}) included. */
  public static final List<String> LABEL_KEYS = Collections.unmodifiableList(labelKeys());

  /**
   * Opens the session's install window and starts the install, or brings the open one to the front. On the event
   * thread.
   *
   * @param parent the window it is placed over, or null
   * @param reinstall the title says Reinstall
   */
  public static void open(Component parent, RendererSetup setup, boolean reinstall) {
    Objects.requireNonNull(setup, "setup");
    if (current != null && current.finished) {
      current.shut();
    }
    if (current != null) {
      current.closeWhenEnded = false;   // asked for again while it was stopping to close
      current.setVisible(true);
      current.toFront();
      return;
    }
    InstallWindow window = new InstallWindow(setup, ResourceBundle.getBundle("sh3dgpu.plugin.package",
        Locale.getDefault(), InstallWindow.class.getClassLoader()), reinstall);
    current = window;
    window.setLocationRelativeTo(parent);
    window.setVisible(true);
    if (setup.installer().running()) {
      window.line.setText(window.labels.getString(Key.INSTALLING));   // not this window's install: only shown
      window.bar.setIndeterminate(true);
    } else {
      window.start(null);
    }
  }

  private InstallWindow(RendererSetup setup, ResourceBundle labels, boolean reinstall) {
    super((Window) null, labels.getString(reinstall ? Key.TITLE_REINSTALL : Key.TITLE_INSTALL), ModalityType.MODELESS);
    this.setup = setup;
    this.labels = labels;
    this.texts = new InstallTexts(labels);
    stopButton = button(Key.STOP, "install.stop");
    tryAgainButton = button(Key.TRY_AGAIN, "install.tryAgain");
    fromFileButton = button(Key.FROM_FILE, "install.fromFile");
    closeButton = button(Key.CLOSE, "install.close");
    zipChooser = this::chooseZip;
    header.setText(texts.header(setup.pin(), setup.platform()));
    line.setEditable(false);
    line.setLineWrap(true);
    line.setWrapStyleWord(true);
    line.setOpaque(false);
    line.setBorder(null);
    line.setFont(UIManager.getFont("Label.font"));
    compiling = new Timer(TICK_MS, event -> showStep(0, 0));
    enableButtons();

    setContentPane(layOut());
    listen();
    pack();
    setup.installer().addRunningListener(runningChanged);
  }

  private JButton button(String key, String name) {
    JButton button = new JButton(labels.getString(key));
    button.setName(name);
    return button;
  }

  private JPanel layOut() {
    JPanel content = new JPanel(new BorderLayout(0, GAP));
    content.setBorder(new EmptyBorder(BORDER, BORDER, BORDER, BORDER));
    JPanel top = new JPanel(new BorderLayout(0, GAP));
    top.add(header, BorderLayout.PAGE_START);
    top.add(bar, BorderLayout.PAGE_END);
    content.add(top, BorderLayout.PAGE_START);
    content.add(line, BorderLayout.CENTER);
    JPanel buttons = new JPanel();
    buttons.setLayout(new BoxLayout(buttons, BoxLayout.X_AXIS));
    buttons.add(stopButton);
    buttons.add(Box.createHorizontalStrut(GAP));
    buttons.add(tryAgainButton);
    buttons.add(Box.createHorizontalStrut(GAP));
    buttons.add(fromFileButton);
    buttons.add(Box.createHorizontalGlue());
    buttons.add(Box.createHorizontalStrut(4 * GAP));
    buttons.add(closeButton);
    content.add(buttons, BorderLayout.PAGE_END);
    return content;
  }

  private void listen() {
    stopButton.addActionListener(event -> stop());
    tryAgainButton.addActionListener(event -> start(source));
    fromFileButton.addActionListener(event -> fromFile());
    closeButton.addActionListener(event -> shut());
    getRootPane().registerKeyboardAction(event -> closeAsked(), KeyStroke.getKeyStroke(KeyEvent.VK_ESCAPE, 0),
        JComponent.WHEN_IN_FOCUSED_WINDOW);
    setDefaultCloseOperation(DO_NOTHING_ON_CLOSE);
    addWindowListener(new WindowAdapter() {
      @Override
      public void windowClosing(WindowEvent event) {
        closeAsked();
      }
    });
  }

  // ---- what the user does ----

  /** Installs: the download for a null {@code zip}, else that file. */
  private void start(Path zip) {
    if (disposed || running || setup.installer().running()) {
      return;
    }
    source = zip;
    next = null;
    running = true;
    stopping = false;
    retry = false;
    finished = false;
    endText = null;
    step = RendererInstaller.Step.SPACE;
    enableButtons();
    showStep(0, 0);
    if (zip == null) {
      setup.installer().install(new Events());
    } else {
      setup.installer().installFromFile(zip, new Events());
    }
  }

  private void stop() {
    if (!running) {
      return;
    }
    stopping = true;
    compiling.stop();
    enableButtons();
    line.setText(labels.getString(Key.STOPPING));
    setup.installer().stop();
  }

  private void fromFile() {
    boolean replacing = running;
    Path zip = zipChooser.apply(this);   // modal: the install goes on behind it
    if (zip == null || disposed || closeWhenEnded || replacing && finished) {
      return;   // the last: the download the file was to replace installed the renderer meanwhile
    }
    if (!running) {
      start(zip);
    } else if (downloading()) {
      next = zip;
      stop();
    }   // else the download it was to replace has passed
  }

  /** The title bar's X and Escape. */
  private void closeAsked() {
    if (running) {
      closeWhenEnded = true;
      stop();
    } else {
      shut();
    }
  }

  private void shut() {
    disposed = true;
    compiling.stop();
    setup.installer().removeRunningListener(runningChanged);
    if (current == this) {
      current = null;
    }
    dispose();
  }

  private Path chooseZip(Component parent) {
    JFileChooser chooser = new JFileChooser();
    chooser.setDialogTitle(labels.getString(Key.FILE_TITLE));
    chooser.setAcceptAllFileFilterUsed(false);
    chooser.setFileFilter(new FileNameExtensionFilter(labels.getString(Key.ZIP_FILES), ZIP));
    File file = chooser.showOpenDialog(parent) == JFileChooser.APPROVE_OPTION ? chooser.getSelectedFile() : null;
    return file != null ? file.toPath() : null;
  }

  // ---- what the installer tells ----

  private boolean downloading() {
    return step == RendererInstaller.Step.SPACE || step == RendererInstaller.Step.DOWNLOAD;
  }

  private void enableButtons() {
    stopButton.setEnabled(running && !stopping);
    tryAgainButton.setEnabled(!running && retry);
    fromFileButton.setEnabled(!running || !stopping && downloading());
    closeButton.setEnabled(!running);
  }

  /** The line and the bar of the running step; a Stop's line stays until the install has ended. */
  private void showStep(long done, long total) {
    if (!running || stopping || endText != null) {
      return;
    }
    long elapsed = compiling.isRunning() ? (System.nanoTime() - compilingSince) / 1_000_000 : -1;
    line.setText(texts.line(step, done, total, elapsed, prewarmStep, prewarmCount));
    bar.setIndeterminate(total <= 0);
    bar.setValue(total > 0 ? (int) Math.min(100, done * 100 / total) : 0);
  }

  private void stepped(RendererInstaller.Step now) {
    step = now;
    compiling.stop();
    prewarmStep = null;
    prewarmCount = null;
    enableButtons();
    showStep(0, 0);
  }

  private void prewarming(String phase, Integer number, Integer count) {
    prewarmStep = number;
    prewarmCount = count;
    if ("compiling".equals(phase) && !compiling.isRunning() && !stopping) {
      compilingSince = System.nanoTime();
      compiling.start();
    }
    showStep(0, 0);
  }

  private void ending(String text, boolean renderer) {
    compiling.stop();
    endText = text;
    endFinished = renderer;
  }

  private void runningChanged() {
    if (!setup.installer().running()) {
      EventQueue.invokeLater(this::ended);   // posted after the terminal event, so it runs after it
    }
  }

  /** The installer has ended: shows how, and does what was waiting for it. */
  private void ended() {
    if (disposed || !running) {
      return;
    }
    running = false;
    stopping = false;
    compiling.stop();
    finished = endFinished && endText != null;
    retry = !finished;
    if (closeWhenEnded) {
      shut();
      return;
    }
    if (next != null && !finished) {
      start(next);
      return;
    }
    bar.setIndeterminate(false);
    bar.setValue(finished ? 100 : 0);
    line.setText(endText != null ? endText
        : texts.failure(new InstallFailure(InstallFailure.Kind.IO, null), null, setup.pin().release()));
    enableButtons();
  }

  /** The installer's events, on its thread, posted to the event thread. */
  private final class Events implements RendererInstaller.Listener {
    @Override
    public void step(RendererInstaller.Step now) {
      EventQueue.invokeLater(() -> stepped(now));
    }

    @Override
    public void progress(long done, long total) {
      EventQueue.invokeLater(() -> showStep(done, total));
    }

    @Override
    public void prewarm(String phase, Integer number, Integer count) {
      EventQueue.invokeLater(() -> prewarming(phase, number, count));
    }

    @Override
    public void failed(RendererInstaller.Step at, InstallFailure failure) {
      String text = texts.failure(failure, setup.pin().zip(setup.platform()), setup.pin().release());
      EventQueue.invokeLater(() -> ending(text, false));
    }

    @Override
    public void stopped(RendererInstaller.Step at) {
      String text = texts.stopped();
      EventQueue.invokeLater(() -> ending(text, false));
    }

    @Override
    public void finished(RendererInstaller.Outcome outcome, String detail) {
      String text = texts.outcome(outcome, detail);
      EventQueue.invokeLater(() -> ending(text, true));
    }
  }

  // ---- for the Windows tests ----

  /** The session's open window, or null. */
  static InstallWindow current() {
    return current;
  }

  String headerText() {
    return header.getText();
  }

  String lineText() {
    return line.getText();
  }

  JProgressBar progressBar() {
    return bar;
  }

  JButton stopButton() {
    return stopButton;
  }

  JButton tryAgainButton() {
    return tryAgainButton;
  }

  JButton fromFileButton() {
    return fromFileButton;
  }

  JButton closeButton() {
    return closeButton;
  }

  void setZipChooser(Function<Component, Path> chooser) {
    zipChooser = Objects.requireNonNull(chooser, "chooser");
  }

  private static List<String> labelKeys() {
    List<String> keys = new ArrayList<String>(Key.ALL);
    keys.addAll(InstallTexts.LABEL_KEYS);
    return keys;
  }

  private static final class Key {
    static final List<String> ALL = new ArrayList<String>();

    static final String TITLE_INSTALL = add("title.install");
    static final String TITLE_REINSTALL = add("title.reinstall");
    static final String STOP = add("stop");
    static final String TRY_AGAIN = add("tryAgain");
    static final String FROM_FILE = add("fromFile");
    static final String CLOSE = add("close");
    static final String FILE_TITLE = add("fileTitle");
    static final String ZIP_FILES = add("zipFiles");
    static final String STOPPING = add("stopping");
    static final String INSTALLING = add("installing");

    private Key() {
    }

    private static String add(String name) {
      String key = "INSTALL_WINDOW." + name;
      ALL.add(key);
      return key;
    }
  }
}
