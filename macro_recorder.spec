# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['macro_recorder.py'],
    pathex=[],
    binaries=[],
    datas=[],
    hiddenimports=[
        'macro_studio.storage',
        'macro_studio.schema',
        'macro_studio.engine',
        'macro_studio.checks',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'pytest',
        '_pytest',
        'py',
        'numpy',
        'pandas',
        'scipy',
        'matplotlib',
        'torch',
        'tensorflow',
        'numba',
        'llvmlite',
        'sqlalchemy',
        'pyarrow',
        'openpyxl',
        'cv2',
    ],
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
    name='MacroStudio',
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
