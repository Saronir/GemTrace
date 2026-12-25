# Install v0.5.0 in your development directory

The recommended working location is **`~/projects/dev/GemTrace`**. Keep the
downloaded archive in Downloads and extract it into a temporary staging folder;
the installer copies the release into the development directory and builds it.

## Linux quick start

Requirements: Python 3.10 or newer, Make, and a compiler supporting C++20. The
installer does not install system packages or require `sudo`.

Stop an existing GemTrace viewer with **Ctrl+C** in its terminal before
replacing its source directory. Then:

```bash
gemtrace_stage="$(mktemp -d -t gemtrace-release-XXXXXX)"
unzip ~/Downloads/GemTrace-v0.5.0.zip -d "$gemtrace_stage"
python3 "$gemtrace_stage/GemTrace/tools/install.py"

cd ~/projects/dev/GemTrace
make test
python3 tests/test_viewer.py --binary build/gemtrace
python3 tools/viewer.py --binary build/gemtrace
```

The first two commands only stage the downloaded release. The installer creates
`~/projects/dev` if needed and uses the CPUs available to its process for the
Make build. It prints the exact installed path and commands to start the viewer
and run the tests. The original archive and extracted source are left unchanged.

To install and open the viewer in one invocation, add `--launch`. The viewer
runs until you stop it with `Ctrl+C`.

The installer builds the CPU executable and does not install a GPU SDK or
replace a graphics driver. To enable the RX 9070, follow
[gpu-setup.md](gpu-setup.md), then build the separate `build-hip/gemtrace`
executable. Both builds can coexist in the development directory.

## Update an existing v0.4.0 working tree

The incremental **`GemTrace-v0.5.0.patch`** applies to the original v0.4.0 source
release and keeps the project in place at `~/projects/dev/GemTrace`. It uses
`a/` and `b/` paths, so apply it with `-p1` from the project root. Stop the
viewer with **Ctrl+C**, then check the patch before applying it:

```bash
cd ~/projects/dev/GemTrace
patch --dry-run --forward -p1 < ~/Downloads/GemTrace-v0.5.0.patch &&
patch --forward -p1 < ~/Downloads/GemTrace-v0.5.0.patch
```

If the dry run reports a rejected hunk, resolve the difference with your local
edits before applying the update. Do not force a patch against a different
source version. Existing renders, Git history and build directories are not
part of the patch. If a different base version or substantial local edits make
the patch unsuitable, use the full **`GemTrace-v0.5.0.zip`** and the installer
above; the existing project is preserved in a dated backup as described below.

Rebuild and check the CPU executable and interface first:

```bash
make -j"$(nproc)" &&
make test &&
python3 tests/test_viewer.py --binary build/gemtrace
```

For the existing RX 9070 / `gfx1201` setup, keep the same working HIP SDK,
`HIPCC` and `PATH` configuration. The source update does not itself require
reinstalling the SDK or graphics driver. Rebuild the separate HIP executable,
check its version and device report, and run the native gate:

```bash
make WITH_HIP=1 BUILD_DIR=build-hip GPU_ARCH=gfx1201 -j"$(nproc)" &&
./build-hip/gemtrace --version &&
./build-hip/gemtrace devices &&
make gpu-check GPU_ARCH=gfx1201
```

The architecture variable in this Makefile is **`GPU_ARCH`**, not `HIP_ARCH`.
If the earlier build used an explicit `HIPCC=/path/to/hipcc`, supply that same
value to both Make invocations. The `gpu-check` target builds and runs the
native runtime test with a required device; a missing GPU is an error rather
than a passing validation result. The version output should read
**GemTrace 0.5.0**. Existing SDK setup and device-selection guidance remains in
[gpu-setup.md](gpu-setup.md).

**Native v0.5.0 validation must run on your machine.** The release's CPU and
host-side checks do not establish a pass on your GPU, and earlier v0.3.1 GPU
results do not validate the rebuilt v0.5.0 kernels. After the native gate
passes, rerun the benchmark if you want current timing and numerical
comparisons:

```bash
python3 tools/benchmark_gpu.py --device auto
```

Use the generated reports for v0.5.0 performance conclusions; no speedup is
implied by this feature update. Restart the viewer with the rebuilt executable:

```bash
python3 tools/viewer.py --binary build-hip/gemtrace
```

For CPU use, start it with `--binary build/gemtrace` instead. An unspecified
binary makes the launcher prefer an existing `build-hip/gemtrace`, so rebuilding
only the CPU executable can leave the viewer using an older HIP build. Check
that the page header says **v0.5.0** and that **Dark field**, source polarizer,
crystal mode and the six new cuts appear in the controls. Refreshing a browser tab alone
does not reload an old Python server or rebuild either executable.

Use **Ctrl+C** to stop the viewer before a later rebuild. **Ctrl+Z** suspends it
and can leave the port occupied; from that shell, use `jobs -l`, `fg %N` for
the suspended viewer job, then **Ctrl+C**. Start the new process after the build
finishes.

The experimental uniaxial renderer is CPU double even when launched from the
HIP-enabled executable. Enable its viewer control on a supported material
(calcite is a clear reference); the interface selects the compatible compute
and polarized beauty settings. The other new lighting/filter/cut/material
features remain available on the GPU with birefringence off. There is no extra
dependency for the CPU crystal solver.

## Existing projects are kept

When the destination already contains a directory, the installer first copies
the new release into a temporary sibling directory. Only after that copy
finishes does it rename the existing project to a dated sibling, for example:

```text
~/projects/dev/GemTrace-backup-YYYYMMDD-HHMMSS-ffffff
```

It then moves the staged release into `~/projects/dev/GemTrace`. **Your previous
source, local edits, Git history, build products and renders stay in the backup.**
They are not merged into the new release. Transfer any local changes you want to
keep before deleting that backup. For development from a Git repository, inspect
and apply release changes through Git when preserving the same working tree is
preferred.

Running the installer from a project whose path already equals the destination
does not copy or back up that directory; it simply builds in place. This is a
convenient way to rebuild after editing the installed sources.

## Options

```bash
# Choose a different directory.
python3 tools/install.py --destination ~/projects/dev/GemTrace-experiment

# Install sources, then build manually or use CMake.
python3 tools/install.py --no-build

# Limit the build to eight parallel compiler jobs.
python3 tools/install.py --build-jobs 8

# Build and then launch the browser viewer.
python3 tools/install.py --launch
```

`--source /path/to/GemTrace` selects a source release explicitly. By default,
the source is the project containing the installer script, independent of the
current working directory.

Source build directories (`build*` and `cmake-build*`), caches, log files and
version-control internals are excluded from the copied release. This exclusion
does not remove anything from the old destination or its backup. Bundled source,
data, documentation, examples and renders are copied.

## Failure behaviour

- A failed staged copy leaves an existing destination untouched.
- If the final directory rename fails after the old project was backed up, the
  installer attempts to restore the old directory immediately. If another
  process has occupied that path or restoration itself fails, it prints the
  intact backup's location.
- A failed compiler build leaves the new sources installed and keeps the old
  project backup. Fix the reported build problem and run `make` again in the
  installed directory.
- Symbolic-link destinations, non-directory destinations and source/destination
  paths nested inside each other are rejected. Choose a real, separate project
  directory explicitly.

The installer removes only the temporary staging directory it created when an
operation fails. It never deletes an existing project or a completed backup.

The automated build route uses Make. On systems using Visual Studio, install
with `--no-build` and follow the README's CMake instructions instead.
