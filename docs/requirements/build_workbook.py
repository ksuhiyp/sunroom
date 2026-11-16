from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.formatting.rule import FormulaRule
from openpyxl.utils import get_column_letter
import sys

OUT = sys.argv[1]
F = "Arial"
HDR_FILL = PatternFill("solid", fgColor="1F3864")
HDR_FONT = Font(name=F, bold=True, color="FFFFFF", size=10)
BODY = Font(name=F, size=10)
BOLD = Font(name=F, size=10, bold=True)
INPUT_FILL = PatternFill("solid", fgColor="FFF2CC")
INPUT_FONT = Font(name=F, size=10, color="0000FF")
THIN = Side(style="thin", color="BFBFBF")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
WRAP = Alignment(wrap_text=True, vertical="top")

wb = Workbook()

def table(ws, headers, rows, widths, input_cols=(), freeze="B2"):
    ws.append(headers)
    for c in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=c)
        cell.font, cell.fill, cell.alignment, cell.border = HDR_FONT, HDR_FILL, WRAP, BORDER
    for r in rows:
        ws.append(r)
    for row in ws.iter_rows(min_row=2, max_row=ws.max_row, max_col=len(headers)):
        for cell in row:
            cell.font, cell.alignment, cell.border = BODY, WRAP, BORDER
            if cell.column in input_cols:
                cell.fill, cell.font = INPUT_FILL, INPUT_FONT
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = freeze
    ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{ws.max_row}"

def dropdown(ws, col, options, last_row):
    dv = DataValidation(type="list", formula1='"' + ",".join(options) + '"', allow_blank=True)
    ws.add_data_validation(dv)
    dv.add(f"{col}2:{col}{last_row}")

# ---------------- README ----------------
ws = wb.active
ws.title = "README"
readme = [
    ("SH3D GPU Render — Use cases & acceptance criteria", None),
    ("Version", "Draft 1 · 5 Nov 2026 · prepared by Claude for Suhayb"),
    ("Purpose", "Agree what the plugin, sidecar renderer and cloud service must do, and how each requirement is proven, before implementation starts in Claude Code."),
    ("R&D doc", "https://claude.ai/artifact/7hJo7yvGNNHxCrU6bP5HGr"),
    ("Reference source", "SweetHome3D-7.6.1-src.zip (PR = j3d/PhotoRenderer.java, APR = j3d/AbstractPhotoRenderer.java, YR = j3d/YafarayRenderer.java)"),
    ("", None),
    ("Sheets", None),
    ("Use Cases", "One row per user goal. AC count is computed; a red cell means no acceptance criterion covers it yet."),
    ("Acceptance Criteria", "Given / When / Then per use case. Threshold values are pulled from the Thresholds sheet, so change numbers there, not here."),
    ("Thresholds", "Every number the criteria depend on, with its basis: Verified (read in source), Proposed (Claude's suggestion, needs your OK), Derived (formula) or Measured (filled after Phase 0)."),
    ("Render Rules", "Geometry (G) and SunFlow-tuning (T) rules found in the 7.6.1 source, and the criterion that tests each."),
    ("Summary", "Counts by phase and status, computed from the other sheets."),
    ("", None),
    ("How to edit", "Yellow cells with blue text are yours to change: Priority, Status, Notes and proposed threshold values. Everything else is either content to review or a formula."),
    ("Status values", "Proposed → Agreed → Changed (agreed with edits) · Dropped"),
    ("Priority values", "Must · Should · Could · Won't (MoSCoW)"),
    ("Phase gates", "P0 Baseline · P1 First GPU image · P2 Visual quality · P3 Ship locally · P4 Cloud MVP"),
    ("Personas", "Designer (local NVIDIA GPU) · Cloud designer (no GPU, Phase 4) · Reviewer (Suhayb) · Operator (cloud) · Developer (Claude)"),
    ("Done when", "Every Must use case is Agreed and has at least one Agreed criterion; every Proposed threshold is Agreed or Measured."),
]
for i, (k, v) in enumerate(readme, 1):
    ws.cell(row=i, column=1, value=k).font = BOLD
    if v is not None:
        c = ws.cell(row=i, column=2, value=v)
        c.font, c.alignment = BODY, WRAP
ws["A1"].font = Font(name=F, bold=True, size=14)
ws.column_dimensions["A"].width = 22
ws.column_dimensions["B"].width = 110

