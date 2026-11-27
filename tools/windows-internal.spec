# Internal Windows x64 build with an optional authorized map pack.
import json
from pathlib import Path

from tools.build_windows_internal import builtin_map_datas, collect_external

root = Path(SPECPATH).parent
analysis = Analysis(
    [str(root / "main.py")],
    pathex=[str(root)],
    datas=builtin_map_datas(),
    excludes=["tkinter", "PySide6.QtPdf", "PySide6.QtWebEngineCore", "PySide6.QtQml",
              "PySide6.QtQuick", "PIL.ImageQt", "PIL.ImageTk", "PIL._imagingtk"],
)
plugins = {
    "platforms/qwindows.dll",
    "imageformats/qjpeg.dll",
    "imageformats/qwebp.dll",
    "styles/qmodernwindowsstyle.dll",
    "tls/qschannelbackend.dll",
}
prefix = "PySide6/plugins/"
analysis.binaries = [
    entry for entry in analysis.binaries
    if not (name := Path(entry[0]).as_posix()).startswith(prefix)
    or name[len(prefix):] in plugins
]
# PyInstaller can discover native dependencies before filtering plugins.
# Keep only the Qt libraries used by the selected modules and plugins.
qt_dlls = {"Qt6Core.dll", "Qt6Gui.dll", "Qt6Network.dll", "Qt6Widgets.dll"}
analysis.binaries = [
    entry for entry in analysis.binaries
    if (not Path(entry[0]).name.startswith("Qt6") or Path(entry[0]).name in qt_dlls)
    and Path(entry[0]).name != "opengl32sw.dll"
]
assert plugins == {
    name[len(prefix):] for entry in analysis.binaries
    if (name := Path(entry[0]).as_posix()).startswith(prefix)
}, "A required Qt plugin was not collected"

analysis.datas = [
    entry for entry in analysis.datas
    if not Path(entry[0]).as_posix().startswith("PySide6/translations/")
]

collect_external(analysis.binaries + analysis.datas, Path(workpath).resolve())
Path(workpath, "inventory-input.json").write_text(
    json.dumps({"external": analysis.binaries + analysis.datas, "python": analysis.pure, "scripts": analysis.scripts}, indent=2),
    encoding="utf-8",
)

pyz = PYZ(analysis.pure)
exe = EXE(
    pyz, analysis.scripts, [], exclude_binaries=True,
    name="TarkovWikiLite", console=False, upx=False,
)
coll = COLLECT(exe, analysis.binaries, analysis.datas, upx=False, name="TarkovWikiLite")
