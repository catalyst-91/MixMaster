#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
target="${1:?Specify arm64 or x86_64}"
case "$target" in arm64|x86_64) ;; *) exit 2 ;; esac
[ "$(uname -m)" = "$target" ] || { echo "Run on a $target macOS runner." >&2; exit 2; }
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
mkdir "$stage/MixMaster"
cp ./*.py ./*.sh ./*.md requirements.txt index.html guest.html "$stage/MixMaster/"
cp -R static "$stage/MixMaster/static"
mkdir -p dist
hdiutil create -ov -format UDZO -volname MixMaster -srcfolder "$stage" "dist/MixMaster-source-setup-$target.dmg"