# ---------------- Thresholds ----------------
th_rows = [
    ("TH-01", "Plugin applicationMinimumVersion", "7.4", "version", "Verified", "Home.java:49 (CURRENT_VERSION 7400); PluginManager.java:239–257", "Agreed"),
    ("TH-02", "GPU probe time on dialog open (warm)", 5, "s", "Proposed", "Claude proposal", "Proposed"),
    ("TH-03", "First-run kernel preparation time, with visible status", 10, "min", "Proposed", "LuxCore compiles CUDA kernels at runtime (R&D: Risks)", "Proposed"),
    ("TH-04", "Preview refresh interval", 1, "s", "Proposed", "R&D: Scene translation (0.5–1 s)", "Proposed"),
    ("TH-05", "Stop latency", 2, "s", "Proposed", "Claude proposal", "Proposed"),
    ("TH-06", "Crash detection latency in SH3D", 2, "s", "Proposed", "Claude proposal", "Proposed"),
    ("TH-07", "Minimum speed-up vs SunFlow level 4, same machine", 10, "×", "Proposed", "2018 SH3D benchmark: 6.7× (YafaRay) to 34.3× (OSPRay) over SunFlow", "Proposed"),
    ("TH-08", "Example home 1024×1024 High, target GPU time", 120, "s", "Measured", "Set from Phase 0 benchmark; 120 s is a placeholder", "Proposed"),
    ("TH-09", "Camera and texture alignment vs SH3D 3D view at 1024 px width", 2, "px", "Proposed", "Claude proposal", "Proposed"),
    ("TH-10", "Sun shadow direction error", 2, "°", "Proposed", "Claude proposal", "Proposed"),
    ("TH-11", "Sun disabled below this elevation", -0.075, "rad", "Verified", "PR:525 (about −4.3°)", "Agreed"),
    ("TH-12", "Default glass IOR (missing or ≤ 1 optical density)", 1.55, "", "Verified", "PR:1352–1357", "Agreed"),
    ("TH-13", "Regression similarity vs approved reference (SSIM)", 0.98, "", "Proposed", "Claude proposal", "Proposed"),
    ("TH-14", "glTF validator errors allowed", 0, "errors", "Proposed", "Khronos glTF-Validator", "Proposed"),
    ("TH-15", "Cloud job acceptance time", 3, "s", "Proposed", "Claude proposal", "Proposed"),
    ("TH-16", "Cloud overhead beyond GPU time, cold start", 120, "s", "Proposed", "Claude proposal; spot GPU boot + image pull", "Proposed"),
    ("TH-17", "Automatic retries after spot interruption", 2, "retries", "Proposed", "Claude proposal", "Proposed"),
    ("TH-18", "Uploaded scene retention", 7, "days", "Proposed", "Claude proposal", "Proposed"),
    ("TH-19", "Signed result link lifetime", 24, "h", "Proposed", "Claude proposal", "Proposed"),
    ("TH-20", "GPU cost per image, spot (derived)", None, "$", "Derived", "Formula: TH-29 × TH-21 / 3600", "Agreed"),
    ("TH-21", "AWS g6.xlarge (1× L4) spot price, us-east-1", 0.4616, "$/h", "Verified", "Holori, retrieved 5 Nov 2026: https://calculator.holori.com/aws/ec2/g6.xlarge/us-east-1", "Agreed"),
    ("TH-22", "AWS g6.xlarge on-demand price, us-east-1", 0.8048, "$/h", "Verified", "Holori, retrieved 5 Nov 2026 (same page)", "Agreed"),
    ("TH-23", "Per-job cost cap before confirmation", 0.10, "$", "Proposed", "Claude proposal", "Proposed"),
    ("TH-24", "Minimum supported GPU VRAM", 8, "GB", "Proposed", "Pending your GPU model", "Proposed"),
    ("TH-25", "Fisheye / spherical image aspect", "1:1 / 2:1", "", "Verified", "PhotoPanel.java:829–836", "Agreed"),
    ("TH-26", "Idle time before GPU workers scale to zero", 10, "min", "Proposed", "Claude proposal", "Proposed"),
    ("TH-27", "Budget alarm level", 0.8, "of monthly budget", "Proposed", "Claude proposal", "Proposed"),
    ("TH-28", "Account-data deletion completed within", 24, "h", "Proposed", "Claude proposal", "Proposed"),
    ("TH-29", "Assumed GPU time per cloud image", 120, "s", "Measured", "Placeholder until Phase 0 benchmark", "Proposed"),
    ("TH-30", "GPU cost per image, on demand (derived)", None, "$", "Derived", "Formula: TH-29 × TH-22 / 3600", "Agreed"),
]
ws = wb.create_sheet("Thresholds")
table(ws, ["ID", "Parameter", "Value", "Unit", "Basis", "Source", "Status", "Notes"],
      [list(r) + [""] for r in th_rows], [9, 46, 12, 14, 11, 62, 11, 30], input_cols=(3, 7, 8))
idx = {r[0]: i + 2 for i, r in enumerate(th_rows)}
ws[f"C{idx['TH-20']}"] = f"=C{idx['TH-29']}*C{idx['TH-21']}/3600"
ws[f"C{idx['TH-30']}"] = f"=C{idx['TH-29']}*C{idx['TH-22']}/3600"
for key in ("TH-20", "TH-30"):
    c = ws[f"C{idx[key]}"]
    c.fill, c.font, c.number_format = PatternFill(fill_type=None), BODY, "$0.0000"
for key in ("TH-21", "TH-22", "TH-23"):
    ws[f"C{idx[key]}"].number_format = "$0.0000"
ws[f"C{idx['TH-27']}"].number_format = "0%"
dropdown(ws, "E", ["Verified", "Proposed", "Derived", "Measured"], ws.max_row)
dropdown(ws, "G", ["Proposed", "Agreed", "Changed", "Dropped"], ws.max_row)
TH_LAST = ws.max_row

