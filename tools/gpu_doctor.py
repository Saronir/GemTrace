#!/usr/bin/env python3
"""Report local AMD/HIP prerequisites without installing or changing anything.

Linux, Python standard library only. Commands have time and output limits. The
report does not prove that a render will succeed; it distinguishes observations
from missing or unverified prerequisites. Exit 0 means the report completed,
1 means --require-hip could not verify the prerequisites, and 2 is a usage error.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import glob
import grp
import os
from pathlib import Path
import platform
import pwd
import re
import selectors
import shlex
import shutil
import signal
import stat
import subprocess
import sys
import time


SOURCE = Path(__file__).resolve().parents[1]
OUTPUT_LIMIT = 65536


@dataclass
class Probe:
    returncode: int | None
    output: str
    problem: str = ""

    @property
    def ok(self):
        return self.returncode == 0 and not self.problem


def read_text(path, limit=16384):
    try:
        with Path(path).open("r", encoding="utf-8", errors="replace") as stream:
            return stream.read(limit).strip()
    except OSError:
        return ""


def say(level, message):
    print(f"[{level}] {message}", flush=True)


def section(name):
    print(f"\n{name}", flush=True)


def stop_process(process):
    # The child owns a new session, so only this probe and its descendants stop.
    for signum in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(process.pid, signum)
        except ProcessLookupError:
            pass
        try:
            process.wait(timeout=0.25)
            return
        except subprocess.TimeoutExpired:
            continue


def run_probe(arguments, timeout):
    """Run one non-interactive metadata command with bounded output and time."""
    environment = os.environ.copy()
    environment.update(LC_ALL="C", LANG="C", PYTHONDONTWRITEBYTECODE="1")
    try:
        process = subprocess.Popen(
            [str(item) for item in arguments], stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=environment,
            start_new_session=True,
        )
    except OSError as exc:
        return Probe(None, "", str(exc))
    collected = bytearray()
    problem = ""
    deadline = time.monotonic() + timeout
    try:
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdout, selectors.EVENT_READ)
            while selector.get_map():
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    problem = f"timed out after {timeout:g} seconds"
                    break
                for key, _ in selector.select(min(remaining, 0.2)):
                    block = os.read(key.fd, min(4096, OUTPUT_LIMIT - len(collected)))
                    if not block:
                        selector.unregister(key.fileobj)
                    else:
                        collected.extend(block)
                    if len(collected) >= OUTPUT_LIMIT:
                        problem = f"output exceeded {OUTPUT_LIMIT} bytes; probe stopped"
                        break
                if problem:
                    break
        if problem:
            stop_process(process)
        else:
            try:
                process.wait(timeout=max(0.001, deadline - time.monotonic()))
            except subprocess.TimeoutExpired:
                problem = f"timed out after {timeout:g} seconds"
                stop_process(process)
    finally:
        if process.poll() is None:
            stop_process(process)
        process.stdout.close()
    return Probe(process.returncode, collected.decode("utf-8", errors="replace"), problem)


def show_probe(arguments, timeout, lines=18):
    say("INFO", shlex.join([str(item) for item in arguments]))
    result = run_probe(arguments, timeout)
    output_lines = result.output.strip().splitlines()
    for line in output_lines[:lines]:
        print(f"    {line}")
    if len(output_lines) > lines:
        print(f"    ... {len(output_lines) - lines} additional lines omitted")
    if result.problem:
        say("WARN", result.problem)
    elif result.returncode:
        say("WARN", f"command returned {result.returncode}")
    return result


def group_name(gid):
    try:
        return grp.getgrgid(gid).gr_name
    except KeyError:
        return str(gid)


def effective_access(path):
    try:
        return os.access(path, os.R_OK | os.W_OK, effective_ids=True)
    except (NotImplementedError, TypeError):
        return os.access(path, os.R_OK | os.W_OK)


def report_node(path):
    try:
        info = path.stat()
    except OSError as exc:
        say("WARN", f"{path}: {exc.strerror or exc}")
        return False
    accessible = stat.S_ISCHR(info.st_mode) and effective_access(path)
    say("OK" if accessible else "WARN",
        f"{path}: {stat.filemode(info.st_mode)} uid={info.st_uid} "
        f"group={group_name(info.st_gid)}; current-process read/write access="
        f"{'yes' if accessible else 'no'}")
    return accessible


def pci_devices():
    devices = []
    for device in sorted(Path("/sys/bus/pci/devices").glob("*")):
        class_value = read_text(device / "class")
        try:
            base_class = int(class_value, 16) >> 16
        except ValueError:
            continue
        vendor = read_text(device / "vendor")
        if base_class != 0x03 and not (vendor == "0x1002" and base_class == 0x12):
            continue
        driver = device / "driver"
        devices.append((device, vendor, read_text(device / "device"),
                        driver.resolve().name if driver.is_symlink() else "unbound"))
    return devices


def tool_paths(name, roots):
    candidates = []
    on_path = shutil.which(name)
    if on_path:
        candidates.append(Path(on_path))
    for root in roots:
        candidates.extend((root / "bin" / name, root / "libexec" / name))
    found = []
    seen = set()
    for candidate in candidates:
        if candidate.is_file() and os.access(candidate, os.X_OK):
            real = candidate.resolve()
            if real not in seen:
                found.append(candidate.absolute())
                seen.add(real)
    return found


def python_sdk_wrapper(path):
    # TheRock's Python entry points can unpack/initialize SDK links on first
    # invocation, even for a version query. Do not invoke them from a doctor.
    try:
        with path.open("rb") as stream:
            header = stream.read(4096)
        return header.startswith(b"#!") and b"rocm_sdk" in header
    except OSError:
        return False


def sdk_roots(explicit):
    roots = [Path(value).expanduser() for value in explicit]
    for variable in ("ROCM_PATH", "HIP_PATH"):
        if os.environ.get(variable):
            roots.append(Path(os.environ[variable]).expanduser())
    roots.append(Path("/opt/rocm"))
    roots.extend(Path(value) for pattern in ("/opt/rocm/core-*", "/opt/rocm-*")
                 for value in sorted(glob.glob(pattern), reverse=True))
    venv = os.environ.get("VIRTUAL_ENV")
    if venv:
        roots.extend(Path(value) for package in ("_rocm_sdk_core", "_rocm_sdk_devel")
                     for value in glob.glob(f"{venv}/lib/python*/site-packages/{package}"))
    return roots


def report_tools(roots, timeout):
    compiler_ok = False
    gpu_agent = False
    for name, arguments in (("hipcc", ["--version"]), ("rocminfo", []),
                            ("amd-smi", ["version"])):
        paths = tool_paths(name, roots)
        if not paths:
            say("WARN", f"{name}: not found on PATH or in the checked SDK roots")
            continue
        selected = None
        for path in paths:
            suffix = " (Python SDK wrapper; version probe skipped)" if python_sdk_wrapper(path) else ""
            say("INFO", f"{name}: {path}{suffix}")
            if not suffix and selected is None:
                selected = path
        if selected is None:
            say("WARN", f"{name}: initialize the Python SDK separately, then pass its actual root with --rocm-path")
            continue
        result = show_probe([selected, *arguments], timeout, lines=30 if name == "rocminfo" else 12)
        if name == "hipcc":
            compiler_ok = result.ok
        elif name == "rocminfo":
            targets = sorted(set(re.findall(r"\bName:\s+(gfx[0-9a-f]+)\b", result.output)))
            gpu_agent = result.ok and bool(targets)
            say("OK" if gpu_agent else "WARN",
                f"rocminfo GPU agent targets: {', '.join(targets) if targets else 'none verified'}")
    return compiler_ok, gpu_agent


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--rocm-path", action="append", default=[], metavar="DIRECTORY",
                        help="Also look in DIRECTORY/bin; may be supplied more than once")
    parser.add_argument("--binary", type=Path, help="Also run this GemTrace executable's devices command")
    parser.add_argument("--timeout", type=float, default=5.0,
                        help="Maximum seconds for each subprocess (default: 5; maximum: 30)")
    parser.add_argument("--require-hip", action="store_true",
                        help="Return 1 unless compiler, node access and a rocminfo GPU agent are verified")
    args = parser.parse_args(argv)
    if not 0.1 <= args.timeout <= 30:
        parser.error("--timeout must be between 0.1 and 30 seconds")
    if args.binary is not None:
        args.binary = args.binary.expanduser().absolute()
        if not args.binary.is_file() or not os.access(args.binary, os.X_OK):
            parser.error(f"--binary is not an executable file: {args.binary}")

    print("GemTrace GPU doctor — observations from this machine only", flush=True)
    section("Operating system")
    release = read_text("/etc/os-release")
    pretty = re.search(r'^PRETTY_NAME=(.*)$', release, flags=re.MULTILINE)
    say("INFO", pretty.group(1).strip('"') if pretty else platform.system())
    say("INFO", f"Kernel: {platform.release()}; machine: {platform.machine()}")
    if platform.system() != "Linux":
        say("WARN", "This diagnostic currently checks the Linux AMD/HIP stack only.")
        return 1 if args.require_hip else 0

    section("PCI graphics and accelerator devices")
    devices = pci_devices()
    lspci = shutil.which("lspci")
    if not devices:
        say("WARN", "No graphics/AMD accelerator PCI devices visible in sysfs; a container may hide them.")
    for device, vendor, product, driver in devices[:16]:
        say("INFO", f"{device.name}: vendor={vendor} device={product} driver={driver}")
        if lspci:
            show_probe([lspci, "-Dnnk", "-s", device.name], args.timeout, lines=5)
    if len(devices) > 16:
        say("INFO", f"{len(devices) - 16} more devices omitted")

    section("Current user and device access")
    user = pwd.getpwuid(os.getuid()).pw_name
    active = {os.getgid(), *os.getgroups()}
    say("INFO", f"User: {user}; active groups: {', '.join(sorted(group_name(gid) for gid in active))}")
    try:
        configured = set(os.getgrouplist(user, os.getgid()))
        pending = configured - active
        if pending:
            say("WARN", "Configured groups absent from this session: " +
                ", ".join(sorted(group_name(gid) for gid in pending)) + "; sign out and back in.")
    except OSError:
        say("INFO", "Configured group membership could not be queried.")
    if os.geteuid() == 0:
        say("WARN", "Running as root; access results do not establish access for an ordinary desktop user.")
    kfd_access = report_node(Path("/dev/kfd"))
    render_nodes = sorted(Path("/dev/dri").glob("renderD*"))
    amd_render_access = False
    if not render_nodes:
        say("WARN", "No /dev/dri/renderD* nodes visible.")
    for node in render_nodes[:32]:
        accessible = report_node(node)
        pci_path = Path("/sys/class/drm") / node.name / "device"
        vendor = read_text(pci_path / "vendor")
        say("INFO", f"{node.name} -> {pci_path.resolve().name}; vendor={vendor or 'unknown'}")
        if vendor == "0x1002" and accessible:
            amd_render_access = True
    say("INFO", "Access checks inspect permissions; they do not launch a GPU kernel.")

    section("Loaded driver and installed driver package")
    if Path("/sys/module/amdgpu").is_dir():
        version = read_text("/sys/module/amdgpu/version")
        say("INFO", f"amdgpu module loaded; reported module version: {version or 'not exposed'}")
    else:
        say("WARN", "amdgpu is not visible in /sys/module.")
    dpkg = shutil.which("dpkg-query")
    if dpkg:
        result = run_probe([dpkg, "-W", "-f=${binary:Package}\t${Version}\t${Status}\n", "amdgpu-dkms"], args.timeout)
        if result.ok:
            say("INFO", result.output.strip())
        else:
            say("INFO", "amdgpu-dkms package version not established; an inbox kernel driver may be in use.")
    say("INFO", "A loaded amdgpu module alone does not establish the AMD driver release or ROCm compatibility.")

    section("HIP SDK and runtime tools")
    roots = sdk_roots(args.rocm_path)
    compiler_ok, gpu_agent = report_tools(roots, args.timeout)
    for variable in ("HIP_VISIBLE_DEVICES", "ROCR_VISIBLE_DEVICES", "CUDA_VISIBLE_DEVICES", "GPU_DEVICE_ORDINAL"):
        if variable in os.environ:
            say("INFO", f"{variable}={os.environ[variable]!r} (can change device visibility or numbering)")

    section("GemTrace device report")
    binary = args.binary
    if binary is None:
        binary = next((path for path in (SOURCE / "build-hip/gemtrace", SOURCE / "build/gemtrace")
                       if path.is_file() and os.access(path, os.X_OK)), None)
    if binary is None:
        say("INFO", "No built GemTrace executable found; build it or pass --binary PATH.")
    else:
        show_probe([binary, "devices"], args.timeout, lines=40)
        say("INFO", "The devices command can succeed with no HIP devices; read its availability report.")

    section("Result")
    ready = compiler_ok and kfd_access and amd_render_access and gpu_agent
    if ready:
        say("OK", "HIP compiler, accessible AMD device nodes and a ROCm GPU agent were observed.")
        say("INFO", "Run a small explicit --backend hip render to verify GemTrace on the selected device.")
    else:
        missing = [name for name, found in (("working hipcc", compiler_ok), ("/dev/kfd access", kfd_access),
                   ("AMD render-node access", amd_render_access), ("rocminfo GPU agent", gpu_agent)) if not found]
        say("WARN", "HIP prerequisites not fully verified: " + ", ".join(missing))
        say("INFO", "The CPU backend remains usable. See docs/gpu-setup.md for the matching setup step.")
    say("INFO", "No packages, drivers, permissions or persistent settings were changed.")
    return 1 if args.require_hip and not ready else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("\nDiagnostic interrupted.", file=sys.stderr)
        raise SystemExit(130)
