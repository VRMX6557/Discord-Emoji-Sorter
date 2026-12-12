# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller: one-file build."""

import os

a = Analysis(
    ['run.py'],
    pathex=['.'],
    binaries=[],
    datas=[(os.path.join(SPECPATH, 'assets', 'discordfavsort.ico'), '.')],
    hiddenimports=['cv2', 'numpy', 'PIL', 'PySide6.QtCore', 'PySide6.QtGui', 'PySide6.QtWidgets'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='DiscordFavSort',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon=os.path.join(SPECPATH, 'assets', 'discordfavsort.ico'),
)
