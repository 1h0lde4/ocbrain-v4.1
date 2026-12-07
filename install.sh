#!/usr/bin/env bash
# OCBrain installer
# Usage:
#   curl -fsSL https://raw.githubusercontent.com/1h0lde4/ocbrain-v4.1/main/install.sh | bash
#   curl -fsSL https://raw.githubusercontent.com/1h0lde4/ocbrain-v4.1/main/install.sh | bash -s -- --apt
#   curl -fsSL https://raw.githubusercontent.com/1h0lde4/ocbrain-v4.1/main/install.sh | bash -s -- --pip
set -Eeuo pipefail

readonly GITHUB_REPO="1h0lde4/ocbrain-v4.1"
readonly GITHUB_RAW="https://raw.githubusercontent.com/${GITHUB_REPO}/main"
readonly APT_REPO="${OCBRAIN_APT_REPO:-https://1h0lde4.github.io/ocbrain-v4.1/apt}"
readonly APT_KEY_URL="${APT_REPO%/}/ocbrain-archive-keyring.gpg"
readonly APT_KEYRING="/usr/share/keyrings/ocbrain-archive-keyring.gpg"
readonly APT_SOURCE="/etc/apt/sources.list.d/ocbrain.list"

INSTALL_MODE="auto"
START_SERVICE=1
PYTHON_BIN=""

# ---------- Output ----------

info()  { printf '\033[0;34m[OCBrain]\033[0m %s\n' "$*"; }
ok()    { printf '\033[0;32m[  OK  ]\033[0m %s\n' "$*"; }
warn()  { printf '\033[0;33m[ WARN ]\033[0m %s\n' "$*" >&2; }
error() { printf '\033[0;31m[ERROR ]\033[0m %s\n' "$*" >&2; }
die()   { error "$*"; exit 1; }

sudo_cmd() {
    if [[ "${EUID}" -eq 0 ]]; then
        "$@"
    else
        command -v sudo >/dev/null 2>&1 || die "sudo is required to install system packages."
        sudo "$@"
    fi
}

is_debian_family() {
    [[ -f /etc/os-release ]] || return 1
    # shellcheck disable=SC1091
    . /etc/os-release
    case "${ID:-}" in
        debian|ubuntu|linuxmint|pop|elementary) return 0 ;;
    esac
    case " ${ID_LIKE:-} " in
        *" debian "*|*" ubuntu "*) return 0 ;;
    esac
    return 1
}

apt_platform_supported() {
    # The published binary is built on Ubuntu 22.04 and requires glibc 2.35.
    command -v dpkg >/dev/null 2>&1 || return 1
    [[ "$(dpkg --print-architecture 2>/dev/null)" == "amd64" ]] || return 1
    local glibc_version
    glibc_version="$(getconf GNU_LIBC_VERSION 2>/dev/null | awk '{print $2}')"
    [[ -n "$glibc_version" ]] || return 1
    dpkg --compare-versions "$glibc_version" ge "2.35"
}

# ---------- Python source installation fallback ----------

find_python() {
    local candidate
    # Discover versioned interpreters instead of freezing the list at 3.14.
    while IFS= read -r candidate; do
        command -v "$candidate" >/dev/null 2>&1 || continue
        if "$candidate" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' >/dev/null 2>&1; then
            PYTHON_BIN="$(command -v "$candidate")"
            return 0
        fi
    done < <(compgen -c | grep -E '^python3(\.[0-9]+)?$' | sort -Vr -u)
    return 1
}

ensure_python() {
    if find_python; then
        return 0
    fi

    if is_debian_family && command -v apt-get >/dev/null 2>&1; then
        info "Checking APT for a Python 3.11+ interpreter and venv package..."
        sudo_cmd apt-get update -qq
        local minor package
        for minor in {20..11}; do
            package="python3.$minor"
            if apt-cache show "$package" >/dev/null 2>&1 && apt-cache show "$package-venv" >/dev/null 2>&1; then
                if sudo_cmd apt-get install -y "$package" "$package-venv" ca-certificates; then
                    break
                fi
            fi
        done
    fi

    find_python || die "Python 3.11 or newer is required for the source install. Your distribution's default Python may be older; install Python 3.11+ and its venv package, then retry."
}

