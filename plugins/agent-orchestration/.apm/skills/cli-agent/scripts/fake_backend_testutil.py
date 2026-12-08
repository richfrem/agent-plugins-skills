"""Test helpers for real fixture backend processes on POSIX and Windows.

Purpose:
    Create executable stand-ins for CLI backends and check process liveness, so the
    dispatcher tests never fall through to a real installed CLI.

Key Input Dependencies:
    - On Windows, the console launcher bundled with pip (pip/_vendor/distlib/t64.exe).
"""
import io
import os
import sys
import zipfile
from pathlib import Path


def write_executable(directory: Path, name: str, source: str) -> Path:
    """Write a Python program that PATH lookup and Popen can run directly.

    Args:
        directory: Folder that receives the executable.
        name: Command name without an extension.
        source: Python source without a shebang line.

    Returns:
        Path of the file to execute (``name.exe`` on Windows).
    """
    shebang = f"#!{sys.executable}\n"
    if os.name != "nt":
        path = directory / name
        path.write_text(shebang + source, encoding="utf-8")
        path.chmod(0o755)
        return path
    import pip._vendor.distlib as distlib

    arch = "-arm" if os.environ.get("PROCESSOR_ARCHITECTURE") == "ARM64" else ""
    launcher = (Path(distlib.__file__).parent / f"t64{arch}.exe").read_bytes()
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr("__main__.py", source)
    path = directory / f"{name}.exe"
    path.write_bytes(launcher + shebang.encode("utf-8") + archive.getvalue())
    return path


def is_alive(pid: int) -> bool:
    """Return True while the process is running.

    ``os.kill(pid, 0)`` is not a probe on Windows, so query the exit code there.
    """
    if os.name != "nt":
        try:
            os.kill(pid, 0)
            return True
        except ProcessLookupError:
            return False
    import ctypes

    kernel32 = ctypes.windll.kernel32
    handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return False
    try:
        code = ctypes.c_ulong()
        kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
        return code.value == 259  # STILL_ACTIVE
    finally:
        kernel32.CloseHandle(handle)
