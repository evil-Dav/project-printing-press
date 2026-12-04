# The Alcove on CachyOS / Arch Linux (headless)

Native installer for a server-style, no-desktop CachyOS install. It sets up
Docker, installs the compose stack into `/opt/the-alcove`, generates
credentials, and registers a systemd service so The Alcove starts at boot.

## Quick install

```bash
curl -fsSL https://raw.githubusercontent.com/evil-Dav/project-printing-press/refs/heads/main/install/cachyos/install_alcove_cachyos.sh -o install_alcove_cachyos.sh
sudo bash install_alcove_cachyos.sh --yes
```

Then open `http://<host-ip>:8080` from another machine on the network.

## Options

| Option | Default | Description |
|---|---|---|
| `--yes` | off | Non-interactive mode (required for headless/SSH installs) |
| `--dir PATH` | `/opt/the-alcove` | Install/data directory |
| `--port PORT` | `8080` | Host port for the web UI |

Environment equivalents: `ALCOVE_DIR`, `ALCOVE_PORT`.

## What it does

1. Verifies Arch-based OS and x86_64
2. Installs `curl`, `docker`, `docker-compose` via `pacman` (plus
   `nvidia-container-toolkit` if an NVIDIA GPU is present)
3. Enables and starts `docker.service`, adds the invoking user to `docker` group
4. Creates `/opt/the-alcove` with `storage/logs`
5. Downloads `management_compose.yaml` + helper scripts, injects a random
   `APP_KEY`, MySQL passwords, and `URL=http://<ip>:<port>`
6. Installs and enables `the-alcove.service` (systemd, `After=docker.service`)
7. Runs `docker compose -p the-alcove up -d`

## Managing the service

```bash
sudo systemctl status the-alcove     # status
sudo systemctl restart the-alcove    # restart stack
sudo systemctl stop the-alcove       # stop and remove containers
sudo systemctl disable the-alcove    # do not start at boot
```

Manual helpers (also in `/opt/the-alcove`): `start_nomad.sh`, `stop_nomad.sh`,
`update_nomad.sh`, `uninstall_nomad.sh`.

## Notes

- Generated secrets are written to `/opt/the-alcove/.env.secrets` (mode 0600).
- Data lives in `/opt/the-alcove/storage`; back that up.
- Headless by design: the web UI is the only interface, no X/Wayland needed.
