from pathlib import Path

app = Path(SPECPATH)
analysis = Analysis(
    [str(app / "KikuSync.py")],
    pathex=[str(app.parent / "server")],
    hiddenimports=["keyring.backends.Windows"],
)
pyz = PYZ(analysis.pure)
exe = EXE(
    pyz, analysis.scripts, analysis.binaries, analysis.datas, [],
    name="KikuSync", console=False, upx=False,
)
