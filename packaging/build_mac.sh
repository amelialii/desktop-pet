#!/bin/bash
# Build dist/Frog.app and a .dmg installer.
#   packaging/build_mac.sh            personal build, includes assets/private art
#   packaging/build_mac.sh --public   safe to share: leaves assets/private out
set -euo pipefail
cd "$(dirname "$0")/.."

export FROG_VERSION="${FROG_VERSION:-0.1.0}"
PY="${FROG_PYTHON:-.venv/bin/python}"
export FROG_PUBLIC=0
name="Frog-$FROG_VERSION-personal"
if [[ "${1:-}" == "--public" ]]; then
    FROG_PUBLIC=1
    name="Frog-$FROG_VERSION"
fi

"$PY" packaging/make_icon.py "$@"
"$PY" -m PyInstaller --noconfirm --clean --log-level WARN packaging/Frog.spec
codesign --force --deep --sign - dist/Frog.app
codesign --verify --deep --strict dist/Frog.app

dist/Frog.app/Contents/MacOS/Frog --self-test
if [[ "$FROG_PUBLIC" == 1 ]]; then
    bad=$(find dist/Frog.app \( -path '*assets/private*' -o -iname '*x265*' -o -iname '*pillow_heif*' \) -print)
    if [[ -n "$bad" ]]; then
        echo "These must not be shipped:"; echo "$bad"; exit 1
    fi
    # Every bundled library must run on the oldest macOS we promise.
    min=$(/usr/libexec/PlistBuddy -c "Print LSMinimumSystemVersion" dist/Frog.app/Contents/Info.plist)
    while IFS= read -r f; do
        need=$(vtool -show-build "$f" 2>/dev/null | awk '/minos|^ *version /{print $2; exit}' || true)
        if [[ -n "$need" && "$(printf '%s\n' "$need" "$min" | sort -V | tail -1)" != "$min" ]]; then
            echo "$f needs macOS $need, but we promise $min"; exit 1
        fi
    done < <(find dist/Frog.app -type f)
fi

stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
ditto dist/Frog.app "$stage/Frog.app"
ln -s /Applications "$stage/Applications"
hdiutil create -quiet -ov -volname Frog -srcfolder "$stage" -format UDZO "dist/$name.dmg"
(cd dist && shasum -a 256 "$name.dmg" > "$name.dmg.sha256")
echo "Built dist/Frog.app and dist/$name.dmg"
