"""Run tests in a task-owned process scope and clean up leftover descendants."""

from __future__ import annotations

import ctypes
import json
import math
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path


CHROME_NAMES = {
    "chrome", "chrome.exe", "google-chrome", "google-chrome-stable",
    "google-chrome-beta", "google-chrome-dev", "chromium",
    "chromium-browser",
}
PROC_ROOT = Path("/proc")
MAX_OUTPUT_LOG_BYTES = 8 * 1024 * 1024


class TestRunError(ValueError):
    """A test run could not be safely prepared or launched."""


class _RunInterrupted(Exception):
    def __init__(self, signum):
        self.signum = signum


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _write_record(path, record):
    fd, temporary = tempfile.mkstemp(prefix=".session-", dir=path.parent)
    try:
        if hasattr(os, "fchmod"):
            os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(record, stream, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def _open_run_log(path):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    return os.fdopen(fd, "wb")


def _capture_output_stream(source, path, max_bytes=MAX_OUTPUT_LOG_BYTES):
    """Drain a child pipe to a private log, capping stored bytes but counting all output."""
    total_bytes = 0
    stored_bytes = 0
    error = None
    stream = None
    try:
        stream = open(path, "ab", buffering=0)
    except OSError as exc:
        error = str(exc)
    try:
        while True:
            chunk = source.read(64 * 1024)
            if not chunk:
                break
            total_bytes += len(chunk)
            remaining = max(0, max_bytes - stored_bytes)
            if stream is not None and remaining:
                try:
                    stored_bytes += stream.write(chunk[:remaining])
                except OSError as exc:
                    error = str(exc)
                    try:
                        stream.close()
                    except OSError:
                        pass
                    stream = None
    except (OSError, ValueError) as exc:
        error = str(exc)
    finally:
        if stream is not None:
            try:
                stream.flush()
                stream.close()
            except OSError as exc:
                error = str(exc)
        try:
            source.close()
        except OSError:
            pass
    return {
        "total_bytes": total_bytes,
        "stored_bytes": stored_bytes,
        "truncated": total_bytes > stored_bytes,
        "error": error,
    }


def _runtime_directory(state_root):
    state_root = Path(state_root).expanduser().resolve()
    runtime_root = state_root / "runtime"
    directory = runtime_root / "test-runs"
    for candidate in (runtime_root, directory):
        if candidate.is_symlink():
            raise TestRunError("refusing a symlinked AEC test-run directory")
        candidate.mkdir(parents=True, exist_ok=True, mode=0o700)
        resolved = candidate.resolve()
        try:
            resolved.relative_to(state_root)
        except ValueError as exc:
            raise TestRunError("AEC test-run directory escapes the selected state root") from exc
    return directory.resolve()


def _prepare_command(command, browser_profile):
    args = list(command)
    name = Path(args[0]).name.lower()
    if name not in CHROME_NAMES:
        return args, False

    supplied = None
    for index, arg in enumerate(args[1:], start=1):
        if arg.startswith("--user-data-dir="):
            supplied = arg.split("=", 1)[1]
            break
        if arg == "--user-data-dir":
            if index + 1 >= len(args):
                raise TestRunError("Chrome --user-data-dir requires a path")
            supplied = args[index + 1]
            break

    profile = Path(browser_profile).resolve()
    if supplied is not None:
        supplied_path = Path(supplied).expanduser().resolve()
        if supplied_path != profile:
            raise TestRunError(
                "refusing to run Chrome with a user profile; use the per-run "
                "AEC_TEST_BROWSER_PROFILE path"
            )
    else:
        args.append("--user-data-dir=" + str(profile))
    return args, True


def _linux_group_has_live_processes(group_id, proc_root=None):
    """Return whether a Linux process group has live members, or None if unknown."""
    if proc_root is None:
        proc_root = PROC_ROOT
    try:
        entries = tuple(proc_root.iterdir())
    except OSError:
        return None

    for entry in entries:
        if not entry.name.isdecimal():
            continue
        try:
            stat = (entry / "stat").read_text(encoding="ascii")
        except FileNotFoundError:
            continue
        except OSError:
            return None

        # comm is parenthesized but may itself contain spaces or parentheses.
        try:
            fields = stat.rsplit(")", 1)[1].split()
            state = fields[0]
            process_group = int(fields[2])
        except (IndexError, ValueError):
            return None
        if process_group == group_id and state not in {"Z", "X"}:
            return True
    return False


def _group_exists(group_id):
    try:
        os.killpg(group_id, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    if sys.platform.startswith("linux"):
        has_live_processes = _linux_group_has_live_processes(group_id)
        if has_live_processes is not None:
            return has_live_processes
    return True


def _stop_posix_group(group_id, process, grace=0.8):
    if group_id <= 1 or group_id == os.getpgrp():
        return False

    try:
        os.killpg(group_id, signal.SIGTERM)
    except ProcessLookupError:
        if process is not None:
            process.poll()
        return True
    except OSError:
        return False

    deadline = time.monotonic() + grace
    while time.monotonic() < deadline and _group_exists(group_id):
        if process is not None:
            process.poll()
        time.sleep(0.04)

    if _group_exists(group_id):
        try:
            os.killpg(group_id, signal.SIGKILL)
        except ProcessLookupError:
            pass
        except OSError:
            return False

    if process is not None:
        try:
            process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            return False

    deadline = time.monotonic() + 1.0
    while time.monotonic() < deadline and _group_exists(group_id):
        time.sleep(0.04)
    return not _group_exists(group_id)


class _WindowsJob:
    """A kill-on-close Windows Job Object for the test worker and descendants."""

    def __init__(self):
        from ctypes import wintypes

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        self._kernel = kernel
        kernel.CreateJobObjectW.argtypes = [wintypes.LPVOID, wintypes.LPCWSTR]
        kernel.CreateJobObjectW.restype = wintypes.HANDLE
        kernel.SetInformationJobObject.argtypes = [
            wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD,
        ]
        kernel.SetInformationJobObject.restype = wintypes.BOOL
        kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        kernel.AssignProcessToJobObject.restype = wintypes.BOOL
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel.CloseHandle.restype = wintypes.BOOL
        kernel.QueryInformationJobObject.argtypes = [
            wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD,
            ctypes.POINTER(wintypes.DWORD),
        ]
        kernel.QueryInformationJobObject.restype = wintypes.BOOL
        kernel.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
        kernel.TerminateJobObject.restype = wintypes.BOOL

        class BasicAccounting(ctypes.Structure):
            _fields_ = [
                ("TotalUserTime", ctypes.c_longlong),
                ("TotalKernelTime", ctypes.c_longlong),
                ("ThisPeriodTotalUserTime", ctypes.c_longlong),
                ("ThisPeriodTotalKernelTime", ctypes.c_longlong),
                ("TotalPageFaultCount", wintypes.DWORD),
                ("TotalProcesses", wintypes.DWORD),
                ("ActiveProcesses", wintypes.DWORD),
                ("TotalTerminatedProcesses", wintypes.DWORD),
            ]

        self._basic_accounting = BasicAccounting

        class BasicLimit(ctypes.Structure):
            _fields_ = [
                ("PerProcessUserTimeLimit", ctypes.c_longlong),
                ("PerJobUserTimeLimit", ctypes.c_longlong),
                ("LimitFlags", wintypes.DWORD),
                ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t),
                ("ActiveProcessLimit", wintypes.DWORD),
                ("Affinity", ctypes.c_size_t),
                ("PriorityClass", wintypes.DWORD),
                ("SchedulingClass", wintypes.DWORD),
            ]

        class IoCounters(ctypes.Structure):
            _fields_ = [
                ("ReadOperationCount", ctypes.c_ulonglong),
                ("WriteOperationCount", ctypes.c_ulonglong),
                ("OtherOperationCount", ctypes.c_ulonglong),
                ("ReadTransferCount", ctypes.c_ulonglong),
                ("WriteTransferCount", ctypes.c_ulonglong),
                ("OtherTransferCount", ctypes.c_ulonglong),
            ]

        class ExtendedLimit(ctypes.Structure):
            _fields_ = [
                ("BasicLimitInformation", BasicLimit),
                ("IoInfo", IoCounters),
                ("ProcessMemoryLimit", ctypes.c_size_t),
                ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t),
                ("PeakJobMemoryUsed", ctypes.c_size_t),
            ]

        self._handle = kernel.CreateJobObjectW(None, None)
        if not self._handle:
            raise OSError(ctypes.get_last_error(), "CreateJobObjectW failed")
        limits = ExtendedLimit()
        limits.BasicLimitInformation.LimitFlags = 0x00002000  # KILL_ON_JOB_CLOSE
        if not kernel.SetInformationJobObject(
            self._handle, 9, ctypes.byref(limits), ctypes.sizeof(limits)
        ):
            error = ctypes.get_last_error()
            self.close()
            raise OSError(error, "SetInformationJobObject failed")

    def assign(self, process):
        from ctypes import wintypes

        handle = wintypes.HANDLE(int(process._handle))
        if not self._kernel.AssignProcessToJobObject(self._handle, handle):
            raise OSError(ctypes.get_last_error(), "AssignProcessToJobObject failed")

    def active_processes(self):
        info = self._basic_accounting()
        returned = ctypes.c_uint32()
        if not self._kernel.QueryInformationJobObject(
            self._handle, 1, ctypes.byref(info), ctypes.sizeof(info), ctypes.byref(returned)
        ):
            raise OSError(ctypes.get_last_error(), "QueryInformationJobObject failed")
        return info.ActiveProcesses

    def terminate_remaining(self, timeout=2.0):
        if not self._handle:
            return False
        try:
            if self.active_processes() == 0:
                return True
            if not self._kernel.TerminateJobObject(self._handle, 1):
                return False
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                if self.active_processes() == 0:
                    return True
                time.sleep(0.04)
            return self.active_processes() == 0
        except OSError:
            return False

    def close(self):
        if self._handle:
            handle, self._handle = self._handle, None
            if not self._kernel.CloseHandle(handle):
                return False
        return True

    def cleanup(self):
        no_processes = self.terminate_remaining()
        return self.close() and no_processes


