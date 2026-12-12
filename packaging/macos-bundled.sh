#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
test "$(uname -s)" = Darwin
app=dist/bundled/MixMaster.app
test -d "$app"
destination="dist/MixMaster-$(uname -m).pkg"
if [ -n "${MIXMASTER_INSTALLER_IDENTITY:-}" ]; then
    pkgbuild --component "$app" --install-location /Applications \
        --identifier com.mixmaster.station --version 1.1.0 \
        --sign "$MIXMASTER_INSTALLER_IDENTITY" "$destination"
else
    pkgbuild --component "$app" --install-location /Applications \
        --identifier com.mixmaster.station --version 1.1.0 "$destination"
fi
