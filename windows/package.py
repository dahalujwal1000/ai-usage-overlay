"""Archive the tested application directory, preserving its portable layout."""
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

root = Path.cwd()
output = root.parent / "AI-Usage-Overlay-Windows-x64.zip"
required = {
    "AI Usage Overlay.cmd", "Add to Start.cmd", "start.py", "overlay.py",
    "runtime/bin/pythonw.exe", "runtime/bin/python.exe", "runtime/bin/overlay-reader.exe",
    "runtime/bin/libgtk-3-0.dll", "runtime/share/glib-2.0/schemas/gschemas.compiled",
}

with ZipFile(output, "w", compression=ZIP_DEFLATED, compresslevel=4) as archive:
    for path in root.rglob("*"):
        if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc":
            archive.write(path, path.relative_to(root))

with ZipFile(output) as archive:
    missing = required.difference(archive.namelist())
    if missing:
        raise RuntimeError(f"Missing application files {missing}")
    damaged = archive.testzip()
    if damaged:
        raise RuntimeError(f"Corrupt archive member {damaged}")
    print(f"Verified {len(archive.namelist())} files in {output.name}")
