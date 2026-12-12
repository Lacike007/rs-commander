# -*- mode: python ; coding: utf-8 -*-
# PyInstaller: okno Rsync Commandera pre Windows ako priečinok (Rsync Commander.exe + _internal).
# Priečinok, nie jeden súbor: štartuje rýchlejšie a nič sa pri spustení nerozbaľuje do TEMP.
# Jadro (engine\RsyncCommander.exe) a nástroje MSYS2 k nemu priloží scripts/windows/package.ps1.
# Vedľa okna je konzolový rscc.exe (Rsync Commander v termináli, linux/rscc.py); zdieľa s oknom _internal.
from pathlib import Path

ROOT = Path(SPECPATH).parent.parent

a = Analysis(
    [str(ROOT / "linux" / "rsync_commander.py")],
    pathex=[],
    datas=[
        (str(ROOT / "Resources" / "Emoji"), "emoji"),     # obrázky ikon obľúbených (+ ich licencia)
        (str(ROOT / "docs" / "icon.png"), "."),           # ikona okna
        (str(ROOT / "linux" / "l10n.json"), "."),         # preklady do francúzštiny, španielčiny, češtiny, poľštiny
    ],
    # Spájanie PDF (pypdf): na Windowse nie je pdfunite. HEIC číta systém Windowsu (rozšírenia
    # z Microsoft Store) – vlastný kodek HEVC sa nepribaľuje (patenty, GPL kodéru x265).
    hiddenimports=["pypdf"],
    excludes=["tkinter", "pytest", "PyInstaller", "PIL", "pillow_heif"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Rsync Commander", console=False,
          icon=str(Path(SPECPATH) / "build" / "rsync-commander.ico"))
# rscc potrebuje len štandardnú knižnicu Pythonu a l10n.json (ten už je v datas okna).
b = Analysis(
    [str(ROOT / "linux" / "rscc.py")],
    pathex=[],
    datas=[(str(ROOT / "linux" / "l10n.json"), ".")],
    excludes=["tkinter", "pytest", "PyInstaller", "PIL", "pillow_heif", "PySide6", "shiboken6", "cryptography", "pypdf"],
    noarchive=False,
)
rscc_pyz = PYZ(b.pure)
rscc = EXE(rscc_pyz, b.scripts, [], exclude_binaries=True, name="rscc", console=True,
           icon=str(Path(SPECPATH) / "build" / "rsync-commander.ico"))
coll = COLLECT(exe, a.binaries, a.datas, rscc, b.binaries, b.datas, name="Rsync Commander")
