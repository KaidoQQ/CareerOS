"""Generate PyInstaller's Windows version resource from the desktop version."""
import json
from pathlib import Path
import re


def resource(version):
    if not re.fullmatch(r"(?:0|[1-9][0-9]{0,4})(?:\.(?:0|[1-9][0-9]{0,4})){2}", version):
        raise ValueError("Expected major.minor.patch")
    numbers = (*map(int, version.split(".")), 0)
    if max(numbers) > 65535:
        raise ValueError("Windows version fields must fit in 16 bits")
    fields = dict(ProductName="CareerOS", FileDescription="CareerOS desktop runtime",
                  OriginalFilename="runtime.exe", InternalName="runtime",
                  FileVersion=version, ProductVersion=version)
    strings = ", ".join(f"StringStruct({k!r}, {v!r})" for k, v in fields.items())
    return f"""VSVersionInfo(
      ffi=FixedFileInfo(filevers={numbers}, prodvers={numbers}, mask=63, flags=0,
                        OS=0x40004, fileType=1, subtype=0, date=(0, 0)),
      kids=[StringFileInfo([StringTable('040904b0', [{strings}])]),
            VarFileInfo([VarStruct('Translation', [1033, 1200])])])"""


if __name__ == "__main__":
    root = Path(__file__).resolve().parent
    version = json.loads((root / "tauri.conf.json").read_text("utf8"))["version"]
    (root / "target/runtime.version").write_text(resource(version), encoding="utf8")
