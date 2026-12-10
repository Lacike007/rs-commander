#!/bin/sh
# Rsync Commander – inštalácia jedným príkazom / one-line install (Linux, macOS):
#
#   curl -fsSL https://raw.githubusercontent.com/Lacike007/rsync-commander/main/scripts/get.sh | sh
#
# Linux s apt (Ubuntu, Debian, KDE neon, Mint): pridá podpísaný repozitár a nainštaluje balík – ďalšie verzie
#   prídu s aktualizáciami systému.
# Linux s dnf/yum (Fedora, RHEL…), zypper (openSUSE) alebo pacman (Arch): doinštaluje závislosti týmto správcom
#   a appku z tar.gz do ~/.local (balík pre tieto systémy zatiaľ nie je).
# macOS: stiahne appku z posledného vydania, overí SHA-256, uloží ju do /Applications (alebo ~/Applications)
#   a ponúkne novší rsync cez Homebrew.
# Sťahuje len z github.com a lacike007.github.io; súbory overuje podpísaným manifestom vydania (Ed25519, kľúč je
# v tomto skripte; treba OpenSSL 3, na macOS z Homebrew), inak aspoň kontrolnými súčtami z vydania.
# Na skúšky: RSC_APP_DIR=<priečinok> (macOS, inam než do Applications, bežiaca appka sa nezatvára),
#            RSC_METHOD=tarball (Linux bez apt repozitára), RSC_SKIP_DEPS=1 (bez inštalácie závislostí).
set -eu

REPO="Lacike007/rsync-commander"
PAGES="https://lacike007.github.io/rsync-commander"
RELEASES="https://github.com/$REPO/releases"

say() { printf '%s\n' "$*"; }
fail() { printf 'Chyba / Error: %s\n' "$*" >&2; exit 1; }
have() { command -v "$1" > /dev/null 2>&1; }

WORK="$(mktemp -d)"
# Prerušenie (Ctrl+C) skript naozaj ukončí; inak by pokračoval ďalším krokom (napr. zmazal appku bez náhrady).
trap 'rm -rf "$WORK"' EXIT
trap 'exit 130' INT TERM

SUDO=""
if [ "$(id -u)" -ne 0 ]; then
    have sudo || SUDO_MISSING=1
    SUDO="sudo"
fi

latest_version() {
    # Číslo posledného vydania z presmerovania …/releases/latest → …/tag/vX.Y.Z (bez API a limitov).
    url="$(curl -fsSIL --proto '=https' -o /dev/null -w '%{url_effective}' "$RELEASES/latest")"
    version="${url##*/tag/v}"
    # Len číslo verzie (napr. 2.7.6) – ide do adries a ciest.
    printf '%s' "$version" | grep -Eq '^[0-9]+(\.[0-9]+){1,3}$' || fail "posledné vydanie sa nenašlo / latest release not found ($url)"
    printf '%s' "$version"
}

download() {
    curl -fsSL --proto '=https' --tlsv1.2 --retry 3 -o "$2" "$1" || fail "sťahovanie zlyhalo / download failed: $1"
}

sha256_of() {
    if have sha256sum; then sha256sum "$1" | cut -d' ' -f1; else shasum -a 256 "$1" | cut -d' ' -f1; fi
}

verify() {
    # verify <súbor> <očakávaný súčet>
    [ -n "$2" ] || fail "kontrolný súčet chýba / checksum missing for $(basename "$1")"
    [ "$(sha256_of "$1")" = "$2" ] || fail "kontrolný súčet nesedí / checksum mismatch: $(basename "$1")"
    say "✓ SHA-256 $(basename "$1")"
}

# Verejný kľúč vydavateľa (Ed25519; ten istý nesie appka pre aktualizáciu na Windowse). Je v tomto skripte,
# nie vo vydaní: podvrhnutý súbor vo vydaní spolu s podvrhnutým súčtom tak neprejde.
PUBLIC_KEY='-----BEGIN PUBLIC KEY-----
MCowBQYDK2VwAyEAm7yo6ytXNfbs47UkEVrSAfZFBHmajq7Kk3LAKEbIfVI=
-----END PUBLIC KEY-----'

