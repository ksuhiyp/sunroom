// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.sidecar;

import java.io.IOException;
import java.io.StringWriter;
import java.nio.file.InvalidPathException;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import sh3dgpu.exporter.ExportOptions;
import sh3dgpu.exporter.JsonWriter;

/**
 * The renderer's side of protocol v1 ({@code docs/protocol-v1.md} sections 3 and 4) as the plugin reads it: one
 * line in, one {@link Message} out. Plain immutable data; what to do with a message (the job's rules, the
 * stop and crash rules) is the renderer client's business.
 */
public final class RendererMessages {
  /** The {@code stop} message as a line to write (protocol section 5.2). */
  public static final String STOP_LINE = "{\"type\":\"stop\"}\n";
  /** The {@code bye} message as a line to write (protocol section 5.3). */
  public static final String BYE_LINE = "{\"type\":\"bye\"}\n";

  private RendererMessages() {
  }

  /**
   * Reads one line the renderer wrote. Unknown fields are ignored; a {@code type} that is not one of the seven
   * below gives {@link Unknown}, whose fields are not looked at (the protocol may grow, section 8.5).
   *
   * <p>Every line that cannot become a message throws {@link IllegalArgumentException}, never anything else:
   * text that is not JSON (the message names the offset, see {@link JsonReader}); JSON that is not an object;
   * an object without a string {@code type}; a known type with a field missing or of the wrong type, the
   * message naming it ({@code done.times.render_s must be a number, not a string}). Every field that section 3
   * lists is required, except the five it marks "or null" ({@code devices[].driver},
   * {@code times.firstSample_s}, {@code vramPeakMB}, {@code toned.image}, {@code toned.message}): those may also be
   * left out, and are then null. So may the fields an older renderer does not send: before Phase 2,
   * {@code done.sceneReused} (then false) and {@code done.times.start_s} (then null); before 0.2.0,
   * {@code frame.exposure_EV} and {@code done.exposure} (then null). Of {@code done.exposure} only
   * {@code exposure_EV} is read, and required when the object is there. Integers must be integers ({@code 1.5} or
   * {@code 1e3} is not one) that fit an {@code int}; the times and exposures may be written with or without a
   * fraction. Since Phase 3 Plan 3 (renderer 0.13.0): {@code status.stopWithin_s} is on a job's first status only
   * (else null); {@code done.texturesReduced} is null or left out when nothing was shrunk, else all five of its fields
   * are required; a {@code too-large} error requires {@code needMB}, {@code freeMB}, {@code othersMB} and
   * {@code part} ({@code fits} is "or null"); an {@code out-of-memory} without {@code memory}, as an older renderer
   * sends it, reads as {@code gpu}.
   *
   * <p>A {@code hello} is read in full whatever its {@code protocol}, so a renderer of another version whose
   * hello has other fields throws here: the caller treats an unreadable first line like a renderer it cannot use.
   *
   * @param line one line of the renderer's stdout, without its line feed
   * @throws IllegalArgumentException as described above, also when {@code line} is null
   */
  public static Message parse(String line) {
    Object tree = JsonReader.parse(line);
    if (!(tree instanceof Map)) {
      throw new IllegalArgumentException("A protocol message is a JSON object, not " + Fields.describe(tree));
    }
    Map<?, ?> object = (Map<?, ?>) tree;
    Object type = object.get("type");
    if (!(type instanceof String)) {
      throw new IllegalArgumentException("A protocol message has a string 'type', not " + Fields.describe(type));
    }
    switch ((String) type) {
      case "hello":
        return hello(new Fields(object, "hello"));
      case "status":
        return new Status(new Fields(object, "status"));
      case "frame":
        return new Frame(new Fields(object, "frame"));
      case "done":
        return done(new Fields(object, "done"));
      case "error":
        return RendererError.read(new Fields(object, "error"));
      case "toned":
        return new Toned(new Fields(object, "toned"));
      default:
        return new Unknown((String) type);
    }
  }

