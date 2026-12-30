# Tournament scraper

Exports public team sheets from Limitless VGC and Victory Road Circuit pages as JSON and CSV. Run these commands from the `tournament-scraper` folder.

## Limitless VGC

The default event is Regional Las Vegas, ID `452`:

```powershell
docker compose run --build --rm scraper
```

The official Limitless VGC archive page contains its team sheets in HTML. The separate Limitless Play API is for online tournaments and is not the source for this official-event page.

## Victory Road Circuit

The default event is VR December Challenge #1:

```powershell
docker compose run --build --rm victory-road
```

The scraper reads the standings page and follows public VR Pastes links for the first 50 standings entries. The JSON output includes team metadata and each Pokémon's species, item, ability, nature, and moves. CSV has one row per player with the team in Showdown-style text.

To group teams by Mega Stone holders and Legendary Pokémon, run:

```powershell
docker compose run --build --rm group-teams
```

The scraper writes results under `output/`, which is ignored by Git. Group signatures infer Mega Stone holders from held items and do not identify which Mega was selected in battle. The grouping code excludes Mythicals and Ultra Beasts.

The Circuit page has no documented public API. Public paste details use the JSON endpoint called by the VR Pastes frontend; that endpoint could change.

## Options

```powershell
docker compose run --build --rm scraper --tournament 452 --limit 50 --output-dir /output
docker compose run --build --rm victory-road --url https://circuit.victoryroad.pro/tournament/vr-dec26 --limit 50 --output-dir /output
```

## Local Python

Requires Python 3.10 or newer.

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python scrape_victoryroad.py
```
