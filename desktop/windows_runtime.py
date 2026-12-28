"""Keep Windows prerequisites out of PyInstaller's COLLECT and its inventory."""
from pathlib import Path


def system_library(name):
    base = name.replace("\\", "/").rsplit("/", 1)[-1].lower()
    return base in {"ucrtbase.dll", "vcruntime140.dll", "vcruntime140_1.dll"} or (
        base.startswith("api-ms-win-") and base.endswith(".dll"))


def prepare_spec(path):
    spec = path.read_text("utf8")
    marker = "pyz = PYZ(a.pure)"
    if spec.count(marker) != 1 or "system_library" in spec:
        raise ValueError("Unexpected PyInstaller spec layout")
    filters = """from pathlib import Path
sys.path.insert(0, str(Path(SPECPATH).parent))
from windows_runtime import system_library
sys.path.pop(0)
a.binaries = [item for item in a.binaries if not system_library(item[0])]
a.datas = [item for item in a.datas if not system_library(item[0])]
"""
    path.write_text(spec.replace(marker, "import sys\n" + filters + marker), "utf8")


if __name__ == "__main__":
    prepare_spec(Path("desktop/target/runtime.spec"))
