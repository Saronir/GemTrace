# AMD GPU setup for GemTrace

GemTrace's HIP backend is optional. The usual Make build and installer retain
the CPU renderer. To render on an AMD GPU, build the HIP executable, make the
GPU accessible to the current user, and choose the actual HIP device reported
by that executable.

## The reported Ubuntu / Navi 48 machine

The setup that prompted this guide reported:

| Observation | What it establishes |
| --- | --- |
| Ubuntu 26.04.1 LTS; kernel `7.0.0-48-generic` | The installed OS and kernel reported by the user |
| Navi 48 / Radeon RX 9070-family device at PCI `03:00.0`, using `amdgpu` | A discrete AMD GPU is bound to a graphics driver |
| Raphael integrated graphics at PCI `13:00.0` | There is a second graphics device; HIP device 0 must not be assumed to be the discrete GPU |
| `hipcc` not found on `PATH` | The compiler is missing from the command search path; an SDK might still exist elsewhere |

AMD's **ROCm 10.1.0** matrix includes Radeon RX 9000, Ubuntu 26.04.1 with GA
kernel 7.0, and AMD driver releases **31.50.0 / 31.60.0**. The RX 9070 / XT
compiler target is **`gfx1201`**. These family-level entries do not independently
verify the local driver, firmware, access permissions, or a particular Ubuntu
kernel build. The Raphael iGPU is not the target of these instructions.
Sources: [AMD compatibility matrix][matrix], [AMD GPU target table][therock].

This guide pins the SDK commands to 10.1 rather than silently following AMD's
changing `latest` documentation. Check the versioned sources before adapting
the commands to another OS or ROCm release.

## 1. Inspect the machine first

From the installed project:

```bash
cd ~/projects/dev/GemTrace
python3 tools/gpu_doctor.py
```

The diagnostic reports the OS and kernel, visible graphics PCI devices, driver
binding, active groups, `/dev/kfd`, DRM render nodes, SDK tools and their output.
It checks `PATH`, `ROCM_PATH`, `HIP_PATH`, common `/opt/rocm` locations and an
active Python virtual environment. Give a custom SDK root explicitly:

```bash
python3 tools/gpu_doctor.py --rocm-path /path/to/rocm
python3 tools/gpu_doctor.py --binary ./build-hip/gemtrace
```

The script installs nothing, never invokes `sudo`, and performs no network
requests. Subprocesses default to a five-second timeout and have an output
limit. Python SDK entry-point wrappers that may initialize files are skipped;
the underlying native tools are used when found. It can run the existing
GemTrace `devices` command, but never renders or writes a report file.

Exit status **0** means the diagnostic completed, including when HIP is missing.
Add `--require-hip` to return **1** unless it observes a working compiler,
accessible AMD device nodes and a GPU agent from `rocminfo`. Usage errors return
**2**. These checks establish prerequisites, not numerical correctness or a
successful GPU kernel launch. Run the diagnostic as your normal desktop user.

If it already finds `hipcc`, first try that full path. A missing `PATH` entry
does not require reinstalling the driver or SDK.

## 2. Install the matching HIP development SDK

For **Ubuntu 26.04 x86-64**, AMD's ROCm Core repository is
`https://stable.repo.amd.com/rocm/core/packages/ubuntu2604/`. The versioned
developer-essentials package is **`amdrocm-core-dev10.1-gfx1201`**; its
dependencies include the base runtime and build tools. The full-suite
`amdrocm-core-sdk` package is not required for this application. These package
names differ from the legacy ROCm packaging. [AMD installation guide][install]

The following configures that SDK repository and installs its developer
package. It is a userspace SDK procedure: the existing kernel driver must be
checked separately in the next section. If AMD repositories are already
configured, inspect those entries first and avoid adding conflicting versions.

