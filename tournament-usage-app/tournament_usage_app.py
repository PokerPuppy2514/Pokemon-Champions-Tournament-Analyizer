#!/usr/bin/env python3
"""Serve a small browser app for comparing Victory Road tournament usage."""

from __future__ import annotations

import json
import re
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import requests
from bs4 import BeautifulSoup


ROOT = Path(__file__).resolve().parent
PORT = 8000
USER_AGENT = "PokemonChampionsTournamentUsageExplorer/1.0 (personal tournament analysis)"
POKEDEX_URL = "https://play.pokemonshowdown.com/data/pokedex.json"
EVENTS = {
    "vr-dec26": {
        "name": "VR December Challenge #1",
        "url": "https://circuit.victoryroad.pro/tournament/vr-dec26/metagame",
        "mega_url": "https://circuit.victoryroad.pro/tournament/vr-dec26/megas",
    },
    "vr-dec26-2": {
        "name": "VR December Challenge #2",
        "url": "https://circuit.victoryroad.pro/tournament/vr-dec26-2/metagame",
        "mega_url": "https://circuit.victoryroad.pro/tournament/vr-dec26-2/megas",
    },
}
PHASES = {
    "all": "All rounds",
    "swiss": "Swiss",
    "day1": "Day 1",
    "day2": "Day 2",
    "topcut": "Top cut",
}
NAME_ALIASES = {
    "Floette (Eternal Flower)": "floetteeternal",
    "Indeedee (Female)": "indeedeef",
    "Indeedee (Male)": "indeedeem",
    "Ninetales (Alolan Form)": "ninetalesalola",
    "Basculegion (Female)": "basculegionf",
    "Basculegion (Male)": "basculegion",
    "Tatsugiri (Droopy Form)": "tatsugiridroopy",
    "Tatsugiri (Stretchy Form)": "tatsugiristretchy",
    "Tatsugiri (Curly Form)": "tatsugiri",
    "Toxtricity (Low Key Form)": "toxtricitylowkey",
    "Toxtricity (Amped Form)": "toxtricityamped",
    "Arcanine (Hisuian Form)": "arcaninehisui",
    "Zoroark (Hisuian Form)": "zoroarkhisui",
    "Maushold (Family of Four)": "mausholdfour",
    "Maushold (Family of Three)": "maushold",
    "Lycanroc (Dusk Form)": "lycanrocdusk",
    "Decidueye (Hisuian Form)": "decidueyehisui",
}

_session = requests.Session()
_session.headers.update({"User-Agent": USER_AGENT})
_cache: dict[tuple[str, str], tuple[float, dict]] = {}
_cache_lock = threading.Lock()
_dex: dict | None = None


