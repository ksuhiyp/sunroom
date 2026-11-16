# Requirements (generated)

Generated from `SH3D-GPU-Render-Requirements.xlsx` by `xlsx_to_md.py`. Do not edit by hand:
edit the workbook, then rerun the script.

## Use Cases

| UC ID | Phase | Persona | Title | User story | Trigger | Main flow | Priority | Status | AC count | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| UC-01 | P0 | Reviewer | Baseline benchmark | As the reviewer, I want SunFlow and YafaRay timings on the golden scenes so that GPU targets are set from real numbers. | Phase 0 starts | Render golden scenes at 360/720/1024 px on SunFlow level 3, level 4 and YafaRay; record time, CPU, RAM. | Must | Proposed | 1 |  |
| UC-02 | P0 | Developer | Prove LuxCore on the target GPU | As the developer, I want to render an exported scene with pyluxcore on CUDA/OptiX so that the engine choice is confirmed on this hardware. | Engine gate | Export example home; render with pyluxcore on GPU and CPU; log device, VRAM, times. | Must | Proposed | 2 |  |
| UC-03 | P1 | Designer | Install the plugin | As a designer, I want to install one .sh3p file so that a GPU photo command appears in SH3D. | Double-click .sh3p or copy to plugins folder | Install; restart SH3D; find the command in the Tools menu. | Must | Proposed | 2 |  |
| UC-04 | P1 | Designer | Detect the GPU | As a designer, I want to see which GPU will render, or why none can, so that I know what to expect. | Open the GPU photo dialog | Plugin starts the sidecar; sidecar reports devices; dialog shows GPU, VRAM, driver, engine version or a reason and fallback. | Must | Proposed | 3 |  |
| UC-05 | P1 | Designer | Render a still from the current camera | As a designer, I want to render the current view at a chosen size so that I get a photoreal image of my home. | Click Render | Snapshot home; export scene; sidecar renders; image appears. | Must | Proposed | 3 |  |
| UC-06 | P1 | Designer | Watch progress | As a designer, I want a live preview with progress so that I can judge the image before it finishes. | Render running | Preview refreshes; progress % and elapsed time shown. | Must | Proposed | 1 |  |
| UC-07 | P1 | Designer | Stop a render | As a designer, I want to stop a render at any time so that I can change the view without waiting. | Click Stop | Sidecar halts; last preview kept; GPU memory released. | Must | Proposed | 1 |  |
| UC-08 | P1 | Designer | Save the image | As a designer, I want to save the result as PNG or JPEG so that I can share it. | Click Save | Choose file and format; full-resolution file written. | Must | Proposed | 1 |  |
| UC-09 | P1 | Designer | Survive renderer failures | As a designer, I want SH3D to keep running if the renderer crashes or runs out of VRAM so that I never lose my work. | Sidecar crash or GPU out-of-memory | Plugin detects exit; shows reason; offers retry or fallback. | Must | Proposed | 2 |  |
| UC-10 | P1 | Developer | Export the scene package | As the developer, I want a .glb + SH3D_render JSON export so that the renderer and cloud worker get one validated input. | Export command or every render | Exporter walks the Java 3D graph, applies rules G1–G13, writes and validates files. | Must | Proposed | 2 |  |
| UC-11 | P1 | Designer | Furniture lights | As a designer, I want lamps to light the room with their power and colour so that night scenes look right. | Home contains lights | Point lights and light-source shapes exported with calibrated power; off lights skipped. | Must | Proposed | 3 |  |
| UC-12 | P2 | Designer | Daylight from date, time and compass | As a designer, I want the sun and sky to follow my compass, date and time so that daylight is realistic. | Render by day or night | Sun direction from compass; sky model; no sun at night; sky texture as environment. | Must | Proposed | 3 |  |
| UC-13 | P2 | Designer | Glass and transparency | As a designer, I want windows and glass objects to let light through so that rooms are lit by daylight. | Home has windows or glass | Transparent materials → transmission with IOR; walls and rooms stay opaque. | Must | Proposed | 3 |  |
| UC-14 | P2 | Designer | Mirrors | As a designer, I want mirrors to reflect so that bathrooms and wardrobes look real. | Model has mirror shapes | Shapes named sweethome3d_window_mirror… get a mirror material. | Should | Proposed | 1 |  |
| UC-15 | P2 | Designer | Textures and material finish | As a designer, I want textures, glossiness and unlit materials to match what I set in SH3D so that the render reflects my choices. | Home has textured or shiny materials | UV scale/angle/offset preserved; shininess → roughness; unlit → flat/emissive. | Must | Proposed | 3 |  |
| UC-16 | P2 | Designer | Lens types | As a designer, I want pinhole, normal (depth of field), fisheye and spherical lenses so that I can make close-ups and 360° panoramas. | Choose lens in SH3D | Camera exported with lens type, focus distance and aspect rules. | Should | Proposed | 2 |  |
| UC-17 | P2 | Designer | Aerial view | As a designer, I want aerial renders without ceilings so that I can show the whole floor plan in 3D. | Top camera selected | Photo object rules: no ceilings, no dimension lines; sun-sky lighting. | Must | Proposed | 1 |  |
| UC-18 | P2 | Designer | Multi-level homes | As a designer, I want only visible levels to render so that I can show one floor at a time. | Home has several levels | Hidden levels and their lights excluded. | Must | Proposed | 1 |  |
| UC-19 | P2 | Designer | Ceiling light option | As a designer, I want the ceiling-light checkbox to add soft room lighting so that dark rooms are readable. | Ceiling light enabled | One soft area light per room with a visible ceiling. | Could | Proposed | 1 |  |
| UC-20 | P2 | Designer | Denoised result | As a designer, I want a clean image without waiting for many samples so that renders finish faster. | Render completes | OIDN runs on the final frame; can be turned off. | Must | Proposed | 1 |  |
| UC-21 | P3 | Designer | Quality presets | As a designer, I want Draft / Standard / High presets so that I can trade time for quality. | Choose a preset | Preset maps to halt time or sample count; High meets the speed target. | Must | Proposed | 2 |  |
| UC-22 | P3 | Designer | Large homes | As a designer, I want big homes with many textures to render on my GPU so that size never blocks me. | Scene near or above VRAM | Texture downscale policy and out-of-core rendering; clear message if still too big. | Should | Proposed | 1 |  |
| UC-23 | P3 | Designer | Install and update the renderer | As a designer, I want a simple installer for the GPU renderer on Windows and Linux so that setup takes minutes. | First install or new version | Installer places sidecar; plugin finds it and checks version. | Must | Proposed | 2 |  |
| UC-24 | P2 | Reviewer | Golden-scene regression | As the reviewer, I want every change rendered against approved references so that quality never silently regresses. | Pull request | CI on a GPU runner renders golden scenes and compares them. | Must | Proposed | 1 |  |
| UC-25 | P4 | Cloud designer | Connect a cloud account | As a designer without a GPU, I want to sign in from the plugin so that I can render in the cloud. | Click Sign in | Browser device-code sign-in; token stored in the OS keychain. | Must | Proposed | 1 |  |
| UC-26 | P4 | Cloud designer | One-click cloud render | As a cloud designer, I want one button to send the current view to the cloud so that I get a GPU render without hardware. | Click Render in cloud | Export; presigned upload; job queued; same engine as local. | Must | Proposed | 2 |  |
| UC-27 | P4 | Cloud designer | Track and download cloud jobs | As a cloud designer, I want job status and a download link so that I can collect results later. | Job submitted | Status in plugin and web; notification; signed download link. | Must | Proposed | 2 |  |
| UC-28 | P4 | Cloud designer | Cost visibility and caps | As a cloud designer, I want to see estimated and actual cost per job so that spending stays predictable. | Before and after a job | Estimate shown; cap needs confirmation; actual GPU seconds and cost recorded. | Should | Proposed | 2 |  |
| UC-29 | P4 | Operator | Elastic, interruption-safe workers | As the operator, I want workers to scale to zero and retry after spot interruptions so that cost stays low without failed jobs. | Queue empty or spot reclaim | Autoscaling to zero; retry policy; budget alarm. | Must | Proposed | 3 |  |
| UC-30 | P4 | Operator | Data retention and deletion | As the operator, I want uploaded homes deleted on schedule or on request so that user data is not kept longer than needed. | Retention period passes or user asks | Lifecycle rules delete scenes; account-data deletion job. | Must | Proposed | 2 |  |