# ---------------- Use Cases ----------------
uc = [
    ("UC-01", "P0", "Reviewer", "Baseline benchmark", "As the reviewer, I want SunFlow and YafaRay timings on the golden scenes so that GPU targets are set from real numbers.", "Phase 0 starts", "Render golden scenes at 360/720/1024 px on SunFlow level 3, level 4 and YafaRay; record time, CPU, RAM.", "Must"),
    ("UC-02", "P0", "Developer", "Prove LuxCore on the target GPU", "As the developer, I want to render an exported scene with pyluxcore on CUDA/OptiX so that the engine choice is confirmed on this hardware.", "Engine gate", "Export example home; render with pyluxcore on GPU and CPU; log device, VRAM, times.", "Must"),
    ("UC-03", "P1", "Designer", "Install the plugin", "As a designer, I want to install one .sh3p file so that a GPU photo command appears in SH3D.", "Double-click .sh3p or copy to plugins folder", "Install; restart SH3D; find the command in the Tools menu.", "Must"),
    ("UC-04", "P1", "Designer", "Detect the GPU", "As a designer, I want to see which GPU will render, or why none can, so that I know what to expect.", "Open the GPU photo dialog", "Plugin starts the sidecar; sidecar reports devices; dialog shows GPU, VRAM, driver, engine version or a reason and fallback.", "Must"),
    ("UC-05", "P1", "Designer", "Render a still from the current camera", "As a designer, I want to render the current view at a chosen size so that I get a photoreal image of my home.", "Click Render", "Snapshot home; export scene; sidecar renders; image appears.", "Must"),
    ("UC-06", "P1", "Designer", "Watch progress", "As a designer, I want a live preview with progress so that I can judge the image before it finishes.", "Render running", "Preview refreshes; progress % and elapsed time shown.", "Must"),
    ("UC-07", "P1", "Designer", "Stop a render", "As a designer, I want to stop a render at any time so that I can change the view without waiting.", "Click Stop", "Sidecar halts; last preview kept; GPU memory released.", "Must"),
    ("UC-08", "P1", "Designer", "Save the image", "As a designer, I want to save the result as PNG or JPEG so that I can share it.", "Click Save", "Choose file and format; full-resolution file written.", "Must"),
    ("UC-09", "P1", "Designer", "Survive renderer failures", "As a designer, I want SH3D to keep running if the renderer crashes or runs out of VRAM so that I never lose my work.", "Sidecar crash or GPU out-of-memory", "Plugin detects exit; shows reason; offers retry or fallback.", "Must"),
    ("UC-10", "P1", "Developer", "Export the scene package", "As the developer, I want a .glb + SH3D_render JSON export so that the renderer and cloud worker get one validated input.", "Export command or every render", "Exporter walks the Java 3D graph, applies rules G1–G13, writes and validates files.", "Must"),
    ("UC-11", "P1", "Designer", "Furniture lights", "As a designer, I want lamps to light the room with their power and colour so that night scenes look right.", "Home contains lights", "Point lights and light-source shapes exported with calibrated power; off lights skipped.", "Must"),
    ("UC-12", "P2", "Designer", "Daylight from date, time and compass", "As a designer, I want the sun and sky to follow my compass, date and time so that daylight is realistic.", "Render by day or night", "Sun direction from compass; sky model; no sun at night; sky texture as environment.", "Must"),
    ("UC-13", "P2", "Designer", "Glass and transparency", "As a designer, I want windows and glass objects to let light through so that rooms are lit by daylight.", "Home has windows or glass", "Transparent materials → transmission with IOR; walls and rooms stay opaque.", "Must"),
    ("UC-14", "P2", "Designer", "Mirrors", "As a designer, I want mirrors to reflect so that bathrooms and wardrobes look real.", "Model has mirror shapes", "Shapes named sweethome3d_window_mirror… get a mirror material.", "Should"),
    ("UC-15", "P2", "Designer", "Textures and material finish", "As a designer, I want textures, glossiness and unlit materials to match what I set in SH3D so that the render reflects my choices.", "Home has textured or shiny materials", "UV scale/angle/offset preserved; shininess → roughness; unlit → flat/emissive.", "Must"),
    ("UC-16", "P2", "Designer", "Lens types", "As a designer, I want pinhole, normal (depth of field), fisheye and spherical lenses so that I can make close-ups and 360° panoramas.", "Choose lens in SH3D", "Camera exported with lens type, focus distance and aspect rules.", "Should"),
    ("UC-17", "P2", "Designer", "Aerial view", "As a designer, I want aerial renders without ceilings so that I can show the whole floor plan in 3D.", "Top camera selected", "Photo object rules: no ceilings, no dimension lines; sun-sky lighting.", "Must"),
    ("UC-18", "P2", "Designer", "Multi-level homes", "As a designer, I want only visible levels to render so that I can show one floor at a time.", "Home has several levels", "Hidden levels and their lights excluded.", "Must"),
    ("UC-19", "P2", "Designer", "Ceiling light option", "As a designer, I want the ceiling-light checkbox to add soft room lighting so that dark rooms are readable.", "Ceiling light enabled", "One soft area light per room with a visible ceiling.", "Could"),
    ("UC-20", "P2", "Designer", "Denoised result", "As a designer, I want a clean image without waiting for many samples so that renders finish faster.", "Render completes", "OIDN runs on the final frame; can be turned off.", "Must"),
    ("UC-21", "P3", "Designer", "Quality presets", "As a designer, I want Draft / Standard / High presets so that I can trade time for quality.", "Choose a preset", "Preset maps to halt time or sample count; High meets the speed target.", "Must"),
    ("UC-22", "P3", "Designer", "Large homes", "As a designer, I want big homes with many textures to render on my GPU so that size never blocks me.", "Scene near or above VRAM", "Texture downscale policy and out-of-core rendering; clear message if still too big.", "Should"),
    ("UC-23", "P3", "Designer", "Install and update the renderer", "As a designer, I want a simple installer for the GPU renderer on Windows and Linux so that setup takes minutes.", "First install or new version", "Installer places sidecar; plugin finds it and checks version.", "Must"),
    ("UC-24", "P2", "Reviewer", "Golden-scene regression", "As the reviewer, I want every change rendered against approved references so that quality never silently regresses.", "Pull request", "CI on a GPU runner renders golden scenes and compares them.", "Must"),
    ("UC-25", "P4", "Cloud designer", "Connect a cloud account", "As a designer without a GPU, I want to sign in from the plugin so that I can render in the cloud.", "Click Sign in", "Browser device-code sign-in; token stored in the OS keychain.", "Must"),
    ("UC-26", "P4", "Cloud designer", "One-click cloud render", "As a cloud designer, I want one button to send the current view to the cloud so that I get a GPU render without hardware.", "Click Render in cloud", "Export; presigned upload; job queued; same engine as local.", "Must"),
    ("UC-27", "P4", "Cloud designer", "Track and download cloud jobs", "As a cloud designer, I want job status and a download link so that I can collect results later.", "Job submitted", "Status in plugin and web; notification; signed download link.", "Must"),
    ("UC-28", "P4", "Cloud designer", "Cost visibility and caps", "As a cloud designer, I want to see estimated and actual cost per job so that spending stays predictable.", "Before and after a job", "Estimate shown; cap needs confirmation; actual GPU seconds and cost recorded.", "Should"),
    ("UC-29", "P4", "Operator", "Elastic, interruption-safe workers", "As the operator, I want workers to scale to zero and retry after spot interruptions so that cost stays low without failed jobs.", "Queue empty or spot reclaim", "Autoscaling to zero; retry policy; budget alarm.", "Must"),
    ("UC-30", "P4", "Operator", "Data retention and deletion", "As the operator, I want uploaded homes deleted on schedule or on request so that user data is not kept longer than needed.", "Retention period passes or user asks", "Lifecycle rules delete scenes; account-data deletion job.", "Must"),
]
ws = wb.create_sheet("Use Cases")
uc_rows = [list(r) + ["Proposed", None, ""] for r in uc]
table(ws, ["UC ID", "Phase", "Persona", "Title", "User story", "Trigger", "Main flow", "Priority", "Status", "AC count", "Notes"],
      uc_rows, [8, 7, 14, 28, 60, 26, 52, 9, 11, 9, 30], input_cols=(8, 9, 11))