def _windows_worker(command, cwd, env, stdout=None, stderr=None):
    creationflags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    worker_script = str(Path(__file__).resolve())
    job = _WindowsJob()
    worker = None
    try:
        worker = subprocess.Popen(
            [sys.executable, worker_script, "--_aec-test-worker"],
            cwd=str(cwd),
            env=env,
            stdin=subprocess.PIPE,
            stdout=stdout,
            stderr=stderr,
            creationflags=creationflags,
        )
        job.assign(worker)
        payload = json.dumps({"command": command, "cwd": str(cwd)}).encode("utf-8") + b"\n"
        worker.stdin.write(payload)
        worker.stdin.close()
        return worker, job, "windows_job_object"
    except BaseException:
        if worker is not None:
            try:
                if worker.stdin and not worker.stdin.closed:
                    worker.stdin.close()
                if worker.poll() is None:
                    worker.terminate()
                worker.wait(timeout=2)
            except (OSError, subprocess.TimeoutExpired):
                pass
        job.close()
        raise


def _windows_worker_main():
    line = sys.stdin.buffer.readline()
    if not line:
        return 2
    try:
        payload = json.loads(line)
        command = payload["command"]
        cwd = payload["cwd"]
        if not isinstance(command, list) or not command or not all(isinstance(x, str) for x in command):
            return 2
        process = subprocess.Popen(
            command, cwd=cwd, env=os.environ.copy(), stdin=subprocess.DEVNULL,
        )
        return process.wait()
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        print("AEC test worker:", exc, file=sys.stderr)
        return 2