  /**
   * The {@code tone} message as a line to write (protocol section 5.4), ending {@code \n}, to be written as UTF-8 like
   * {@link RenderRequest#toLine()}: {@code job} is written as {@code toString()} writes it, as the {@code render} line
   * does, so the renderer recognises its running job by it.
   *
   * @param job a job folder, an absolute path
   * @param exposureEv the exposure, EV, within the schema's range for {@code imagePipeline.exposure_EV}
   * @throws IllegalArgumentException for what the renderer would answer with {@code bad-message}: a null or relative
   *     {@code job}, an exposure that is not a number or out of range
   */
  public static String toneLine(Path job, double exposureEv) {
    if (job == null || !job.isAbsolute()) {
      throw new IllegalArgumentException("The job folder must be an absolute path, not " + job);
    }
    if (!(exposureEv >= ExportOptions.MIN_EXPOSURE_EV && exposureEv <= ExportOptions.MAX_EXPOSURE_EV)) {
      throw new IllegalArgumentException("The exposure must be a number from " + ExportOptions.MIN_EXPOSURE_EV
          + " to " + ExportOptions.MAX_EXPOSURE_EV + " EV, not " + exposureEv);
    }
    Map<String, Object> message = new LinkedHashMap<String, Object>();
    message.put("type", "tone");
    message.put("job", job.toString());
    message.put("exposure_EV", exposureEv);
    StringWriter out = new StringWriter();
    try {
      JsonWriter.write(message, out);
    } catch (IOException e) {
      throw new AssertionError(e); // a StringWriter does not fail
    }
    out.write('\n');
    return out.toString();
  }

  private static Hello hello(Fields f) {
    List<Device> devices = new ArrayList<Device>();
    List<?> entries = f.list("devices");
    for (int i = 0; i < entries.size(); i++) {
      devices.add(new Device(f.element("devices", i)));
    }
    return new Hello(f.integer("protocol"), f.string("renderer"), f.string("luxcore"), devices, f.bool("optix"),
        f.strings("notes"));
  }

  private static Done done(Fields f) {
    Fields images = f.object("images");
    Fields times = f.object("times");
    Fields exposure = f.optionalObject("exposure");
    Fields reduced = f.optionalObject("texturesReduced");
    return new Done(images.path("png"), images.path("exr"), f.bool("stopped"), f.string("device"),
        f.string("deviceName"), f.integer("samples"), times.optionalNumber("firstSample_s"), times.number("load_s"),
        times.number("render_s"), times.number("denoise_s"), f.optionalInteger("vramPeakMB"), f.strings("notes"),
        f.optionalBool("sceneReused"), times.optionalNumber("start_s"),
        exposure != null ? Double.valueOf(exposure.number("exposure_EV")) : null,
        reduced != null ? new TexturesReduced(reduced) : null);
  }

  private static <T> List<T> copy(List<T> list) {
    return Collections.unmodifiableList(new ArrayList<T>(list));
  }

  /**
   * What a renderer line can be: {@link Hello}, {@link Status}, {@link Frame}, {@link Done}, {@link RendererError},
   * {@link Toned} or {@link Unknown}.
   */
  public abstract static class Message {
    private Message() {
    }
  }

  /** The first line (protocol section 3.1). */
  public static final class Hello extends Message {
    private final int protocol;
    private final String renderer;
    private final String luxcore;
    private final List<Device> devices;
    private final boolean optix;
    private final List<String> notes;

    public Hello(int protocol, String renderer, String luxcore, List<Device> devices, boolean optix,
                 List<String> notes) {
      this.protocol = protocol;
      this.renderer = renderer;
      this.luxcore = luxcore;
      this.devices = copy(devices);
      this.optix = optix;
      this.notes = copy(notes);
    }

    /** The protocol version the renderer speaks; this client speaks 1. */
    public int protocol() {
      return protocol;
    }

    /** The renderer's own version. */
    public String renderer() {
      return renderer;
    }

    /** The pyluxcore version. */
    public String luxcore() {
      return luxcore;
    }

    /** The CUDA GPUs, one per GPU; empty without one. Unmodifiable. */
    public List<Device> devices() {
      return devices;
    }

    /** Whether LuxCore could open the first GPU with OptiX. */
    public boolean optix() {
      return optix;
    }

    /** Why renders will use the CPU, or why OptiX is off; shown to the user, never parsed. Unmodifiable. */
    public List<String> notes() {
      return notes;
    }

    /** Whether the renderer found a CUDA GPU ({@code devices} is not empty). */
    public boolean gpuAvailable() {
      return !devices.isEmpty();
    }