```bash
sudo install -d -m 0755 /etc/apt/keyrings
curl -fsSL https://stable.repo.amd.com/rocm/gpg/packages.gpg \
  | gpg --dearmor \
  | sudo tee /etc/apt/keyrings/amdrocm.gpg >/dev/null

sudo tee /etc/apt/sources.list.d/amdrocm-stable.sources >/dev/null <<'EOF'
Types: deb
URIs: https://stable.repo.amd.com/rocm/core/packages/ubuntu2604/
Suites: stable
Components: main
Architectures: amd64
Signed-By: /etc/apt/keyrings/amdrocm.gpg
Enabled: yes
EOF

sudo apt update
apt-cache policy amdrocm-core-dev10.1-gfx1201
apt-get --simulate install amdrocm-core-dev10.1-gfx1201
sudo apt install amdrocm-core-dev10.1-gfx1201
```

Read the simulation's package changes before the final command. A missing
candidate or proposed unrelated removals should be resolved before installing;
do not substitute an older Ubuntu repository. This guide does not bundle a
kernel-driver replacement into that command.

The 10.1 SDK uses `/opt/rocm/core-10.1`; AMD's package manager installation also
provides compatibility links under `/opt/rocm`. HIPCC now belongs to the
`amdrocm-llvm` component. [AMD transition guide][transition]

For this terminal session:

```bash
export ROCM_PATH=/opt/rocm/core-10.1
export PATH="$ROCM_PATH/bin:$PATH"
"$ROCM_PATH/bin/hipcc" --version
rocminfo
```

Use the actual path reported by the doctor if the installation has a different
prefix. Do not point `ROCM_PATH` at one release while using another release's
compiler or libraries.

## 3. Establish the driver and GPU permissions

`lspci` reporting `Kernel driver in use: amdgpu` is useful but does not identify
the installed AMD driver release. The doctor also queries the loaded module
and the `amdgpu-dkms` package when available. An Ubuntu inbox driver can be in
use without that package, and the module's version string is not necessarily
AMD's release number.

AMD's versioned Radeon installation instructions require a compatible AMD
GPU driver. The separate [31.60 Ubuntu driver procedure][driver] documents the
Ubuntu **resolute** repository, driver installation and reboot. Review that
procedure only if the existing driver does not satisfy the support matrix or
runtime checks fail. A compiler missing from `PATH` alone is not evidence that
a working display driver needs replacement. Driver changes affect the desktop
and should be treated as a separate maintenance step.

On Linux, compute access requires the relevant `/dev/kfd` and
`/dev/dri/renderD*` nodes. Their existence and permissions are separate from
installing HIP headers. If the nodes exist but your user is denied access and
the required group membership is absent, AMD documents the following group
setup: [AMD GPU access instructions][install]

```bash
sudo usermod -a -G render,video "$(id -un)"
```

Sign out of the entire desktop session and back in, then rerun the diagnostic.
Already-running terminals and the viewer keep their old group membership.
Do not solve this by running the renderer as root or making device nodes
world-writable. If `/dev/kfd` is absent, changing groups cannot create it;
investigate driver initialization or container device passthrough.

## 4. Build and identify the discrete GPU

The Make route needs no CMake installation:

```bash
cd ~/projects/dev/GemTrace
make hip HIPCC="$ROCM_PATH/bin/hipcc" GPU_ARCH=gfx1201 -j"$(nproc)"
./build-hip/gemtrace devices
```

Read the device name, architecture and PCI bus ID in the output. Select the
device matching **`03:00.0` / `gfx1201`** on the reported machine. Its HIP index
can change when GPU visibility variables or the environment change. The PCI
bus ID is not the number supplied to `--device`.

A separate CMake HIP build is available with CMake **3.21 or newer**:

```bash
cmake -S . -B build-hip-cmake \
  -DCMAKE_BUILD_TYPE=Release \
  -DGEMTRACE_ENABLE_HIP=ON \
  -DCMAKE_HIP_ARCHITECTURES=gfx1201
cmake --build build-hip-cmake --parallel
./build-hip-cmake/gemtrace devices
```

Keep the SDK's `bin` directory on `PATH` for compiler discovery. If CMake
cannot find the HIP compiler, inspect its reported paths and the SDK prefix
before changing architecture flags. Use separate build directories for CPU
and HIP configurations.