install_from_source() {
    ensure_python

    local data_home config_home venv_dir bin_dir unit_dir
    data_home="${XDG_DATA_HOME:-$HOME/.local/share}"
    config_home="${XDG_CONFIG_HOME:-$HOME/.config}"
    venv_dir="${OCBRAIN_VENV_DIR:-$data_home/ocbrain/venv}"
    bin_dir="$HOME/.local/bin"
    unit_dir="$config_home/systemd/user"

    info "Creating isolated Python environment at $venv_dir..."
    mkdir -p "$(dirname "$venv_dir")" "$bin_dir" "$unit_dir" "$data_home/ocbrain" "$config_home/ocbrain"
    if [[ ! -x "$venv_dir/bin/python" ]]; then
        "$PYTHON_BIN" -m venv "$venv_dir" || {
            if is_debian_family; then
                local python_version
                python_version="$("$PYTHON_BIN" -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"
                sudo_cmd apt-get install -y "python${python_version}-venv"
                "$PYTHON_BIN" -m venv "$venv_dir"
            else
                die "Could not create a Python virtual environment. Install the venv package matching $PYTHON_BIN and retry."
            fi
        }
    fi

    "$venv_dir/bin/python" -m pip install --upgrade pip
    "$venv_dir/bin/python" -m pip install --upgrade \
        "https://github.com/${GITHUB_REPO}/archive/refs/heads/main.tar.gz"

    [[ -x "$venv_dir/bin/ocbrain" ]] || die "The package installed without producing the 'ocbrain' command."
    [[ -x "$venv_dir/bin/ocbrain-start" ]] || die "The package installed without producing the 'ocbrain-start' service command."

    ln -sfn "$venv_dir/bin/ocbrain" "$bin_dir/ocbrain"
    ln -sfn "$venv_dir/bin/ocbrain-start" "$bin_dir/ocbrain-start"

    cat > "$unit_dir/ocbrain.service" <<EOF
[Unit]
Description=OCBrain local cognitive service
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
ExecStart=$venv_dir/bin/ocbrain-start
WorkingDirectory=$data_home/ocbrain
Environment=OCBRAIN_CONFIG_DIR=$config_home/ocbrain
Environment=OCBRAIN_DATA_DIR=$data_home/ocbrain
Restart=on-failure
RestartSec=5
UMask=0077

[Install]
WantedBy=default.target
EOF

    ok "Installed OCBrain in an isolated Python environment."
    if [[ ":$PATH:" != *":$bin_dir:"* ]]; then
        warn "Add $bin_dir to PATH to use 'ocbrain' and 'ocbrain-start' in new shells."
    fi
    export PATH="$bin_dir:$PATH"

    if [[ "$START_SERVICE" -eq 1 ]]; then
        enable_user_service "$unit_dir"
    fi
}

# ---------- Signed APT repository ----------

