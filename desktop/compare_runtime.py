"""Build the comparison runtime from a clean Windows venv. Local measurements only."""
from pathlib import Path
import shutil
import sys

dst = Path(__file__).resolve().parent / "out" / "isolated"
base = Path(sys.base_prefix)
if sys.prefix == sys.base_prefix or sys.platform != "win32":
    raise SystemExit("Use a disposable Windows venv")
dst.mkdir(parents=True)
for path in [base / "python.exe", *base.glob("*.dll")]:
    shutil.copyfile(path, dst / path.name)
skip = shutil.ignore_patterns("__pycache__", "site-packages", "idlelib", "tkinter", "ensurepip")
for name in ("Lib", "DLLs"):
    shutil.copytree(base / name, dst / name, ignore=skip)
shutil.copytree(Path(sys.prefix) / "Lib/site-packages", dst / "packages",
                ignore=shutil.ignore_patterns("__pycache__", "PyInstaller", "psutil*", "pip", "_pyinstaller*"))
shutil.copytree("job_studio", dst / "job_studio", ignore=shutil.ignore_patterns("__pycache__", "*.sqlite*", ".env*"))
shutil.copyfile("desktop/backend.py", dst / "backend.py")
(dst / "python._pth").write_text("Lib\nDLLs\npackages\npackages/win32\npackages/pywin32_system32\n.\n", encoding="ascii")
