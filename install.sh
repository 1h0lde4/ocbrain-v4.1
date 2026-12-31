#!/usr/bin/env bash
# install.sh — OCBrain one-liner installer
# Usage: curl -fsSL https://raw.githubusercontent.com/1h0lde4/ocbrain-v4.1/main/install.sh | bash
#
# Supports: Debian/Ubuntu (apt), Fedora/RHEL (dnf),
#           Arch Linux (AUR), macOS (Homebrew), any OS (pip)

set -euo pipefail

GITHUB_REPO="1h0lde4/ocbrain-v4.1"
GITHUB_RAW="https://raw.githubusercontent.com/${GITHUB_REPO}/main"
GITHUB_API="https://api.github.com/repos/${GITHUB_REPO}/releases/latest"
APT_REPO="https://1h0lde4.github.io/ocbrain/apt"
GPG_KEY_URL="https://1h0lde4.github.io/ocbrain/apt/ocbrain.gpg"

RED='\033[0;31m'; GRN='\033[0;32m'; YLW='\033[1;33m'; BLU='\033[0;34m'; NC='\033[0m'
info()  { echo -e "${BLU}[ocbrain]${NC} $*"; }
ok()    { echo -e "${GRN}[ocbrain]${NC} ✓ $*"; }
warn()  { echo -e "${YLW}[ocbrain]${NC} ⚠ $*"; }
die()   { echo -e "${RED}[ocbrain]${NC} ✗ $*"; exit 1; }

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
INSTALLER_VERSION="$(cat "$SCRIPT_DIR/version.txt" 2>/dev/null || echo "1.0.0")"

banner() {
    echo ""
    echo "  ╔══════════════════════════════════════╗"
    echo "  ║   OCBrain  Installer  v${INSTALLER_VERSION}   ║"
    echo "  ║   github.com/${GITHUB_REPO}  ║"
    echo "  ╚══════════════════════════════════════╝"
    echo ""
}

detect_os() {
    if [[ "$OSTYPE" == "darwin"* ]]; then echo "macos"; return; fi
    [[ -f /etc/os-release ]] || die "Cannot detect OS"
    . /etc/os-release
    local id="${ID:-linux}" like="${ID_LIKE:-}"
    for s in "$id" $like; do
        case "${s,,}" in
            arch|manjaro|endeavouros) echo "arch";  return ;;
            fedora|rhel|centos|rocky|alma) echo "rpm"; return ;;
        esac
    done
    echo "deb"
}

check_python() {
    command -v python3 &>/dev/null || die "Python 3 not found. Install Python 3.11+ first."
    local ver
    ver=$(python3 -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}')")
    # Tuple comparison: Python 4.x is acceptable; only reject below (3, 11, 0).
    python3 -c "
import sys
if sys.version_info[:3] < (3, 11, 0):
    raise SystemExit(1)
" || die "Python 3.11+ required (found $ver)"
    ok "Python $ver"
}

get_latest_version() {
    curl -fsSL "$GITHUB_API" 2>/dev/null \
        | grep '"tag_name"' | cut -d'"' -f4 | tr -d 'v' \
        || echo "1.0.0"
}

# ── Installation methods ──────────────────────────────────────

install_pip() {
    info "Installing via pip from GitHub..."
    pip3 install --upgrade pip --quiet
    pip3 install "git+https://github.com/${GITHUB_REPO}.git" --quiet
    ok "Installed via pip"
}

install_deb() {
    info "Installing via apt (Debian/Ubuntu)..."

    if ! sudo apt-get update -qq; then
        warn "System APT metadata refresh failed — falling back to pip"
        install_pip
        _post_install_linux
        return
    fi

    if ! sudo apt-get install -y curl gnupg python3 python3-pip; then
        warn "APT prerequisites could not be installed — falling back to pip"
        install_pip
        _post_install_linux
        return
    fi

    if curl -fsSL "$GPG_KEY_URL" | sudo gpg --dearmor --yes -o /usr/share/keyrings/ocbrain.gpg; then
        if echo "deb [signed-by=/usr/share/keyrings/ocbrain.gpg] $APT_REPO stable main" \
            | sudo tee /etc/apt/sources.list.d/ocbrain.list > /dev/null; then
            if sudo apt-get update -qq; then
                if sudo apt-get install -y ocbrain 2>/dev/null; then
                    ok "Installed via apt"
                    return
                else
                    warn "OCBrain package install failed — removing its source and falling back to pip"
                    sudo rm -f /etc/apt/sources.list.d/ocbrain.list /usr/share/keyrings/ocbrain.gpg || true
                fi
            else
                warn "OCBrain APT metadata refresh failed — removing its source and falling back to pip"
                sudo rm -f /etc/apt/sources.list.d/ocbrain.list /usr/share/keyrings/ocbrain.gpg || true
            fi
        else
            warn "Could not register the OCBrain APT source — removing its key and falling back to pip"
            sudo rm -f /usr/share/keyrings/ocbrain.gpg || true
        fi
    else
        warn "OCBrain APT key download or import failed — falling back to pip"
    fi

    warn "APT repo not ready — falling back to pip"
    install_pip
    _post_install_linux
}

install_rpm() {
    info "Installing via dnf (Fedora/RHEL)..."
    if command -v dnf &>/dev/null; then
        if sudo dnf copr enable -y "$GITHUB_REPO" 2>/dev/null; then
            sudo dnf install -y ocbrain 2>/dev/null && { ok "Installed via dnf"; return; }
        fi
    fi
    warn "COPR repo not ready — falling back to pip"
    sudo dnf install -y python3 python3-pip 2>/dev/null || true
    install_pip
    _post_install_linux
}

