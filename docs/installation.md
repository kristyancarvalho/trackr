# Installation

The backend runs in Docker. The GTK app builds in a Debian container and installs into your user account.

## Arch Linux

Install [`trackr`](https://aur.archlinux.org/packages/trackr) with an AUR helper, or with `makepkg`:

```bash
git clone https://aur.archlinux.org/trackr.git
cd trackr
makepkg -si
sudo systemctl enable --now docker
trackr-server up
trackr
```

The package installs the desktop app and the backend source. `trackr-server` copies the backend to `~/.local/share/trackr/server`, creates the configuration on first use and runs it with Docker; your user needs access to Docker. It accepts `setup`, `up`, `down`, `logs` and `backup`. After updating the package, run `trackr-server up` again.

The other sections describe installing from source.

## Requirements

- Docker with Compose
- `make`
- A Linux desktop with GTK 4 and libadwaita runtime libraries
- Docker access to build the desktop app
- Fonts for the scripts you want to read, such as `noto-fonts-cjk` on Arch or `fonts-noto-cjk` on Debian for Chinese, Japanese and Korean

## Install

```bash
git clone https://github.com/kristyancarvalho/trackr.git
cd trackr
make setup
make up
make ui-install
```

`make setup` creates `.env`, `config/trackr.toml`, and `~/.config/trackr/ui.env` without overwriting existing files. It also records your group id as `TRACKR_GID` in `.env` and makes `config/` group-writable, so preferences saved from the app can be written back to `trackr.toml`.

Add AI keys in Preferences, or in `.env`. The app appears in the desktop application menu as `trackr.`.

The backend health endpoint is available at `http://127.0.0.1:8000/health`. The API listens only on loopback by default.

Run `make down` to stop the service. `make backup` creates a compressed archive in `backups/` containing the database and image cache.

## Make targets

| Target | Purpose |
|---|---|
| `setup` | Create the configuration files and the API token, keeping existing ones |
| `up`, `down` | Start and stop the backend |
| `logs` | Follow the backend logs |
| `check` | Run lint and type checks for both components |
| `test` | Run backend and interface tests |
| `ui-check`, `ui-test` | Check or test the Go interface |
| `ui-build` | Build the interface in a container into `build/trackr` |
| `ui-install` | Install the binary and desktop entry for the current user |
| `backup` | Copy the database and images |