install_from_apt() {
    is_debian_family || return 1
    apt_platform_supported || {
        warn "The published APT binary requires amd64 and glibc 2.35 or newer; using the source installation path instead."
        return 1
    }
    command -v apt-get >/dev/null 2>&1 || return 1
    command -v curl >/dev/null 2>&1 || return 1
    if ! command -v gpg >/dev/null 2>&1; then
        info "Installing GnuPG to verify the OCBrain APT repository..."
        sudo_cmd apt-get update -qq || {
            warn "APT could not refresh package indexes to install GnuPG."
            return 1
        }
        sudo_cmd apt-get install -y gnupg ca-certificates || {
            warn "Could not install GnuPG; the APT route is unavailable."
            return 1
        }
    fi

    local temporary_key actual_fingerprint expected_fingerprint architecture candidate
    temporary_key="$(mktemp)"

    info "Checking the signed OCBrain APT repository..."
    if ! curl --fail --silent --show-error --location "$APT_KEY_URL" --output "$temporary_key"; then
        rm -f "$temporary_key"
        warn "The OCBrain APT signing key is not published yet."
        return 1
    fi
    if ! gpg --batch --show-keys "$temporary_key" >/dev/null 2>&1; then
        rm -f "$temporary_key"
        warn "The downloaded APT key is not a valid OpenPGP public key."
        return 1
    fi

    actual_fingerprint="$(gpg --batch --with-colons --show-keys "$temporary_key" | awk -F: '$1 == "fpr" { print toupper($10); exit }')"
    if [[ -z "$actual_fingerprint" ]]; then
        rm -f "$temporary_key"
        warn "Could not read the APT key fingerprint."
        return 1
    fi
    expected_fingerprint="${OCBRAIN_APT_KEY_FINGERPRINT:-}"
    expected_fingerprint="$(printf '%s' "${expected_fingerprint// /}" | tr '[:lower:]' '[:upper:]')"
    if [[ -z "$expected_fingerprint" ]]; then
        rm -f "$temporary_key"
        warn "Set OCBRAIN_APT_KEY_FINGERPRINT to the independently published APT signing-key fingerprint; refusing an unpinned key."
        return 1
    fi
    if [[ "$actual_fingerprint" != "$expected_fingerprint" ]]; then
        rm -f "$temporary_key"
        warn "APT signing-key fingerprint mismatch; refusing to configure the repository."
        return 1
    fi

    architecture="$(dpkg --print-architecture)"
    case "$architecture" in
        amd64) ;;
        *)
            rm -f "$temporary_key"
            warn "The OCBrain APT repository does not publish architecture '$architecture'."
            return 1
            ;;
    esac

    if ! sudo_cmd install -D -m 0644 "$temporary_key" "$APT_KEYRING"; then
        rm -f "$temporary_key"
        warn "Could not install the OCBrain APT keyring."
        return 1
    fi
    rm -f "$temporary_key"

    if ! printf 'deb [arch=%s signed-by=%s] %s stable main\n' \
        "$architecture" "$APT_KEYRING" "$APT_REPO" |
        sudo_cmd tee "$APT_SOURCE" >/dev/null; then
        warn "Could not configure the OCBrain APT source."
        return 1
    fi

    if ! sudo_cmd apt-get update -qq; then
        warn "APT could not refresh the OCBrain repository."
        sudo_cmd rm -f "$APT_SOURCE" "$APT_KEYRING"
        return 1
    fi

    candidate="$(apt-cache policy ocbrain 2>/dev/null | awk '/Candidate:/ {print $2; exit}')"
    if [[ -z "$candidate" || "$candidate" == "(none)" ]]; then
        warn "No OCBrain .deb package is published for this architecture yet."
        sudo_cmd rm -f "$APT_SOURCE" "$APT_KEYRING"
        return 1
    fi

    if ! sudo_cmd apt-get install -y ocbrain; then
        warn "A package candidate exists, but apt could not install it. No pip fallback will be attempted."
        return 2
    fi
    ok "Installed OCBrain $candidate from the signed APT repository."
    if [[ "$START_SERVICE" -eq 1 ]]; then
        enable_user_service ""
    fi
    return 0
}

enable_user_service() {
    local unit_dir="${1:-}"
    command -v systemctl >/dev/null 2>&1 || {
        warn "systemd was not found. Start the service with 'ocbrain-start' when needed."
        return 0
    }
    systemctl --user daemon-reload >/dev/null 2>&1 || {
        warn "No active systemd user manager. Enable the service after login with: systemctl --user enable --now ocbrain.service"
        return 0
    }
    if systemctl --user enable --now ocbrain.service; then
        ok "OCBrain user service enabled and started."
    else
        warn "The package is installed, but the service did not start. Inspect: systemctl --user status ocbrain.service"
    fi
}

# ---------- Post-install checks ----------

check_local_provider() {
    local ollama_host
    ollama_host="${OLLAMA_HOST:-http://127.0.0.1:11434}"
    if command -v ollama >/dev/null 2>&1; then
        if curl --fail --silent --max-time 2 "$ollama_host/api/tags" >/dev/null 2>&1; then
            ok "A local Ollama endpoint is responding."
        else
            warn "Ollama is installed but not responding at $ollama_host. OCBrain is installed; configure an available local model provider before querying."
        fi
    else
        warn "No Ollama executable was detected. OCBrain does not install a model server or download model weights automatically."
    fi
}