    /**
     * The NVIDIA driver of the first GPU, the one the renderer renders on (P3-5 design section 5.2); null without a
     * GPU, and when {@code nvidia-smi} could not be run.
     */
    public String driver() {
      return devices.isEmpty() ? null : devices.get(0).driver();
    }
  }

  /** One CUDA GPU of the {@link Hello}. */
  public static final class Device {
    private final String name;
    private final int vramMB;
    private final String driver;

    /** @param driver the NVIDIA driver version, or null when {@code nvidia-smi} could not be run */
    public Device(String name, int vramMB, String driver) {
      this.name = name;
      this.vramMB = vramMB;
      this.driver = driver;
    }

    private Device(Fields f) {
      this(f.string("name"), f.integer("vramMB"), f.optionalString("driver"));
    }

    /** The GPU's name, for example {@code NVIDIA GeForce RTX 3070 Ti}. */
    public String name() {
      return name;
    }

    /** The GPU's total memory in MiB, as LuxCore reports it. */
    public int vramMB() {
      return vramMB;
    }

    /** The NVIDIA driver version, or null when {@code nvidia-smi} could not be run. */
    public String driver() {
      return driver;
    }
  }

  /** The job moved to a new phase (protocol section 3.2). */
  public static final class Status extends Message {
    /** The package was read and its scene is not the kept one: the scene is being built. */
    public static final String LOADING = "loading";
    /** The package was read and its scene is the one kept from the last job: only the camera is applied. */
    public static final String REUSING = "reusing";
    /** The GPU kernels are being compiled (about 2 minutes, not interruptible); show "Preparing GPU... m:ss". */
    public static final String PREPARING_GPU = "preparing-gpu";
    /** Samples are being taken. */
    public static final String RENDERING = "rendering";
    /** A stop has halted the session; the stopped images follow. */
    public static final String STOPPING = "stopping";
    /** The job reached its halt: it is denoising and writing, and a stop changes nothing any more. */
    public static final String FINISHING = "finishing";

    private final String phase;
    private final double elapsedS;
    private final Double stopWithinS;

    /** A {@code status} without {@code stopWithin_s}: every one but a job's first. */
    public Status(String phase, double elapsedS) {
      this(phase, elapsedS, null);
    }

    /**
     * @param phase {@link #LOADING}, {@link #REUSING}, {@link #PREPARING_GPU}, {@link #RENDERING}, {@link #STOPPING}
     *     or {@link #FINISHING}; a phase this client does not know is kept as it came
     * @param stopWithinS {@code stopWithin_s}, or null when the status has none
     */
    public Status(String phase, double elapsedS, Double stopWithinS) {
      this.phase = phase;
      this.elapsedS = elapsedS;
      this.stopWithinS = stopWithinS;
    }

    private Status(Fields f) {
      this(f.string("phase"), f.number("elapsed_s"), f.optionalNumber("stopWithin_s"));
    }

    /** The phase as the renderer wrote it. */
    public String phase() {
      return phase;
    }

    /** Seconds since the renderer started the job (the export before it is not counted). */
    public double elapsedS() {
      return elapsedS;
    }

    /**
     * The renderer's estimate, in seconds, of the longest a {@code stop} sent now may have to wait before rendering
     * starts ({@code stopWithin_s}); only on the job's first status, {@link #LOADING} or {@link #REUSING}, null on
     * the others and for a renderer before 0.13.0.
     */
    public Double stopWithinS() {
      return stopWithinS;
    }
  }

  /** A preview image is ready (protocol section 3.3). */
  public static final class Frame extends Message {
    private final Path image;
    private final int seq;
    private final int samples;
    private final int target;
    private final int progress;
    private final double elapsedS;
    private final Double exposureEv;

    /** A {@code frame} of a renderer that does not say which exposure its preview has (before 0.2.0). */
    public Frame(Path image, int seq, int samples, int target, int progress, double elapsedS) {
      this(image, seq, samples, target, progress, elapsedS, null);
    }

    /** @param exposureEv the exposure the preview was toned with, EV; null when the renderer does not say */
    public Frame(Path image, int seq, int samples, int target, int progress, double elapsedS, Double exposureEv) {
      this.image = image;
      this.seq = seq;
      this.samples = samples;
      this.target = target;
      this.progress = progress;
      this.elapsedS = elapsedS;
      this.exposureEv = exposureEv;
    }