UC_LAST = ws.max_row
for r in range(2, UC_LAST + 1):
    c = ws.cell(row=r, column=10, value=f"=COUNTIF('Acceptance Criteria'!$B$2:$B$500,A{r})")
    c.alignment = Alignment(horizontal="center", vertical="top")
ws.conditional_formatting.add(f"J2:J{UC_LAST}", FormulaRule(formula=["J2=0"], fill=PatternFill("solid", fgColor="F4CCCC")))
dropdown(ws, "H", ["Must", "Should", "Could", "Won't"], UC_LAST)
dropdown(ws, "I", ["Proposed", "Agreed", "Changed", "Dropped"], UC_LAST)

# ---------------- Acceptance Criteria ----------------
A = "Automated test"; G = "Golden image review"; B = "Benchmark"; M = "Manual"; I = "Inspection"
ac = [
    ("AC-01-1", "UC-01", "the golden scenes (SH3D example home + 3 of Suhayb's homes)", "each is rendered at 360, 720 and 1024 px with SunFlow level 3, level 4 and YafaRay", "render time, CPU model, peak RAM and output image are recorded for every run", "", B, "benchmark CSV + images", "P0"),
    ("AC-02-1", "UC-02", "the example home exported to the scene contract", "it is rendered with pyluxcore using CUDA/OptiX", "an image is produced and the log shows GPU name, VRAM used and render time", "TH-24", B, "log + PNG", "P0"),
    ("AC-02-2", "UC-02", "the same scene and sample count", "it is rendered on GPU and on CPU", "the GPU/CPU speed-up is reported and the two images agree visually", "", B, "comparison sheet", "P0"),
    ("AC-03-1", "UC-03", "SH3D 7.6.1 and the version Suhayb runs", "the .sh3p is installed and SH3D restarts", "a “GPU Photo…” command appears in the Tools menu", "", M, "screenshots", "P1"),
    ("AC-03-2", "UC-03", "the plugin's ApplicationPlugin.properties", "it is loaded by SH3D 7.6.1", "it is not silently ignored: applicationMinimumVersion is at most the threshold", "TH-01", A, "unit test on properties", "P1"),
    ("AC-04-1", "UC-04", "a supported NVIDIA GPU and driver", "the GPU photo dialog opens", "GPU name, VRAM, driver and engine version are shown within the threshold", "TH-02", A, "timed test log", "P1"),
    ("AC-04-2", "UC-04", "no supported GPU, or a missing driver", "the dialog opens", "a plain message names the cause and offers SunFlow (and cloud from P4); GPU render is disabled", "", M, "screenshots", "P1"),
    ("AC-04-3", "UC-04", "a first run on a new machine", "GPU kernels are prepared", "a “Preparing GPU” status with elapsed time is shown, it finishes within the threshold, and later runs reuse the cache", "TH-03", B, "timed log, first vs second run", "P1"),
    ("AC-05-1", "UC-05", "an open home and a chosen size", "the user renders", "the image has exactly the requested width × height, with fisheye and spherical aspect rules applied", "TH-25", A, "unit test", "P1"),
    ("AC-05-2", "UC-05", "the same camera and size", "the GPU image is overlaid on SH3D's 3D view image", "wall and furniture edges align within the threshold", "TH-09", G, "overlay images", "P1"),
    ("AC-05-3", "UC-05", "the user edits the home while a render runs", "the render continues", "it uses the snapshot taken at start and the SH3D window stays responsive", "", M, "screen recording", "P1"),
    ("AC-06-1", "UC-06", "a render in progress", "time passes", "the preview refreshes at least once per threshold interval and shows progress % and elapsed time", "TH-04", A, "timed test log", "P1"),
    ("AC-07-1", "UC-07", "a render in progress", "the user clicks Stop", "rendering halts within the threshold, the last preview stays visible and GPU memory is released", "TH-05", A, "timed test log + nvidia-smi", "P1"),
    ("AC-08-1", "UC-08", "a finished render", "the user saves as PNG or JPEG", "the file has the full rendered resolution and opens in a standard viewer", "", M, "saved files", "P1"),
    ("AC-09-1", "UC-09", "a render in progress", "the sidecar process is killed", "SH3D shows an error within the threshold, stays usable, and the open home is unchanged", "TH-06", A, "fault-injection test", "P1"),
    ("AC-09-2", "UC-09", "a scene larger than available VRAM", "it is rendered", "the user gets a clear out-of-memory message or an out-of-core render; SH3D never crashes", "TH-24", A, "fault-injection test", "P1"),
    ("AC-10-1", "UC-10", "any golden scene", "it is exported", "the .glb has no more validator errors than the threshold and the JSON validates against sh3d_render.schema.json", "TH-14", A, "CI validation report", "P1"),
    ("AC-10-2", "UC-10", "an export of each golden scene", "the files are inspected by tests", "units are metres, Z-up, and geometry rules G1, G3, G5–G8 hold (see Render Rules)", "", A, "exporter unit tests", "P1"),
    ("AC-11-1", "UC-11", "a light switched off or at power 0", "the scene is rendered", "its contribution is indistinguishable from a render without that light", "TH-13", G, "A/B images", "P1"),
    ("AC-11-2", "UC-11", "a lamp with light-source shapes", "it is rendered", "only the listed light-source materials emit light (rule G10)", "", G, "golden image", "P2"),
    ("AC-11-3", "UC-11", "two identical lights at power P and 2P with different colours", "they are rendered", "brightness ordering and hue follow the calibration table in the scene contract", "", G, "calibration scene", "P2"),
    ("AC-12-1", "UC-12", "a compass orientation, date and time", "the home is rendered by day", "shadow direction matches the computed sun azimuth within the threshold", "TH-10", A, "shadow-angle test scene", "P2"),
    ("AC-12-2", "UC-12", "a time when the sun elevation is below the threshold", "the home is rendered", "there is no sun light; only artificial lights and sky contribute", "TH-11", A, "night test scene", "P2"),
    ("AC-12-3", "UC-12", "a virtual visit with a sky texture", "the home is rendered", "the sky appears as the background and lights the scene with no seam at the horizon (rule G11)", "", G, "golden image", "P2"),
    ("AC-13-1", "UC-13", "windows and transparent objects", "the home is rendered by day", "light passes through them using transmission, with IOR from the model or the default", "TH-12", G, "golden image", "P2"),
    ("AC-13-2", "UC-13", "walls or rooms with transparency set", "they are rendered", "they stay opaque (rule G4)", "", A, "exporter unit test", "P2"),
    ("AC-13-3", "UC-13", "textures with transparency (e.g. plants, curtains)", "they are rendered", "transparent texture areas show what is behind them", "", G, "golden image", "P2"),
    ("AC-14-1", "UC-14", "a model with shapes named sweethome3d_window_mirror…", "it is rendered", "those shapes reflect the room like a mirror (rule G9)", "", G, "golden image", "P2"),
    ("AC-15-1", "UC-15", "a checker-textured floor with scale, angle and offset", "it is rendered", "the pattern aligns with SH3D's 3D view within the threshold", "TH-09", G, "overlay images", "P2"),
    ("AC-15-2", "UC-15", "materials with shininess above 1 and matte materials", "they are rendered", "shiny ones show highlights with roughness mapped per the scene contract; matte ones show none", "", G, "material test scene", "P2"),
    ("AC-15-3", "UC-15", "materials with lighting disabled", "they are rendered", "they appear as flat colour, unaffected by scene lights", "", G, "material test scene", "P2"),
    ("AC-16-1", "UC-16", "the Normal lens", "the home is rendered", "depth of field uses focus distance 250 cm and lens radius 1 unless overridden", "", G, "golden image", "P2"),
    ("AC-16-2", "UC-16", "the Spherical lens", "the home is rendered", "a 2:1 equirectangular image with level horizon is produced and opens as a 360° panorama", "TH-25", A, "panorama viewer check", "P2"),
    ("AC-17-1", "UC-17", "the aerial (top) camera", "the home is rendered", "rooms have no ceilings, dimension lines are absent and sun-sky lights the scene (rule G2)", "", G, "golden image", "P2"),
    ("AC-18-1", "UC-18", "a multi-level home with one level hidden", "it is rendered", "objects and lights of hidden levels do not appear", "", A, "exporter unit test", "P2"),
    ("AC-19-1", "UC-19", "the ceiling-light option on, then off", "the home is rendered", "each room with a visible ceiling gets one soft light when on, none when off", "", G, "A/B images", "P2"),
    ("AC-20-1", "UC-20", "the High preset", "a render completes", "OIDN denoising is applied by default and can be turned off; the denoised image meets the similarity threshold against a 4× sample reference", "TH-13", B, "denoise comparison", "P2"),
    ("AC-21-1", "UC-21", "Draft, Standard and High presets", "each is chosen", "it maps to a fixed halt time or sample count documented in the scene contract", "", I, "scene-contract review", "P3"),
    ("AC-21-2", "UC-21", "the example home at 1024×1024 on High", "it is rendered on Suhayb's GPU", "GPU time is at most TH-08 and at least the TH-07 speed-up over SunFlow level 4 on the same machine", "TH-07", B, "benchmark report", "P3"),
    ("AC-22-1", "UC-22", "a home whose textures exceed VRAM", "it is rendered", "the texture policy keeps it within VRAM and logs the downscale applied", "TH-24", B, "benchmark report", "P3"),
    ("AC-23-1", "UC-23", "clean Windows 11 and Ubuntu LTS machines with an NVIDIA driver", "the renderer installer runs", "the sidecar installs without extra admin steps and the plugin finds it", "", M, "install checklist", "P3"),
    ("AC-23-2", "UC-23", "a plugin and sidecar of different versions", "the plugin starts", "it detects the mismatch and tells the user how to update", "", A, "version test", "P3"),
    ("AC-24-1", "UC-24", "approved reference renders", "CI runs on a GPU runner for a pull request", "each golden scene meets the similarity threshold, or the PR fails with diff images attached", "TH-13", A, "CI report", "P2"),
    ("AC-25-1", "UC-25", "the plugin", "the user signs in", "browser device-code sign-in completes and the token is stored in the OS keychain, never in .sh3d or plain files", "", I, "security review", "P4"),
    ("AC-26-1", "UC-26", "a signed-in user", "“Render in cloud” is clicked", "the job is accepted within the threshold and the upload resumes after a dropped connection", "TH-15", A, "API test", "P4"),
    ("AC-26-2", "UC-26", "the same scene and preset", "it is rendered locally and in the cloud", "the two images meet the similarity threshold", "TH-13", A, "image comparison", "P4"),
    ("AC-27-1", "UC-27", "a submitted job", "it moves through queued, rendering, done or failed", "status shows in the plugin and on the web, and the result downloads via a signed link valid for the threshold", "TH-19", A, "API test", "P4"),
    ("AC-27-2", "UC-27", "an empty queue (cold start)", "a job is submitted", "end-to-end overhead beyond GPU time is within the threshold", "TH-16", B, "load test", "P4"),
    ("AC-28-1", "UC-28", "a job about to be submitted", "its estimate exceeds the cap", "the user must confirm before it runs", "TH-23", A, "API test", "P4"),
    ("AC-28-2", "UC-28", "a finished job", "billing is recorded", "GPU seconds and cost (seconds × hourly rate / 3600) are stored per job", "TH-20", A, "billing test", "P4"),
    ("AC-29-1", "UC-29", "no jobs for the idle threshold", "the autoscaler runs", "GPU worker count is 0", "TH-26", A, "infra test", "P4"),
    ("AC-29-2", "UC-29", "a spot interruption mid-render", "it happens", "the job retries automatically up to the threshold, then fails with credits returned", "TH-17", A, "chaos test", "P4"),
    ("AC-29-3", "UC-29", "a monthly budget", "spend reaches the alarm level", "the owner is alerted", "TH-27", A, "budget alarm test", "P4"),
    ("AC-30-1", "UC-30", "uploaded scenes", "the retention period passes", "scenes and textures are deleted automatically", "TH-18", A, "lifecycle test", "P4"),
    ("AC-30-2", "UC-30", "a user's deletion request", "it is submitted", "all their scenes and results are deleted within the threshold", "TH-28", A, "deletion test", "P4"),
]
ws = wb.create_sheet("Acceptance Criteria")
ac_rows = [[a[0], a[1], None, a[2], a[3], a[4], a[5], None, a[6], a[7], a[8], "Proposed", ""] for a in ac]
table(ws, ["AC ID", "UC ID", "Use case", "Given", "When", "Then", "Threshold ID", "Threshold", "Verification", "Evidence", "Gate", "Status", "Notes"],
      ac_rows, [9, 8, 26, 36, 34, 52, 10, 16, 17, 22, 7, 11, 30], input_cols=(12, 13))