def run_test(command, cwd, state_root, timeout=None):
    """Run a foreground test command and clean its isolated process scope."""
    if not isinstance(command, (list, tuple)) or not command or not command[0]:
        raise TestRunError("provide a test command after --")
    if not all(isinstance(arg, str) and "\x00" not in arg for arg in command):
        raise TestRunError("test command arguments must be strings without NUL bytes")
    if timeout is not None and (not isinstance(timeout, (int, float)) or not math.isfinite(timeout) or timeout <= 0):
        raise TestRunError("timeout must be a positive number of seconds")

    cwd = Path(cwd).expanduser().resolve()
    if not cwd.is_dir():
        raise TestRunError("test working directory is not a directory: " + str(cwd))

    run_id = uuid.uuid4().hex
    runs_root = _runtime_directory(state_root)
    run_dir = runs_root / run_id
    run_dir.mkdir(mode=0o700)
    record_path = run_dir / "session.json"
    browser_profile = Path(tempfile.mkdtemp(prefix="chrome-profile-", dir=run_dir))
    try:
        prepared_command, direct_chrome = _prepare_command(command, browser_profile)
    except TestRunError:
        shutil.rmtree(run_dir, ignore_errors=True)
        raise

    record = {
        "schema_version": 1,
        "run_id": run_id,
        "status": "starting",
        "started_at": _now(),
        "working_directory": str(cwd),
        "command_executable": Path(command[0]).name,
        "argument_count": len(command) - 1,
        "resources": {
            "ownership": "aec_test_run",
            "process_scope": "pending",
            "process_id": None,
            "process_group_id": None,
            "browser_profile": str(browser_profile),
            "direct_chrome_isolated": direct_chrome,
        },
        "cleanup": {"status": "pending", "browser_profile_removed": False},
        "output": {
            "stdout_log": str(run_dir / "stdout.log"),
            "stderr_log": str(run_dir / "stderr.log"),
            "stdout_bytes": 0,
            "stderr_bytes": 0,
            "stdout_total_bytes": 0,
            "stderr_total_bytes": 0,
            "max_bytes_per_stream": MAX_OUTPUT_LOG_BYTES,
            "truncated": False,
            "status": "pending",
            "permissions": "0600",
        },
    }
    try:
        for log_path in (run_dir / "stdout.log", run_dir / "stderr.log"):
            stream = _open_run_log(log_path)
            stream.close()
        _write_record(record_path, record)
    except OSError as exc:
        shutil.rmtree(run_dir, ignore_errors=True)
        raise TestRunError("cannot create the AEC test-run record or private output logs: " + str(exc)) from exc
    print("AEC test run " + run_id + " started; owned resources are isolated.", flush=True)

    env = os.environ.copy()
    env.update({
        "AEC_TEST_RUN_ID": run_id,
        "AEC_TEST_RUN_DIR": str(run_dir),
        "AEC_TEST_BROWSER_PROFILE": str(browser_profile),
    })
    process = None
    job = None
    group_id = None
    process_scope = "windows_job_object" if os.name == "nt" else "posix_process_group"
    status = "launch_failed"
    exit_code = 2
    cleanup_ok = True
    previous_term = None
    capture_threads = []
    capture_results = {}

    def handle_term(signum, frame):
        raise _RunInterrupted(signum)

    try:
        if hasattr(signal, "SIGTERM"):
            previous_term = signal.signal(signal.SIGTERM, handle_term)
        if os.name == "nt":
            process, job, process_scope = _windows_worker(
                prepared_command, cwd, env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            )
        else:
            process = subprocess.Popen(
                prepared_command,
                cwd=str(cwd),
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                start_new_session=True,
            )
            group_id = process.pid
        for name, pipe in (("stdout", process.stdout), ("stderr", process.stderr)):
            if pipe is None:
                continue
            thread = threading.Thread(
                target=lambda key=name, stream=pipe: capture_results.__setitem__(
                    key, _capture_output_stream(stream, run_dir / f"{key}.log")
                ),
                name=f"aec-test-log-{name}",
                daemon=True,
            )
            capture_threads.append(thread)
            thread.start()

        record["status"] = "running"
        record["resources"].update({
            "process_scope": process_scope,
            "process_id": process.pid,
            "process_group_id": group_id,
        })
        _write_record(record_path, record)

        try:
            exit_code = process.wait(timeout=timeout)
            status = "completed" if exit_code == 0 else "failed"
        except subprocess.TimeoutExpired:
            status = "timed_out"
            exit_code = 124
        except KeyboardInterrupt:
            status = "interrupted"
            exit_code = 130
        except _RunInterrupted as exc:
            status = "interrupted"
            exit_code = 128 + exc.signum
    except _RunInterrupted as exc:
        status = "interrupted"
        exit_code = 128 + exc.signum
    except KeyboardInterrupt:
        status = "interrupted"
        exit_code = 130
    except (OSError, subprocess.SubprocessError) as exc:
        print("AEC test run launch failed: " + str(exc), file=sys.stderr)
        status = "launch_failed"
        exit_code = 2
    finally:
        if process is not None:
            if os.name != "nt" and group_id is None:
                group_id = process.pid
            record["resources"].update({
                "process_scope": process_scope,
                "process_id": process.pid,
                "process_group_id": group_id,
            })
            if os.name == "nt":
                try:
                    cleanup_ok = job.cleanup() if job is not None else False
                except OSError:
                    cleanup_ok = False
                if process.poll() is None:
                    try:
                        process.wait(timeout=2)
                    except subprocess.TimeoutExpired:
                        cleanup_ok = False
            else:
                cleanup_ok = _stop_posix_group(group_id, process)
        try:
            if previous_term is not None:
                signal.signal(signal.SIGTERM, previous_term)
        except (ValueError, OSError):
            pass

        for thread in capture_threads:
            thread.join(timeout=5)
        output_ok = (
            all(not thread.is_alive() for thread in capture_threads)
            and len(capture_results) == len(capture_threads)
        )
        for name in ("stdout", "stderr"):
            captured = capture_results.get(name, {
                "total_bytes": 0, "stored_bytes": 0, "truncated": False, "error": None,
            })
            record["output"][name + "_bytes"] = captured["stored_bytes"]
            record["output"][name + "_total_bytes"] = captured["total_bytes"]
            record["output"]["truncated"] = record["output"]["truncated"] or captured["truncated"]
            if captured["error"]:
                output_ok = False
                record["output"][name + "_error"] = captured["error"][:300]
        record["output"]["status"] = (
            "FAILED" if not output_ok else "TRUNCATED" if record["output"]["truncated"] else "COMPLETE"
        )

        profile_removed = False
        if cleanup_ok:
            try:
                shutil.rmtree(browser_profile)
                profile_removed = True
            except FileNotFoundError:
                profile_removed = True
            except OSError:
                cleanup_ok = False

        if not cleanup_ok:
            status = "cleanup_failed"
        record["status"] = status
        record["finished_at"] = _now()
        record["exit_code"] = exit_code
        record["cleanup"] = {
            "status": "complete" if cleanup_ok else "failed",
            "browser_profile_removed": profile_removed,
        }
        try:
            _write_record(record_path, record)
        except OSError as exc:
            print("AEC test run record update failed: " + str(exc), file=sys.stderr)
            cleanup_ok = False
            status = "cleanup_failed"

    print(
        "AEC test run " + run_id + " finished: status=" + status
        + " exit_code=" + str(exit_code)
        + " cleanup=" + ("complete" if cleanup_ok else "FAILED")
        + " stdout_log=" + str(record["output"]["stdout_log"])
        + " (" + str(record["output"]["stdout_bytes"]) + "/"
        + str(record["output"]["stdout_total_bytes"]) + " B)"
        + " stderr_log=" + str(record["output"]["stderr_log"])
        + " (" + str(record["output"]["stderr_bytes"]) + "/"
        + str(record["output"]["stderr_total_bytes"]) + " B)"
        + " output=" + str(record["output"]["status"]),
        flush=True,
    )
    if not cleanup_ok:
        print("AEC test run cleanup failed; inspect " + str(record_path), file=sys.stderr)
        return 3
    return 3 if not output_ok else exit_code


if __name__ == "__main__" and sys.argv[1:] == ["--_aec-test-worker"]:
    raise SystemExit(_windows_worker_main())
