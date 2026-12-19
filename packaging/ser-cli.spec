from pathlib import Path
import os

root = Path(SPECPATH).parent
version = Path(workpath) / "VERSION"
version.write_text(os.environ.get("SER_VERSION", "dev"))
a = Analysis(
    [str(root / "ser-cli")],
    pathex=[str(root)],
    runtime_hooks=[str(root / "packaging/system_ca.py")],
    datas=[(str(root / "ser_cli/playback/progress.lua"), "ser_cli/playback"),
           (str(version), "ser_cli")],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, [],
          name="ser-cli-linux-x86_64", console=True, upx=False)
