"""Build and inventory the local Windows onedir package."""

import hashlib
import json
import os
import platform
import shutil
import sqlite3
import ssl
import subprocess
import sys
from importlib.metadata import distribution, version
from pathlib import Path
from tempfile import mkdtemp
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from app.models.builtin_maps import RESOURCE_DEST, read_builtin_maps

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
LOCK = TOOLS / "windows-internal-requirements.txt"
PYTHON = "3.14.6"
LABEL = "Internal local homologation only. Public distribution is pending P0-4."
QT_LICENSE = "LGPL-3.0-only route under review"
CRT = {"msvcp140.dll", "msvcp140_1.dll", "msvcp140_2.dll",
       "vcruntime140.dll", "vcruntime140_1.dll"}
PYTHON_NATIVE = {
    "python3.dll", "python314.dll", "select.pyd", "unicodedata.pyd", "pyexpat.pyd",
    "_asyncio.pyd", "_bz2.pyd", "_ctypes.pyd", "_decimal.pyd", "_elementtree.pyd",
    "_hashlib.pyd", "_lzma.pyd", "_multiprocessing.pyd", "_overlapped.pyd",
    "_queue.pyd", "_socket.pyd", "_sqlite3.pyd", "_ssl.pyd", "_uuid.pyd",
    "_wmi.pyd", "_zstd.pyd", "libssl-3.dll", "libcrypto-3.dll", "libffi-8.dll",
    "sqlite3.dll",
}
QT_NATIVE = {
    "QtCore.pyd", "QtGui.pyd", "QtWidgets.pyd", "QtNetwork.pyd", "pyside6.abi3.dll",
    "Qt6Core.dll", "Qt6Gui.dll", "Qt6Widgets.dll", "Qt6Network.dll",
    "plugins/platforms/qwindows.dll", "plugins/imageformats/qjpeg.dll",
    "plugins/imageformats/qwebp.dll", "plugins/styles/qmodernwindowsstyle.dll",
    "plugins/tls/qschannelbackend.dll",
}
PILLOW_NATIVE = {"_imaging", "_imagingcms", "_avif", "_webp"}
BOOTLOADER_ENTRIES = {
    "struct", "pyimod01_archive", "pyimod02_importers", "pyimod03_ctypes",
    "pyimod04_pywin32", "pyiboot01_bootstrap",
}
UPSTREAM_LICENSES = {
    "GPL-3.0-only.txt": ("Qt", "6.12.0", "GPL-3.0-only", "https://github.com/qt/qtbase/blob/v6.12.0/LICENSES/GPL-3.0-only.txt"),
    "LGPL-3.0-only.txt": ("Qt", "6.12.0", "LGPL-3.0-only", "https://github.com/qt/qtbase/blob/v6.12.0/LICENSES/LGPL-3.0-only.txt"),
    "OpenSSL-LICENSE.txt": ("OpenSSL", "3.5.7", "Apache-2.0", "https://github.com/openssl/openssl/blob/openssl-3.5.7/LICENSE.txt"),
    "libffi-LICENSE": ("libffi", "3.4.4", "MIT", "https://github.com/libffi/libffi/blob/v3.4.4/LICENSE"),
}
LICENSE_FILES = {
    "Pillow": "LICENSE",
    "PyInstaller": "COPYING.txt",
}


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def describe(path, component, release, license_name, origin, status="Public review pending"):
    return {
        "path": str(path), "component": component, "version": release, "license": license_name,
        "origin": origin, "approval": status,
    }


def pe_version(path):
    import pefile

    with pefile.PE(str(path), fast_load=True) as binary:
        binary.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_RESOURCE"]])
        info = binary.VS_FIXEDFILEINFO[0]
        parts = (info.FileVersionMS >> 16, info.FileVersionMS & 0xffff,
                 info.FileVersionLS >> 16, info.FileVersionLS & 0xffff)
        return ".".join(map(str, parts))


def wheel_source(source, package):
    wheel = distribution(package)
    for entry in wheel.files or ():
        if wheel.locate_file(entry).resolve() == source:
            return f"{wheel.metadata['Name']} wheel/{entry.as_posix()}"
    raise ValueError(f"{source.name} is absent from {package} wheel RECORD")


