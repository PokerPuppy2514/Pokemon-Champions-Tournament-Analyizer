# Pokémon Champions tournament tools

This repository contains three separate projects:

| Folder | Purpose |
|---|---|
| [`tournament-scraper/`](tournament-scraper/README.md) | Scrape team sheets from Limitless VGC and Victory Road; write CSV and JSON under its `output/` folder. |
| [`tournament-usage-app/`](tournament-usage-app/README.md) | Browse Victory Road tournament usage by Pokémon, type, and base Speed. |
| [`pasrs-replay-router/`](pasrs-replay-router/README.md) | Local replay intake and optional routing to team-specific PASRS Google Sheets. |

Each project has its own run instructions and dependencies. The scraper's existing output files were moved with that project and remain ignored by Git.

## Quick start

Scrape Victory Road team sheets:

```powershell
cd tournament-scraper
docker compose run --build --rm victory-road --url https://circuit.victoryroad.pro/tournament/vr-dec26-2 --limit 252 --output-dir /output
```

Open the tournament usage app:

```powershell
cd tournament-usage-app
docker compose up --build
```

Then open <http://localhost:8000>.

Run the PASRS replay router locally:

```powershell
Copy-Item pasrs-replay-router/config.example.json pasrs-replay-router/config.json
python -m pip install -r pasrs-replay-router/requirements.txt
python pasrs-replay-router/router.py
```
