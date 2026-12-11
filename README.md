# ASCEND

A local-first algorithmic training workspace for Linux. Track timed attempts, inspect judged submissions, build revision collections, and run personal contests in **The Gym**. Training data lives in SQLite. The interface and charts run locally after installation.

## Install and start

Use Python 3.11 or later with SQLite FTS5, Node.js 22.12 or later, npm, and inotify-tools. Initial installation downloads dependencies.

**Fedora**

```bash
sudo dnf install git python3 python3-pip nodejs npm inotify-tools
```

**Arch Linux**

```bash
sudo pacman -S --needed git python python-pip nodejs npm inotify-tools
```

```bash
git clone git@github.com:Ajaysvasan/dsa_monitor.git
cd dsa_monitor
./start.sh
```

Open **http://127.0.0.1:8765**. The launcher creates the virtual environment and builds the frontend on first use. Run `./install.sh` after pulling dependency or frontend changes. Use `./dev.sh` for backend reload and continuous frontend builds.

## First session

1. Open **Local inbox**. On first launch Ascend registers `~/Documents/DSA_in_cpp` if the directory exists. Inspect source, confirm a problem mapping, or create a custom problem. Discovery alone contributes no practice events to the heatmap.
2. Open **Settings** and connect your platform usernames. Each account reports its own synchronization window, last success and errors. Import an older archive through **Collections → Import spreadsheet** or use the account's submission JSON importer.
3. Import a revision sheet. Map your headers to Ascend fields. A recognized URL resolves to the existing problem, preserving its history. Importing twice under different collection names can reuse the same problem.
4. Open a problem and start a timed attempt, or select a revision. Record the outcome and assistance when finishing. Use **Stash notes** to save a failed approach, invariant, optimal solution, or reattempt objective.
5. Generate a contest in **The Gym**. Sources and quotas must supply enough eligible problems. The timer survives restarts. Online scoring follows qualifying judged submissions. Custom problems support self-reported completion.
6. Compare date ranges in **Analytics**. Restrict by difficulty and attempt source before interpreting a change. Each timed solve contributes one duration observation.

## Historical submissions

In Settings, each account accepts a JSON array. Supply an actual platform submission ID (`sid`), Unix timestamp in seconds (`stamp`), title, problem URL, and verdict. Use `AC` or `OK` for acceptance. Optional keys include `language`, `runtime` (milliseconds), `memory` (bytes), `contest`, `topics`, and `rating`. Duplicate platform submission IDs update their observed verdict. Historical imports do not generate timed attempts. Sheets with only problem names or solved statuses cannot supply submission timestamps.

## Verification and maintenance

```bash
./install.sh
.venv/bin/python -m pip install pytest
.venv/bin/python -m pytest -q
(cd frontend && npm run build)
```

Download a consistent backup in Settings. Stop the server, then run `./start.sh restore /path/to/ascend-backup.db`. Restore validates the schema, foreign keys, and SQLite integrity and saves the previous database alongside the live one. Move source directories separately and update their registrations when moving computers.

[Architecture and platform access](docs/architecture.md) · [Database schema](docs/schema.md) · [Configuration and metric definitions](docs/configuration.md) · [Development checklist and limitations](CHECKLIST.md)