    private Frame(Fields f) {
      this(f.path("image"), f.integer("seq"), f.integer("samples"), f.integer("target"), f.integer("progress"),
          f.number("elapsed_s"), f.optionalNumber("exposure_EV"));
    }

    /** {@code preview.png} in the job folder: the same file for every frame; read it briefly and close it. */
    public Path image() {
      return image;
    }

    /** 1, 2, 3, ... per job. */
    public int seq() {
      return seq;
    }

    /** Samples per pixel so far; may exceed {@link #target()}. */
    public int samples() {
      return samples;
    }

    /** The job's sample halt; 0 when it has none. */
    public int target() {
      return target;
    }

    /** Percent of the way to the halt that comes first, 0 to 100; 0 when it cannot be computed. */
    public int progress() {
      return progress;
    }

    /** Seconds since the renderer started the job. */
    public double elapsedS() {
      return elapsedS;
    }

    /**
     * The exposure the preview was toned with, EV: the package's {@code imagePipeline.exposure_EV}, or the last
     * {@code tone} for the job that came before it; null for a renderer before 0.2.0, which does not say.
     */
    public Double exposureEv() {
      return exposureEv;
    }
  }

  /** The job ended with images on disk: it ran to a halt or was stopped (protocol section 3.4). */
  public static final class Done extends Message {
    private final Path png;
    private final Path exr;
    private final boolean stopped;
    private final String device;
    private final String deviceName;
    private final int samples;
    private final Double firstSampleS;
    private final double loadS;
    private final double renderS;
    private final double denoiseS;
    private final Integer vramPeakMB;
    private final List<String> notes;
    private final boolean sceneReused;
    private final Double startS;
    private final Double exposureEv;
    private final TexturesReduced texturesReduced;

    /** A {@code done} of a renderer that does not say whether it reused the scene: not reused, no start time. */
    public Done(Path png, Path exr, boolean stopped, String device, String deviceName, int samples,
                Double firstSampleS, double loadS, double renderS, double denoiseS, Integer vramPeakMB,
                List<String> notes) {
      this(png, exr, stopped, device, deviceName, samples, firstSampleS, loadS, renderS, denoiseS, vramPeakMB, notes,
          false, null);
    }

    /**
     * A {@code done} of a renderer that does not say which exposure {@code final.png} has (before 0.2.0).
     *
     * @param sceneReused whether the job took the scene kept from an earlier job
     * @param startS seconds inside LuxCore's {@code Start()}, or null when the renderer did not say
     */
    public Done(Path png, Path exr, boolean stopped, String device, String deviceName, int samples,
                Double firstSampleS, double loadS, double renderS, double denoiseS, Integer vramPeakMB,
                List<String> notes, boolean sceneReused, Double startS) {
      this(png, exr, stopped, device, deviceName, samples, firstSampleS, loadS, renderS, denoiseS, vramPeakMB, notes,
          sceneReused, startS, null);
    }

    /**
     * A {@code done} whose job shrank no textures.
     *
     * @param sceneReused whether the job took the scene kept from an earlier job
     * @param startS seconds inside LuxCore's {@code Start()}, or null when the renderer did not say
     * @param exposureEv the exposure {@code final.png} was toned with ({@code exposure.exposure_EV}), or null when the
     *     renderer did not say
     */
    public Done(Path png, Path exr, boolean stopped, String device, String deviceName, int samples,
                Double firstSampleS, double loadS, double renderS, double denoiseS, Integer vramPeakMB,
                List<String> notes, boolean sceneReused, Double startS, Double exposureEv) {
      this(png, exr, stopped, device, deviceName, samples, firstSampleS, loadS, renderS, denoiseS, vramPeakMB, notes,
          sceneReused, startS, exposureEv, null);
    }

