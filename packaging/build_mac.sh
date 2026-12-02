#!/bin/bash
# Build dist/Frog.app and a .dmg installer.
#   packaging/build_mac.sh            personal build, includes assets/private art
#   packaging/build_mac.sh --public   safe to share: leaves assets/private out
set -euo pipefail
cd "$(dirname "$0")/.."

export FROG_VERSION="${FROG_VERSION:-0.1.0}"
export FROG_PUBLIC=0
name="Frog-$FROG_VERSION-personal"
if [[ "${1:-}" == "--public" ]]; then
    FROG_PUBLIC=1
    name="Frog-$FROG_VERSION"
fi

.venv/bin/python packaging/make_icon.py "$@"
.venv/bin/pyinstaller --noconfirm --clean --log-level WARN packaging/Frog.spec
codesign --force --deep --sign - dist/Frog.app
codesign --verify --deep --strict dist/Frog.app

stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
ditto dist/Frog.app "$stage/Frog.app"
ln -s /Applications "$stage/Applications"
hdiutil create -quiet -ov -volname Frog -srcfolder "$stage" -format UDZO "dist/$name.dmg"
echo "Built dist/Frog.app and dist/$name.dmg"
