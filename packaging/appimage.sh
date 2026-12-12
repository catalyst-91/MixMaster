#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
test "$(uname -s)" = Linux || { echo 'Build this package on Linux.' >&2; exit 1; }
command -v appimagetool >/dev/null
test -x dist/bundled/MixMaster/MixMaster
appdir=$(mktemp -d)
trap 'rm -rf "$appdir"' EXIT HUP INT TERM
cp -R dist/bundled/MixMaster/. "$appdir/"
cat > "$appdir/AppRun" <<'APP'
#!/bin/sh
exec "$(dirname "$0")/MixMaster" "$@"
APP
chmod 755 "$appdir/AppRun"
cat > "$appdir/MixMaster.desktop" <<'DESKTOP'
[Desktop Entry]
Name=MixMaster
Exec=MixMaster
Icon=mixmaster
Type=Application
Categories=AudioVideo;Audio;
DESKTOP
cat > "$appdir/mixmaster.svg" <<'SVG'
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">
<rect width="100" height="100" rx="16" fill="#171c2a"/>
<path d="M18 67V33l16 19 16-19v34m7 0V33l13 17 13-17v34" stroke="#21d9ed" fill="none" stroke-width="6"/>
</svg>
SVG
appimagetool "$appdir" "dist/MixMaster-$(uname -m).AppImage"