    /**
     * @param sceneReused whether the job took the scene kept from an earlier job
     * @param startS seconds inside LuxCore's {@code Start()}, or null when the renderer did not say
     * @param exposureEv the exposure {@code final.png} was toned with ({@code exposure.exposure_EV}), or null when the
     *     renderer did not say
     * @param texturesReduced the textures halved so that the GPU job fits, or null when none were
     */
    public Done(Path png, Path exr, boolean stopped, String device, String deviceName, int samples,
                Double firstSampleS, double loadS, double renderS, double denoiseS, Integer vramPeakMB,
                List<String> notes, boolean sceneReused, Double startS, Double exposureEv,
                TexturesReduced texturesReduced) {
      this.png = png;
      this.exr = exr;
      this.stopped = stopped;
      this.device = device;
      this.deviceName = deviceName;
      this.samples = samples;
      this.firstSampleS = firstSampleS;
      this.loadS = loadS;
      this.renderS = renderS;
      this.denoiseS = denoiseS;
      this.vramPeakMB = vramPeakMB;
      this.notes = copy(notes);
      this.sceneReused = sceneReused;
      this.startS = startS;
      this.exposureEv = exposureEv;
      this.texturesReduced = texturesReduced;
    }

    /** {@code final.png}; read it briefly and close it. */
    public Path png() {
      return png;
    }

    /** {@code final.exr}. */
    public Path exr() {
      return exr;
    }

    /** True when {@code stop}, {@code bye} or the end of input ended the job. */
    public boolean stopped() {
      return stopped;
    }

    /** The device actually used: {@code gpu} or {@code cpu}. */
    public String device() {
      return device;
    }

    /** The GPU's name, or the CPU's model name. */
    public String deviceName() {
      return deviceName;
    }

    /** Samples per pixel taken; 0 when stopped before rendering. */
    public int samples() {
      return samples;
    }

    /** Seconds from the start of rendering to the first finished pass; null when no sample was taken. */
    public Double firstSampleS() {
      return firstSampleS;
    }

    /** Seconds from the start of the job until the scene was built. */
    public double loadS() {
      return loadS;
    }

    /** Rendering seconds; 0 when none. */
    public double renderS() {
      return renderS;
    }

    /** Seconds spent writing the final images, denoising included; 0 when OIDN did not run. */
    public double denoiseS() {
      return denoiseS;
    }

    /**
     * Peak VRAM in use on the whole GPU during a GPU job, in MiB; null for CPU jobs and when {@code nvidia-smi}
     * could not answer.
     */
    public Integer vramPeakMB() {
      return vramPeakMB;
    }

    /** Anything the user should know; shown, never parsed. Unmodifiable. */
    public List<String> notes() {
      return notes;
    }

    /**
     * Whether the job took the scene the renderer kept from an earlier job instead of building one (its first
     * {@code status} was {@code reusing}); false for a renderer that does not say.
     */
    public boolean sceneReused() {
      return sceneReused;
    }

    /**
     * Seconds spent inside LuxCore's {@code Start()}, a cold kernel compile included; 0 when the session was not
     * started, null for a renderer that does not say.
     */
    public Double startS() {
      return startS;
    }

    /**
     * The exposure {@code final.png} was toned with, EV ({@code exposure.exposure_EV}): the package's, or the last
     * {@code tone} for the job that came before {@code final.png} was toned. A later one is not in it: when this is
     * not the brightness wanted, re-tone the finished job ({@link Renderer#tone}). Null for a renderer before 0.2.0.
     */
    public Double exposureEv() {
      return exposureEv;
    }

    /** The textures halved in the renderer's copy so that the GPU job fits, or null when nothing was shrunk. */
    public TexturesReduced texturesReduced() {
      return texturesReduced;
    }
  }

  /** {@code done.texturesReduced} (protocol section 3.4): what the job's texture plan halved. */
  public static final class TexturesReduced {
    private final int count;
    private final int of;
    private final int largestFrom;
    private final int largestTo;
    private final int savedMB;

    public TexturesReduced(int count, int of, int largestFrom, int largestTo, int savedMB) {
      this.count = count;
      this.of = of;
      this.largestFrom = largestFrom;
      this.largestTo = largestTo;
      this.savedMB = savedMB;
    }

    private TexturesReduced(Fields f) {
      this(f.integer("count"), f.integer("of"), f.integer("largestFrom"), f.integer("largestTo"),
          f.integer("savedMB"));
    }

    /** How many textures were halved, once or more. */
    public int count() {
      return count;
    }

    /** How many textures the package has. */
    public int of() {
      return of;
    }

