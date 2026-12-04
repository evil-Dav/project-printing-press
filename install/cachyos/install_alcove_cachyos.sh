#!/usr/bin/env bash
#
# The Alcove — native headless installer for CachyOS / Arch Linux
#
# Installs Docker, pulls the management compose file, generates credentials,
# and registers a systemd service so The Alcove starts at boot with no
# desktop environment required.
#
# Usage (headless):
#   curl -fsSL https://raw.githubusercontent.com/evil-Dav/project-printing-press/refs/heads/main/install/cachyos/install_alcove_cachyos.sh -o install_alcove_cachyos.sh
#   sudo bash install_alcove_cachyos.sh --yes
#
# Options:
#   --yes            non-interactive: accept everything, no prompts (headless)
#   --dir PATH       install directory (default: /opt/the-alcove)
#   --port PORT      host port for the web UI (default: 8080)
#
set -euo pipefail

RESET='\033[0m'
RED='\033[1;31m'
GREEN='\033[1;32m'
YELLOW='\033[1;33m'

REPO_RAW_BASE="https://raw.githubusercontent.com/evil-Dav/project-printing-press/refs/heads/main/install"
ALCOVE_DIR="${ALCOVE_DIR:-/opt/the-alcove}"
ALCOVE_PORT="${ALCOVE_PORT:-8080}"
COMPOSE_PROJECT="the-alcove"
SERVICE_NAME="the-alcove"
ASSUME_YES="false"

log()  { echo -e "${GREEN}#${RESET} $*"; }
warn() { echo -e "${YELLOW}#${RESET} $*"; }
err()  { echo -e "${RED}#${RESET} $*" >&2; }

while [[ $# -gt 0 ]]; do
  case "$1" in
    --yes)   ASSUME_YES="true"; shift ;;
    --dir)   ALCOVE_DIR="$2"; shift 2 ;;
    --port)  ALCOVE_PORT="$2"; shift 2 ;;
    -h|--help)
      sed -n '2,16p' "$0"; exit 0 ;;
    *) err "Unknown option: $1"; exit 1 ;;
  esac
done

confirm() {
  if [[ "$ASSUME_YES" == "true" ]]; then return 0; fi
  local prompt="$1" answer
  read -rp "$prompt [y/N] " answer
  [[ "$answer" =~ ^[Yy]$ ]]
}

check_is_arch() {
  if [[ -f /etc/arch-release ]] || grep -qE '^ID=(arch|cachyos|manjaro|endeavouros)' /etc/os-release 2>/dev/null; then
    log "Arch-based system detected ($(grep '^PRETTY_NAME' /etc/os-release | cut -d= -f2- | tr -d '"'))."
  else
    err "This installer targets CachyOS / Arch Linux only. Detected: $(grep '^PRETTY_NAME' /etc/os-release 2>/dev/null || echo unknown)."
    exit 1
  fi
}

check_is_x86_64() {
  local arch; arch="$(uname -m)"
  if [[ "$arch" != "x86_64" ]]; then
    err "Unsupported architecture '$arch'. The Alcove supports x86_64 only."
    exit 1
  fi
  log "Architecture check passed (${arch})."
}

check_is_root() {
  if [[ "$EUID" -ne 0 ]]; then
    err "Please run with sudo/root: sudo bash $0 $*"
    exit 1
  fi
}

