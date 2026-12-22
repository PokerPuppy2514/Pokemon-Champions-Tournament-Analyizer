# VGC Tournament Team Scrapers

This project exports team sheets from Limitless VGC and Victory Road Circuit tournament pages as JSON and CSV.

## Limitless VGC

The default Limitless tournament is Regional Las Vegas, ID `452`:

```powershell
docker compose run --build --rm scraper
```

The official Limitless VGC archive page contains team sheets in its HTML. The separate Limitless Play API documented at `play.limitlesstcg.com/api` covers online tournaments and is not the source for this official event page.

## Victory Road Circuit

The default event is VR December Challenge #1:

```powershell
docker compose run --build --rm victory-road
```

The scraper reads the standings page and follows public VR Pastes team links for the first 50 standings entries. The JSON output includes team metadata and each Pokemon's species, item, ability, nature, and moves. CSV has one row per player with the team in Showdown-style text.

To group those teams by Mega Stone holders and Legendary Pokemon, run:

```powershell
docker compose run --build --rm group-teams
```

This creates a grouped CSV and a Markdown summary in `output/`. The grouping calls them Mega Stone holders because a team sheet does not show which Mega was selected in battle. The current legend classification excludes Mythicals and Ultra Beasts.

The Circuit page does not appear to publish a documented API. Public paste details are retrieved from the JSON endpoint used by VR Pastes' own frontend; this endpoint is not documented as a public API and could change.

## Output

Both commands write files to the local `output/` folder through the Docker volume. The output directory is ignored by Git.

## Options

Limitless:

```powershell
docker compose run --build --rm scraper --tournament 452 --limit 50 --output-dir /output
```

Victory Road:

```powershell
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