install_arch() {
    info "Installing via AUR (Arch Linux)..."
    if command -v yay &>/dev/null; then
        yay -S --noconfirm ocbrain 2>/dev/null && { ok "Installed via yay"; return; }
    elif command -v paru &>/dev/null; then
        paru -S --noconfirm ocbrain 2>/dev/null && { ok "Installed via paru"; return; }
    fi
    warn "AUR package not ready — falling back to pip"
    install_pip
    _post_install_linux
}

install_macos() {
    info "Installing on macOS..."
    if ! command -v brew &>/dev/null; then
        info "Installing Homebrew..."
        /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
    fi
    local cask_url="https://github.com/${GITHUB_REPO}/releases/download/v${INSTALLER_VERSION}/ocbrain.rb"
    if brew install --cask "$cask_url" 2>/dev/null; then
        ok "Installed via the versioned Homebrew Cask"
        # The macOS package installs its own LaunchAgent at /Library/LaunchAgents.
        # Do not create a second per-user agent for the same service.
        return
    fi

    warn "Versioned Homebrew Cask is not published — falling back to pip"
    install_pip

    # launchd does not inherit the interactive shell's PATH. Resolve the service
    # executable now and store its absolute path in the fallback LaunchAgent.
    local service_executable
    service_executable="$(command -v ocbrain-start || true)"
    if [[ -z "$service_executable" ]]; then
        warn "ocbrain-start is not in PATH; skipping LaunchAgent autostart"
        return
    fi

    # LaunchAgent autostart (generated locally, never fetched from a remote URL).
    local plist_dir="$HOME/Library/LaunchAgents"
    local plist="$plist_dir/io.ocbrain.plist"
    mkdir -p "$plist_dir"
    # Replace a previously generated LaunchAgent so upgrades also remove the old
    # PATH-dependent ProgramArguments entry.
    launchctl bootout "gui/$(id -u)" "$plist" 2>/dev/null || true
    python3 - "$plist" "$service_executable" <<'PY'
import plistlib
import sys

path, executable = sys.argv[1:3]
with open(path, "wb") as stream:
    plistlib.dump(
        {
            "Label": "io.ocbrain",
            "ProgramArguments": [executable],
            "RunAtLoad": True,
            "KeepAlive": True,
        },
        stream,
        fmt=plistlib.FMT_XML,
    )
PY
    launchctl bootstrap "gui/$(id -u)" "$plist" 2>/dev/null || true
}

_post_install_linux() {
    # Install systemd user service if available
    if command -v systemctl &>/dev/null; then
        local svc_dir="$HOME/.config/systemd/user"
        mkdir -p "$svc_dir"
        cat > "$svc_dir/ocbrain.service" << 'SVC'
[Unit]
Description=OCBrain
After=network.target

[Service]
Type=simple
ExecStart=ocbrain-start
Restart=on-failure
RestartSec=5

[Install]
WantedBy=default.target
SVC
        systemctl --user daemon-reload 2>/dev/null || true
        systemctl --user enable ocbrain 2>/dev/null || true
        ok "Systemd service enabled (ocbrain.service)"
    fi
}

check_ollama() {
    echo ""
    if command -v ollama &>/dev/null; then
        ok "Ollama found"
        if ! ollama list 2>/dev/null | grep -qE "mistral|llama|gemma"; then
            info "Pulling mistral model (may take a few minutes)..."
            ollama pull mistral && ok "mistral model ready"
        else
            ok "Ollama model(s) ready"
        fi
    else
        warn "Ollama not installed — required for bootstrap stage"
        warn "Install from: https://ollama.ai"
        warn "Then run: ollama pull mistral && ollama pull codestral"
    fi
}

post_install() {
    echo ""
    if command -v ocbrain &>/dev/null || python3 -c "import interface.cli" 2>/dev/null; then
        ok "OCBrain installed successfully!"
    else
        warn "ocbrain not found in PATH — you may need to restart your shell"
        warn "Or activate your virtualenv: source .venv/bin/activate"
    fi

    echo ""
    echo "  ╔═════════════════════════════════════════╗"
    echo "  ║   Getting started                       ║"
    echo "  ║                                         ║"
    echo "  ║   Start:    ocbrain-start              ║"
    echo "  ║   Web UI:   http://localhost:7437       ║"
    echo "  ║   Token:    ocbrain token --show        ║"
    echo "  ║   CLI:      ocbrain \"your question\"   ║"
    echo "  ║                                         ║"
    echo "  ║   GitHub:                               ║"
    echo "  ║   github.com/${GITHUB_REPO}    ║"
    echo "  ╚═════════════════════════════════════════╝"
    echo ""
}

main() {
    banner
    check_python

    OS=$(detect_os)
    VERSION=$(get_latest_version)
    info "OS: $OS | Latest release: v$VERSION"

    # Allow --pip flag to force pip install
    if [[ "${1:-}" == "--pip" ]]; then
        install_pip
        check_ollama
        post_install
        exit 0
    fi

    case "$OS" in
        deb)   install_deb   ;;
        rpm)   install_rpm   ;;
        arch)  install_arch  ;;
        macos) install_macos ;;
        *)     warn "Unknown OS — using pip"; install_pip ;;
    esac

    check_ollama
    post_install
}

main "$@"
