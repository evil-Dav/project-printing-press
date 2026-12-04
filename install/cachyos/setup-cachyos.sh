#!/usr/bin/env bash
#
# The Alcove — branch-based deployment installer for CachyOS (catch-serf)
#
# Deploys The Alcove by building the fork's rebrand/the-alcove branch locally
# as the-alcove:local, so the branding always comes from the repository.
# The upstream auto-updater sidecar is not deployed.
# A second run is an idempotent update (git pull, rebuild, restart).
#
# Usage:  sudo bash setup-cachyos.sh
#
set -euo pipefail

RESET='\033[0m'
RED='\033[1;31m'
GREEN='\033[1;32m'
YELLOW='\033[1;33m'

ALCOVE_DIR="${ALCOVE_DIR:-/opt/the-alcove}"
SRC_DIR="${ALCOVE_SRC:-$ALCOVE_DIR/src}"
STORAGE_DIR="${ALCOVE_STORAGE:-/srv/the-alcove-storage}"
COMPOSE_OUT="$ALCOVE_DIR/management_compose.yaml"
SECRETS_FILE="$ALCOVE_DIR/.env.secrets"
SERVICE_NAME="the-alcove"
COMPOSE_PROJECT="the-alcove"
IMAGE="the-alcove:local"
REPO_URL="${ALCOVE_REPO:-https://github.com/evil-Dav/project-printing-press.git}"
REPO_BRANCH="${ALCOVE_BRANCH:-rebrand/the-alcove}"
# URL the dashboard will consider canonical. Override with: ALCOVE_URL=... bash setup-cachyos.sh
ALCOVE_URL="${ALCOVE_URL:-http://catch-serf.dragonfish-herring.ts.net:8080}"

log()  { echo -e "${GREEN}#${RESET} $*"; }
warn() { echo -e "${YELLOW}#${RESET} $*"; }
err()   { echo -e "${RED}#${RESET} $*" >&2; }

check_root() {
  if [[ "${EUID}" -ne 0 ]]; then
    err "Please run with sudo: sudo bash $0"
    exit 1
  fi
}

