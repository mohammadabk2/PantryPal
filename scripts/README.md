# Scripts

Shortcuts for development. They work from any folder; the commands below are for the repo root.

| Command | What it does |
|---|---|
| `bash scripts/start.sh` | Starts the database, backend, frontend and a database shell, each in its own terminal |
| `bash scripts/db/update.sh` | Applies new migrations and loads the seed. Run it after a pull, with the database running |
| `bash scripts/db/shell.sh` | Opens a `psql` shell in the database |

Do the [backend setup](../backend/README.md#setup) and run `npm install` in `client/` once before the first start.

## What's inside

```
scripts/
├── start.sh        picks the right script below for your computer
├── start/
│   ├── mac.sh      macOS Terminal
│   ├── ubuntu.sh   GNOME Terminal
│   └── wsl.sh      Windows Terminal, with WSL
└── db/
    ├── update.sh
    ├── shell.sh
    └── wait.sh     waits until the database is ready; used by the other two
```

If you change what starts in one of the `start/` scripts, change the other two as well.
