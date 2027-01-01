#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DIST="$ROOT/dist"
VERSION="$(tr -d "\r\n" < "$ROOT/version.txt")"
ARCH_ROOT="${RUNNER_TEMP:-${TMPDIR:-/tmp}}/ocbrain-arch-build"
rm -rf "$ARCH_ROOT"
mkdir -p "$ARCH_ROOT/sources" "$ARCH_ROOT/release" "$ARCH_ROOT/upgrade" "$ARCH_ROOT/artifacts"
cp "$DIST/PKGBUILD" "$ARCH_ROOT/release/PKGBUILD"
cp "$DIST/PKGBUILD" "$ARCH_ROOT/upgrade/PKGBUILD"
cp "$DIST/ocbrain" "$ARCH_ROOT/sources/ocbrain-linux-amd64"
cp "$DIST/ocbrain-start" "$ARCH_ROOT/sources/ocbrain-start-linux-amd64"
cp "$ROOT/LICENSE" "$ARCH_ROOT/sources/LICENSE"
cp "$ROOT/NOTICE" "$ARCH_ROOT/sources/NOTICE"
cp "$DIST/third-party-licenses-linux.json" "$ARCH_ROOT/sources/third-party-licenses-linux.json"
cp "$DIST/NOTICE.thirdparty" "$ARCH_ROOT/sources/NOTICE.thirdparty"
for recipe in "$ARCH_ROOT/release/PKGBUILD" "$ARCH_ROOT/upgrade/PKGBUILD"; do
  sed -i "s|https://github.com/1h0lde4/ocbrain-v4.1/releases/download/v${VERSION}/ocbrain-linux-amd64|file:///workspace/sources/ocbrain-linux-amd64|g" "$recipe"
  sed -i "s|https://github.com/1h0lde4/ocbrain-v4.1/releases/download/v${VERSION}/ocbrain-start-linux-amd64|file:///workspace/sources/ocbrain-start-linux-amd64|g" "$recipe"
  sed -i "s|https://raw.githubusercontent.com/1h0lde4/ocbrain-v4.1/v${VERSION}/LICENSE|file:///workspace/sources/LICENSE|g" "$recipe"
  sed -i "s|https://raw.githubusercontent.com/1h0lde4/ocbrain-v4.1/v${VERSION}/NOTICE|file:///workspace/sources/NOTICE|g" "$recipe"
  sed -i "s|https://github.com/1h0lde4/ocbrain-v4.1/releases/download/v${VERSION}/third-party-licenses-linux.json|file:///workspace/sources/third-party-licenses-linux.json|g" "$recipe"
  sed -i "s|https://github.com/1h0lde4/ocbrain-v4.1/releases/download/v${VERSION}/NOTICE.thirdparty|file:///workspace/sources/NOTICE.thirdparty|g" "$recipe"
done
sed -i "s/^pkgrel=1$/pkgrel=2/" "$ARCH_ROOT/upgrade/PKGBUILD"
if ! grep -q "file:///workspace/sources/ocbrain-linux-amd64" "$ARCH_ROOT/release/PKGBUILD"; then
  echo "::error::Arch test recipe source substitution failed"
  exit 1
fi
# Keep Docker options before the image reference and enable bash tracing so any
# container-side failure is attributable to its exact command in the Actions log.
docker run --rm -i --platform linux/amd64 \
  --env "OCBRAIN_VERSION=$VERSION" \
  --volume "$ARCH_ROOT:/workspace" \
  --entrypoint /usr/bin/bash \
  archlinux:base-devel -se -x <<'ARCH'
set -euo pipefail
trap 'status=$?; echo "::error::Arch package lifecycle failed at: ${BASH_COMMAND} (exit ${status})"; exit "$status"' ERR
echo "[package-lifecycle] Arch container started"
pacman -Syu --noconfirm
id builder >/dev/null 2>&1 || useradd -m builder
chown -R builder:builder /workspace
runuser -u builder -- bash -lc 'cd /workspace/release && makepkg --noconfirm --nodeps --nosign --force'
runuser -u builder -- bash -lc 'cd /workspace/upgrade && makepkg --noconfirm --nodeps --nosign --force'
release_package="$(find /workspace/release -maxdepth 1 -type f -name "ocbrain-${OCBRAIN_VERSION}-1-*.pkg.tar.zst" -print -quit)"
upgrade_package="$(find /workspace/upgrade -maxdepth 1 -type f -name "ocbrain-${OCBRAIN_VERSION}-2-*.pkg.tar.zst" -print -quit)"
test -s "$release_package"
test -s "$upgrade_package"
echo "[package-lifecycle] Arch package documentation and license payload:"
bsdtar -tvf "$release_package" | grep -E 'usr/share/(doc|licenses)/ocbrain/' || true
state_root="/root/.local/share/ocbrain"
if [[ -e "$state_root" ]]; then echo "::error::Refusing to alter pre-existing Arch user state"; exit 1; fi
mkdir -p "$state_root"
printf '%s\n' 'preserve this user state' > /root/.local/share/ocbrain/.f08-package-lifecycle-sentinel
echo "[package-lifecycle] pacman NoExtract rules:"
pacman-conf NoExtract || true
grep -nE '^[[:space:]]*NoExtract[[:space:]]*=' /etc/pacman.conf /etc/pacman.conf.d/*.conf 2>/dev/null || true
pacman -U --noconfirm "$release_package"
pacman -Qk ocbrain
pacman -Ql ocbrain
for path in /usr/bin/ocbrain /usr/bin/ocbrain-start /usr/share/licenses/ocbrain/LICENSE /usr/share/licenses/ocbrain/NOTICE /usr/share/licenses/ocbrain/third-party-licenses-linux.json /usr/share/licenses/ocbrain/NOTICE.thirdparty; do
  if [[ ! -f "$path" ]]; then
    echo "[package-lifecycle] expected regular file missing: $path"
    ls -lad "$path" || true
    stat -c 'type=%F mode=%a uid=%u gid=%g link=%N' "$path" || true
    readlink "$path" || true
    exit 1
  fi
done
test "$(pacman -Q ocbrain | awk '{print $2}')" = "$OCBRAIN_VERSION-1"
pacman -U --noconfirm "$upgrade_package"
test "$(pacman -Q ocbrain | awk '{print $2}')" = "$OCBRAIN_VERSION-2"
test "$(cat /root/.local/share/ocbrain/.f08-package-lifecycle-sentinel)" = "preserve this user state"
pacman -R --noconfirm ocbrain
for path in /usr/bin/ocbrain /usr/bin/ocbrain-start /usr/share/licenses/ocbrain/LICENSE /usr/share/licenses/ocbrain/NOTICE /usr/share/licenses/ocbrain/third-party-licenses-linux.json /usr/share/licenses/ocbrain/NOTICE.thirdparty; do test ! -e "$path"; done
test "$(cat /root/.local/share/ocbrain/.f08-package-lifecycle-sentinel)" = "preserve this user state"
mkdir -p /workspace/artifacts
cp "$release_package" /workspace/artifacts/
rm -f /root/.local/share/ocbrain/.f08-package-lifecycle-sentinel
rmdir /root/.local/share/ocbrain 2>/dev/null || true
ARCH
package="$(find "$ARCH_ROOT/artifacts" -maxdepth 1 -type f -name "*.pkg.tar.zst" -print -quit)"
test -s "$package"
cp "$package" "$DIST/"
echo "[package-lifecycle] Arch install -> upgrade -> remove PASS: $(basename "$package")"