AC_LAST = ws.max_row
for r in range(2, AC_LAST + 1):
    ws.cell(row=r, column=3, value=f"=IFERROR(INDEX('Use Cases'!$D$2:$D${UC_LAST},MATCH(B{r},'Use Cases'!$A$2:$A${UC_LAST},0)),\"?\")")
    ws.cell(row=r, column=8, value=(f"=IF(G{r}=\"\",\"\",IFERROR(INDEX(Thresholds!$C$2:$C${TH_LAST},MATCH(G{r},Thresholds!$A$2:$A${TH_LAST},0))"
                                    f"&\" \"&INDEX(Thresholds!$D$2:$D${TH_LAST},MATCH(G{r},Thresholds!$A$2:$A${TH_LAST},0)),\"?\"))"))
dropdown(ws, "I", [A, G, B, M, I], AC_LAST)
dropdown(ws, "K", ["P0", "P1", "P2", "P3", "P4"], AC_LAST)
dropdown(ws, "L", ["Proposed", "Agreed", "Changed", "Dropped"], AC_LAST)

# ---------------- Render Rules ----------------
rules = [
    ("G1", "No subdivision under lights", "PR:221–223, 265", "subpartSizeUnderLight set to 0 while exporting", "Keep", "AC-10-2"),
    ("G2", "Photo object factory", "APR:534–549", "Aerial camera: no ceilings; no dimension lines; drawing mode off", "Keep", "AC-17-1"),
    ("G3", "Ground", "PR:258–264", "1E7 cm ground lowered 0.1 cm below floors", "Keep (metres)", "AC-10-2"),
    ("G4", "Walls and rooms opaque", "PR:252, 264", "Transparency ignored for walls, rooms, ground", "Keep", "AC-13-2"),
    ("G5", "Skip hidden shapes", "PR:754–758", "Invisible and fully transparent shapes dropped unless light sources", "Keep", "AC-10-2"),
    ("G6", "De-duplicate triangles", "APR:456–505, PR:891", "Repeated and opposite-facing triangles removed", "Keep + two-sided flag", "AC-10-2"),
    ("G7", "Winding and normals", "APR:336–342, 389–394", "CULL_FRONT reverses winding; back-face normal flip honoured", "Keep", "AC-10-2"),
    ("G8", "Data guards", "PR:1228–1250", "NaN normals and UVs above 1E9 dropped", "Keep as validation", "AC-10-1"),
    ("G9", "Mirrors", "PR:797–800; ModelManager:139", "sweethome3d_window_mirror… shapes are mirrors", "Keep", "AC-14-1"),
    ("G10", "Light-source shapes", "PR:740–752", "lightSourceMaterialNames materials emit", "Keep", "AC-11-2"),
    ("G11", "Sky texture", "PR:267–299", "Sky image mirrored below horizon into a 2×-tall light map", "Keep idea; equirect env light", "AC-12-3"),
    ("G12", "Night threshold", "PR:525", "Sun only above −0.075 rad elevation", "Keep", "AC-12-2"),
    ("G13", "Lens and image shape", "PR:582–598; PhotoPanel:829–836", "Thin lens 250 cm / r 1; fisheye 1:1; spherical 2:1, pitch 0", "Keep", "AC-16-2"),
    ("T1", "Point lights", "PR:1420–1444", "5·P²/r² × colour × home light colour; r default 3.25 cm", "Replace (watts)", "AC-11-3"),
    ("T2", "Mesh lights", "PR:788–790 vs YR:1353", "32·P² SunFlow vs 10·P² YafaRay", "Replace", "AC-11-2"),
    ("T3", "Ceiling light option", "PR:302–356", "Sphere r 20 cm, 25 cm below ceiling, power √area/3", "Replace (area light)", "AC-19-1"),
    ("T4", "Sun", "PR:548–558 vs YR:636", "Sphere r 10,000 at 1E6; power 10/40 (YafaRay 20/40)", "Replace (sun + sky)", "AC-12-1"),
    ("T5", "Sky", "PR:268, 526–535", "Sun-sky, turbidity 6, aerial or no sky texture", "Replace (sky2)", "AC-17-1"),
    ("T6", "Global illumination", "PR:560–578", "Ambient occlusion by day in virtual visit; optional path 64", "Replace (path tracing)", "AC-21-2"),
    ("T7", "Ray depths", "PR:440–442", "Diffuse 1, reflection 4, refraction 16", "Replace", "AC-13-1"),
    ("T8", "Shininess", "PR:677–688, 1316–1335, 1371–1386", "shiny_diffuse or uber silk shader", "Replace (roughness)", "AC-15-2"),
    ("T9", "Glass", "PR:1343–1368", "Glass shader; IOR from MTL or 1.55", "Replace (transmission)", "AC-13-1"),
    ("T10", "Texture opacity", "PR:1291–1310", "Transparency baked into PNG alpha", "Replace (opacity)", "AC-13-3"),
    ("T11", "Unlit materials", "PR:1388–1400", "constant shader", "Replace (unlit/emissive)", "AC-15-3"),
    ("T12", "Sampling", "PhotoRenderer.properties; PR:455–456, 635–642", "AA, filter, 64 px spiral buckets", "Drop (samples/halt)", "AC-21-1"),
    ("D1", "2D lines", "PR:1196–1203", "Rendered as 0.15-wide hair", "Drop for v1", ""),
]
ws = wb.create_sheet("Render Rules")
rr_rows = [list(r) + [None] for r in rules]
table(ws, ["Rule", "Name", "Where (7.6.1)", "What SH3D does", "GPU path", "Tested by", "AC exists?"],
      rr_rows, [7, 26, 30, 52, 26, 11, 11])
