# Installation

> Status: planned. Nothing described here is implemented yet. The commands below are the planned interface and do not work yet.

## Requirements

- Docker with Compose
- `make`
- A Linux desktop with GTK 4 and libadwaita

Python and Go are not required on the host: the builds run in containers.

## Planned steps

```bash
git clone https://github.com/kristyancarvalho/trackr.git
cd trackr
make setup
make up
make ui-install
```

## Make targets

| Target | Purpose |
|---|---|
| `setup` | Create the configuration files and the API token, keeping existing ones |
| `up`, `down` | Start and stop the backend |
| `logs` | Follow the backend logs |
| `check` | Lint and type check |
| `test` | Run the tests |
| `ui-build` | Build the interface in a container |
| `ui-install` | Install the binary, desktop entry and icon for the current user |
| `backup` | Copy the database and images |