openssl3() {
    # OpenSSL 3 vie Ed25519; LibreSSL v macOS nie (vtedy ostane len kontrolný súčet).
    for candidate in openssl /opt/homebrew/bin/openssl /usr/local/bin/openssl; do
        if have "$candidate" && "$candidate" version 2> /dev/null | grep -q '^OpenSSL [3-9]'; then
            printf '%s' "$candidate"
            return 0
        fi
    done
    return 1
}

# signed_sha256 <verzia> <druh: linux|macos> → podpísaný súčet z manifestu vydania; prázdne len vtedy, keď chýba
# OpenSSL 3 (alebo pri dnešnom vydaní 2.7.6, ktoré súbory pre Linux a macOS ešte nepodpisovalo). Každé vydanie
# od 2.8 ich v manifeste nesie, takže chýbajúci manifest, súbor v ňom či neplatný podpis inštaláciu
# zastavia – inak by stačilo manifest z vydania zmazať a podpis by sa obišiel.
signed_sha256() {
    # Výnimka len pre presne to vydanie, ktoré je zverejnené teraz (nepodpisovalo súbory pre Linux a macOS); číslo
    # verzie prichádza zo siete, takže iný rozsah by si útočník vybral vydaním „staršej“ verzie. Pri vydaní 2.8 sa zmaže.
    case "$1" in
        2.7.6) say "– vydanie $1 je staršie než podpisovanie, len SHA-256 / older release, SHA-256 only" >&2; return 0 ;;
    esac
    tool="$(openssl3)" || { say "– podpis sa nedá overiť (chýba OpenSSL 3), len SHA-256 / signature not checked (no OpenSSL 3), SHA-256 only" >&2; return 0; }
    curl -fsSL --proto '=https' --tlsv1.2 --retry 3 -o "$WORK/manifest.json" "$RELEASES/download/v$1/rsync-commander-update.json" 2> /dev/null \
        && curl -fsSL --proto '=https' --tlsv1.2 --retry 3 -o "$WORK/manifest.sig" "$RELEASES/download/v$1/rsync-commander-update.json.sig" 2> /dev/null \
        || fail "vydanie nemá podpísaný manifest / the release has no signed manifest"
    printf '%s\n' "$PUBLIC_KEY" > "$WORK/public.pem"
    base64 -d < "$WORK/manifest.sig" > "$WORK/manifest.sig.bin" 2> /dev/null \
        || base64 -D < "$WORK/manifest.sig" > "$WORK/manifest.sig.bin" 2> /dev/null || fail "podpis sa nedá prečítať / unreadable signature"
    "$tool" pkeyutl -verify -rawin -pubin -inkey "$WORK/public.pem" -in "$WORK/manifest.json" -sigfile "$WORK/manifest.sig.bin" > /dev/null 2>&1 \
        || fail "podpis vydania nesedí / release signature is invalid"
    grep -qF "\"version\": \"$1\"" "$WORK/manifest.json" || fail "podpísaný manifest je pre inú verziu / signed manifest is for another version"
    # Súčet z bloku "sha256" (manifest píše update-manifest.sh, jeden kľúč na riadok).
    digest="$(awk -v kind="\"$2\":" '/"sha256": \{/ { block = 1; next } block && /\}/ { block = 0 }
        block && $1 == kind { gsub(/[",]/, "", $2); print $2 }' "$WORK/manifest.json")"
    [ -n "$digest" ] || fail "v podpísanom manifeste chýba súbor pre $2 / the signed manifest lacks the $2 file"
    say "✓ podpis vydania / release signature" >&2
    printf '%s' "$digest"
}

# verify_release <súbor> <súčet zo SHA256SUMS> <podpísaný súčet alebo prázdne>: podpísaný má prednosť.
verify_release() {
    verify "$1" "${3:-$2}"
}

# --- macOS ---------------------------------------------------------------------------------------------

install_mac() {
    version="$(latest_version)"
    say "Rsync Commander $version pre macOS / for macOS"
    download "$RELEASES/download/v$version/RsyncCommander.zip" "$WORK/RsyncCommander.zip"
    download "$RELEASES/download/v$version/RsyncCommander.zip.sha256" "$WORK/zip.sha256"
    signed="$(signed_sha256 "$version" macos)" || exit 1
    verify_release "$WORK/RsyncCommander.zip" "$(cut -d' ' -f1 < "$WORK/zip.sha256")" "$signed"
    ditto -x -k "$WORK/RsyncCommander.zip" "$WORK/app"
    [ -d "$WORK/app/Rsync Commander.app" ] || fail "v archíve nie je appka / app missing in the archive"
    target="${RSC_APP_DIR:-/Applications}"
    [ -w "$target" ] || { target="$HOME/Applications"; mkdir -p "$target"; }
    # Bežiaca appka sa najprv slušne ukončí, potom sa nahradí.
    # Nová appka sa najprv celá skopíruje vedľa a až potom vymení: pri chybe (plný disk) ostane stará.
    ditto "$WORK/app/Rsync Commander.app" "$target/.Rsync Commander.app.new" || { rm -rf "$target/.Rsync Commander.app.new"; fail "kopírovanie zlyhalo / copy failed"; }
    [ -n "${RSC_APP_DIR:-}" ] || osascript -e 'tell application id "local.rsynccommander" to quit' > /dev/null 2>&1 || true
    rm -rf "$target/Rsync Commander.app"
    mv "$target/.Rsync Commander.app.new" "$target/Rsync Commander.app"
    say "Nainštalované / Installed: $target/Rsync Commander.app"
    if have brew; then
        if ! brew list rsync > /dev/null 2>&1; then
            say "Novší rsync (odporúča sa) / A newer rsync (recommended):  brew install rsync"
        fi
    else
        say "Tip: novší rsync cez Homebrew (https://brew.sh) / a newer rsync via Homebrew:  brew install rsync"
    fi
    [ -n "${RSC_APP_DIR:-}" ] || open "$target/Rsync Commander.app" || true
}

# --- Linux ---------------------------------------------------------------------------------------------

install_apt() {
    [ "$(dpkg --print-architecture)" = "amd64" ] || return 1
    [ -z "${SUDO_MISSING:-}" ] || fail "treba sudo / sudo is needed"
    say "Repozitár apt / apt repository: $PAGES"
    download "$PAGES/rsync-commander.gpg" "$WORK/rsync-commander.gpg"
    download "$PAGES/rsync-commander.sources" "$WORK/rsync-commander.sources"
    grep -q "^Signed-By: /usr/share/keyrings/rsync-commander.gpg" "$WORK/rsync-commander.sources" \
        || fail "neočakávaný súbor repozitára / unexpected repository file"
    # Každý krok sa kontroluje (funkcia beží v „install_apt && …“, kde set -e neplatí). Keď balík nejde
    # nainštalovať (napr. starší systém), repozitár sa zase odstráni a skript to povie.
    $SUDO install -m 644 "$WORK/rsync-commander.gpg" /usr/share/keyrings/rsync-commander.gpg || fail "sudo zlyhalo / sudo failed"
    $SUDO install -m 644 "$WORK/rsync-commander.sources" /etc/apt/sources.list.d/rsync-commander.sources || fail "sudo zlyhalo / sudo failed"
    if ! $SUDO apt-get update || ! $SUDO apt-get install -y rsync-commander; then
        $SUDO rm -f /etc/apt/sources.list.d/rsync-commander.sources /usr/share/keyrings/rsync-commander.gpg
        fail "balík sa nepodarilo nainštalovať / the package could not be installed (skúste / try: RSC_METHOD=tarball)"
    fi
    say "Nainštalované / Installed: rsync-commander (aktualizácie s aktualizáciami systému / updates come with system updates)"
}

# install_packages <povinné> <voliteľné> <príkaz správcu>
install_packages() {
    required="$1" optional="$2" manager="$3"
    say "Závislosti / Dependencies: $required"
    # shellcheck disable=SC2086
    $SUDO $manager $required || fail "závislosti sa nepodarilo nainštalovať / dependencies failed"
    for package in $optional; do
        # shellcheck disable=SC2086
        $SUDO $manager "$package" > /dev/null 2>&1 && say "✓ $package" || say "– $package (nenašiel sa / not available)"
    done
}

install_tarball() {
    [ "$(uname -m)" = "x86_64" ] || fail "zatiaľ len x86_64 / x86_64 only for now"
    [ "$(id -u)" -ne 0 ] || fail "spustite ako bežný používateľ, nie root – appka sa inštaluje do ~/.local / run as a normal user, not root"
    version="$(latest_version)"
    name="rsync-commander-$version-linux-x86_64"
    download "$RELEASES/download/v$version/$name.tar.gz" "$WORK/$name.tar.gz"
    download "$RELEASES/download/v$version/SHA256SUMS-linux.txt" "$WORK/SHA256SUMS"
    signed="$(signed_sha256 "$version" linux)" || exit 1
    verify_release "$WORK/$name.tar.gz" "$(grep "  $name.tar.gz\$" "$WORK/SHA256SUMS" | cut -d' ' -f1)" "$signed"
    # Záloha cez Python, keby systémový tar zlyhal (napr. GNU tar pod emuláciou x86_64); filter „data“
    # nepustí cesty mimo priečinka ani špeciálne súbory.
    tar -xzf "$WORK/$name.tar.gz" -C "$WORK" 2> /dev/null || python3 -c '
import sys, tarfile
with tarfile.open(sys.argv[1]) as archive:
    archive.extractall(sys.argv[2], filter="data")' "$WORK/$name.tar.gz" "$WORK" || fail "archív sa nedá rozbaliť / cannot unpack the archive"
    RSC_NO_TOOLS=1 sh "$WORK/$name/install.sh"
}

install_linux() {
    if [ "${RSC_METHOD:-}" != tarball ] && have apt-get && have dpkg; then
        install_apt && return
    fi
    if [ -n "${RSC_SKIP_DEPS:-}" ]; then
        install_tarball
        return
    fi
    [ -z "${SUDO_MISSING:-}" ] || fail "treba sudo / sudo is needed"
    if have dnf || have yum; then
        manager="$(have dnf && echo dnf || echo yum) install -y"
        install_packages "python3 python3-pyside6 python3-cryptography rsync openssh-clients" \
            "bsdtar libsecret p7zip-plugins libheif-tools poppler-utils gvfs-fuse tesseract" "$manager"
    elif have zypper; then
        install_packages "python3 python3-pyside6 python3-cryptography rsync openssh-clients" \
            "bsdtar libsecret-tools 7zip libheif1 poppler-tools gvfs-fuse tesseract-ocr" "zypper --non-interactive install"
    elif have pacman; then
        install_packages "python pyside6 python-cryptography rsync openssh" \
            "libarchive libsecret 7zip libheif poppler gvfs tesseract" "pacman -S --needed --noconfirm"
    else
        say "Správca balíkov sa nenašiel – závislosti (python3, PySide6, rsync, ssh) nainštalujte sami."
        say "No supported package manager – install python3, PySide6, rsync and ssh yourself."
    fi
    install_tarball
}

case "$(uname -s)" in
    Darwin) install_mac ;;
    Linux) install_linux ;;
    *) fail "nepodporovaný systém / unsupported system: $(uname -s) – Windows: $RELEASES/latest" ;;
esac
