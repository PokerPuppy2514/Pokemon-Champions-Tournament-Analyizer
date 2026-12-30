# Tournament usage explorer

Compare Pokémon usage from Victory Road tournament events by focus Pokémon, type, and base Speed. The current selectors include VR December Challenge #1 and #2 and the All rounds, Swiss, Day 1, Day 2, and Top cut phases.

## Run with Docker

Run from this folder:

```powershell
docker compose up --build
```

Open <http://localhost:8000>. Press `Ctrl+C` in the terminal to stop.

## Run with local Python

Requires Python 3.10 or newer:

```powershell
python -m pip install -r requirements.txt
python tournament_usage_app.py
```

The app reads species usage from Victory Road's public metagame pages and Mega Stone usage from its Megas pages. For a species with Mega Stone users, the base row is species usage minus all listed Mega Stone usage; each Mega form gets its own row and type and base Speed lookup. Victory Road counts a Mega when its Pokémon holds its own Mega Stone, which does not establish whether it Mega Evolved in a particular game. Types and base Speed come from the public Pokémon Showdown Pokédex. The faster-than filter compares base Speed, not in-battle Speed; nature, training, items, abilities, and effects also affect in-battle Speed.
