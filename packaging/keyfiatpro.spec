# PyInstaller spec: build the Windows executable.
#   pip install pyinstaller
#   pyinstaller packaging/keyfiatpro.spec
# Output: dist/KeyfiatPro/KeyfiatPro.exe (one-folder build, faster start
# and fewer antivirus false positives than one-file).

block_cipher = None

a = Analysis(
    ["../app.py"],
    pathex=[".."],
    binaries=[],
    datas=[("../inspection_log.csv", "."), ("../assets", "assets")],
    hiddenimports=[],
    hookspath=[],
    runtime_hooks=[],
    excludes=[],
    cipher=block_cipher,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="KeyfiatPro",
    debug=False,
    strip=False,
    upx=False,
    console=True,  # keep console so factory IT can see logs; set False later
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="KeyfiatPro",
)
