#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
root="$stage/pkg"
mkdir -p "$root/DEBIAN" "$root/usr/share/mixmaster" "$root/usr/bin"
cp ./*.py ./*.md requirements.txt index.html guest.html "$root/usr/share/mixmaster/"
cp -R static "$root/usr/share/mixmaster/static"
cat > "$root/DEBIAN/control" <<'CONTROL'
Package: mixmaster-source-setup
Version: 1.0~development2
Section: sound
Priority: optional
Architecture: all
Depends: python3, python3-venv, ffmpeg
Maintainer: MixMaster
Description: MixMaster local DJ development workstation
 Python dependencies are installed separately in a per-user virtual environment.
CONTROL
cat > "$root/usr/bin/mixmaster" <<'LAUNCHER'
#!/bin/sh
set -eu
venv="${XDG_DATA_HOME:-$HOME/.local/share}/mixmaster/runtime"
if [ "${1:-}" = --install-deps ]; then
    python3 -m venv "$venv"
    exec "$venv/bin/python" -m pip install -r /usr/share/mixmaster/requirements.txt
fi
if [ ! -x "$venv/bin/python" ]; then
    echo 'Run mixmaster --install-deps before first launch.' >&2
    exit 1
fi
exec "$venv/bin/python" /usr/share/mixmaster/run.py "$@"
LAUNCHER
chmod 755 "$root/usr/bin/mixmaster"
mkdir -p dist
if command -v dpkg-deb >/dev/null; then
    dpkg-deb --root-owner-group --build "$root" dist/mixmaster-source-setup_all.deb
else
    # Build the same deb container when preparing source packages on macOS.
    export COPYFILE_DISABLE=1
    /usr/bin/tar --format ustar --uid 0 --gid 0 -czf "$stage/control.tar.gz" -C "$root/DEBIAN" .
    /usr/bin/tar --format ustar --uid 0 --gid 0 -czf "$stage/data.tar.gz" -C "$root" usr
    echo 2.0 > "$stage/debian-binary"
    destination="$PWD/dist/mixmaster-source-setup_all.deb"
    python3 - "$stage" "$destination" <<'PYAR'
from pathlib import Path
import sys

stage, destination = map(Path, sys.argv[1:])
with destination.open('wb') as output:
    output.write(b'!<arch>\n')
    for name in ('debian-binary', 'control.tar.gz', 'data.tar.gz'):
        content = (stage / name).read_bytes()
        output.write(f'{name:<16}{0:<12}{0:<6}{0:<6}{100644:<8}{len(content):<10}`\n'.encode())
        output.write(content)
        if len(content) % 2:
            output.write(b'\n')
PYAR
fi