post_install() {
    printf '\n'
    ok "OCBrain installation finished."
    printf '  Client:  ocbrain "your question"\n'
    printf '  Status:  ocbrain status\n'
    printf '  Service: systemctl --user status ocbrain.service\n'
    printf '  Web UI:  http://127.0.0.1:7437\n'
    printf '  Token:   ocbrain token --show\n'
    printf '\n'
    check_local_provider
}

# ---------- Main ----------

usage() {
    cat <<'EOF'
OCBrain installer

Options:
  --apt         Require the signed Debian/Ubuntu amd64 APT package (no source fallback).
  --pip         Install from the source repository in an isolated virtualenv.
  --no-service  Install but do not enable/start the user service.
  --help        Show this help.

Default on Debian/Ubuntu: use the signed APT package when published; otherwise
fall back to an isolated virtualenv. Other supported POSIX systems use the
virtualenv installation. The installer never runs pip against system Python.
EOF
}

main() {
    if [[ "${EUID}" -eq 0 ]]; then
        die "Run this installer as your normal user, not with sudo. It will request sudo only for APT operations."
    fi

    while [[ $# -gt 0 ]]; do
        case "$1" in
            --apt) INSTALL_MODE="apt" ;;
            --pip) INSTALL_MODE="pip" ;;
            --no-service) START_SERVICE=0 ;;
            --help|-h) usage; return 0 ;;
            *) die "Unknown option: $1 (use --help)" ;;
        esac
        shift
    done

    printf '\n'
    printf '  OCBrain installer\n'
    printf '  Local-first cognitive runtime\n\n'

    if [[ "$INSTALL_MODE" == "apt" ]]; then
        install_from_apt || die "APT installation is unavailable. The signed repository/key must be published and enabled first."
    elif [[ "$INSTALL_MODE" == "pip" ]]; then
        install_from_source
    elif is_debian_family; then
        apt_status=0
        install_from_apt || apt_status=$?
        case "$apt_status" in
            0) ;;
            1)
                info "APT packages are not published yet; using the isolated Python installation path."
                install_from_source
                ;;
            *) die "APT package installation failed. Resolve the APT error and retry." ;;
        esac
    else
        info "Using the isolated Python installation path."
        install_from_source
    fi

    post_install
}

main "$@"
 || true; } | sort -Vr -u)
    return 1
}

ensure_python() {
    if find_python; then
        return 0
    fi

    if is_debian_family && command -v apt-get >/dev/null 2>&1; then
        info "Installing Python venv prerequisites..."
        sudo_cmd apt-get update -qq
        sudo_cmd apt-get install -y python3 python3-venv python3-pip ca-certificates
    fi

    find_python || die "Python 3.11 or newer is required for the source install. Install Python 3.11+ and python3-venv, then retry."
}

install_from_source() {
    ensure_python

    local data_home config_home venv_dir bin_dir unit_dir
    data_home="${XDG_DATA_HOME:-$HOME/.local/share}"
    config_home="${XDG_CONFIG_HOME:-$HOME/.config}"
    venv_dir="${OCBRAIN_VENV_DIR:-$data_home/ocbrain/venv}"
    bin_dir="$HOME/.local/bin"
    unit_dir="$config_home/systemd/user"

    info "Creating isolated Python environment at $venv_dir..."
    mkdir -p "$(dirname "$venv_dir")" "$bin_dir" "$unit_dir" "$data_home/ocbrain" "$config_home/ocbrain"
    if [[ ! -x "$venv_dir/bin/python" ]]; then
        "$PYTHON_BIN" -m venv "$venv_dir" || {
            if is_debian_family; then
                sudo_cmd apt-get install -y python3-venv
                "$PYTHON_BIN" -m venv "$venv_dir"
            else
                die "Could not create a Python virtual environment. Install your OS venv package and retry."
            fi
        }
    fi

    "$venv_dir/bin/python" -m pip install --upgrade pip
    "$venv_dir/bin/python" -m pip install --upgrade \
        "https://github.com/${GITHUB_REPO}/archive/refs/heads/main.tar.gz"

    [[ -x "$venv_dir/bin/ocbrain" ]] || die "The package installed without producing the 'ocbrain' command."
    [[ -x "$venv_dir/bin/ocbrain-start" ]] || die "The package installed without producing the 'ocbrain-start' service command."

    ln -sfn "$venv_dir/bin/ocbrain" "$bin_dir/ocbrain"
    ln -sfn "$venv_dir/bin/ocbrain-start" "$bin_dir/ocbrain-start"

    cat > "$unit_dir/ocbrain.service" <<EOF
[Unit]
Description=OCBrain local cognitive service
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
ExecStart=$venv_dir/bin/ocbrain-start
WorkingDirectory=$data_home/ocbrain
Environment=OCBRAIN_CONFIG_DIR=$config_home/ocbrain
Environment=OCBRAIN_DATA_DIR=$data_home/ocbrain
Restart=on-failure
RestartSec=5
UMask=0077

[Install]
WantedBy=default.target
EOF

    ok "Installed OCBrain in an isolated Python environment."
    if [[ ":$PATH:" != *":$bin_dir:"* ]]; then
        warn "Add $bin_dir to PATH to use 'ocbrain' and 'ocbrain-start' in new shells."
    fi
    export PATH="$bin_dir:$PATH"

    if [[ "$START_SERVICE" -eq 1 ]]; then
        enable_user_service "$unit_dir"
    fi
}

