#!/usr/bin/env python3
"""Export the highest-placing teams from a Victory Road Circuit event."""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup


DEFAULT_URL = "https://circuit.victoryroad.pro/tournament/vr-dec26"
PASTE_API = "https://vrpaste-backend.vercel.app/api/paste/{paste_id}?lang=english"
USER_AGENT = "PokemonChampionsScraper/1.0 (personal tournament data tool)"


def clean_text(node) -> str:
    return " ".join(node.stripped_strings) if node else ""


def showdown_text(pokemon: list[dict]) -> str:
    blocks = []
    for mon in pokemon:
        species = mon.get("species") or mon.get("name") or "Unknown Pokémon"
        item = mon.get("item")
        first = f"{species} @ {item}" if item else species
        lines = [first]
        if mon.get("ability"):
            lines.append(f"Ability: {mon['ability']}")
        if mon.get("level"):
            lines.append(f"Level: {mon['level']}")
        if mon.get("nature"):
            lines.append(f"{mon['nature']} Nature")
        lines.extend(f"- {move}" for move in mon.get("moves", []))
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def paste_id_from_url(url: str) -> str | None:
    parsed = urlparse(url)
    if parsed.hostname not in {"vrpastes.com", "www.vrpastes.com"}:
        return None
    return parsed.path.strip("/").split("/")[0] or None


def fetch_paste(session: requests.Session, paste_url: str) -> dict:
    paste_id = paste_id_from_url(paste_url)
    if not paste_id:
        return {"paste_url": paste_url, "error": "Unrecognized VR Pastes link"}
    response = session.get(PASTE_API.format(paste_id=paste_id), timeout=30)
    response.raise_for_status()
    payload = response.json()
    pokemon = payload.get("teams", [])
    return {
        "paste_id": paste_id,
        "paste_url": paste_url,
        "paste_title": payload.get("title"),
        "pokemon": pokemon,
        "showdown_text": showdown_text(pokemon),
    }


def fetch_event(url: str, limit: int, delay: float) -> dict:
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})
    page = session.get(url, timeout=30)
    page.raise_for_status()
    soup = BeautifulSoup(page.text, "html.parser")
    title = clean_text(soup.title)
    rows = soup.select("table.tabla tbody tr")
    if not rows:
        raise RuntimeError("No standings rows found; the Victory Road page layout may have changed.")

    players = []
    for row in rows:
        placing_text = clean_text(row.select_one(".c-pos"))
        if not placing_text.isdigit():
            continue
        team_link = row.select_one("td.c-eq a.team[href]")
        player = {
            "placing": int(placing_text),
            "player": clean_text(row.select_one(".jug")),
            "country": clean_text(row.select_one(".jug-pais")),
            "record": clean_text(row.select_one(".c-rec")),
            "team_url": team_link.get("href") if team_link else None,
            "pokemon_preview": [
                (node.get("title", "").split(" @ ", 1)[0])
                for node in (team_link.select(".mon-slot") if team_link else [])
            ],
        }
        players.append(player)
        if len(players) >= limit:
            break

    if not players:
        raise RuntimeError("No players could be parsed from the standings page.")

    for index, player in enumerate(players):
        if player["team_url"]:
            try:
                player["team"] = fetch_paste(session, player["team_url"])
            except (requests.RequestException, ValueError) as error:
                player["team"] = {"paste_url": player["team_url"], "error": str(error)}
            if delay and index + 1 < len(players):
                time.sleep(delay)
        else:
            player["team"] = None

    return {
        "tournament": title,
        "source_url": url,
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "player_count": len(players),
        "team_count": sum(bool(p.get("team", {}).get("pokemon")) for p in players if p.get("team")),
        "players": players,
    }


def write_outputs(data: dict, output_dir: Path) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    slug = urlparse(data["source_url"]).path.rstrip("/").split("/")[-1]
    stem = f"victoryroad_{slug}_top_{data['player_count']}"
    json_path = output_dir / f"{stem}.json"
    csv_path = output_dir / f"{stem}.csv"
    json_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    with csv_path.open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=["placing", "player", "country", "record", "team", "team_url"])
        writer.writeheader()
        for player in data["players"]:
            team = player.get("team") or {}
            writer.writerow({
                "placing": player["placing"],
                "player": player["player"],
                "country": player["country"],
                "record": player["record"],
                "team": team.get("showdown_text", ""),
                "team_url": player.get("team_url") or "",
            })
    return json_path, csv_path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default=DEFAULT_URL, help="Victory Road Circuit tournament page")
    parser.add_argument("--limit", type=int, default=50, help="Number of standings entries to export (default: 50)")
    parser.add_argument("--delay", type=float, default=0.2, help="Seconds between public paste requests (default: 0.2)")
    parser.add_argument("--output-dir", type=Path, default=Path("output"), help="Output directory (default: output)")
    args = parser.parse_args()
    if args.limit < 1:
        parser.error("--limit must be at least 1")
    if args.delay < 0:
        parser.error("--delay cannot be negative")
    try:
        data = fetch_event(args.url, args.limit, args.delay)
        json_path, csv_path = write_outputs(data, args.output_dir)
    except (requests.RequestException, RuntimeError, OSError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    print(f"Fetched standings for {data['player_count']} players from {data['tournament']}.")
    print(f"Retrieved public team pastes for {data['team_count']} players.")
    print(f"JSON: {json_path}")
    print(f"CSV:  {csv_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
