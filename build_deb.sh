#!/usr/bin/env bash
# Build the Debian package (.deb) for corsair-fan-control.
#
# Usage:  ./build_deb.sh [version]
# Output: dist/corsair-fan-control_<version>_all.deb
#
# Requires: dpkg-deb, python3 with PIL (for the icon). No root needed.
#
# SPDX-License-Identifier: GPL-3.0-or-later
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VERSION="${1:-1.1.0}"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT

echo "==> staging corsair-fan-control $VERSION"

mkdir -p "$STAGE/DEBIAN" \
         "$STAGE/opt/corsair-fan-control" \
         "$STAGE/usr/bin" \
         "$STAGE/usr/share/applications" \
         "$STAGE/usr/share/doc/corsair-fan-control" \
         "$STAGE/lib/udev/rules.d"

# --- python sources -----------------------------------------------------------
cp -R "$ROOT/corsair_fanctl" "$STAGE/opt/corsair-fan-control/"
find "$STAGE/opt" -name '__pycache__' -type d -exec rm -rf {} + 2>/dev/null || true
find "$STAGE/opt" -name '*.pyc' -delete

# --- launcher ------------------------------------------------------------------
cat > "$STAGE/usr/bin/corsair-fanctl" <<'EOF'
#!/bin/sh
# corsair-fan-control launcher (GUI by default, subcommands for tools)
PYTHONPATH=/opt/corsair-fan-control${PYTHONPATH:+:$PYTHONPATH}
export PYTHONPATH
exec python3 -m corsair_fanctl "$@"
EOF
chmod 0755 "$STAGE/usr/bin/corsair-fanctl"

# --- desktop entry + icon ---------------------------------------------------------
install -Dm 0644 "$ROOT/packaging/debian/corsair-fan-control.desktop" \
    "$STAGE/usr/share/applications/corsair-fan-control.desktop"
if python3 -c "import PIL" 2>/dev/null; then
    python3 "$ROOT/packaging/make_icon.py" "$STAGE/usr/share/icons/hicolor" >/dev/null
else
    echo "warning: PIL not available, skipping icon" >&2
fi

# --- udev rules --------------------------------------------------------------------
install -Dm 0644 "$ROOT/packaging/linux/99-corsair-fan-control.rules" \
    "$STAGE/lib/udev/rules.d/99-corsair-fan-control.rules"

# --- docs ----------------------------------------------------------------------------
install -Dm 0644 "$ROOT/README.md" "$STAGE/usr/share/doc/corsair-fan-control/README.md"
install -Dm 0644 "$ROOT/LICENSE" "$STAGE/usr/share/doc/corsair-fan-control/copyright"
sed "s/@VERSION@/$VERSION/g" "$ROOT/packaging/debian/changelog" \
    > "$STAGE/usr/share/doc/corsair-fan-control/changelog"

# --- debian metadata --------------------------------------------------------------------
sed "s/@VERSION@/$VERSION/g" "$ROOT/packaging/debian/control" > "$STAGE/DEBIAN/control"
install -m 0755 "$ROOT/packaging/debian/postinst" "$STAGE/DEBIAN/postinst"
install -m 0755 "$ROOT/packaging/debian/postrm" "$STAGE/DEBIAN/postrm"

# --- build --------------------------------------------------------------------------------
mkdir -p "$ROOT/dist"
OUT="$ROOT/dist/corsair-fan-control_${VERSION}_all.deb"
dpkg-deb --build --root-owner-group "$STAGE" "$OUT"

echo "==> built: $OUT"
dpkg-deb --info "$OUT" | sed -n '1,12p'
echo "==> contents:"
dpkg-deb --contents "$OUT" | awk '{print $6}' | head -20
