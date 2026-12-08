#!/bin/sh
# Nainštaluje Swift do domovského priečinka oficiálnym inštalátorom swiftly (https://www.swift.org/install/linux/).
# Netreba sudo; knižnice, ktoré Swift potrebuje zo systému, dodá ./scripts/linux/install-deps.sh --build.
set -eu
if [ -x "$HOME/.local/share/swiftly/bin/swift" ] || command -v swift > /dev/null; then
    echo "Swift už je nainštalovaný."
    exit 0
fi
ARCH="$(uname -m)"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
cd "$WORK"
curl -fsSLO "https://download.swift.org/swiftly/linux/swiftly-$ARCH.tar.gz"
tar zxf "swiftly-$ARCH.tar.gz"
# Odvodeniny Ubuntu (KDE neon, Mint, Pop!_OS…) swiftly podľa mena nepozná – povieme mu, z čoho vychádzajú.
PLATFORM=""
. /etc/os-release
case "${ID:-}" in
    ubuntu|debian|fedora|rhel|amzn) ;;
    *)
        case "${UBUNTU_CODENAME:-}" in
            noble) PLATFORM="ubuntu24.04" ;;
            jammy) PLATFORM="ubuntu22.04" ;;
            focal) PLATFORM="ubuntu20.04" ;;
        esac ;;
esac
if [ -n "$PLATFORM" ]; then
    ./swiftly init --assume-yes --quiet-shell-followup --platform "$PLATFORM"
else
    ./swiftly init --assume-yes --quiet-shell-followup
fi
echo
echo "Hotovo. V novom termináli je príkaz swift dostupný; v tomto ho sprístupní:"
echo "  . \"\${SWIFTLY_HOME_DIR:-\$HOME/.local/share/swiftly}/env.sh\""