    /** The longer side, in pixels, of the halved texture that was largest, before. */
    public int largestFrom() {
      return largestFrom;
    }

    /** The longer side, in pixels, of that texture after. */
    public int largestTo() {
      return largestTo;
    }

    /** The memory the halving saved, MiB. */
    public int savedMB() {
      return savedMB;
    }
  }

  /**
   * The answer to a {@code tone} of a finished job (protocol section 3.6, renderer 0.2.0): its {@code final.png}
   * re-toned, or why it could not be.
   */
  public static final class Toned extends Message {
    private final Path job;
    private final Path image;
    private final double exposureEv;
    private final String message;

    /**
     * @param job the request's job folder, as it was sent
     * @param image {@code final.png} toned with {@code exposureEv}, or null when it could not be
     * @param exposureEv the exposure asked for, EV
     * @param message null with an image; else why there is none, one line of English
     */
    public Toned(Path job, Path image, double exposureEv, String message) {
      this.job = job;
      this.image = image;
      this.exposureEv = exposureEv;
      this.message = message;
    }

    private Toned(Fields f) {
      this(f.path("job"), f.optionalPath("image"), f.number("exposure_EV"), f.optionalString("message"));
    }

    /** The job folder of the request: a {@code toned} is matched to its {@code tone} by it. */
    public Path job() {
      return job;
    }

    /**
     * The job's {@code final.png}, now toned with {@link #exposureEv()}; read it briefly and close it. Null when it
     * could not be re-toned: the folder is gone (pruned, deleted), holds no readable {@code final.npz}, or another
     * program holds {@code final.png} open.
     */
    public Path image() {
      return image;
    }

    /** The exposure asked for, EV. */
    public double exposureEv() {
      return exposureEv;
    }

    /** Why there is no image, naming the folder or the file, for a log or a dialog; null with an image. */
    public String message() {
      return message;
    }
  }

  /** A failure (protocol sections 3.5 and 4). */
  public static final class RendererError extends Message {
    /** CUDA or host memory ran out; {@link #memory()} says which. */
    public static final String OUT_OF_MEMORY = "out-of-memory";
    /** A GPU job cannot fit in the GPU memory free now; it ends before anything is loaded. */
    public static final String TOO_LARGE = "too-large";
    /** The effective device is the GPU and there is none. */
    public static final String NO_DEVICE = "no-device";
    /**
     * The NVIDIA driver is too old for the renderer's GPU code (renderer 0.15.0, BL-232); {@link #driver()} is the
     * one its probe saw.
     */
    public static final String DRIVER_TOO_OLD = "driver-too-old";
    /** The scene package cannot be used. */
    public static final String BAD_SCENE = "bad-scene";
    /** A {@code render} arrived while a job was running; the running job continues. */
    public static final String BUSY = "busy";
    /** A line the renderer could not act on; a running job continues. */
    public static final String BAD_MESSAGE = "bad-message";
    /** Any other failure; also what an unknown code is taken for. */
    public static final String INTERNAL = "internal";

    private static final List<String> KNOWN =
        Arrays.asList(OUT_OF_MEMORY, TOO_LARGE, NO_DEVICE, DRIVER_TOO_OLD, BAD_SCENE, BUSY, BAD_MESSAGE, INTERNAL);

    private final String code;
    private final String rawCode;
    private final String message;
    private final Integer needMB;
    private final Integer freeMB;
    private final Integer othersMB;
    private final int[] fits;
    private final String part;
    private final String memory;
    private final String driver;

    /**
     * An error with none of the fields of {@code too-large}; an {@code out-of-memory} is the GPU's.
     *
     * @param code the code; one that is not in the list above becomes {@link #INTERNAL}
     * @param rawCode the code as the renderer wrote it, for the log
     * @param message the renderer's English text, for a log or a dialog
     */
    public RendererError(String code, String rawCode, String message) {
      this(code, rawCode, message, null, null, null, null, null, null);
    }

