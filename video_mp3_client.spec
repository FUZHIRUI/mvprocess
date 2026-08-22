# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path


project_root = Path.cwd()
ffmpeg_bin = project_root / "tools" / "ffmpeg" / "bin"

binaries = [
    (str(ffmpeg_bin / "ffmpeg.exe"), "."),
    (str(ffmpeg_bin / "ffprobe.exe"), "."),
]

a = Analysis(
    ["src/video_mp3_client/__main__.py"],
    pathex=[str(project_root / "src")],
    binaries=binaries,
    datas=[],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="VideoMp3Client",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
