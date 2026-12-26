# P3-4 spike S7: the oldest driver, and NVRTC's redistribution terms

Desk research, 26 Dec 2026. No GPU work, and no older driver was tried.

## 1. Result

- Floor: **R570** (Windows 570.65, Linux 570.26), CUDA 12.8's figures. CUDA is the larger of the two minimums.
- OptiX: pyluxcore 2.10.1 asks for **ABI 36** (OptiX SDK 7.1.0), which needs **R450**. It does not raise the floor.
- NVRTC may be redistributed (CUDA EULA, Attachment A), on the conditions in §5. They put obligations on the
  distributor: the owner's decision before release.
- Open point: the wheel's NVRTC 12.8.93 is CUDA 12.8 **Update 1**'s, not GA's (§3).

## 2. The OptiX ABI

**LuxCore's source.** The release tag is `wheels-v2.10.1` (commit `54ee101247f51b12e666bcdb333e39138d78a41c`; there is no
tag `v2.10.1`). It carries its own OptiX headers in `deps/optix-7.1.0/include/`.

<https://raw.githubusercontent.com/LuxCoreRender/LuxCore/wheels-v2.10.1/deps/optix-7.1.0/include/optix_function_table.h>

> `/// The OptiX ABI version.`
> `#define OPTIX_ABI_VERSION 36`