# ---------- Signed APT repository ----------

install_from_apt() {
    is_debian_family || return 1
    command -v apt-get >/dev/null 2>&1 || return 1
    command -v curl >/dev/null 2>&1 || return 1
    if ! command -v gpg >/dev/null 2>&1; then
        info "Installing GnuPG to verify the OCBrain APT repository..."
        sudo_cmd apt-get update -qq || {
            warn "APT could not refresh package indexes to install GnuPG."
            return 1
        }
        sudo_cmd apt-get install -y gnupg ca-certificates || {
            warn "Could not install GnuPG; the APT route is unavailable."
            return 1
        }
    fi

    local temporary_key actual_fingerprint expected_fingerprint architecture candidate
    temporary_key="$(mktemp)"

    info "Checking the signed OCBrain APT repository..."
    if ! curl --fail --silent --show-error --location "$APT_KEY_URL" --output "$temporary_key"; then
        rm -f "$temporary_key"
        warn "The OCBrain APT signing key is not published yet."
        return 1
    fi
    if ! gpg --batch --show-keys "$temporary_key" >/dev/null 2>&1; then
        rm -f "$temporary_key"
        warn "The downloaded APT key is not a valid OpenPGP public key."
        return 1
    fi

    actual_fingerprint="$(gpg --batch --with-colons --show-keys "$temporary_key" | awk -F: '$1 == "fpr" { print toupper($10); exit }')"
    if [[ -z "$actual_fingerprint" ]]; then
        rm -f "$temporary_key"
        warn "Could not read the APT key fingerprint."
        return 1
    fi
    expected_fingerprint="${OCBRAIN_APT_KEY_FINGERPRINT:-}"
    expected_fingerprint="$(printf '%s' "${expected_fingerprint// /}" | tr '[:lower:]' '[:upper:]')"
    if [[ -n "$expected_fingerprint" && "$actual_fingerprint" != "$expected_fingerprint" ]]; then
        rm -f "$temporary_key"
        warn "APT signing-key fingerprint mismatch; refusing to configure the repository."
        return 1
    fi

    architecture="$(dpkg --print-architecture)"
    case "$architecture" in
        amd64) ;;
        *)
            rm -f "$temporary_key"
            warn "The OCBrain APT repository does not publish architecture '$architecture'."
            return 1
            ;;
    esac

    if ! sudo_cmd install -D -m 0644 "$temporary_key" "$APT_KEYRING"; then
        rm -f "$temporary_key"
        warn "Could not install the OCBrain APT keyring."
        return 1
    fi
    rm -f "$temporary_key"

    if ! printf 'deb [arch=%s signed-by=%s] %s stable main\n' \
        "$architecture" "$APT_KEYRING" "$APT_REPO" |
        sudo_cmd tee "$APT_SOURCE" >/dev/null; then
        warn "Could not configure the OCBrain APT source."
        return 1
    fi

    if ! sudo_cmd apt-get update -qq; then
        warn "APT could not refresh the OCBrain repository."
        sudo_cmd rm -f "$APT_SOURCE" "$APT_KEYRING"
        return 1
    fi

    candidate="$(apt-cache policy ocbrain 2>/dev/null | awk '/Candidate:/ {print $2; exit}')"
    if [[ -z "$candidate" || "$candidate" == "(none)" ]]; then
        warn "No OCBrain .deb package is published for this architecture yet."
        sudo_cmd rm -f "$APT_SOURCE" "$APT_KEYRING"
        return 1
    fi

    if ! sudo_cmd apt-get install -y ocbrain; then
        warn "A package candidate exists, but apt could not install it. No pip fallback will be attempted."
        return 2
    fi
    ok "Installed OCBrain $candidate from the signed APT repository."
    if [[ "$START_SERVICE" -eq 1 ]]; then
        enable_user_service ""
    fi
    return 0
}