## Acceptance Criteria

| AC ID | UC ID | Use case | Given | When | Then | Threshold ID | Threshold | Verification | Evidence | Gate | Status | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| AC-01-1 | UC-01 | Baseline benchmark | the golden scenes (SH3D example home + 3 of Suhayb's homes) | each is rendered at 360, 720 and 1024 px with SunFlow level 3, level 4 and YafaRay | render time, CPU model, peak RAM and output image are recorded for every run |  |  | Benchmark | benchmark CSV + images | P0 | Proposed |  |
| AC-02-1 | UC-02 | Prove LuxCore on the target GPU | the example home exported to the scene contract | it is rendered with pyluxcore using CUDA/OptiX | an image is produced and the log shows GPU name, VRAM used and render time | TH-24 | 8 GB | Benchmark | log + PNG | P0 | Proposed |  |
| AC-02-2 | UC-02 | Prove LuxCore on the target GPU | the same scene and sample count | it is rendered on GPU and on CPU | the GPU/CPU speed-up is reported and the two images agree visually |  |  | Benchmark | comparison sheet | P0 | Proposed |  |
| AC-03-1 | UC-03 | Install the plugin | SH3D 7.6.1 and the version Suhayb runs | the .sh3p is installed and SH3D restarts | a “GPU Photo…” command appears in the Tools menu |  |  | Manual | screenshots | P1 | Proposed |  |
| AC-03-2 | UC-03 | Install the plugin | the plugin's ApplicationPlugin.properties | it is loaded by SH3D 7.6.1 | it is not silently ignored: applicationMinimumVersion is at most the threshold | TH-01 | 7.4 version | Automated test | unit test on properties | P1 | Proposed |  |
| AC-04-1 | UC-04 | Detect the GPU | a supported NVIDIA GPU and driver | the GPU photo dialog opens | GPU name, VRAM, driver and engine version are shown within the threshold | TH-02 | 5 s | Automated test | timed test log | P1 | Proposed |  |
| AC-04-2 | UC-04 | Detect the GPU | no supported GPU, or a missing driver | the dialog opens | a plain message names the cause and offers SunFlow (and cloud from P4); GPU render is disabled |  |  | Manual | screenshots | P1 | Proposed |  |
| AC-04-3 | UC-04 | Detect the GPU | a first run on a new machine | GPU kernels are prepared | a “Preparing GPU” status with elapsed time is shown, it finishes within the threshold, and later runs reuse the cache | TH-03 | 10 min | Benchmark | timed log, first vs second run | P1 | Proposed |  |
| AC-05-1 | UC-05 | Render a still from the current camera | an open home and a chosen size | the user renders | the image has exactly the requested width × height, with fisheye and spherical aspect rules applied | TH-25 | 1:1 / 2:1  | Automated test | unit test | P1 | Proposed |  |
| AC-05-2 | UC-05 | Render a still from the current camera | the same camera and size | the GPU image is overlaid on SH3D's 3D view image | wall and furniture edges align within the threshold | TH-09 | 2 px | Golden image review | overlay images | P1 | Proposed |  |
| AC-05-3 | UC-05 | Render a still from the current camera | the user edits the home while a render runs | the render continues | it uses the snapshot taken at start and the SH3D window stays responsive |  |  | Manual | screen recording | P1 | Proposed |  |
| AC-06-1 | UC-06 | Watch progress | a render in progress | time passes | the preview refreshes at least once per threshold interval and shows progress % and elapsed time | TH-04 | 1 s | Automated test | timed test log | P1 | Proposed |  |
| AC-07-1 | UC-07 | Stop a render | a render in progress | the user clicks Stop | rendering halts within the threshold, the last preview stays visible and GPU memory is released | TH-05 | 2 s | Automated test | timed test log + nvidia-smi | P1 | Proposed |  |
| AC-08-1 | UC-08 | Save the image | a finished render | the user saves as PNG or JPEG | the file has the full rendered resolution and opens in a standard viewer |  |  | Manual | saved files | P1 | Proposed |  |
| AC-09-1 | UC-09 | Survive renderer failures | a render in progress | the sidecar process is killed | SH3D shows an error within the threshold, stays usable, and the open home is unchanged | TH-06 | 2 s | Automated test | fault-injection test | P1 | Proposed |  |
| AC-09-2 | UC-09 | Survive renderer failures | a scene larger than available VRAM | it is rendered | the user gets a clear out-of-memory message or an out-of-core render; SH3D never crashes | TH-24 | 8 GB | Automated test | fault-injection test | P1 | Proposed |  |
| AC-10-1 | UC-10 | Export the scene package | any golden scene | it is exported | the .glb has no more validator errors than the threshold and the JSON validates against sh3d_render.schema.json | TH-14 | 0 errors | Automated test | CI validation report | P1 | Proposed |  |
| AC-10-2 | UC-10 | Export the scene package | an export of each golden scene | the files are inspected by tests | units are metres, Z-up, and geometry rules G1, G3, G5–G8 hold (see Render Rules) |  |  | Automated test | exporter unit tests | P1 | Proposed |  |
| AC-11-1 | UC-11 | Furniture lights | a light switched off or at power 0 | the scene is rendered | its contribution is indistinguishable from a render without that light | TH-13 | 0.98  | Golden image review | A/B images | P1 | Proposed |  |
| AC-11-2 | UC-11 | Furniture lights | a lamp with light-source shapes | it is rendered | only the listed light-source materials emit light (rule G10) |  |  | Golden image review | golden image | P2 | Proposed |  |
| AC-11-3 | UC-11 | Furniture lights | two identical lights at power P and 2P with different colours | they are rendered | brightness ordering and hue follow the calibration table in the scene contract |  |  | Golden image review | calibration scene | P2 | Proposed |  |
| AC-12-1 | UC-12 | Daylight from date, time and compass | a compass orientation, date and time | the home is rendered by day | shadow direction matches the computed sun azimuth within the threshold | TH-10 | 2 ° | Automated test | shadow-angle test scene | P2 | Proposed |  |
| AC-12-2 | UC-12 | Daylight from date, time and compass | a time when the sun elevation is below the threshold | the home is rendered | there is no sun light; only artificial lights and sky contribute | TH-11 | -0.075 rad | Automated test | night test scene | P2 | Proposed |  |
| AC-12-3 | UC-12 | Daylight from date, time and compass | a virtual visit with a sky texture | the home is rendered | the sky appears as the background and lights the scene with no seam at the horizon (rule G11) |  |  | Golden image review | golden image | P2 | Proposed |  |
| AC-13-1 | UC-13 | Glass and transparency | windows and transparent objects | the home is rendered by day | light passes through them using transmission, with IOR from the model or the default | TH-12 | 1.55  | Golden image review | golden image | P2 | Proposed |  |
| AC-13-2 | UC-13 | Glass and transparency | walls or rooms with transparency set | they are rendered | they stay opaque (rule G4) |  |  | Automated test | exporter unit test | P2 | Proposed |  |
| AC-13-3 | UC-13 | Glass and transparency | textures with transparency (e.g. plants, curtains) | they are rendered | transparent texture areas show what is behind them |  |  | Golden image review | golden image | P2 | Proposed |  |
| AC-14-1 | UC-14 | Mirrors | a model with shapes named sweethome3d_window_mirror… | it is rendered | those shapes reflect the room like a mirror (rule G9) |  |  | Golden image review | golden image | P2 | Proposed |  |
| AC-15-1 | UC-15 | Textures and material finish | a checker-textured floor with scale, angle and offset | it is rendered | the pattern aligns with SH3D's 3D view within the threshold | TH-09 | 2 px | Golden image review | overlay images | P2 | Proposed |  |
| AC-15-2 | UC-15 | Textures and material finish | materials with shininess above 1 and matte materials | they are rendered | shiny ones show highlights with roughness mapped per the scene contract; matte ones show none |  |  | Golden image review | material test scene | P2 | Proposed |  |
| AC-15-3 | UC-15 | Textures and material finish | materials with lighting disabled | they are rendered | they appear as flat colour, unaffected by scene lights |  |  | Golden image review | material test scene | P2 | Proposed |  |
| AC-16-1 | UC-16 | Lens types | the Normal lens | the home is rendered | depth of field uses focus distance 250 cm and lens radius 1 unless overridden |  |  | Golden image review | golden image | P2 | Proposed |  |
| AC-16-2 | UC-16 | Lens types | the Spherical lens | the home is rendered | a 2:1 equirectangular image with level horizon is produced and opens as a 360° panorama | TH-25 | 1:1 / 2:1  | Automated test | panorama viewer check | P2 | Proposed |  |
| AC-17-1 | UC-17 | Aerial view | the aerial (top) camera | the home is rendered | rooms have no ceilings, dimension lines are absent and sun-sky lights the scene (rule G2) |  |  | Golden image review | golden image | P2 | Proposed |  |
| AC-18-1 | UC-18 | Multi-level homes | a multi-level home with one level hidden | it is rendered | objects and lights of hidden levels do not appear |  |  | Automated test | exporter unit test | P2 | Proposed |  |
| AC-19-1 | UC-19 | Ceiling light option | the ceiling-light option on, then off | the home is rendered | each room with a visible ceiling gets one soft light when on, none when off |  |  | Golden image review | A/B images | P2 | Proposed |  |
| AC-20-1 | UC-20 | Denoised result | the High preset | a render completes | OIDN denoising is applied by default and can be turned off; the denoised image meets the similarity threshold against a 4× sample reference | TH-13 | 0.98  | Benchmark | denoise comparison | P2 | Proposed |  |
| AC-21-1 | UC-21 | Quality presets | Draft, Standard and High presets | each is chosen | it maps to a fixed halt time or sample count documented in the scene contract |  |  | Inspection | scene-contract review | P3 | Proposed |  |
| AC-21-2 | UC-21 | Quality presets | the example home at 1024×1024 on High | it is rendered on Suhayb's GPU | GPU time is at most TH-08 and at least the TH-07 speed-up over SunFlow level 4 on the same machine | TH-07 | 10 × | Benchmark | benchmark report | P3 | Proposed |  |
| AC-22-1 | UC-22 | Large homes | a home whose textures exceed VRAM | it is rendered | the texture policy keeps it within VRAM and logs the downscale applied | TH-24 | 8 GB | Benchmark | benchmark report | P3 | Proposed |  |
| AC-23-1 | UC-23 | Install and update the renderer | clean Windows 11 and Ubuntu LTS machines with an NVIDIA driver | the renderer installer runs | the sidecar installs without extra admin steps and the plugin finds it |  |  | Manual | install checklist | P3 | Proposed |  |
| AC-23-2 | UC-23 | Install and update the renderer | a plugin and sidecar of different versions | the plugin starts | it detects the mismatch and tells the user how to update |  |  | Automated test | version test | P3 | Proposed |  |
| AC-24-1 | UC-24 | Golden-scene regression | approved reference renders | CI runs on a GPU runner for a pull request | each golden scene meets the similarity threshold, or the PR fails with diff images attached | TH-13 | 0.98  | Automated test | CI report | P2 | Proposed |  |
| AC-25-1 | UC-25 | Connect a cloud account | the plugin | the user signs in | browser device-code sign-in completes and the token is stored in the OS keychain, never in .sh3d or plain files |  |  | Inspection | security review | P4 | Proposed |  |
| AC-26-1 | UC-26 | One-click cloud render | a signed-in user | “Render in cloud” is clicked | the job is accepted within the threshold and the upload resumes after a dropped connection | TH-15 | 3 s | Automated test | API test | P4 | Proposed |  |
| AC-26-2 | UC-26 | One-click cloud render | the same scene and preset | it is rendered locally and in the cloud | the two images meet the similarity threshold | TH-13 | 0.98  | Automated test | image comparison | P4 | Proposed |  |
| AC-27-1 | UC-27 | Track and download cloud jobs | a submitted job | it moves through queued, rendering, done or failed | status shows in the plugin and on the web, and the result downloads via a signed link valid for the threshold | TH-19 | 24 h | Automated test | API test | P4 | Proposed |  |
| AC-27-2 | UC-27 | Track and download cloud jobs | an empty queue (cold start) | a job is submitted | end-to-end overhead beyond GPU time is within the threshold | TH-16 | 120 s | Benchmark | load test | P4 | Proposed |  |
| AC-28-1 | UC-28 | Cost visibility and caps | a job about to be submitted | its estimate exceeds the cap | the user must confirm before it runs | TH-23 | 0.1 $ | Automated test | API test | P4 | Proposed |  |
| AC-28-2 | UC-28 | Cost visibility and caps | a finished job | billing is recorded | GPU seconds and cost (seconds × hourly rate / 3600) are stored per job | TH-20 | 0.0153866666666667 $ | Automated test | billing test | P4 | Proposed |  |
| AC-29-1 | UC-29 | Elastic, interruption-safe workers | no jobs for the idle threshold | the autoscaler runs | GPU worker count is 0 | TH-26 | 10 min | Automated test | infra test | P4 | Proposed |  |
| AC-29-2 | UC-29 | Elastic, interruption-safe workers | a spot interruption mid-render | it happens | the job retries automatically up to the threshold, then fails with credits returned | TH-17 | 2 retries | Automated test | chaos test | P4 | Proposed |  |
| AC-29-3 | UC-29 | Elastic, interruption-safe workers | a monthly budget | spend reaches the alarm level | the owner is alerted | TH-27 | 0.8 of monthly budget | Automated test | budget alarm test | P4 | Proposed |  |
| AC-30-1 | UC-30 | Data retention and deletion | uploaded scenes | the retention period passes | scenes and textures are deleted automatically | TH-18 | 7 days | Automated test | lifecycle test | P4 | Proposed |  |
| AC-30-2 | UC-30 | Data retention and deletion | a user's deletion request | it is submitted | all their scenes and results are deleted within the threshold | TH-28 | 24 h | Automated test | deletion test | P4 | Proposed |  |

## Thresholds

| ID | Parameter | Value | Unit | Basis | Source | Status | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| TH-01 | Plugin applicationMinimumVersion | 7.4 | version | Verified | Home.java:49 (CURRENT_VERSION 7400); PluginManager.java:239–257 | Agreed |  |
| TH-02 | GPU probe time on dialog open (warm) | 5 | s | Proposed | Claude proposal | Proposed |  |
| TH-03 | First-run kernel preparation time, with visible status | 10 | min | Proposed | LuxCore compiles CUDA kernels at runtime (R&D: Risks) | Proposed |  |
| TH-04 | Preview refresh interval | 1 | s | Proposed | R&D: Scene translation (0.5–1 s) | Proposed |  |
| TH-05 | Stop latency | 2 | s | Proposed | Claude proposal | Proposed |  |
| TH-06 | Crash detection latency in SH3D | 2 | s | Proposed | Claude proposal | Proposed |  |
| TH-07 | Minimum speed-up vs SunFlow level 4, same machine | 10 | × | Proposed | 2018 SH3D benchmark: 6.7× (YafaRay) to 34.3× (OSPRay) over SunFlow | Proposed |  |
| TH-08 | Example home 1024×1024 High, target GPU time | 120 | s | Measured | Set from Phase 0 benchmark; 120 s is a placeholder | Proposed |  |
| TH-09 | Camera and texture alignment vs SH3D 3D view at 1024 px width | 2 | px | Proposed | Claude proposal | Proposed |  |
| TH-10 | Sun shadow direction error | 2 | ° | Proposed | Claude proposal | Proposed |  |
| TH-11 | Sun disabled below this elevation | -0.075 | rad | Verified | PR:525 (about −4.3°) | Agreed |  |
| TH-12 | Default glass IOR (missing or ≤ 1 optical density) | 1.55 |  | Verified | PR:1352–1357 | Agreed |  |
| TH-13 | Regression similarity vs approved reference (SSIM) | 0.98 |  | Proposed | Claude proposal | Proposed |  |
| TH-14 | glTF validator errors allowed | 0 | errors | Proposed | Khronos glTF-Validator | Proposed |  |
| TH-15 | Cloud job acceptance time | 3 | s | Proposed | Claude proposal | Proposed |  |
| TH-16 | Cloud overhead beyond GPU time, cold start | 120 | s | Proposed | Claude proposal; spot GPU boot + image pull | Proposed |  |
| TH-17 | Automatic retries after spot interruption | 2 | retries | Proposed | Claude proposal | Proposed |  |
| TH-18 | Uploaded scene retention | 7 | days | Proposed | Claude proposal | Proposed |  |
| TH-19 | Signed result link lifetime | 24 | h | Proposed | Claude proposal | Proposed |  |
| TH-20 | GPU cost per image, spot (derived) | 0.0154 | $ | Derived | Formula: TH-29 × TH-21 / 3600 | Agreed |  |
| TH-21 | AWS g6.xlarge (1× L4) spot price, us-east-1 | 0.4616 | $/h | Verified | Holori, retrieved 5 Nov 2026: https://calculator.holori.com/aws/ec2/g6.xlarge/us-east-1 | Agreed |  |
| TH-22 | AWS g6.xlarge on-demand price, us-east-1 | 0.8048 | $/h | Verified | Holori, retrieved 5 Nov 2026 (same page) | Agreed |  |
| TH-23 | Per-job cost cap before confirmation | 0.1 | $ | Proposed | Claude proposal | Proposed |  |
| TH-24 | Minimum supported GPU VRAM | 8 | GB | Proposed | Pending your GPU model | Proposed |  |
| TH-25 | Fisheye / spherical image aspect | 1:1 / 2:1 |  | Verified | PhotoPanel.java:829–836 | Agreed |  |
| TH-26 | Idle time before GPU workers scale to zero | 10 | min | Proposed | Claude proposal | Proposed |  |
| TH-27 | Budget alarm level | 0.8 | of monthly budget | Proposed | Claude proposal | Proposed |  |
| TH-28 | Account-data deletion completed within | 24 | h | Proposed | Claude proposal | Proposed |  |
| TH-29 | Assumed GPU time per cloud image | 120 | s | Measured | Placeholder until Phase 0 benchmark | Proposed |  |
| TH-30 | GPU cost per image, on demand (derived) | 0.0268 | $ | Derived | Formula: TH-29 × TH-22 / 3600 | Agreed |  |

## Render Rules

| Rule | Name | Where (7.6.1) | What SH3D does | GPU path | Tested by | AC exists? |
| --- | --- | --- | --- | --- | --- | --- |
| G1 | No subdivision under lights | PR:221–223, 265 | subpartSizeUnderLight set to 0 while exporting | Keep | AC-10-2 | Yes |
| G2 | Photo object factory | APR:534–549 | Aerial camera: no ceilings; no dimension lines; drawing mode off | Keep | AC-17-1 | Yes |
| G3 | Ground | PR:258–264 | 1E7 cm ground lowered 0.1 cm below floors | Keep (metres) | AC-10-2 | Yes |
| G4 | Walls and rooms opaque | PR:252, 264 | Transparency ignored for walls, rooms, ground | Keep | AC-13-2 | Yes |
| G5 | Skip hidden shapes | PR:754–758 | Invisible and fully transparent shapes dropped unless light sources | Keep | AC-10-2 | Yes |
| G6 | De-duplicate triangles | APR:456–505, PR:891 | Repeated and opposite-facing triangles removed | Keep + two-sided flag | AC-10-2 | Yes |
| G7 | Winding and normals | APR:336–342, 389–394 | CULL_FRONT reverses winding; back-face normal flip honoured | Keep | AC-10-2 | Yes |
| G8 | Data guards | PR:1228–1250 | NaN normals and UVs above 1E9 dropped | Keep as validation | AC-10-1 | Yes |
| G9 | Mirrors | PR:797–800; ModelManager:139 | sweethome3d_window_mirror… shapes are mirrors | Keep | AC-14-1 | Yes |
| G10 | Light-source shapes | PR:740–752 | lightSourceMaterialNames materials emit | Keep | AC-11-2 | Yes |
| G11 | Sky texture | PR:267–299 | Sky image mirrored below horizon into a 2×-tall light map | Keep idea; equirect env light | AC-12-3 | Yes |
| G12 | Night threshold | PR:525 | Sun only above −0.075 rad elevation | Keep | AC-12-2 | Yes |
| G13 | Lens and image shape | PR:582–598; PhotoPanel:829–836 | Thin lens 250 cm / r 1; fisheye 1:1; spherical 2:1, pitch 0 | Keep | AC-16-2 | Yes |
| T1 | Point lights | PR:1420–1444 | 5·P²/r² × colour × home light colour; r default 3.25 cm | Replace (watts) | AC-11-3 | Yes |
| T2 | Mesh lights | PR:788–790 vs YR:1353 | 32·P² SunFlow vs 10·P² YafaRay | Replace | AC-11-2 | Yes |
| T3 | Ceiling light option | PR:302–356 | Sphere r 20 cm, 25 cm below ceiling, power √area/3 | Replace (area light) | AC-19-1 | Yes |
| T4 | Sun | PR:548–558 vs YR:636 | Sphere r 10,000 at 1E6; power 10/40 (YafaRay 20/40) | Replace (sun + sky) | AC-12-1 | Yes |
| T5 | Sky | PR:268, 526–535 | Sun-sky, turbidity 6, aerial or no sky texture | Replace (sky2) | AC-17-1 | Yes |
| T6 | Global illumination | PR:560–578 | Ambient occlusion by day in virtual visit; optional path 64 | Replace (path tracing) | AC-21-2 | Yes |
| T7 | Ray depths | PR:440–442 | Diffuse 1, reflection 4, refraction 16 | Replace | AC-13-1 | Yes |
| T8 | Shininess | PR:677–688, 1316–1335, 1371–1386 | shiny_diffuse or uber silk shader | Replace (roughness) | AC-15-2 | Yes |
| T9 | Glass | PR:1343–1368 | Glass shader; IOR from MTL or 1.55 | Replace (transmission) | AC-13-1 | Yes |
| T10 | Texture opacity | PR:1291–1310 | Transparency baked into PNG alpha | Replace (opacity) | AC-13-3 | Yes |
| T11 | Unlit materials | PR:1388–1400 | constant shader | Replace (unlit/emissive) | AC-15-3 | Yes |
| T12 | Sampling | PhotoRenderer.properties; PR:455–456, 635–642 | AA, filter, 64 px spiral buckets | Drop (samples/halt) | AC-21-1 | Yes |
| D1 | 2D lines | PR:1196–1203 | Rendered as 0.15-wide hair | Drop for v1 |  | n/a |
