#!/bin/bash
# Build dist/desktop-pet-<version>.dmg:   packaging/build_mac.sh 0.1.2
# Uses the art in assets/private (or assets/public) on this computer.
set -euo pipefail
cd "$(dirname "$0")/.."

export FROG_VERSION="${1:-}"
if [[ ! "$FROG_VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
    echo "Give a version number, like: packaging/build_mac.sh 0.1.2"; exit 1
fi
unset FROG_ASSETS  # always build with the art in this folder
dmg="desktop-pet-$FROG_VERSION.dmg"
if [[ -e "dist/$dmg" ]]; then
    echo "dist/$dmg already exists. Pick a new version, or delete that file first."; exit 1
fi
if ! compgen -G 'assets/private/*/idle' >/dev/null && ! compgen -G 'assets/public/*/idle' >/dev/null; then
    echo "No frog art found in assets/private or assets/public."; exit 1
fi

# Release builds use their own Python setup with exact library versions.
[[ -x .venv-build/bin/python ]] || python3 -m venv .venv-build
PY=.venv-build/bin/python
"$PY" -m pip install -q --disable-pip-version-check -r packaging/requirements-build.txt

"$PY" packaging/make_icon.py
"$PY" -m PyInstaller --noconfirm --clean --log-level WARN packaging/Frog.spec
codesign --force --deep --sign - dist/Frog.app
codesign --verify --deep --strict dist/Frog.app

# Checks: skills work, no GPL image libraries, and everything runs on the oldest macOS we promise.
dist/Frog.app/Contents/MacOS/Frog --self-test
bad=$(find dist/Frog.app \( -iname '*x265*' -o -iname '*pillow_heif*' \) -print)
if [[ -n "$bad" ]]; then
    echo "These must not be shipped:"; echo "$bad"; exit 1
fi
min=$(/usr/libexec/PlistBuddy -c "Print LSMinimumSystemVersion" dist/Frog.app/Contents/Info.plist)
while IFS= read -r f; do
    need=$(vtool -show-build "$f" 2>/dev/null | awk '/minos|^ *version /{print $2; exit}' || true)
    if [[ -n "$need" && "$(printf '%s\n' "$need" "$min" | sort -V | tail -1)" != "$min" ]]; then
        echo "$f needs macOS $need, but we promise $min"; exit 1
    fi
done < <(find dist/Frog.app -type f)

stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
ditto dist/Frog.app "$stage/Frog.app"
ln -s /Applications "$stage/Applications"
hdiutil create -quiet -volname Frog -srcfolder "$stage" -format UDZO "dist/$dmg"
(cd dist && shasum -a 256 "$dmg" > "$dmg.sha256")
echo "Built dist/$dmg"