    /**
     * @param code the code; one that is not in the list above becomes {@link #INTERNAL}
     * @param rawCode the code as the renderer wrote it, for the log
     * @param message the renderer's English text, for a log or a dialog
     * @param needMB {@code too-large}'s GPU memory needed, MiB; else null
     * @param freeMB {@code too-large}'s GPU memory free, MiB; else null
     * @param othersMB {@code too-large}'s GPU memory used by other programs, MiB; else null
     * @param fits {@code too-large}'s largest size that would fit, {@code {width, height}}; null when none would
     * @param part {@code too-large}'s {@code image} or {@code home}; else null
     * @param memory {@code out-of-memory}'s {@code gpu} or {@code host}, null for {@code gpu}; ignored for other codes
     */
    public RendererError(String code, String rawCode, String message, Integer needMB, Integer freeMB,
                         Integer othersMB, int[] fits, String part, String memory) {
      this(code, rawCode, message, needMB, freeMB, othersMB, fits, part, memory, null);
    }

    /**
     * As the constructor above, with {@code driver-too-old}'s driver.
     *
     * @param driver {@code driver-too-old}'s driver, or null when the renderer saw none; ignored for other codes
     */
    public RendererError(String code, String rawCode, String message, Integer needMB, Integer freeMB,
                         Integer othersMB, int[] fits, String part, String memory, String driver) {
      this.code = KNOWN.contains(code) ? code : INTERNAL;
      this.rawCode = rawCode;
      this.message = message;
      this.needMB = needMB;
      this.freeMB = freeMB;
      this.othersMB = othersMB;
      this.fits = fits == null ? null : fits.clone();
      this.part = part;
      this.memory = !OUT_OF_MEMORY.equals(this.code) ? null : memory == null ? "gpu" : memory;
      this.driver = DRIVER_TOO_OLD.equals(this.code) ? driver : null;
    }

    private static RendererError read(Fields f) {
      String code = f.string("code");
      String message = f.string("message");
      if (TOO_LARGE.equals(code)) {
        Fields fits = f.optionalObject("fits");
        return new RendererError(code, code, message, f.integer("needMB"), f.integer("freeMB"),
            f.integer("othersMB"),
            fits == null ? null : new int[] {fits.integer("width"), fits.integer("height")}, f.string("part"), null);
      }
      return new RendererError(code, code, message, null, null, null, null, null,
          OUT_OF_MEMORY.equals(code) ? f.optionalString("memory") : null,
          DRIVER_TOO_OLD.equals(code) ? f.optionalString("driver") : null);
    }

    /** One of the eight codes of protocol section 4: an unknown code is {@link #INTERNAL}. */
    public String code() {
      return code;
    }

    /** The code as the renderer wrote it. */
    public String rawCode() {
      return rawCode;
    }

    /** The renderer's English text, for a log or a dialog; never parsed. */
    public String message() {
      return message;
    }

    /** {@code too-large}: the GPU memory the job needs, MiB; null for other codes. */
    public Integer needMB() {
      return needMB;
    }

    /** {@code too-large}: the GPU memory free now, MiB; null for other codes. */
    public Integer freeMB() {
      return freeMB;
    }

    /** {@code too-large}: the GPU memory other programs use, MiB; null for other codes. */
    public Integer othersMB() {
      return othersMB;
    }

    /**
     * {@code too-large}: the largest image of the job's proportions that would fit, {@code {width, height}}; null
     * when none would, and for other codes.
     */
    public int[] fits() {
      return fits == null ? null : fits.clone();
    }

    /** {@code too-large}: {@code image} when a smaller image would fit, else {@code home}; null for other codes. */
    public String part() {
      return part;
    }

    /**
     * {@code out-of-memory}: whose memory ran out, {@code gpu} or {@code host}; {@code gpu} when the renderer did not
     * say (before 0.13.0); null for other codes.
     */
    public String memory() {
      return memory;
    }

    /** {@code driver-too-old}: the NVIDIA driver the renderer saw, or null; null for other codes. */
    public String driver() {
      return driver;
    }

    /**
     * Whether this error ends the job in flight: false only for {@link #BUSY} and {@link #BAD_MESSAGE}
     * (protocol section 4). The client's other rule, that any error before the job's first {@code status}
     * ends it, is not decided here.
     */
    public boolean endsJob() {
      return !BUSY.equals(code) && !BAD_MESSAGE.equals(code);
    }
  }

  /** A line whose {@code type} this client does not know; to be ignored. */
  public static final class Unknown extends Message {
    private final String type;

