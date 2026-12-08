#!/bin/sh
# Pribalí rsync, ssh a bsdtar z MSYS2 pre Windows verziu Rsync Commandera (spúšťa sa v shelli MSYS2).
#   sh scripts/windows/bundle-tools.sh <cieľový priečinok>
# Výsledok: <cieľ>/usr/bin/{rsync,ssh,sh,bsdtar}.exe + knižnice msys-*.dll, <cieľ>/etc/nsswitch.conf,
# licencie v <cieľ>/share/licenses a zoznam verzií v <cieľ>/VERSIONS.txt.
set -eu
DEST="$1"
BINS="rsync ssh ssh-keygen sh rm bsdtar"
mkdir -p "$DEST/usr/bin" "$DEST/etc" "$DEST/tmp" "$DEST/share/licenses"
for b in $BINS; do cp "/usr/bin/$b.exe" "$DEST/usr/bin/"; done
# Knižnice, ktoré programy potrebujú (msys-2.0.dll, crypto, zlib, zstd…).
for b in $BINS; do ldd "/usr/bin/$b.exe"; done | awk '$3 ~ /^\/usr\/bin\/msys-/ {print $3}' | sort -u |
    while read -r dll; do cp "$dll" "$DEST/usr/bin/"; done
# Domovský priečinok = profil vo Windowse (C:\Users\meno), aby ssh našlo ~/.ssh tam, kde ho čakajú aj ostatné programy.
# Prázdny priečinok by sa pri balení stratil a sh by sa sťažoval, že nemá /tmp.
: > "$DEST/tmp/keep"
printf 'db_home: windows\n' > "$DEST/etc/nsswitch.conf"
# Disky ako /c/…, /d/… (bez tohto súboru by boli pod /cygdrive/c); noacl: práva na NTFS spravuje Windows,
# rsync ich neprepisuje na zvláštne zoznamy ACL.
printf 'none / cygdrive binary,posix=0,noacl,user 0 0\n' > "$DEST/etc/fstab"
for pkg in rsync openssh msys2-runtime bash libarchive coreutils; do
    [ -d "/usr/share/licenses/$pkg" ] && cp -r "/usr/share/licenses/$pkg" "$DEST/share/licenses/"
done
pacman -Q rsync openssh msys2-runtime bash libarchive coreutils > "$DEST/VERSIONS.txt"
cat >> "$DEST/VERSIONS.txt" <<TXT

Programy v tomto priečinku sú z projektu MSYS2 (https://www.msys2.org) a majú vlastné licencie
(rsync: GPL-3.0, OpenSSH: BSD, libarchive (bsdtar): BSD, coreutils (rm): GPL-3.0, MSYS2 runtime: LGPL/GPL) – texty sú v share/licenses.
Zdrojové kódy: https://github.com/msys2/MSYS2-packages
TXT
ls "$DEST/usr/bin"