install_dependencies() {
  local pkgs=(curl ca-certificates docker docker-compose)
  local missing=()
  command -v curl          >/dev/null || missing+=(curl)
  command -v docker        >/dev/null || missing+=(docker)
  docker compose version   >/dev/null 2>&1 || missing+=(docker-compose)

  if [[ ${#missing[@]} -gt 0 ]]; then
    warn "Installing missing packages via pacman: ${missing[*]}"
    pacman -Sy --noconfirm --needed "${missing[@]}"
  else
    log "All required packages already installed."
  fi

  # NVIDIA container toolkit (optional, non-fatal if unavailable)
  if command -v lspci >/dev/null && lspci 2>/dev/null | grep -qi nvidia; then
    log "NVIDIA GPU detected; installing nvidia-container-toolkit."
    pacman -Sy --noconfirm --needed nvidia-container-toolkit || warn "Could not install nvidia-container-toolkit; continuing without GPU support."
  fi
}

enable_docker() {
  systemctl enable --now docker
  systemctl is-active --quiet docker || { err "docker.service failed to start."; exit 1; }
  log "docker.service enabled and running."
  # Give the invoking user socket access without requiring re-login
  if [[ -n "${SUDO_USER:-}" ]]; then
    usermod -aG docker "$SUDO_USER" && log "Added $SUDO_USER to the docker group (re-login required for it to take effect)."
  fi
}

get_local_ip() {
  local ip=""
  # GNU hostname supports -I; Arch/CachyOS hostname does not, so fall back to ip(8)
  if command -v hostname >/dev/null && hostname -I >/dev/null 2>&1; then
    ip="$(hostname -I 2>/dev/null | awk '{print $1}')"
  fi
  if [[ -z "$ip" ]] && command -v ip >/dev/null; then
    ip="$(ip -4 route get 1.1.1.1 2>/dev/null | awk '{for (i=1; i<=NF; i++) if ($i=="src") print $(i+1)}')"
  fi
  if [[ -z "$ip" ]] && command -v ip >/dev/null; then
    ip="$(ip -4 addr show scope global 2>/dev/null | awk '/inet / {print $2}' | cut -d/ -f1)"
    ip="${ip%%$'\n'*}"
  fi
  echo "$ip"
}

generate_secret() {
  # head|tr|cut (not tr|head): with pipefail, an early-exiting consumer
  # SIGPIPEs the producer and kills the script under set -e
  head -c 256 /dev/urandom | LC_ALL=C tr -dc 'A-Za-z0-9' | cut -c1-32
}

create_alcove_directory() {
  if [[ ! -d "$ALCOVE_DIR" ]]; then
    log "Creating $ALCOVE_DIR"
    mkdir -p "$ALCOVE_DIR"
  fi
  mkdir -p "${ALCOVE_DIR}/storage/logs"
  touch "${ALCOVE_DIR}/storage/logs/admin.log"
  log "Install directory ready at $ALCOVE_DIR"
}

download_files() {
  local compose="${ALCOVE_DIR}/compose.yml"
  log "Downloading compose file and helper scripts from $REPO_RAW_BASE"
  curl -fsSL --retry 5 --retry-delay 3 "${REPO_RAW_BASE}/management_compose.yaml" -o "$compose"
  for s in start_nomad.sh stop_nomad.sh update_nomad.sh uninstall_nomad.sh; do
    curl -fsSL --retry 5 --retry-delay 3 "${REPO_RAW_BASE}/${s}" -o "${ALCOVE_DIR}/${s}"
    chmod +x "${ALCOVE_DIR}/${s}"
  done
  log "Files downloaded to $ALCOVE_DIR"
}

configure_compose() {
  local compose="$1"
  local ip app_key db_pass root_pass
  ip="$(get_local_ip)"
  [[ -z "$ip" ]] && { err "Could not determine local IP."; exit 1; }
  app_key="$(generate_secret)"
  db_pass="$(generate_secret)"
  root_pass="$(generate_secret)"

  # Fresh MySQL data dir so first-boot credentials take effect
  rm -rf "${ALCOVE_DIR}/mysql"

  sed -i "s|URL=replaceme|URL=http://${ip}:${ALCOVE_PORT}|g" "$compose"
  sed -i "s|APP_KEY=replaceme|APP_KEY=${app_key}|g" "$compose"
  sed -i "s|DB_PASSWORD=replaceme|DB_PASSWORD=${db_pass}|g" "$compose"
  sed -i "s|MYSQL_ROOT_PASSWORD=replaceme|MYSQL_ROOT_PASSWORD=${root_pass}|g" "$compose"
  sed -i "s|MYSQL_PASSWORD=replaceme|MYSQL_PASSWORD=${db_pass}|g" "$compose"
  # Keep storage path in sync with the install dir
  sed -i "s|/opt/project-nomad/storage|${ALCOVE_DIR}/storage|g" "$compose"
  # Host port mapping
  if [[ "$ALCOVE_PORT" != "8080" ]]; then
    sed -i "s|\"8080:8080\"|\"${ALCOVE_PORT}:8080\"|g" "$compose"
  fi

  # Persist credentials for the admin (do not print secrets to logs)
  umask 077
  {
    echo "ALCOVE_URL=http://${ip}:${ALCOVE_PORT}"
    echo "APP_KEY=${app_key}"
    echo "DB_PASSWORD=${db_pass}"
    echo "MYSQL_ROOT_PASSWORD=${root_pass}"
  } > "${ALCOVE_DIR}/.env.secrets"
  log "Compose file configured (URL=http://${ip}:${ALCOVE_PORT}). Secrets saved to ${ALCOVE_DIR}/.env.secrets"
}

install_systemd_service() {
  local unit="/etc/systemd/system/${SERVICE_NAME}.service"
  log "Installing systemd unit ${SERVICE_NAME}.service"
  cat > "$unit" <<EOF
[Unit]
Description=The Alcove (offline knowledge server) — Docker Compose stack
Requires=docker.service
After=docker.service network-online.target
Wants=network-online.target

[Service]
Type=oneshot
RemainAfterExit=yes
WorkingDirectory=${ALCOVE_DIR}
ExecStart=/usr/bin/docker compose -p ${COMPOSE_PROJECT} -f ${ALCOVE_DIR}/compose.yml up -d
ExecStop=/usr/bin/docker compose -p ${COMPOSE_PROJECT} -f ${ALCOVE_DIR}/compose.yml down
TimeoutStartSec=600

[Install]
WantedBy=multi-user.target
EOF
  systemctl daemon-reload
  systemctl enable "${SERVICE_NAME}.service"
  log "Service ${SERVICE_NAME}.service enabled (starts at boot)."
}

start_stack() {
  log "Starting The Alcove stack..."
  docker compose -p "$COMPOSE_PROJECT" -f "${ALCOVE_DIR}/compose.yml" up -d
  log "Stack started."
}

main() {
  check_is_root "$@"
  check_is_arch
  check_is_x86_64

  if ! confirm "Install The Alcove to ${ALCOVE_DIR} on port ${ALCOVE_PORT}?"; then
    warn "Aborted by user."
    exit 0
  fi

  install_dependencies
  enable_docker
  create_alcove_directory
  download_files
  configure_compose "${ALCOVE_DIR}/compose.yml"
  install_systemd_service
  start_stack

  local ip; ip="$(get_local_ip)"
  echo
  log "==================================================="
  log " The Alcove is installed and running (headless)."
  log " Web UI:  http://${ip}:${ALCOVE_PORT}  (or http://localhost:${ALCOVE_PORT})"
  log " Data:    ${ALCOVE_DIR}/storage"
  log " Service: systemctl status ${SERVICE_NAME}  (auto-starts at boot)"
  log " Secrets: ${ALCOVE_DIR}/.env.secrets"
  log "==================================================="
}

main "$@"