enable_user_service() {
    local unit_dir="${1:-}"
    command -v systemctl >/dev/null 2>&1 || {
        warn "systemd was not found. Start the service with 'ocbrain-start' when needed."
        return 0
    }
    systemctl --user daemon-reload >/dev/null 2>&1 || {
        warn "No active systemd user manager. Enable the service after login with: systemctl --user enable --now ocbrain.service"
        return 0
    }
    if systemctl --user enable --now ocbrain.service; then
        ok "OCBrain user service enabled and started."
    else
        warn "The package is installed, but the service did not start. Inspect: systemctl --user status ocbrain.service"
    fi
}

# ---------- Post-install checks ----------

check_local_provider() {
    local ollama_host
    ollama_host="${OLLAMA_HOST:-http://127.0.0.1:11434}"
    if command -v ollama >/dev/null 2>&1; then
        if curl --fail --silent --max-time 2 "$ollama_host/api/tags" >/dev/null 2>&1; then
            ok "A local Ollama endpoint is responding."
        else
            warn "Ollama is installed but not responding at $ollama_host. OCBrain is installed; configure an available local model provider before querying."
        fi
    else
        warn "No Ollama executable was detected. OCBrain does not install a model server or download model weights automatically."
    fi
}

post_install() {
    printf '\n'
    ok "OCBrain installation finished."
    printf '  Client:  ocbrain "your question"\n'
    printf '  Status:  ocbrain status\n'
    printf '  Service: systemctl --user status ocbrain.service\n'
    printf '  Web UI:  http://127.0.0.1:7437\n'
    printf '  Token:   ocbrain token --show\n'
    printf '\n'
    check_local_provider
}

# ---------- Main ----------

usage() {
    cat <<'EOF'
OCBrain installer

Options:
  --apt         Require the signed Debian/Ubuntu amd64 APT package (no source fallback).
  --pip         Install from the source repository in an isolated virtualenv.
  --no-service  Install but do not enable/start the user service.
  --help        Show this help.

Default on Debian/Ubuntu: use the signed APT package when published; otherwise
fall back to an isolated virtualenv. Other supported POSIX systems use the
virtualenv installation. The installer never runs pip against system Python.
EOF
}

main() {
    if [[ "${EUID}" -eq 0 ]]; then
        die "Run this installer as your normal user, not with sudo. It will request sudo only for APT operations."
    fi

    while [[ $# -gt 0 ]]; do
        case "$1" in
            --apt) INSTALL_MODE="apt" ;;
            --pip) INSTALL_MODE="pip" ;;
            --no-service) START_SERVICE=0 ;;
            --help|-h) usage; return 0 ;;
            *) die "Unknown option: $1 (use --help)" ;;
        esac
        shift
    done

    printf '\n'
    printf '  OCBrain installer\n'
    printf '  Local-first cognitive runtime\n\n'

    if [[ "$INSTALL_MODE" == "apt" ]]; then
        install_from_apt || die "APT installation is unavailable. The signed repository/key must be published and enabled first."
    elif [[ "$INSTALL_MODE" == "pip" ]]; then
        install_from_source
    elif is_debian_family; then
        apt_status=0
        install_from_apt || apt_status=$?
        case "$apt_status" in
            0) ;;
            1)
                info "APT packages are not published yet; using the isolated Python installation path."
                install_from_source
                ;;
            *) die "APT package installation failed. Resolve the APT error and retry." ;;
        esac
    else
        info "Using the isolated Python installation path."
        install_from_source
    fi

    post_install
}

main "$@"