def module_origin(source, base, site):
    if source.is_relative_to(site):
        package_dir = source.relative_to(site).parts[0]
        names = {"PIL": ("Pillow", "MIT-CMU"), "PySide6": ("PySide6_Essentials", QT_LICENSE),
                 "shiboken6": ("shiboken6", QT_LICENSE), "PyInstaller": ("PyInstaller", "GPL-2.0 with bootloader exception")}
        package, license_name = names[package_dir]
        return package, version(package), license_name, wheel_source(source, package)
    if source.is_relative_to(ROOT) and (
        source == ROOT / "main.py" or
        (source.is_relative_to(ROOT / "app") and source.suffix == ".py")
    ):
        return "Tarkov Wiki Lite", "V1.0 internal", "Maintainer source, public grant pending", source.relative_to(ROOT).as_posix()
    if source.is_relative_to(base / "Lib"):
        return "CPython", PYTHON, "PSF and bundled notices", "CPython/" + source.relative_to(base).as_posix()
    raise ValueError(f"Unidentified module origin: {source.name}")


def builtin_map_resources():
    """Return only manifest-listed assets from the opted-in release pack."""
    configured = os.environ.get("EXFILDESK_BUILTIN_MAPS")
    if not configured:
        return {}
    from app.models.maps_catalog import MAPS

    root = Path(configured).resolve()
    maps = read_builtin_maps(root)
    catalog = {(location, edition.id) for location, editions in MAPS.items() for edition in editions}
    files = {}
    for entry in maps:
        if (entry.location, entry.edition_id) not in catalog:
            raise ValueError(f"Unknown catalog edition for built-in map: {entry.id}")
        for asset in (entry.path, entry.license_file):
            destination = f"{RESOURCE_DEST}/{asset.relative_to(root).as_posix()}"
            previous = files.get(destination)
            if previous and previous[1] != entry.license_name:
                raise ValueError(f"Conflicting licenses for {destination}")
            files[destination] = (asset, entry.license_name, entry.source_url)
    files[f"{RESOURCE_DEST}/manifest.json"] = (
        (root / "manifest.json").resolve(), "Map pack index", "Maintainer-supplied map manifest",
    )
    if len({name.casefold() for name in files}) != len(files):
        raise ValueError("Built-in maps have conflicting Windows filenames")
    return files


def builtin_map_datas():
    return [(str(path), str(Path(name).parent))
            for name, (path, _, _) in builtin_map_resources().items()]


def external_record(name, source, kind, base, site, work, map_resources=None):
    path = "_internal/" + name
    if name == "base_library.zip" and kind == "DATA" and source == work / name:
        return describe(path, "CPython", PYTHON, "PSF and bundled notices", "PyInstaller subset of CPython stdlib")
    if kind == "DATA" and map_resources and name in map_resources:
        expected, license_name, origin = map_resources[name]
        if source != expected.resolve():
            raise ValueError(f"Unexpected source for bundled map resource: {name}")
        return describe(path, "Built-in maps", "Manifest v1", license_name, origin,
                        status="Included from explicitly supplied map pack")
    if kind not in {"BINARY", "EXTENSION"}:
        raise ValueError(f"Unexpected bundled resource: {name}")
    parent, filename = Path(name).parent.as_posix(), Path(name).name
    if filename.lower() in CRT:
        if parent == "." and source.parent == base and source.name.lower() == filename.lower():
            origin = f"CPython installer/{source.name}"
        elif parent in {"PySide6", "shiboken6"} and source.parent == site / parent:
            package = "PySide6_Essentials" if parent == "PySide6" else "shiboken6"
            origin = wheel_source(source, package)
        else:
            raise ValueError(f"Unexpected MSVC source for {name}")
        return describe(path, "Microsoft Visual C++ Runtime", pe_version(source),
                        "Microsoft Visual Studio REDIST terms", origin)
    if parent == "." and filename in PYTHON_NATIVE and source.parent in {base, base / "DLLs"}:
        origin = f"CPython installer/{source.relative_to(base).as_posix()}"
        if filename == "sqlite3.dll":
            return describe(path, "SQLite", sqlite3.sqlite_version, "Public domain upstream", origin)
        if filename in {"libssl-3.dll", "libcrypto-3.dll"}:
            return describe(path, "OpenSSL", ssl.OPENSSL_VERSION.split()[1], "Apache-2.0", origin)
        if filename == "libffi-8.dll":
            return describe(path, "libffi", "3.4.4", "MIT", origin)
        return describe(path, "CPython", PYTHON, "PSF and bundled notices", origin)
    if name.startswith("PySide6/") and name.removeprefix("PySide6/") in QT_NATIVE:
        origin = wheel_source(source, "PySide6_Essentials")
        component = "Qt plugin" if "/plugins/" in name else "Qt" if filename.startswith("Qt6") else "PySide6"
        return describe(path, component, version("PySide6_Essentials"), QT_LICENSE, origin)
    if parent == "shiboken6" and filename in {"Shiboken.pyd", "shiboken6.abi3.dll"}:
        return describe(path, "Shiboken6", version("shiboken6"), QT_LICENSE, wheel_source(source, "shiboken6"))
    if parent == "PIL" and filename.split(".")[0] in PILLOW_NATIVE:
        return describe(path, "Pillow", version("Pillow"), "MIT-CMU and codec notices", wheel_source(source, "Pillow"))
    raise ValueError(f"Unapproved collection entry: {name}")


