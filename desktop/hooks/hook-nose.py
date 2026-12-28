# Ship PyNose as replaceable source, outside the embedded PYZ archive.
from PyInstaller.utils.hooks import collect_data_files

module_collection_mode = "py"
datas = collect_data_files("nose", include_py_files=True, includes=["**/*.py"])
