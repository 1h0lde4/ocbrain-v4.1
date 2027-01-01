#!/usr/bin/env bash
set -euo pipefail
set -x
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
test_home="$RUNNER_TEMP/ocbrain-f08-home-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT"
state_root="$test_home/Library/Application Support/OCBrain"
marker="$state_root/.f08-package-lifecycle-sentinel"
docs_root="/Library/Application Support/OCBrain"
test_home_created=false

if pkgutil --pkg-info io.ocbrain >/dev/null 2>&1; then
  echo "::error::OCBrain package receipt already exists on this runner"
  exit 1
fi
for path in /usr/local/bin/ocbrain /usr/local/bin/ocbrain-start /Library/LaunchAgents/io.ocbrain.plist "$docs_root"; do
  if [[ -e "$path" ]]; then
    echo "::error::Refusing to overwrite pre-existing package path: $path"
    exit 1
  fi
done
verify_package_documents() {
  local inventory="$ROOT/dist/third-party-licenses-macos.json"
  test -s "$docs_root/LICENSE"
  test -s "$docs_root/NOTICE"
  test -s "$docs_root/NOTICE.thirdparty"
  test -s "$docs_root/third-party-licenses-macos.json"
  python3 - "$ROOT/LICENSE" "$docs_root/LICENSE" "$ROOT/NOTICE" "$docs_root/NOTICE" "$ROOT/dist/NOTICE.thirdparty" "$docs_root/NOTICE.thirdparty" "$inventory" "$docs_root/third-party-licenses-macos.json" <<'PY'
from pathlib import Path
import hashlib
import sys

arguments = sys.argv[1:]
if len(arguments) != 8 or len(arguments) % 2:
    raise SystemExit("expected three source/installed document pairs")

for source_name, installed_name in zip(arguments[::2], arguments[1::2]):
    source = Path(source_name)
    installed = Path(installed_name)
    if not source.is_file():
        raise SystemExit(f"missing build-input document: {source}")
    if not installed.is_file():
        raise SystemExit(f"missing installed document: {installed}")
    try:
        source_bytes = source.read_bytes()
        installed_bytes = installed.read_bytes()
    except OSError as exc:
        raise SystemExit(f"cannot read package document pair {source} / {installed}: {exc}") from exc
    source_hash = hashlib.sha256(source_bytes).hexdigest()
    installed_hash = hashlib.sha256(installed_bytes).hexdigest()
    if source_hash != installed_hash:
        raise SystemExit(
            f"installed package document differs from build input: {installed} "
            f"(source sha256={source_hash}, installed sha256={installed_hash})"
        )
    print(f"[package-lifecycle] exact document match: {installed}")
PY
}

cleanup() {
  sudo launchctl bootout "gui/$(id -u)" /Library/LaunchAgents/io.ocbrain.plist >/dev/null 2>&1 || true
  sudo pkgutil --forget io.ocbrain >/dev/null 2>&1 || true
  sudo rm -f /usr/local/bin/ocbrain /usr/local/bin/ocbrain-start /Library/LaunchAgents/io.ocbrain.plist
  sudo rm -rf "$docs_root"
  rm -f "$upgrade_package"
  if [[ "$test_home_created" == true ]]; then rm -rf "$test_home"; fi
}
trap cleanup EXIT

if [[ -e "$test_home" ]]; then
  echo "::error::Refusing to reuse isolated runtime root: $test_home"
  exit 1
fi
mkdir -p "$state_root"
test_home_created=true
if [[ -e "$marker" ]]; then
  echo "::error::Refusing to overwrite pre-existing user state marker"
  exit 1
fi
printf "preserve this user state\n" > "$marker"

test -s "$package"
test -d "$package_root"
pkgbuild --identifier io.ocbrain --version "$VERSION.1" --root "$package_root" "$upgrade_package"
sudo installer -pkg "$package" -target /

if [[ "$GITHUB_EVENT_NAME" == "pull_request" ]]; then
  if [[ -z "$OCBRAIN_LEGACY_BASE_SHA" ]]; then
    echo "::error::Pull-request migration proof has no exact base commit SHA"
    exit 1
  fi
  if [[ ! -f "$ROOT/legacy-source/pyproject.toml" ]]; then
    echo "::error::Pre-PR legacy-source checkout is missing"
    exit 1
  fi
  python3 "$ROOT/scripts/verify_legacy_wheel_migration.py" \
    --legacy-source "$ROOT/legacy-source" \
    --expected-base-sha "$OCBRAIN_LEGACY_BASE_SHA" \
    --service-binary /usr/local/bin/ocbrain-start \
    --runtime-root "$state_root"
else
  echo "[legacy-wheel-migration] SKIP: exact PR base checkout is available only on pull_request runs"
fi

for path in /usr/local/bin/ocbrain /usr/local/bin/ocbrain-start /Library/LaunchAgents/io.ocbrain.plist; do
  test -f "$path"
done
verify_package_documents
pkgutil --pkg-info io.ocbrain | grep -F "version: $VERSION"
sudo installer -pkg "$upgrade_package" -target /
pkgutil --pkg-info io.ocbrain | grep -F "version: $VERSION.1"
for path in /usr/local/bin/ocbrain /usr/local/bin/ocbrain-start /Library/LaunchAgents/io.ocbrain.plist; do
  test -f "$path"
done
verify_package_documents
test "$(cat "$marker")" = "preserve this user state"

# Exercise the package cleanup operations emitted in the Homebrew Cask.
sudo launchctl bootout "gui/$(id -u)" /Library/LaunchAgents/io.ocbrain.plist >/dev/null 2>&1 || true
sudo pkgutil --forget io.ocbrain
sudo rm -f /usr/local/bin/ocbrain /usr/local/bin/ocbrain-start /Library/LaunchAgents/io.ocbrain.plist
sudo rm -rf "$docs_root"
for path in /usr/local/bin/ocbrain /usr/local/bin/ocbrain-start /Library/LaunchAgents/io.ocbrain.plist "$docs_root"; do
  test ! -e "$path"
done
if pkgutil --pkg-info io.ocbrain >/dev/null 2>&1; then
  echo "::error::Package receipt remained after uninstall"
  exit 1
fi
test "$(cat "$marker")" = "preserve this user state"
echo "[package-lifecycle] macOS install -> versioned upgrade -> uninstall PASS"
