"""Own only the descendants of one local browser session.

Windows keeps a kill-on-close Job handle in the HTTP parent. On POSIX a small
guardian holds the lifetime of the browser session's process group. On Linux
it also adopts and reaps grandchildren that detach from that group.
"""
import ctypes
import os
import signal
import time


class WindowsJob:
    def __init__(self, process):
        from ctypes import wintypes
        from ctypes import c_size_t

        class BasicLimits(ctypes.Structure):
            _fields_ = [
                ("process_time", ctypes.c_longlong), ("job_time", ctypes.c_longlong),
                ("flags", wintypes.DWORD), ("min_ws", c_size_t), ("max_ws", c_size_t),
                ("active", wintypes.DWORD), ("affinity", c_size_t),
                ("priority", wintypes.DWORD), ("scheduling", wintypes.DWORD),
            ]

        class Limits(ctypes.Structure):
            _fields_ = [
                ("basic", BasicLimits), ("io", ctypes.c_ulonglong * 6),
                ("process_memory", c_size_t), ("job_memory", c_size_t),
                ("peak_process", c_size_t), ("peak_job", c_size_t),
            ]

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        for name, result, args in (
            ("CreateJobObjectW", wintypes.HANDLE, (ctypes.c_void_p, wintypes.LPCWSTR)),
            ("SetInformationJobObject", wintypes.BOOL, (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD)),
            ("AssignProcessToJobObject", wintypes.BOOL, (wintypes.HANDLE, wintypes.HANDLE)),
            ("CloseHandle", wintypes.BOOL, (wintypes.HANDLE,)),
        ):
            fn = getattr(kernel, name)
            fn.restype, fn.argtypes = result, args
        self.kernel = kernel
        self.handle = kernel.CreateJobObjectW(None, None)
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())
        limits = Limits()
        limits.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not (kernel.SetInformationJobObject(self.handle, 9, ctypes.byref(limits), ctypes.sizeof(limits))
                and kernel.AssignProcessToJobObject(self.handle, process.sentinel)):
            error = ctypes.get_last_error()
            self.close()
            raise ctypes.WinError(error)

    def close(self):
        if self.handle:
            self.kernel.CloseHandle(self.handle)
            self.handle = None


def _reap_linux_children():
    # PR_SET_CHILD_SUBREAPER makes detached Chromium grandchildren ours when
    # their parents exit. Use direct child PIDs only; reap before reading again.
    while True:
        try:
            while os.waitpid(-1, os.WNOHANG)[0]:
                pass
        except ChildProcessError:
            return
        with open(f"/proc/self/task/{os.getpid()}/children") as stream:
            children = stream.read().split()
        for pid in children:
            try:
                os.kill(int(pid), signal.SIGKILL)
            except ProcessLookupError:
                pass
        time.sleep(0.02)


def guarded_entry(target, connection, args, parent_pid):
    if os.name == "nt":
        # Parent installs the Job before sending start. EOF means it went away.
        target(connection, *args)
        return
    import sys
    linux = sys.platform.startswith("linux")
    if linux:
        libc = ctypes.CDLL(None, use_errno=True)
        if libc.prctl(36, 1, 0, 0, 0) < 0:  # PR_SET_CHILD_SUBREAPER
            raise OSError(ctypes.get_errno(), "Cannot establish browser containment")
    stopping = False

    def stop(signum, frame):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, stop)
    pid = os.fork()
    if pid == 0:
        signal.signal(signal.SIGTERM, signal.SIG_DFL)
        os.setsid()
        try:
            target(connection, *args)
        finally:
            os._exit(0)
    connection.close()
    try:
        # Keep the departed group leader's PID reserved until group cleanup.
        while not stopping and os.getppid() == parent_pid:
            if os.waitid(os.P_PID, pid, os.WEXITED | os.WNOHANG | os.WNOWAIT):
                break
            time.sleep(0.1)
    finally:
        try:
            os.killpg(pid, signal.SIGKILL)
        except ProcessLookupError:
            try:
                os.kill(pid, signal.SIGKILL)  # Before setsid().
            except ProcessLookupError:
                pass
        if linux:
            _reap_linux_children()
        else:
            os.waitpid(pid, 0)