The entry point is asked for that ABI
(<https://raw.githubusercontent.com/LuxCoreRender/LuxCore/wheels-v2.10.1/deps/optix-7.1.0/include/optix_stubs.h>):

> `return optixQueryFunctionTable( OPTIX_ABI_VERSION, 0, 0, 0, &g_optixFunctionTable, sizeof( g_optixFunctionTable ) );`

**The binary agrees** (Linux wheel, `pyluxcore.cpython-313-x86_64-linux-gnu.so`). It holds the strings
`libnvoptix.so.1` and `optixQueryFunctionTable`. In `luxrays::Init()` the call after `dlsym` of that name passes
`edi = 0x24` (36) and a table size `r9d = 0x128`.

The Windows `pyluxcore.pyd` was not disassembled. It is built from the same source and vendored headers.

**Driver minimum** (<https://developer.nvidia.com/designworks/optix/downloads/legacy>, section "OptiX SDK 7.1"):

> "Version 7.1.0 06/30/2020" ... "NOTE: Requires NVIDIA R450 driver or newer."

The same line is in NVIDIA's release entry <https://github.com/NVIDIA/optix-dev/releases/tag/v7.1.0>:

> "NOTE: Requires NVIDIA R450 driver or newer."

The 7.1.0 release notes PDF is behind a developer login and was not read.

## 3. The CUDA / NVRTC floor

**What the wheel brings.** `pyluxcore-2.10.1` requires `nvidia-cuda-nvrtc-cu12==12.8.93; sys_platform != "darwin"`
(<https://pypi.org/pypi/pyluxcore/2.10.1/json>). The Linux `libnvrtc.so.12` and the installed Windows
`nvrtc64_120_0.dll` both read `Cuda compilation tools, release 12.8, V12.8.93`. The cached kernels on this PC (Windows
`%TEMP%\luxcorerender.org`: 4; WSL `~/.config/luxcorerender.org`: 7) read `release 12.8, V12.8.93`, `.version 8.7`,
`.target sm_86`.

**PTX ISA 8.7 needs R570** (NVIDIA's CCCL,
<https://github.com/NVIDIA/cccl/blob/main/libcudacxx/include/cuda/std/__cccl/ptx_isa.h>):

> "PTX ISA 8.7 is available from CUDA 12.8, driver r570"

**CUDA 12.8's "Corresponding Driver Versions"**
(<https://docs.nvidia.com/cuda/archive/12.8.0/cuda-toolkit-release-notes/index.html>, table "Toolkit Driver Version",
columns Linux x86_64, Windows x86_64):

> "CUDA 12.8 GA | >=570.26 | >=570.65"

**NVIDIA's later pages add an Update 1 row, and do not agree on GA.**

- <https://docs.nvidia.com/cuda/archive/12.9.0/cuda-toolkit-release-notes/index.html>:
  > "CUDA 12.8 Update 1 | >=570.124.06 | >=572.61" and "CUDA 12.8 GA | >=570.26 | >=570.65"
- <https://docs.nvidia.com/cuda/archive/12.8.1/cuda-toolkit-release-notes/index.html>:
  > "CUDA 12.8 Update 1 | >=570.124.06 | >=572.61" and "CUDA 12.8 GA | >=570.117 | >=572.30"

The same 12.8.1 page lists "CUDA NVRTC ... 12.8.93". The 12.8.0 page lists NVRTC 12.8.61 for GA. So the wheel's NVRTC
is Update 1's.

These are the drivers each toolkit is packaged with. The JIT's need is a driver that reads PTX ISA 8.7, which NVIDIA
states as r570. This record keeps GA's figures, as the plan says. A driver from 570.65 (570.26) up to below 572.61
(570.124.06) is the range no source settles for NVRTC 12.8.93, and nothing here tested it.

## 4. The forum post's 576.02 / 575.51.03

<https://blenderartists.org/t/luxcorerender-v2-10/1594230?page=2>, CodeHD (LuxCore developer), 28 May 2025:

> "LuxCore currently installs the latest nvidia-runtime-compilers for CUDA/OptiX support. This in turn requires very
> recent drivers. According to the docs, at least `576.02` for Windows and `575.51.03` on Linux"

The same author, <https://forums.luxcorerender.org/viewtopic.php?t=6684> (June 2025):

> "The python bindings of LuxCore, "pyluxcore", which are used by BlendLuxCore, install the CUDA runtime compiler
> through a python package. Currently that is the latest version of this: [nvidia-cuda-nvrtc-cu12] Currently, this will
> install CUDA 12.9. According to the release notes, you will need at least driver version 575.51.03 on linux."

> "(Note: With the next release we will pin a specific version, to avoid unintended feature changes and not forcing the
> driver updates too frequently)"

> "luxcoreconsole and luxcoreui don't use the python bindings and so don't suffer the auto update. They include NVRTC
> 12.8, for which your driver 570.X is recent eneough."

PyPI confirms it. `pyluxcore` 2.10.0 requires `nvidia-cuda-nvrtc-cu12` with no version
(<https://pypi.org/pypi/pyluxcore/2.10.0/json>). NVRTC 12.9.41 was uploaded on 1 May 2025, before the posts
(<https://pypi.org/pypi/nvidia-cuda-nvrtc-cu12/json>). `pyluxcore` 2.10.1 (20 July 2025) pins `==12.8.93`.

So the figures are CUDA 12.9's, from 2.10.0's unpinned NVRTC. They do not apply to 2.10.1. The renderer's lock must
keep the 12.8.93 pin.

## 5. NVRTC redistribution

**The wheel's own licence** (`nvidia_cuda_nvrtc_cu12-12.8.93.dist-info/License.txt`), "2.6. Attachment A":

> "The following portions of the SDK are distributable under the Agreement:" ... "NVIDIA Runtime Compilation Library and
> Header | All: nvrtc.h | Windows: nvrtc.dll, nvrtc-builtins.dll | Mac OSX: libnvrtc.dylib, libnvrtc-builtins.dylib |
> Linux: libnvrtc.so, libnvrtc-builtins.so"

**The online EULA** (<https://docs.nvidia.com/cuda/eula/index.html>, "2.6. Attachment A"; a newer edition than the
wheel's) lists the same files and says that names with version and architecture are covered:

> "The following CUDA Toolkit files may be distributed with applications developed by you, including certain variations
> of these files that have version number or architecture specific information embedded in the file name - as an example
> only, for release version 9.0 of the 64-bit Windows software, the file cudart64_90.dll is redistributable."

> "Windows | nvrtc.dll, nvrtc-builtins.dll" ... "Linux | libnvrtc.so, libnvrtc-builtins.so, libnvrtc_static.a,
> libnvrtc-builtins_static.a"

This covers `nvrtc64_120_0.dll`, `nvrtc-builtins64_128.dll`, `libnvrtc.so.12` and `libnvrtc-builtins.so.12.8`.

**Conditions** (the wheel's License.txt; section numbers are its own). Distributing the zips accepts them.
**These obligations fall on whoever distributes the zips, here the owner. Accepting them is the owner's decision before
release.** This record does not make it, and it is not legal advice.

Shipping the files:

- §1.1.1 item 3: distribute the distributable portions "as incorporated in object code format into a software
  application that meets the distribution requirements indicated in this Agreement". The licence is non-exclusive and
  non-transferable, "without the right to sublicense (except as expressly provided in this Agreement)".
- §1.1.2 item 1: "Your application must have material additional functionality, beyond the included portions of the
  SDK."
- §1.1.2 item 2: "The distributable portions of the SDK shall only be accessed by your application."
- §1.1.2 item 3 (only for modified sample source code, which the zips do not carry): the notice "This software contains
  source code provided by NVIDIA Corporation."
- §1.1.2 item 4: "Unless a developer tool is identified in this Agreement as distributable, it is delivered for your
  internal use only."
- §2.3 (Linux files): "provided that the object code files are not modified in any way (except for unzipping of
  compressed files)".

The distributor's terms and duties:

- §1.1.2 item 5: "The terms under which you distribute your application must be consistent with the terms of this
  Agreement, including (without limitation) terms relating to the license grant and license restrictions and protection
  of NVIDIA's intellectual property rights. Additionally, you agree that you will protect the privacy, security and legal
  rights of your application users."
- §1.1.2 item 6: "You agree to notify NVIDIA in writing of any known or suspected distribution or use of the SDK not in
  compliance with the requirements of this Agreement, and to enforce the terms of your agreements with respect to
  distributed SDK."

Limitations (§1.2):

- item 1: "You may not reverse engineer, decompile or disassemble, or remove copyright or other proprietary notices from
  any portion of the SDK or copies of the SDK."
- item 2: no copying, sale, sublicence, distribution or modification except as the Agreement provides; "you may not
  distribute or sublicense the SDK as a stand-alone product".
- item 3: without an agreement, "you may not indicate that an application created with the SDK is sponsored or endorsed
  by NVIDIA".
- item 4: no bypassing of "any encryption, security, digital rights management or authentication mechanism in the SDK".
- item 5: no use that would make the SDK subject to an open source licence, for example one that requires it to be
  "Disclosed or distributed in source code form", "Licensed for the purpose of making derivative works" or
  "Redistributable at no charge".
- item 6: without an agreement, no use with a system where failure "can reasonably be expected to threaten or result in
  personal injury, death, or catastrophic loss" (avionics, medical, life support and the like).
- item 7: "You agree to defend, indemnify and hold harmless NVIDIA and its affiliates, and their respective employees,
  contractors, agents, officers and directors, from and against any and all claims, damages, obligations, losses,
  liabilities, costs or debt, fines, restitutions and expenses (including but not limited to attorney's fees and costs
  incident to establishing the right of indemnification) arising out of or related to your use of the SDK outside of the
  scope of this Agreement, or not in compliance with its terms."

Also binding on the distributor:

- §1.4 and §1.5: the SDK comes "AS IS", with no warranty, and NVIDIA's total liability is capped at US$10.00.
- §1.6: NVIDIA may terminate, for example for non-compliance not fixed within 30 days of notice (at once for a breach of
  its intellectual property rights). Then use stops and copies are destroyed. "Your prior distributions in accordance
  with this Agreement are not affected".
- §1.7: cooperation in compliance checks; no assignment without NVIDIA's written approval; Delaware law, Santa Clara
  County courts.
- §2.1: the SDK is licensed to develop applications "only for use in systems with NVIDIA GPUs".

So NVIDIA permits the zips to carry NVRTC, unmodified, inside the renderer, on these conditions. Keeping the wheel's
`License.txt` in the zip and leaving NVRTC outside the renderer's Apache-2.0 licence is needed, but may not be enough on
its own: §1.1.2 item 5 asks the terms the zips are distributed under to carry the licence restrictions and protect
NVIDIA's rights. What those terms say is the owner's decision before release.

**The `.alt` libraries** (`nvrtc64_120_0.alt.dll`, `libnvrtc.alt.so.12`, `libnvrtc-builtins.alt.so.12.8`) ship in the
wheel. pyluxcore's loader skips them (`pyluxcore/__init__.py`: `"alt" not in f.name`). The EULA does not name `.alt`;
reading them as "variations" is our reading, not NVIDIA's words.

## 6. minDriver

```json
{"windows": "570.65", "linux": "570.26", "verified": false, "sources": [
  "CUDA 12.8 release notes, Toolkit Driver Version: CUDA 12.8 GA, Linux >=570.26, Windows >=570.65",
  "NVIDIA CCCL ptx_isa.h: PTX ISA 8.7 is available from CUDA 12.8, driver r570 (pyluxcore 2.10.1 pins NVRTC 12.8.93)",
  "OptiX 7.1.0 (ABI 36, LuxCore wheels-v2.10.1 deps/optix-7.1.0): requires R450 or newer, below the CUDA floor"
]}
```