def normalized(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", value.lower())


def get_dex() -> dict:
    global _dex
    if _dex is None:
        response = _session.get(POKEDEX_URL, timeout=30)
        response.raise_for_status()
        _dex = response.json()
    return _dex


def pokemon_details(name: str, dex: dict) -> dict:
    key = NAME_ALIASES.get(name)
    if key is None:
        wanted = normalized(name)
        key = next((dex_key for dex_key, entry in dex.items()
                    if normalized(entry.get("name", dex_key)) == wanted), None)
        if key is None and name.casefold().startswith("mega "):
            # Showdown calls forms Garchomp-Mega-Z; Victory Road uses Mega Garchomp Z.
            body = name[5:].strip()
            suffix = body[-1:].casefold() if body[-1:].casefold() in {"x", "y", "z"} else ""
            base = body[:-1].rstrip() if suffix else body
            candidate = normalized(base) + "mega" + suffix
            key = next((dex_key for dex_key, entry in dex.items()
                        if normalized(entry.get("name", dex_key)) == candidate
                        or normalized(dex_key) == candidate), None)
    entry = dex.get(key, {}) if key else {}
    stats = entry.get("baseStats", {})
    return {
        "types": entry.get("types", []),
        "base_speed": stats.get("spe"),
    }


def phase_for_table(table) -> str | None:
    heading = table.find_previous(["h2", "h3"])
    phase_name = " ".join(heading.stripped_strings).casefold() if heading else ""
    return (
        "all" if "all rounds" in phase_name else
        "swiss" if phase_name == "swiss" else
        "day1" if "day 1" in phase_name else
        "day2" if "day 2" in phase_name else
        "topcut" if "top cut" in phase_name else None
    )


def read_usage_rows(soup, phase_key: str) -> list[dict]:
    rows = []
    for table in soup.find_all("table"):
        if phase_for_table(table) != phase_key:
            continue
        for row in table.find_all("tr"):
            cells = row.find_all("td", recursive=False)
            if len(cells) < 3:
                continue
            name = " ".join(cells[1].stripped_strings).strip()
            usage_match = re.search(r"(\d+(?:\.\d+)?)\s*%", " ".join(cells[2].stripped_strings))
            if not name or not usage_match:
                continue
            win_rate = None
            if len(cells) > 3:
                win_match = re.search(r"(\d+(?:\.\d+)?)\s*%", " ".join(cells[3].stripped_strings))
                if win_match:
                    win_rate = float(win_match.group(1))
            rows.append({"name": name, "usage": float(usage_match.group(1)), "win_rate": win_rate})
    return rows


def parse_usage_page(event_slug: str, phase_key: str) -> dict:
    if event_slug not in EVENTS:
        raise ValueError("Unknown tournament selection.")
    if phase_key not in PHASES:
        raise ValueError("Unknown tournament phase.")

    response = _session.get(EVENTS[event_slug]["url"], timeout=40)
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")
    species_rows = read_usage_rows(soup, phase_key)
    mega_response = _session.get(EVENTS[event_slug]["mega_url"], timeout=40)
    mega_response.raise_for_status()
    mega_rows = read_usage_rows(BeautifulSoup(mega_response.text, "html.parser"), phase_key)
    try:
        dex = get_dex()
    except requests.RequestException:
        dex = {}
    if not species_rows:
        raise RuntimeError(
            "No usage rows were found for this phase. Victory Road may have changed its page layout."
        )
    if not mega_rows:
        raise RuntimeError(
            "No Mega usage rows were found for this phase. Victory Road may have changed its page layout."
        )

    mega_by_species: dict[str, list[dict]] = {}
    for mega in mega_rows:
        match = re.search(r"\s+(\d+(?:\.\d+)?)\s*%\s+of\s+(.+)$", mega["name"])
        if not match:
            continue
        mega_name = mega["name"][:match.start()].strip()
        species_name = match.group(2).strip()
        mega_by_species.setdefault(normalized(species_name), []).append({
            **mega,
            "name": mega_name,
        })

    usage_rows: list[dict] = []
    for species in species_rows:
        species_megas = mega_by_species.get(normalized(species["name"]), [])
        mega_usage = sum(mega["usage"] for mega in species_megas)
        detail = pokemon_details(species["name"], dex)
        usage_rows.append({
            "id": f"base:{normalized(species['name'])}",
            "name": f"{species['name']} (no Mega Stone)" if species_megas else species["name"],
            "usage": round(max(0.0, species["usage"] - mega_usage), 1),
            "win_rate": None if species_megas else species["win_rate"],
            "types": detail["types"],
            "base_speed": detail["base_speed"],
            "form_kind": "base",
        })
        for mega in species_megas:
            detail = pokemon_details(mega["name"], dex)
            usage_rows.append({
                "id": f"mega:{normalized(mega['name'])}",
                "name": mega["name"],
                "usage": mega["usage"],
                "win_rate": mega["win_rate"],
                "types": detail["types"],
                "base_speed": detail["base_speed"],
                "form_kind": "mega",
            })
    usage_rows.sort(key=lambda row: (-row["usage"], row["name"].casefold()))
    return {
        "event": event_slug,
        "event_name": EVENTS[event_slug]["name"],
        "phase": phase_key,
        "phase_name": PHASES[phase_key],
        "source_url": EVENTS[event_slug]["url"],
        "mega_source_url": EVENTS[event_slug]["mega_url"],
        "usage_definition": "Share of teams that bring each Pokémon, as published by Victory Road.",
        "speed_definition": "Base Speed from the Pokémon Showdown Pokédex; this is not an in-battle Speed calculation.",
        "pokemon": usage_rows,
    }


def get_usage(event_slug: str, phase_key: str) -> dict:
    key = (event_slug, phase_key)
    with _cache_lock:
        cached = _cache.get(key)
        if cached and cached[0] > time.time():
            return cached[1]
    result = parse_usage_page(event_slug, phase_key)
    with _cache_lock:
        _cache[key] = (time.time() + 900, result)
    return result


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/events":
            return self.send_json({"events": EVENTS, "phases": PHASES})
        if parsed.path == "/api/usage":
            query = parse_qs(parsed.query)
            event = query.get("event", ["vr-dec26-2"])[0]
            phase = query.get("phase", ["all"])[0]
            try:
                return self.send_json(get_usage(event, phase))
            except (requests.RequestException, ValueError, RuntimeError) as error:
                return self.send_json({"error": str(error)}, status=502)
        if parsed.path == "/":
            self.path = "/tournament_usage_app.html"
        return super().do_GET()

    def send_json(self, value: dict, status: int = 200) -> None:
        payload = json.dumps(value, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(payload)


def main() -> None:
    server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    print(f"Tournament usage app: http://localhost:{PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping tournament usage app.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
