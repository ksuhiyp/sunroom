// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import java.awt.Color;
import java.awt.Component;
import java.awt.Dimension;
import java.awt.EventQueue;
import java.awt.GridBagConstraints;
import java.awt.GridBagLayout;
import java.awt.Insets;
import java.awt.Window;
import java.awt.event.KeyEvent;
import java.awt.event.WindowAdapter;
import java.awt.event.WindowEvent;
import java.io.File;
import java.io.InterruptedIOException;
import java.nio.file.Path;
import java.text.MessageFormat;
import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.time.format.FormatStyle;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Objects;
import java.util.ResourceBundle;
import java.util.concurrent.CompletableFuture;
import java.util.function.Function;
import java.util.function.Supplier;
import javax.swing.Box;
import javax.swing.BoxLayout;
import javax.swing.JButton;
import javax.swing.JCheckBox;
import javax.swing.JComponent;
import javax.swing.JDialog;
import javax.swing.JFileChooser;
import javax.swing.JLabel;
import javax.swing.JOptionPane;
import javax.swing.JPanel;
import javax.swing.JScrollPane;
import javax.swing.JTextArea;
import javax.swing.KeyStroke;
import javax.swing.UIManager;
import javax.swing.border.EmptyBorder;
import sh3dgpu.sidecar.JobFolders;
import sh3dgpu.sidecar.PluginLog;
import sh3dgpu.support.SupportFile;

/**
 * The window of GPU Photo's Support file… button (R7): it lists what the support zip holds
 * ({@link SupportFile#entries}, listed again when either box changes), has two boxes, both unticked, that add the last
 * job's scene and its images, and Save…, which asks where to put the zip and writes it. Nothing is sent anywhere: the
 * user sends the file themselves.
 *
 * <p>A line under the list names the last job, the one whose files the boxes add: its home and when it began. The
 * window pins that job ({@link SupportFile.Inputs#withLastJob}): the zip is made of the job the line names. When Save…
 * finds a newer job than the line names, it writes nothing, shows the newer job and the list again and says so: the
 * user looks at the line again and saves again. The lines of {@code about.txt} are asked for again at each listing and
 * each Save, so they carry the state of the moment.
 *
 * <p>Modeless, owned by the GPU Photo dialog (it goes with it). Every look at the files and the write run on a thread
 * of their own, as they read megabytes and {@code nvidia-smi} may take 10 s ({@link SupportFile}); their results come
 * back on the event thread, and a result for a list that has been replaced, or for a window that is closed, is dropped.
 * A failure is shown as a keyed sentence with the Java message after {@code Details:} and goes to {@link PluginLog}.
 * Closing the window interrupts a write that has not yet reached the copying: {@link SupportFile#write} then makes no
 * zip, and one that has finished its part is whole (it writes beside the target and moves into place), so a closed
 * window leaves no thread waiting and no partial file.
 *
 * <p>Swing event thread only, except the two worker threads.
 */
public final class SupportWindow extends JDialog {
  /** Every key of package.properties this window reads, for the plugin's loading test (ruling R-T4c). */
  public static final List<String> LABEL_KEYS = Collections.unmodifiableList(new ArrayList<String>(Key.ALL));

  private static final DateTimeFormatter FILE_TIME = DateTimeFormatter.ofPattern("yyyyMMdd-HHmmss", Locale.ROOT);
  private static final String NAME_START = "sunroom-support-";
  private static final String ZIP = ".zip";
  private static final Color ERROR_COLOR = new Color(0xB0, 0x00, 0x20);
  private static final int GAP = 6;
  private static final int BORDER = 10;
  private static final int LIST_ROWS = 9;
  private static final int COLUMNS = 46;
  /** The folder of this session's last Save…, where the next one starts; null before the first. */
  private static volatile File lastFolder;

  private final ResourceBundle labels;
  /** The caller's inputs with both boxes off; the boxes are applied to it each time they are read. */
  private final SupportFile.Inputs inputs;
  /** The lines of {@code about.txt} as they are now, asked for at each listing and Save (event thread); or null. */
  private final Supplier<Map<String, String>> about;
  private final Function<Component, Path> chooser;
  private final JCheckBox sceneBox;
  private final JCheckBox imagesBox;
  private final JTextArea entriesArea = new JTextArea(LIST_ROWS, COLUMNS);
  /** Names the last job, whose files the two boxes add; blank until the first listing arrives. */
  private final JLabel lastJobLine = new JLabel(" ");
  private final JTextArea message = new JTextArea(2, COLUMNS);
  private final Color messageColor;
  private final JButton saveButton;
  private final JButton closeButton;

