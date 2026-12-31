# -*- mode: python ; coding: utf-8 -*-

import os
from pathlib import Path
import ssl
import sys


# PyInstaller resolves DLLs through PATH. Tools such as Poppler ship an
# incompatible icuuc.dll that can shadow Windows ICU and break QtCore.
# Only use Windows and this Python environment during dependency collection.
if sys.platform == 'win32':
    windows_dir = os.environ['SystemRoot']
    os.environ['PATH'] = os.pathsep.join([
        os.path.join(windows_dir, 'System32'),
        windows_dir,
        sys.base_prefix,
        os.path.join(sys.prefix, 'Scripts'),
    ])


# Some Python distributions load a certificate distrust list next to ssl.py
# whenever they create an SSLContext. PyInstaller only collects the module.
ssl_policy = Path(ssl.__file__).with_name('codex-rejected-cas.pem')

a = Analysis(
    ['gui_search.py'],
    pathex=[],
    binaries=[],
    datas=[(str(ssl_policy), '.')] if ssl_policy.is_file() else [],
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
    [],
    exclude_binaries=True,
    name='EVEM_CBG_SearchPlus',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='EVEM_CBG_SearchPlus',
)