install_deps() {
  local missing=()
  command -v git      >/dev/null || missing+=(git)
  command -v docker   >/dev/null || missing+=(docker)
  command -v python3  >/dev/null || missing+=(python)
  docker compose version >/dev/null 2>&1 || missing+=(docker-compose)
  if [[ ${#missing[@]} -gt 0 ]]; then
    warn "Installing missing packages via pacman: ${missing[*]}"
    pacman -Sy --noconfirm --needed "${missing[@]}"
  else
    log "All required packages already installed."
  fi
  systemctl enable --now docker
  systemctl is-active --quiet docker || { err "docker.service failed to start."; exit 1; }
}

retire_old_deployment() {
  # The earlier headless installer deployed the upstream image via compose.yml.
  if [[ -f "$ALCOVE_DIR/compose.yml" ]]; then
    log "Found the previous (upstream-image) deployment; stopping it."
    docker compose -p "$COMPOSE_PROJECT" -f "$ALCOVE_DIR/compose.yml" down --remove-orphans || \
      warn "Could not stop the old stack; continuing."
    mv "$ALCOVE_DIR/compose.yml" "$ALCOVE_DIR/compose.yml.upstream.bak"
    log "Old compose file kept as compose.yml.upstream.bak"
  fi
}

clone_or_update() {
  if [[ -d "$SRC_DIR/.git" ]]; then
    log "Updating source at $SRC_DIR ($REPO_BRANCH)"
    git -C "$SRC_DIR" fetch origin "$REPO_BRANCH"
    git -C "$SRC_DIR" checkout "$REPO_BRANCH"
    git -C "$SRC_DIR" reset --hard "origin/$REPO_BRANCH"
  else
    log "Cloning $REPO_URL ($REPO_BRANCH) into $SRC_DIR"
    mkdir -p "$ALCOVE_DIR"
    git clone --branch "$REPO_BRANCH" "$REPO_URL" "$SRC_DIR"
  fi
}

build_image() {
  log "Building $IMAGE locally (this takes 10-20 minutes)."
  docker build -t "$IMAGE" "$SRC_DIR"
  log "Image built."
}

generate_secret() {
  # head first, bounded input: no SIGPIPE under pipefail.
  head -c 256 /dev/urandom | LC_ALL=C tr -dc 'A-Za-z0-9' | cut -c1-32
}

ensure_secrets() {
  if [[ -f "$SECRETS_FILE" ]]; then
    log "Reusing existing secrets in $SECRETS_FILE"
    # shellcheck disable=SC1090
    source "$SECRETS_FILE"
    return
  fi
  APP_KEY="$(generate_secret)"
  DB_PASSWORD="$(generate_secret)"
  MYSQL_ROOT_PASSWORD="$(generate_secret)"
  umask 077
  {
    echo "APP_KEY=${APP_KEY}"
    echo "DB_PASSWORD=${DB_PASSWORD}"
    echo "MYSQL_ROOT_PASSWORD=${MYSQL_ROOT_PASSWORD}"
  } > "$SECRETS_FILE"
  log "Secrets generated and saved to $SECRETS_FILE (mode 600)."
}

render_compose() {
  log "Rendering $COMPOSE_OUT"
  umask 077
  sed -e "s|APP_KEY=replaceme|APP_KEY=${APP_KEY}|g" \
      -e "s|DB_PASSWORD=replaceme|DB_PASSWORD=${DB_PASSWORD}|g" \
      -e "s|MYSQL_ROOT_PASSWORD=replaceme|MYSQL_ROOT_PASSWORD=${MYSQL_ROOT_PASSWORD}|g" \
      -e "s|MYSQL_PASSWORD=replaceme|MYSQL_PASSWORD=${DB_PASSWORD}|g" \
      -e "s|URL=replaceme|URL=${ALCOVE_URL}|g" \
      "$SRC_DIR/install/cachyos/management_compose.alcove.yaml" > "$COMPOSE_OUT"
  chmod 600 "$COMPOSE_OUT"
  log "Compose rendered with URL=${ALCOVE_URL}"
}

install_service() {
  local unit="/etc/systemd/system/${SERVICE_NAME}.service"
  log "Installing systemd unit ${SERVICE_NAME}.service"
  cat > "$unit" <<EOF
[Unit]
Description=The Alcove (offline knowledge server) - local rebranded stack
Requires=docker.service
After=docker.service network-online.target
Wants=network-online.target

[Service]
Type=oneshot
RemainAfterExit=yes
WorkingDirectory=${ALCOVE_DIR}
ExecStart=/usr/bin/docker compose -p ${COMPOSE_PROJECT} -f ${COMPOSE_OUT} up -d
ExecStop=/usr/bin/docker compose -p ${COMPOSE_PROJECT} -f ${COMPOSE_OUT} down
TimeoutStartSec=1800

[Install]
WantedBy=multi-user.target
EOF
  systemctl daemon-reload
  systemctl enable "${SERVICE_NAME}.service"
  log "Service ${SERVICE_NAME}.service enabled (starts at boot)."
}

start_stack() {
  mkdir -p "$STORAGE_DIR"
  log "Starting The Alcove stack..."
  docker compose -p "$COMPOSE_PROJECT" -f "$COMPOSE_OUT" up -d
  log "Stack started."
}

main() {
  check_root
  install_deps
  retire_old_deployment
  clone_or_update
  build_image
  ensure_secrets
  render_compose
  install_service
  start_stack
  echo
  log "==================================================="
  log " The Alcove is deployed from ${REPO_BRANCH}."
  log " Web UI:  ${ALCOVE_URL}"
  log " Dozzle:  http://catch-serf.dragonfish-herring.ts.net:9999"
  log " Data:    ${STORAGE_DIR}"
  log " Source:  ${SRC_DIR} (update: sudo bash setup-cachyos.sh)"
  log " Secrets: ${SECRETS_FILE}"
  log "==================================================="
}

main "$@"