RR_LAST = ws.max_row
for r in range(2, RR_LAST + 1):
    ws.cell(row=r, column=7, value=f"=IF(F{r}=\"\",\"n/a\",IF(COUNTIF('Acceptance Criteria'!$A$2:$A${AC_LAST},F{r})>0,\"Yes\",\"MISSING\"))")
ws.conditional_formatting.add(f"G2:G{RR_LAST}", FormulaRule(formula=['G2="MISSING"'], fill=PatternFill("solid", fgColor="F4CCCC")))

# ---------------- Summary ----------------
ws = wb.create_sheet("Summary")
headers = ["Phase", "Use cases", "Must use cases", "Acceptance criteria", "AC Agreed", "AC Agreed %", "Use cases without AC"]
ws.append(headers)
for c in range(1, len(headers) + 1):
    cell = ws.cell(row=1, column=c)
    cell.font, cell.fill, cell.alignment, cell.border = HDR_FONT, HDR_FILL, WRAP, BORDER
phases = ["P0", "P1", "P2", "P3", "P4"]
for i, p in enumerate(phases, 2):
    ws.cell(row=i, column=1, value=p)
    ws.cell(row=i, column=2, value=f"=COUNTIF('Use Cases'!$B$2:$B${UC_LAST},A{i})")
    ws.cell(row=i, column=3, value=f"=COUNTIFS('Use Cases'!$B$2:$B${UC_LAST},A{i},'Use Cases'!$H$2:$H${UC_LAST},\"Must\")")
    ws.cell(row=i, column=4, value=f"=COUNTIF('Acceptance Criteria'!$K$2:$K${AC_LAST},A{i})")
    ws.cell(row=i, column=5, value=f"=COUNTIFS('Acceptance Criteria'!$K$2:$K${AC_LAST},A{i},'Acceptance Criteria'!$L$2:$L${AC_LAST},\"Agreed\")")
    ws.cell(row=i, column=6, value=f"=IF(D{i}=0,0,E{i}/D{i})")
    ws.cell(row=i, column=7, value=f"=COUNTIFS('Use Cases'!$B$2:$B${UC_LAST},A{i},'Use Cases'!$J$2:$J${UC_LAST},0)")