## 5. Run a small explicit GPU render

Replace `0` below with the actual discrete-GPU index from `devices`:

```bash
./build-hip/gemtrace render \
  --backend hip --device 0 --precision float --gpu-batch-spp 64 \
  --cut emerald --material sapphire \
  --width 128 --height 128 --spp 64 \
  --output renders/local/hip-check.png --linear
```

An explicit HIP request makes an unavailable GPU a visible error. For normal
use, `--backend auto` can select from the available backends; `--backend cpu`
selects the CPU renderer. Inspect the output and metadata before starting a
long render. A successful `devices` report alone does not test kernel execution.

Launch the viewer with the HIP executable:

```bash
python3 tools/viewer.py --binary build-hip/gemtrace
```

The viewer defaults to **Automatic** compute selection and displays the actual
backend after each render. Before benchmarking, run the separate device gate:

```bash
make gpu-check HIPCC="$ROCM_PATH/bin/hipcc" GPU_ARCH=gfx1201
python3 tools/benchmark_gpu.py --device auto
```

The gate must execute real kernels in both precisions and exits with an error
when no device is available. The benchmark compares CPU double, HIP double and
HIP float with matched scenes and seeds; see [gpu-benchmark.md](gpu-benchmark.md)
for its reports. The release compiler and host checks did not include a physical
GPU, so this local gate is the remaining hardware validation step.

The CPU executable remains available through the usual `make` build. Precision,
compiler behavior and random-path evaluation can produce differences between
backends; compare the linear PFM outputs for numerical comparisons, not only
tone-mapped PNGs.

## Troubleshooting by observation

| Observation | Next check |
| --- | --- |
| `hipcc` absent from `PATH` but present under the SDK | Use its full path or add the matching SDK `bin` directory to `PATH` |
| No compiler anywhere in the checked roots | Install the developer package; a runtime-only installation is insufficient |
| `/dev/kfd` missing | Check the kernel driver, initialization and device passthrough; SDK headers do not create it |
| Nodes exist but access is denied | Check active group membership, node ownership and the desktop session |
| `rocminfo` fails or lists no GPU agent | Read its error; verify driver compatibility and visibility before rebuilding GemTrace |
| `devices` reports HIP not compiled | Run `build-hip/gemtrace`, or rebuild with HIP enabled |
| Wrong GPU selected | Match name, `gfx1201` and PCI `03:00.0`, then pass that report's HIP index |
| No binary for the selected GPU / invalid device function | Build for the selected GPU's actual architecture; the Navi 48 build targets `gfx1201` |
| Allocation or long-dispatch failures | Reduce image dimensions or `--gpu-batch-spp`, check available memory, and rerun a small render |

`HIP_VISIBLE_DEVICES`, `ROCR_VISIBLE_DEVICES`, `CUDA_VISIBLE_DEVICES` and
`GPU_DEVICE_ORDINAL` can affect runtime visibility or enumeration. The doctor
reports any existing values. Avoid carrying an old masking setting into the
first device check.

## Primary sources

- [ROCm 10.1.0 compatibility matrix][matrix]
- [ROCm 10.1.0 installation and package options][install]
- [ROCm Core SDK package and directory transition][transition]
- [AMD GPU Driver 31.60.0: native Ubuntu installation][driver]
- [AMD TheRock: GPU targets and Python SDK tools][therock]

[matrix]: https://rocm.docs.amd.com/en/docs-10.1.0/compatibility/compatibility-matrix.html
[install]: https://rocm.docs.amd.com/en/docs-10.1.0/install/rocm.html
[transition]: https://rocm.docs.amd.com/en/docs-10.1.0/about/transition-guide-TheRock.html
[driver]: https://instinct.docs.amd.com/projects/amdgpu-docs/en/docs-31.60.0/install/detailed-install/package-manager/package-manager-ubuntu.html
[therock]: https://github.com/ROCm/TheRock/blob/main/RELEASES.md