    public Unknown(String type) {
      this.type = type;
    }

    /** The {@code type} as written. */
    public String type() {
      return type;
    }
  }

  /** Typed reads of one JSON object's fields, with errors that name the field ({@code where.key}). */
  private static final class Fields {
    private final Map<?, ?> map;
    private final String where;

    Fields(Map<?, ?> map, String where) {
      this.map = map;
      this.where = where;
    }

    static String describe(Object value) {
      if (value == null) {
        return "null";
      } else if (value instanceof String) {
        return "a string";
      } else if (value instanceof Boolean) {
        return "a boolean";
      } else if (value instanceof Number) {
        return "a number";
      } else if (value instanceof List) {
        return "an array";
      } else {
        return "an object";
      }
    }

    private IllegalArgumentException problem(String key, String what) {
      return new IllegalArgumentException(where + "." + key + " " + what);
    }

    private Object required(String key) {
      Object value = map.get(key);
      if (value == null) {
        throw problem(key, map.containsKey(key) ? "must not be null" : "is missing");
      }
      return value;
    }

    private IllegalArgumentException wrongType(String key, String expected, Object value) {
      return problem(key, "must be " + expected + ", not " + describe(value));
    }

    String string(String key) {
      Object value = required(key);
      if (!(value instanceof String)) {
        throw wrongType(key, "a string", value);
      }
      return (String) value;
    }

    String optionalString(String key) {
      return map.get(key) == null ? null : string(key);
    }

    int integer(String key) {
      Object value = required(key);
      if (!(value instanceof Long)) {
        throw wrongType(key, "an integer", value);
      }
      long number = (Long) value;
      if (number < Integer.MIN_VALUE || number > Integer.MAX_VALUE) {
        throw problem(key, "is out of range: " + number);
      }
      return (int) number;
    }

    Integer optionalInteger(String key) {
      return map.get(key) == null ? null : Integer.valueOf(integer(key));
    }

    double number(String key) {
      Object value = required(key);
      if (!(value instanceof Number)) {
        throw wrongType(key, "a number", value);
      }
      return ((Number) value).doubleValue();
    }

    Double optionalNumber(String key) {
      return map.get(key) == null ? null : Double.valueOf(number(key));
    }

    boolean bool(String key) {
      Object value = required(key);
      if (!(value instanceof Boolean)) {
        throw wrongType(key, "a boolean", value);
      }
      return (Boolean) value;
    }

    /** The boolean {@code key}, false when it is missing or null. */
    boolean optionalBool(String key) {
      return map.get(key) != null && bool(key);
    }

    Path path(String key) {
      String text = string(key);
      try {
        return Paths.get(text);
      } catch (InvalidPathException e) {
        throw problem(key, "is not a usable path: " + e.getMessage());
      }
    }

    List<?> list(String key) {
      Object value = required(key);
      if (!(value instanceof List)) {
        throw wrongType(key, "an array", value);
      }
      return (List<?>) value;
    }

    List<String> strings(String key) {
      List<?> entries = list(key);
      List<String> strings = new ArrayList<String>(entries.size());
      for (int i = 0; i < entries.size(); i++) {
        Object entry = entries.get(i);
        if (!(entry instanceof String)) {
          throw problem(key + "[" + i + "]", "must be a string, not " + describe(entry));
        }
        strings.add((String) entry);
      }
      return strings;
    }

    /** The path {@code key}, null when it is missing or null. */
    Path optionalPath(String key) {
      return map.get(key) == null ? null : path(key);
    }

    Fields object(String key) {
      Object value = required(key);
      if (!(value instanceof Map)) {
        throw wrongType(key, "an object", value);
      }
      return new Fields((Map<?, ?>) value, where + "." + key);
    }

    /** The object {@code key}, null when it is missing or null. */
    Fields optionalObject(String key) {
      return map.get(key) == null ? null : object(key);
    }

    /** The {@code index}th entry of the array {@code key}, which must be an object. */
    Fields element(String key, int index) {
      Object value = list(key).get(index);
      if (!(value instanceof Map)) {
        throw problem(key + "[" + index + "]", "must be an object, not " + describe(value));
      }
      return new Fields((Map<?, ?>) value, where + "." + key + "[" + index + "]");
    }
  }
}