  /** The entry names last listed, in the zip's order; empty until the first listing arrives. */
  private List<String> listed = Collections.emptyList();
  /** The job folder the last listing named (null: none), valid once {@link #listedJobKnown}. */
  private Path listedJob;
  private boolean listedJobKnown;
  /** Counts the listings asked for: the answer of an earlier one is dropped. */
  private int listing;
  private boolean writing;
  private boolean closed;
  /** The thread writing the zip, or null. */
  private Thread writer;

  /**
   * Builds the window without showing it, and starts listing the entries.
   *
   * @param owner the GPU Photo dialog (the window closes with it), or null
   * @param labels the plugin's package.properties, holding {@link #LABEL_KEYS}
   * @param inputs what the zip is made of; the boxes of the window decide its scene and images
   * @param chooser asks the user where to put the zip, given the window as the parent; null when the user cancels
   *     ({@link #fileChooser})
   */
  SupportWindow(Window owner, ResourceBundle labels, SupportFile.Inputs inputs, Function<Component, Path> chooser) {
    this(owner, labels, inputs, null, chooser);
  }

  /**
   * As above, with {@code about} giving the lines of {@code about.txt} as they are when it is called: at each listing
   * and each Save, on the event thread, in place of the lines {@code inputs} holds. Null keeps {@code inputs}' own.
   */
  SupportWindow(Window owner, ResourceBundle labels, SupportFile.Inputs inputs, Supplier<Map<String, String>> about,
      Function<Component, Path> chooser) {
    super(owner, Objects.requireNonNull(labels, "labels").getString(Key.TITLE), ModalityType.MODELESS);
    this.labels = labels;
    this.inputs = Objects.requireNonNull(inputs, "inputs");
    this.about = about;
    this.chooser = Objects.requireNonNull(chooser, "chooser");
    sceneBox = new JCheckBox(text(Key.ADD_SCENE), false);
    sceneBox.setToolTipText(text(Key.ADD_SCENE_TIP));
    imagesBox = new JCheckBox(text(Key.ADD_IMAGES), false);
    imagesBox.setToolTipText(text(Key.ADD_IMAGES_TIP));
    saveButton = new JButton(text(Key.SAVE));
    closeButton = new JButton(text(Key.CLOSE));
    entriesArea.setEditable(false);
    message.setEditable(false);
    message.setLineWrap(true);
    message.setWrapStyleWord(true);
    message.setOpaque(false);
    message.setBorder(null);
    message.setFont(UIManager.getFont("Label.font"));
    messageColor = message.getForeground();

    setContentPane(layOut());
    listen();
    pack();
    setLocationRelativeTo(owner);
    relist();
  }

  /**
   * The file chooser GPU Photo uses: a save dialog suggesting {@link #defaultFileName}, starting in the folder of the
   * last one, that asks before it replaces a file ({@code GPU_PHOTO.replace}) and gives the name a {@code .zip} when it
   * has none. Returns null when the user cancels or does not replace.
   */
  static Function<Component, Path> fileChooser(ResourceBundle labels) {
    return parent -> {
      JFileChooser chooser = new JFileChooser(lastFolder);
      chooser.setDialogTitle(labels.getString(Key.CHOOSER_TITLE));
      chooser.setSelectedFile(new File(chooser.getCurrentDirectory(), defaultFileName(LocalDateTime.now())));
      if (chooser.showSaveDialog(parent) != JFileChooser.APPROVE_OPTION || chooser.getSelectedFile() == null) {
        return null;
      }
      File target = withZipExtension(chooser.getSelectedFile());
      if (target.exists() && JOptionPane.showConfirmDialog(parent,
          MessageFormat.format(labels.getString(Key.REPLACE), target.getName()), labels.getString(Key.TITLE),
          JOptionPane.YES_NO_OPTION, JOptionPane.WARNING_MESSAGE) != JOptionPane.YES_OPTION) {
        return null;
      }
      lastFolder = target.getAbsoluteFile().getParentFile();
      return target.toPath();
    };
  }

