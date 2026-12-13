# -*- mode: python ; coding: utf-8 -*-
# PyInstaller recipe for Matinee. Build with:  pyinstaller matinee.spec
import os
from PyInstaller.utils.hooks import collect_all, collect_submodules

SERVER = os.path.abspath(os.path.join(SPECPATH, "..", "..", "server"))
FFMPEG_DIR = os.path.join(SPECPATH, "ffmpeg")  # holds ffmpeg.exe when building the Windows app

datas = [(os.path.join(SERVER, "app", "static"), os.path.join("app", "static"))]
binaries = []
hiddenimports = collect_submodules("uvicorn") + ["sqlalchemy.dialects.sqlite"]

# Packages that load data files or modules by name at run time.
for package in ("guessit", "rebulk", "babelfish"):
    pkg_datas, pkg_binaries, pkg_hidden = collect_all(package)
    datas += pkg_datas
    binaries += pkg_binaries
    hiddenimports += pkg_hidden

if os.path.isdir(FFMPEG_DIR):
    datas.append((FFMPEG_DIR, "ffmpeg"))

a = Analysis(
    [os.path.join(SERVER, "matinee_server.py")],
    pathex=[SERVER],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["tkinter"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Matinee",
    console=True,  # the console window shows the server address and logs
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="Matinee", upx=False)
