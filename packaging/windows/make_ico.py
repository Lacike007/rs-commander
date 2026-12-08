"""Ikona appky pre Windows (.ico so všetkými veľkosťami) z docs/icon.png – tá istá ako na macOS a Linuxe.

    python packaging/windows/make_ico.py docs/icon.png packaging/windows/build/rsync-commander.ico
"""
import sys
from pathlib import Path

from PIL import Image

source, target = Path(sys.argv[1]), Path(sys.argv[2])
target.parent.mkdir(parents=True, exist_ok=True)
Image.open(source).convert("RGBA").save(target, sizes=[(size, size) for size in (16, 20, 24, 32, 40, 48, 64, 128, 256)])
print(target)
