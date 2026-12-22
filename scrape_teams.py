#!/usr/bin/env python3
"""Download the highest-placing team sheets from a Limitless VGC tournament."""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import requests
from bs4 import BeautifulSoup


BASE_URL = "https://limitlessvgc.com/tournaments/{tournament_id}/teams"
USER_AGENT = "PokemonChampionsScraper/1.0 (personal tournament data tool)"


def clean_text(node) -> str:
    return " ".join(node.stripped_strings) if node else ""


def parse_team_card(card, source_url: str) -> dict | None:
    heading = card.select_one(".teamlist-toggle")
    label = clean_text(heading)
    match = re.match(r"^(\d+)(?:st|nd|rd|th)\s+(.+)$", label, re.IGNORECASE)
    if not match:
        return None

    pokemon = []
    for entry in card.select(".pkmn"):
        name = clean_text(entry.select_one(".name"))
        details = entry.select_one(".details")
        item = clean_text(details.select_one(".item")) if details else ""
        ability = clean_text(details.select_one(".ability")) if details else ""
        nature = clean_text(details.select_one(".nature")) if details else ""
        moves = [clean_text(move) for move in entry.select(".moves li")]
        if name:
            pokemon.append({
                "pokemon": name,
                "item": item,
                "ability": re.sub(r"^Ability:\s*", "", ability),
                "nature": re.sub(r"\s+Nature$", "", nature),
                "moves": moves,
            })

    if not pokemon:
        return None
    return {
        "placing": int(match.group(1)),
        "player": match.group(2),
        "pokemon": pokemon,
        "showdown_text": to_showdown_text(pokemon),
        "source_url": source_url,
    }


def to_showdown_text(pokemon: list[dict]) -> str:
    sets = []
    for mon in pokemon:
        first = mon["pokemon"]
        if mon["item"]:
            first += f" @ {mon['item']}"
        lines = [first]
        if mon["ability"]:
            lines.append(f"Ability: {mon['ability']}")
        if mon["nature"]:
            lines.append(f"{mon['nature']} Nature")
        lines.extend(f"- {move}" for move in mon["moves"])
        sets.append("\n".join(lines))
    return "\n\n".join(sets)


def fetch_teams(tournament_id: str, limit: int) -> dict:
    url = BASE_URL.format(tournament_id=tournament_id)
    response = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=30)
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")
    title = clean_text(soup.title)
    cards = soup.select(".tournament-teamlists .tournament-decklist")
    teams = []
    for card in cards:
        team = parse_team_card(card, url)
        if team:
            teams.append(team)
            if len(teams) >= limit:
                break
    if not teams:
        raise RuntimeError("No team sheets were found. The page may have changed or have no published teams.")
    return {
        "tournament_id": tournament_id,
        "tournament": re.sub(r"\s*[–-]\s*Teams\s*$", "", title),
        "source_url": url,
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "team_count": len(teams),
        "teams": teams,
    }


def write_outputs(data: dict, output_dir: Path) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    stem = f"tournament_{data['tournament_id']}_top_{data['team_count']}"
    json_path = output_dir / f"{stem}.json"
    csv_path = output_dir / f"{stem}.csv"
    json_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    with csv_path.open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=["placing", "player", "team", "source_url"])
        writer.writeheader()
        for team in data["teams"]:
            writer.writerow({
                "placing": team["placing"],
                "player": team["player"],
                "team": team["showdown_text"],
                "source_url": team["source_url"],
            })
    return json_path, csv_path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tournament", default="452", help="Limitless VGC tournament ID (default: 452)")
    parser.add_argument("--limit", type=int, default=50, help="Number of teams by placement to export (default: 50)")
    parser.add_argument("--output-dir", type=Path, default=Path("output"), help="Output directory (default: output)")
    args = parser.parse_args()
    if args.limit < 1:
        parser.error("--limit must be at least 1")
    try:
        data = fetch_teams(args.tournament, args.limit)
        json_path, csv_path = write_outputs(data, args.output_dir)
    except (requests.RequestException, RuntimeError, OSError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    print(f"Fetched {data['team_count']} teams from {data['tournament']}.")
    print(f"JSON: {json_path}")
    print(f"CSV:  {csv_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
