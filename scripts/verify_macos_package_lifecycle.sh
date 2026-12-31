#!/usr/bin/env bash
set -euo pipefail
ROOT="$GITHUB_WORKSPACE"
VERSION="$(tr -d "\r\n" < "$ROOT/version.txt")"
case "$OCBRAIN_MACOS_ARCH" in
  x86_64) suffix="amd64" ;;
  arm64) suffix="arm64" ;;
  *) echo "::error::Unsupported macOS architecture: $OCBRAIN_MACOS_ARCH"; exit 1 ;;
esac
package="$ROOT/dist/ocbrain-macos-$suffix.pkg"
package_root="$ROOT/dist/ocbrain-macos-$suffix-root"
upgrade_package="$RUNNER_TEMP/ocbrain-macos-$suffix-upgrade.pkg"
state_root="$HOME/Library/Application Support/OCBrain"
marker="$state_root/.f08-package-lifecycle-sentinel"
state_root_existed=false
if [[ -d "$state_root" ]]; then state_root_existed=true; fi

if pkgutil --pkg-info io.ocbrain >/dev/null 2>&1; then
  echo "::error::OCBrain package receipt already exists on this runner"
  exit 1
fi
for path in /usr/local/bin/ocbrain /usr/local/bin/ocbrain-start /Library/LaunchAgents/io.ocbrain.plist /usr/share/doc/ocbrain; do
  if [[ -e "$path" ]]; then
    echo "::error::Refusing to overwrite pre-existing package path: $path"
    exit 1
  fi
done
mkdir -p "$state_root"
if [[ -e "$marker" ]]; then echo "::error::Refusing to overwrite pre-existing user-state marker"; exit 1; fi
printf "preserve this user state\n" > "$marker"

cleanup() {
  sudo launchctl bootout "gui/$(id -u)" /Library/LaunchAgents/io.ocbrain.plist >/dev/null 2>&1 || true
  sudo pkgutil --forget io.ocbrain >/dev/null 2>&1 || true
  sudo rm -f /usr/local/bin/ocbrain /usr/local/bin/ocbrain-start /Library/LaunchAgents/io.ocbrain.plist
  sudo rm -rf /usr/share/doc/ocbrain
  rm -f "$upgrade_package"
  rm -f "$marker"
  if [[ "$state_root_existed" == false ]]; then
    rmdir "$state_root" "$HOME/Library/Application Support" 2>/dev/null || true
  fi
}
trap cleanup EXIT

test -s "$package"
test -d "$package_root"
pkgbuild --identifier io.ocbrain --version "$VERSION.1" --root "$package_root" "$upgrade_package"
sudo installer -pkg "$package" -target /
for path in /usr/local/bin/ocbrain /usr/local/bin/ocbrain-start /Library/LaunchAgents/io.ocbrain.plist /usr/share/doc/ocbrain/LICENSE /usr/share/doc/ocbrain/NOTICE /usr/share/doc/ocbrain/third-party-licenses-macos.json; do
  test -f "$path"
done
pkgutil --pkg-info io.ocbrain | grep -F "version: $VERSION"
sudo installer -pkg "$upgrade_package" -target /
pkgutil --pkg-info io.ocbrain | grep -F "version: $VERSION.1"
for path in /usr/local/bin/ocbrain /usr/local/bin/ocbrain-start /Library/LaunchAgents/io.ocbrain.plist /usr/share/doc/ocbrain/LICENSE /usr/share/doc/ocbrain/NOTICE /usr/share/doc/ocbrain/third-party-licenses-macos.json; do
  test -f "$path"
done
test "$(cat "$marker")" = "preserve this user state"

# Exercise the package cleanup operations emitted in the Homebrew Cask.
sudo launchctl bootout "gui/$(id -u)" /Library/LaunchAgents/io.ocbrain.plist >/dev/null 2>&1 || true
sudo pkgutil --forget io.ocbrain
sudo rm -f /usr/local/bin/ocbrain /usr/local/bin/ocbrain-start /Library/LaunchAgents/io.ocbrain.plist
sudo rm -rf /usr/share/doc/ocbrain
for path in /usr/local/bin/ocbrain /usr/local/bin/ocbrain-start /Library/LaunchAgents/io.ocbrain.plist /usr/share/doc/ocbrain; do
  test ! -e "$path"
done
if pkgutil --pkg-info io.ocbrain >/dev/null 2>&1; then
  echo "::error::Package receipt remained after uninstall"
  exit 1
fi
test "$(cat "$marker")" = "preserve this user state"
echo "[package-lifecycle] macOS install -> versioned upgrade -> uninstall PASS"