  /**
   * The line that names the job the boxes take their files from: its home and the time it began, in {@code locale}'s
   * medium date and short time (the home alone when the time cannot be read), or that there is none.
   *
   * @param last the last job, or null
   */
  static String lastJobText(ResourceBundle labels, SupportFile.LastJob last, Locale locale) {
    if (last == null) {
      return labels.getString(Key.NO_JOB);
    }
    if (last.time() == null) {
      return MessageFormat.format(labels.getString(Key.LAST_JOB_NO_TIME), last.home());
    }
    String time = DateTimeFormatter.ofLocalizedDateTime(FormatStyle.MEDIUM, FormatStyle.SHORT).withLocale(locale)
        .format(last.time());
    return MessageFormat.format(labels.getString(Key.LAST_JOB), last.home(), time);
  }

  /** {@code sunroom-support-<yyyyMMdd-HHmmss>.zip}. */
  static String defaultFileName(LocalDateTime now) {
    return NAME_START + FILE_TIME.format(now) + ZIP;
  }

  /** {@code chosen}, or with {@code .zip} added when its name does not end with it (in any case). */
  static File withZipExtension(File chosen) {
    return chosen.getName().toLowerCase(Locale.ROOT).endsWith(ZIP) ? chosen
        : new File(chosen.getParentFile(), chosen.getName() + ZIP);
  }

  // ---- layout ----

  private JPanel layOut() {
    JPanel content = new JPanel(new GridBagLayout());
    content.setBorder(new EmptyBorder(BORDER, BORDER, BORDER, BORDER));
    JTextArea intro = new JTextArea(text(Key.INTRO) + "\n" + text(Key.NOT_HIDDEN) + "\n" + text(Key.HOLDS));
    intro.setColumns(COLUMNS);
    intro.setEditable(false);
    intro.setLineWrap(true);
    intro.setWrapStyleWord(true);
    intro.setOpaque(false);
    intro.setBorder(null);
    intro.setFont(UIManager.getFont("Label.font"));
    // As tall as the text needs at that width (a longer wording, a translation), not a guessed number of rows.
    int width = intro.getPreferredSize().width;
    intro.setSize(width, Short.MAX_VALUE);
    intro.setPreferredSize(new Dimension(width, intro.getPreferredSize().height));
    addRow(content, 0, intro, GridBagConstraints.HORIZONTAL, 0);
    addRow(content, 1, new JScrollPane(entriesArea), GridBagConstraints.BOTH, 1);
    int lineHeight = lastJobLine.getPreferredSize().height;   // the width the list gives it; cut with an ellipsis
    lastJobLine.setPreferredSize(new Dimension(1, lineHeight));
    lastJobLine.setMinimumSize(new Dimension(1, lineHeight));
    addRow(content, 2, lastJobLine, GridBagConstraints.HORIZONTAL, 0);
    addRow(content, 3, sceneBox, GridBagConstraints.NONE, 0);
    addRow(content, 4, imagesBox, GridBagConstraints.NONE, 0);
    addRow(content, 5, message, GridBagConstraints.HORIZONTAL, 0);
    JPanel buttons = new JPanel();
    buttons.setLayout(new BoxLayout(buttons, BoxLayout.X_AXIS));
    buttons.add(saveButton);
    buttons.add(Box.createHorizontalGlue());
    buttons.add(closeButton);
    addRow(content, 6, buttons, GridBagConstraints.HORIZONTAL, 0);
    return content;
  }

  private static void addRow(JPanel content, int y, Component component, int fill, double weighty) {
    GridBagConstraints constraints = new GridBagConstraints();
    constraints.gridy = y;
    constraints.weightx = 1;
    constraints.weighty = weighty;
    constraints.fill = fill;
    constraints.anchor = GridBagConstraints.LINE_START;
    constraints.insets = new Insets(0, 0, GAP, 0);
    content.add(component, constraints);
  }

