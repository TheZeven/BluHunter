# -*- mode: python ; coding: utf-8 -*-
# PyInstaller recipe for the released BluHunter.exe.
# Build from the repo root:  pyinstaller app/BluHunter.spec
# Tool versions used for releases are pinned in app/requirements-build.txt.
import os

APP = SPECPATH  # folder holding this file (app/)
ICON = os.path.join(APP, 'bluhunter.ico')

a = Analysis(
    [os.path.join(APP, 'bluhunter.pyw')],
    pathex=[APP],
    binaries=[],
    datas=[(ICON, '.')],
    hiddenimports=['build_data'],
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
    name='BluHunter',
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
    icon=[ICON],
)
