# Installation

trackr has two parts:

| Package | What it is |
|---|---|
| `trackr-bin` | The GTK desktop app, prebuilt for x86_64 |
| `trackr` | The same app, compiled on your machine |
| `trackr-server` | The server that collects, ranks and translates news |

## Arch Linux

To run everything on one computer, install both with an AUR helper:

```bash
paru -S trackr-bin trackr-server
trackr-server start
trackr
```

`yay -S trackr-bin trackr-server` works the same way. No Docker is needed. Compiling `trackr` takes several minutes; `trackr-bin` downloads the binary attached to the GitHub release.

To use a server running somewhere else, install only the app and enter the server address and token when it asks:

```bash
paru -S trackr-bin
```

The app also asks for the server under Preferences, Server. When the address points to this computer and `trackr-server` is installed but stopped, the app starts it.

### The server command

`trackr-server` runs as a systemd user service.

| Command | Effect |
|---|---|
| `start` | Create the configuration on first use, enable the service and start it |
| `stop` | Stop and disable the service |
| `status`, `logs` | Show the service state or follow its log |
| `backup` | Write an archive with the database and images |
| `reprocess` | Rebuild the content of stored articles |
| `setup` | Only create the configuration |
| `run` | Run the server in the foreground |

| Path | Contents |
|---|---|
| `~/.config/trackr/trackr.toml` | Server behavior |
| `~/.config/trackr/server.env` | API token, listen address and optional AI keys |
| `~/.config/trackr/ui.env` | Server address and token used by the app |
| `~/.local/share/trackr/` | Database, images and backups |

After updating the package, run `systemctl --user restart trackr-server`.

The service stops when you log out. To keep it collecting, run `loginctl enable-linger`.

## Other distributions

Run the server with Docker, as described in [self-hosting](self-hosting.md), and build the app from source:

```bash
git clone https://github.com/kristyancarvalho/trackr.git
cd trackr
make ui-install
```

`make ui-install` needs Docker to build and the GTK 4 and libadwaita libraries to run.

## Fonts

Install fonts for the scripts you want to read, such as `noto-fonts-cjk` on Arch or `fonts-noto-cjk` on Debian for Chinese, Japanese and Korean.

## Make targets

| Target | Purpose |
|---|---|
| `setup` | Create the configuration files and the API token for Docker, keeping existing ones |
| `up`, `down` | Start and stop the server in Docker |
| `logs` | Follow the server logs |
| `check` | Run lint and type checks for both components |
| `test` | Run server, server command and app tests |
| `server-test` | Test the setup done by `trackr-server` |
| `ui-check`, `ui-test` | Check or test the Go app |
| `ui-build` | Build the app in a container into `build/trackr` |
| `ui-install` | Install the binary and desktop entry for the current user |
| `backup` | Copy the database and images from Docker |
