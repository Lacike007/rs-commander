# -*- mode: python ; coding: utf-8 -*-
# PyInstaller: okno Rsync Commandera pre Windows ako priečinok (Rsync Commander.exe + _internal).
# Priečinok, nie jeden súbor: štartuje rýchlejšie a nič sa pri spustení nerozbaľuje do TEMP.
# Jadro (engine\RsyncCommander.exe) a nástroje MSYS2 k nemu priloží scripts/windows/package.ps1.
from pathlib import Path

ROOT = Path(SPECPATH).parent.parent

a = Analysis(
    [str(ROOT / "linux" / "rsync_commander.py")],
    pathex=[],
    datas=[
        (str(ROOT / "Resources" / "Emoji"), "emoji"),     # obrázky ikon obľúbených (+ ich licencia)
        (str(ROOT / "docs" / "icon.png"), "."),           # ikona okna
    ],
    # HEIC (pillow-heif + Pillow) a spájanie PDF (pypdf): na Windowse nie sú heif-convert ani pdfunite.
    hiddenimports=["pillow_heif", "PIL.Image", "PIL.ImageOps", "pypdf"],
    excludes=["tkinter", "pytest", "PyInstaller"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Rsync Commander", console=False,
          icon=str(Path(SPECPATH) / "build" / "rsync-commander.ico"))
coll = COLLECT(exe, a.binaries, a.datas, name="Rsync Commander")