def include_documents(staging, base):
    records = {}
    sources = [
        (ROOT / "docs/V1_0_WINDOWS_INTERNAL_BUILD.md", "INTERNAL-BUILD.md", "Project documentation"),
        (ROOT / "THIRD_PARTY_NOTICES.md", "THIRD_PARTY_NOTICES.md", "Project documentation"),
        (base / "LICENSE.txt", "licenses/CPython.txt", "CPython"),
    ]
    for package, filename in LICENSE_FILES.items():
        wheel = distribution(package)
        entry, = (p for p in wheel.files if p.name == filename and "dist-info" in str(p))
        sources.append((wheel.locate_file(entry), f"licenses/{package}-{filename}", package))
    for source, target, component in sources:
        dest = staging / target
        dest.parent.mkdir(exist_ok=True)
        shutil.copyfile(source, dest)
        release = "V1.0 internal" if component == "Project documentation" else PYTHON if component == "CPython" else version(component)
        records[target] = describe(target, component, release, "See document", source.name)
    for filename, details in UPSTREAM_LICENSES.items():
        target = f"licenses/{filename}"
        shutil.copyfile(TOOLS / "windows-internal-licenses" / filename, staging / target)
        records[target] = describe(target, *details, status="Upstream license text")
    return records


def collect_external(entries, work):
    base = Path(sys.base_prefix).resolve()
    site = Path(sys.prefix, "Lib", "site-packages").resolve()
    records = {}
    map_resources = builtin_map_resources()
    for name, source, kind in entries:
        row = external_record(Path(name).as_posix(), Path(source).resolve(), kind, base, site, work, map_resources)
        if row["path"] in records:
            raise ValueError(f"Duplicate collection entry: {name}")
        records[row["path"]] = row
    missing = {f"_internal/{name}" for name in map_resources} - records.keys()
    if missing:
        raise ValueError(f"Built-in map assets missing from collection: {sorted(missing)}")
    return records


def inventory(staging, work, dependencies):
    from PyInstaller.archive.readers import CArchiveReader

    base = Path(sys.base_prefix).resolve()
    site = Path(sys.prefix, "Lib", "site-packages").resolve()
    collected = json.loads((work / "inventory-input.json").read_text(encoding="utf-8"))
    records = collect_external(collected["external"], work)
    exe = staging / "TarkovWikiLite.exe"
    archive = CArchiveReader(str(exe))
    pyz = archive.open_embedded_archive("PYZ.pyz")
    modules = {name: (Path(source).resolve(), kind) for name, source, kind in collected["python"]}
    scripts = {name: Path(source).resolve() for name, source, _ in collected["scripts"]}
    embedded = []
    for name in sorted(pyz.toc):
        source, kind = modules[name]
        if kind not in {"PYMODULE", "PYMODULE-1", "PYMODULE-2"}:
            raise ValueError(f"Unexpected embedded module type: {name}")
        embedded.append(describe(name, *module_origin(source, base, site)))
    for name, (_, _, _, _, kind) in sorted(archive.toc.items()):
        if name == "PYZ.pyz" and kind == "z":
            continue
        if name in scripts and kind == "s":
            embedded.append(describe(name, *module_origin(scripts[name], base, site)))
        elif name in BOOTLOADER_ENTRIES and kind in {"m", "s"}:
            embedded.append(describe(name, "PyInstaller", version("PyInstaller"), "GPL-2.0 with bootloader exception", "PyInstaller bootstrap"))
        else:
            raise ValueError(f"Unexpected executable archive entry: {name}")
    with ZipFile(staging / "_internal/base_library.zip") as stdlib:
        stdlib_entries = sorted(stdlib.namelist())
        if any(not name.endswith(".pyc") for name in stdlib_entries):
            raise ValueError("Unexpected non-Python resource in the stdlib archive")
    records[exe.name] = describe(exe.name, "Tarkov Wiki Lite / PyInstaller", f"V1.0 internal / {version('PyInstaller')}",
                                "Maintainer source and PyInstaller bootloader exception", "main.py + PYZ + Windows x64 runw bootloader")
    records.update(include_documents(staging, base))
    actual = {p.relative_to(staging).as_posix() for p in staging.rglob("*") if p.is_file()}
    if actual != records.keys():
        raise ValueError(f"Staging differs from inventory: {sorted(actual ^ records.keys())}")
    for name, row in records.items():
        path = staging / name
        row.update(bytes=path.stat().st_size, sha256=digest(path))
    return {
        "schema": 1, "scope": LABEL, "python": sys.version, "platform": platform.platform(),
        "dependencies": dependencies, "files": [records[n] for n in sorted(records)],
        "resource_audit": {
            "reference": "docs/V1_0_RESOURCE_MANIFEST.md",
            "project_data_files": sorted(name for name, row in records.items() if row["component"] == "Built-in maps"),
            "project_code": "Internal maintainer build only. Public approval pending.",
            "public_review": "Native and embedded dependency review remains open.",
        },
        "executable_archive_modules": embedded, "base_library_modules": stdlib_entries,
        "inputs": {p.relative_to(ROOT).as_posix(): digest(p) for p in sorted(
            [ROOT / "main.py", LOCK, TOOLS / "windows-internal.spec", Path(__file__).resolve(),
             ROOT / "docs/V1_0_RESOURCE_MANIFEST.md", ROOT / "docs/V1_0_WINDOWS_INTERNAL_BUILD.md",
             ROOT / "THIRD_PARTY_NOTICES.md",
             *(TOOLS / "windows-internal-licenses" / name for name in UPSTREAM_LICENSES),
             *(ROOT / row["origin"] for row in embedded
               if row["component"] == "Tarkov Wiki Lite" and row["origin"] != "main.py")]
        )},
    }


