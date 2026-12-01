# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['C:\\Users\\CsengerMolnár\\OneDrive - HydrogenPro ASA\\Dokumenter\\GitHub\\qc_data_manager\\main.py'],
    pathex=[],
    binaries=[],
    datas=[('../assets/app_icon.ico', 'assets'),
           ('../assets/app_icon.png', 'assets'),
           # The crack model's data, next to its own module: predict.py finds
           # them with Path(__file__).parent, so they have to land on that
           # exact path inside the bundle. The weights are 85 MB and are
           # git-ignored, so a clone without them builds an app that falls
           # back to downloading from the hub, which an operator machine
           # cannot do. Check they are there before releasing.
           ('../src/data_access/sem_edx/crack_model/crack_score.joblib',
            'src/data_access/sem_edx/crack_model'),
           ('../src/data_access/sem_edx/crack_model/crack_score.json',
            'src/data_access/sem_edx/crack_model'),
           ('../src/data_access/sem_edx/crack_model/selftest_expected.json',
            'src/data_access/sem_edx/crack_model'),
           ('../src/data_access/sem_edx/crack_model/weights',
            'src/data_access/sem_edx/crack_model/weights')],
    hiddenimports=['PyQt6.QtCore', 'PyQt6.QtGui', 'PyQt6.QtWidgets'],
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
    name='QC Data Manager',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    # Windows needs the .ico for the exe. The .png is shipped too, in
    # COLLECT below, because anything that scales the artwork wants it.
    icon='../assets/app_icon.ico',
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='QC Data Manager',
)