tr = len(phases) + 2
ws.cell(row=tr, column=1, value="Total")
for col in range(2, 8):
    L = get_column_letter(col)
    if col == 6:
        ws.cell(row=tr, column=col, value=f"=IF(D{tr}=0,0,E{tr}/D{tr})")
    else:
        ws.cell(row=tr, column=col, value=f"=SUM({L}2:{L}{tr-1})")
for row in ws.iter_rows(min_row=2, max_row=tr, max_col=7):
    for cell in row:
        cell.font, cell.border = BODY, BORDER
        if cell.column == 6:
            cell.number_format = "0%"
for cell in ws[tr]:
    cell.font = BOLD

r0 = tr + 2
ws.cell(row=r0, column=1, value="Thresholds by basis").font = BOLD
for j, basis in enumerate(["Verified", "Proposed", "Derived", "Measured"]):
    ws.cell(row=r0 + 1 + j, column=1, value=basis).font = BODY
    ws.cell(row=r0 + 1 + j, column=2, value=f"=COUNTIF(Thresholds!$E$2:$E${TH_LAST},A{r0+1+j})").font = BODY
r1 = r0 + 6
ws.cell(row=r1, column=1, value="Render rules without a test").font = BOLD
ws.cell(row=r1, column=2, value=f"=COUNTIF('Render Rules'!$G$2:$G${RR_LAST},\"MISSING\")").font = BODY
ws.cell(row=r1 + 1, column=1, value="Use cases still Proposed").font = BOLD
ws.cell(row=r1 + 1, column=2, value=f"=COUNTIF('Use Cases'!$I$2:$I${UC_LAST},\"Proposed\")").font = BODY
for col, w in zip("ABCDEFG", [30, 12, 15, 19, 12, 13, 21]):
    ws.column_dimensions[col].width = w

wb.move_sheet("Summary", offset=-(len(wb.sheetnames) - 2))
wb.save(OUT)
print(len(uc), "use cases,", len(ac), "criteria,", len(th_rows), "thresholds,", len(rules), "rules")