  private void listen() {
    sceneBox.addItemListener(event -> relist());
    imagesBox.addItemListener(event -> relist());
    saveButton.addActionListener(event -> chooseAndSave());
    closeButton.addActionListener(event -> close());
    getRootPane().setDefaultButton(saveButton);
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
        cancel();   // disposed by its owner: the GPU Photo dialog closed
      }
    });
  }

  // ---- what the window does ----

  /**
   * Lists the entries for the boxes as they are now, and the newest job as it is now, on a thread of its own; the
   * newest listing is the one shown. Also what a second click on Support file… does with the window that is open.
   */
  void refresh() {
    if (!closed) {
      relist();
    }
  }

  private void relist() {
    int generation = ++listing;
    SupportFile.Inputs asked = currentInputs();
    Thread thread = new Thread(() -> {
      Listing made = null;
      Throwable failure = null;
      try {
        made = listFor(asked, SupportFile.newestJob(asked));
      } catch (Throwable thrown) {   // out of memory included: the list must not stay empty without a word
        failure = thrown;
        PluginLog.session().failure("GPU Photo could not list the support file's entries", thrown);
      }
      Listing listedNow = made;
      Throwable failed = failure;
      EventQueue.invokeLater(() -> listingEnded(generation, listedNow, failed));
    }, "Sunroom support list");
    thread.setDaemon(true);
    thread.start();
  }

  /** What the window shows of a listing: the job it is pinned to, the entries and the line that names the job. */
  private static final class Listing {
    final Path job;
    final List<String> names;
    final SupportFile.LastJob last;

    Listing(Path job, List<String> names, SupportFile.LastJob last) {
      this.job = job;
      this.names = names;
      this.last = last;
    }
  }

  /** The entries and the job line of {@code asked} pinned to {@code job}: off the event thread. */
  private static Listing listFor(SupportFile.Inputs asked, Path job) {
    SupportFile.Inputs pinned = asked.withLastJob(job);
    return new Listing(job, SupportFile.entries(pinned), SupportFile.lastJob(pinned));
  }

  private void listingEnded(int generation, Listing made, Throwable failure) {
    if (closed || generation != listing) {
      return;
    }
    if (failure != null) {
      showMessage(text(Key.LIST_FAILED, PluginLog.describe(failure)), true);
      return;
    }
    show(made);
    if (!writing) {
      showMessage("", false);   // an earlier failed listing is over
    }
  }

  /**
   * Shows a listing: the list, the line naming the job, and that job as the one Save writes, its folder held from the
   * prune while the window names it.
   */
  private void show(Listing made) {
    JobFolders.hold(this, made.job);
    listedJob = made.job;
    listedJobKnown = true;
    listed = Collections.unmodifiableList(made.names);
    entriesArea.setText(String.join("\n", made.names));
    entriesArea.setCaretPosition(0);
    String lastJob = lastJobText(labels, made.last, Locale.getDefault(Locale.Category.FORMAT));
    lastJobLine.setText(lastJob);
    lastJobLine.setToolTipText(lastJob);
  }

  /** The caller's inputs with the lines of {@code about.txt} as they are now and the boxes as they are now. */
  private SupportFile.Inputs currentInputs() {
    SupportFile.Inputs current = about == null ? inputs : inputs.withAbout(about.get());
    return current.withScene(sceneBox.isSelected()).withImages(imagesBox.isSelected());
  }

  private void chooseAndSave() {
    if (writing || closed) {
      return;
    }
    try {
      Path target = chooser.apply(this);
      if (target != null) {
        saveTo(target);
      }
    } catch (Throwable thrown) {   // a file chooser on a broken Windows shell folder, a path no system can make
      PluginLog.session().failure("GPU Photo could not start saving the support file", thrown);
      writing = false;
      writer = null;
      saveButton.setEnabled(true);
      showMessage(text(Key.SAVE_FAILED, PluginLog.describe(thrown)), true);
    }
  }

  /**
   * Writes the zip for the boxes as they are now to {@code target} on a thread of its own; Save is off meanwhile and
   * the message says {@code Saved to …} or why not. The zip is made of the job the window named. If a newer job has
   * begun since, nothing is written: the window shows the newer job and a list made for it, and says so.
   *
   * @return completes when the file is written, or with the failure or, when the last job had changed, an
   *     {@link IllegalStateException}
   */
  CompletableFuture<Path> saveTo(Path target) {
    CompletableFuture<Path> saved = new CompletableFuture<Path>();
    if (writing || closed) {
      saved.completeExceptionally(
          new IllegalStateException("The support file is being written, or the window is closed"));
      return saved;
    }
    SupportFile.Inputs asked = currentInputs();
    boolean named = listedJobKnown;   // the window named a job: this is the one to write, if it is still the newest
    Path namedJob = listedJob;
    writing = true;
    saveButton.setEnabled(false);
    showMessage(text(Key.SAVING), false);
    Thread thread = new Thread(() -> {
      Throwable failure = null;
      Listing newer = null;
      try {
        Path newest = named ? SupportFile.newestJob(asked) : null;
        if (named && !Objects.equals(newest, namedJob)) {
          newer = listFor(asked, newest);
        } else {
          SupportFile.write(target, named ? asked.withLastJob(namedJob) : asked);
        }
      } catch (Throwable thrown) {   // out of memory included: Save must not stay off without a word
        failure = thrown;
        if (!(thrown instanceof InterruptedIOException)) {   // the window was closed: nobody is waiting
          PluginLog.session().failure("GPU Photo could not write the support file to " + target, thrown);
        }
      }
      Throwable failed = failure;
      Listing changed = newer;
      EventQueue.invokeLater(() -> writeEnded(target, failed, changed));
      if (failed != null) {
        saved.completeExceptionally(failed);
      } else if (changed != null) {
        saved.completeExceptionally(new IllegalStateException("The last job changed: nothing was written"));
      } else {
        saved.complete(target);
      }
    }, "Sunroom support file");
    thread.setDaemon(true);
    writer = thread;
    thread.start();
    return saved;
  }

  /** @param newer the listing of a newer job when the write was refused for it (nothing was written), else null */
  private void writeEnded(Path target, Throwable failure, Listing newer) {
    writing = false;
    writer = null;
    if (closed) {
      return;
    }
    saveButton.setEnabled(true);
    if (newer != null) {
      listing++;   // a listing still on its way is older than this one
      show(newer);
      showMessage(text(Key.LIST_CHANGED), false);
      return;
    }
    showMessage(failure == null ? text(Key.SAVED, target.toString())
        : text(Key.SAVE_FAILED, PluginLog.describe(failure)), failure != null);
  }

  private void showMessage(String text, boolean error) {
    if (!text.equals(message.getText())) {   // unlike a label, a text area replaces its text even when it is the same
      message.setText(text);
    }
    message.setForeground(error ? ERROR_COLOR : messageColor);
    if (isDisplayable() && message.getPreferredSize().height > message.getHeight()) {
      pack();   // a long Details: grows the window, never cut
    }
  }

  /** Closes the window: a write that waits for {@code nvidia-smi} stops, and no answer is shown again. */
  private void close() {
    cancel();
    dispose();
  }

  private void cancel() {
    closed = true;
    listing++;
    JobFolders.release(this);
    Thread running = writer;
    if (running != null) {
      running.interrupt();
    }
  }

  private String text(String key, Object... arguments) {
    return MessageFormat.format(labels.getString(key), arguments);
  }

  // ---- for the Windows test (same package) ----

  /** The entry names listed, in the zip's order; empty until the first listing arrives. */
  List<String> listedEntries() {
    return listed;
  }

  /** The line that names the last job. */
  String lastJobText() {
    return lastJobLine.getText();
  }

  JCheckBox sceneBox() {
    return sceneBox;
  }

  JCheckBox imagesBox() {
    return imagesBox;
  }

  JButton saveButton() {
    return saveButton;
  }

  JButton closeButton() {
    return closeButton;
  }

  String messageText() {
    return message.getText();
  }

  boolean messageShownAsError() {
    return ERROR_COLOR.equals(message.getForeground());
  }

  /** Whether a write is running. */
  boolean writing() {
    return writing;
  }

  /** The keys of package.properties this window reads; {@link #ALL} fills as they are initialised. */
  private static final class Key {
    private static final String PREFIX = "GPU_PHOTO.";
    static final List<String> ALL = new ArrayList<String>();

    static final String TITLE = add("support.title");
    static final String INTRO = add("support.intro");
    static final String NOT_HIDDEN = add("support.notHidden");
    static final String HOLDS = add("support.holds");
    static final String LAST_JOB = add("support.lastJob");
    static final String LAST_JOB_NO_TIME = add("support.lastJobNoTime");
    static final String NO_JOB = add("support.noJob");
    static final String ADD_SCENE = add("support.addScene");
    static final String ADD_SCENE_TIP = add("support.addSceneTip");
    static final String ADD_IMAGES = add("support.addImages");
    static final String ADD_IMAGES_TIP = add("support.addImagesTip");
    static final String CHOOSER_TITLE = add("support.chooserTitle");
    static final String SAVING = add("support.saving");
    static final String SAVED = add("support.saved");
    static final String SAVE_FAILED = add("support.saveFailed");
    static final String LIST_FAILED = add("support.listFailed");
    static final String LIST_CHANGED = add("support.listChanged");
    /** The dialog's own Save…, Close and replace question, shared. */
    static final String SAVE = add("save");
    static final String CLOSE = add("close");
    static final String REPLACE = add("replace");

    private Key() {
    }

    private static String add(String name) {
      String key = PREFIX + name;
      ALL.add(key);
      return key;
    }
  }
}