def make_zip(staging, target, manifest):
    archive_root = staging.name
    with ZipFile(target, "x", compression=ZIP_DEFLATED, compresslevel=6) as archive:
        for row in manifest["files"]:
            name = row["path"]
            data = (staging / name).read_bytes()
            if hashlib.sha256(data).hexdigest() != row["sha256"]:
                raise ValueError(f"Staging changed during ZIP assembly: {name}")
            archive.writestr(ZipInfo(f"{archive_root}/{name}"), data, compress_type=ZIP_DEFLATED, compresslevel=6)
    with ZipFile(target) as archive:
        if archive.testzip() is not None:
            raise ValueError("ZIP integrity check failed")


def main():
    if sys.platform != "win32" or platform.machine().upper() != "AMD64" or platform.python_version() != PYTHON:
        raise SystemExit(f"Use CPython {PYTHON} x64 on Windows.")
    if sys.prefix == sys.base_prefix:
        raise SystemExit("Use a dedicated virtual environment with the locked build dependencies.")
    dependencies = {}
    for line in LOCK.read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            requirement, wheel_hash = line.split(" --hash=")
            package, release = requirement.split("==")
            if version(package) != release:
                raise SystemExit(f"Install the exact lockfile version of {package}.")
            dependencies[package] = {"version": release, "wheel_hash": wheel_hash}
    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    output = Path(mkdtemp(prefix="windows-internal-", dir=dist))
    staging = output / "staging" / "TarkovWikiLite"
    work = output / "work" / "windows-internal"
    print(f"Internal build directory: {output.relative_to(ROOT)}", flush=True)
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    env.update(PYTHONHASHSEED="0", PYTHONNOUSERSITE="1", PYINSTALLER_CONFIG_DIR=str(output / "pyinstaller-cache"))
    command = [
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--workpath",
        str(work.parent.relative_to(ROOT)), "--distpath", str(staging.parent.relative_to(ROOT)),
        "tools/windows-internal.spec",
    ]
    with (output / "build.log").open("w", encoding="utf-8") as log:
        subprocess.run(command, cwd=ROOT, env=env, check=True, stdout=log, stderr=subprocess.STDOUT)
    manifest = inventory(staging, work, dependencies)
    manifest["command"] = [f"python-{PYTHON}-x64", *command[1:]]
    zip_path = output / "TarkovWikiLite-windows-x64-INTERNAL.zip"
    make_zip(staging, zip_path, manifest)
    staging.rename(output / staging.name)
    manifest["zip"] = {"path": zip_path.name, "bytes": zip_path.stat().st_size, "sha256": digest(zip_path)}
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    (output / "SHA256SUMS.txt").write_text(f"{manifest['zip']['sha256']}  {zip_path.name}\n", encoding="ascii")
    print(f"{zip_path.name}: {zip_path.stat().st_size:,} bytes, SHA-256 {manifest['zip']['sha256']}")


if __name__ == "__main__":
    main()
