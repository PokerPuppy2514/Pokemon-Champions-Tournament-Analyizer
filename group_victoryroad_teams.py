#!/usr/bin/env python3
"""Group a Victory Road team CSV by Mega Stone holders and legendary Pokemon."""

from __future__ import annotations

import argparse
import csv
import re
from collections import defaultdict
from pathlib import Path


# Legendary Pokemon present in the supplied VR December Challenge dataset.
# Mythical Pokemon and Ultra Beasts are not included in this grouping label.
LEGENDARIES = {"Heatran", "Regice", "Regidrago", "Regieleki", "Registeel"}


def parse_team(team_text: str) -> list[dict]:
    pokemon = []
    for block in re.split(r"\n\s*\n", team_text.strip()):
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        if not lines:
            continue
        match = re.match(r"^(.*?)\s+@\s+(.+)$", lines[0])
        species = match.group(1).strip() if match else lines[0]
        item = match.group(2).strip() if match else ""
        pokemon.append({"species": species, "item": item})
    return pokemon


def is_mega_stone(item: str) -> bool:
    # The event's new Mega stones end in "ite"; Garchompite Z and Lucarionite Z
    # are alternate Mega Stone names and retain the same suffix before " Z".
    return bool(re.search(r"ite(?:\s+Z)?$", item, re.IGNORECASE))


def classify(team_text: str) -> tuple[list[str], list[str], list[str]]:
    pokemon = parse_team(team_text)
    mega_holders = [mon["species"] for mon in pokemon if is_mega_stone(mon["item"])]
    legendaries = [mon["species"] for mon in pokemon if mon["species"] in LEGENDARIES]
    roster = [mon["species"] for mon in pokemon]
    return mega_holders, legendaries, roster


def group_label(mega_holders: list[str], legendaries: list[str]) -> str:
    mega = " + ".join(mega_holders) if mega_holders else "No Mega Stone"
    legendary = " + ".join(legendaries) if legendaries else "No Legendary"
    return f"Mega Stone holder(s): {mega} | Legendary: {legendary}"


def create_groupings(input_path: Path, output_dir: Path) -> tuple[Path, Path, int]:
    with input_path.open("r", newline="", encoding="utf-8-sig") as stream:
        teams = list(csv.DictReader(stream))
    if not teams:
        raise ValueError(f"No team rows found in {input_path}")

    output_dir.mkdir(parents=True, exist_ok=True)
    stem = input_path.stem.replace("_top_50", "")
    grouped_path = output_dir / f"{stem}_grouped.csv"
    summary_path = output_dir / f"{stem}_groups.md"
    groups = defaultdict(list)

    for team in teams:
        mega_holders, legendaries, roster = classify(team.get("team", ""))
        label = group_label(mega_holders, legendaries)
        team.update({
            "group": label,
            "mega_stone_holders": ", ".join(mega_holders) or "None",
            "legendary_pokemon": ", ".join(legendaries) or "None",
            "roster": ", ".join(roster),
        })
        groups[label].append(team)

    groups_sorted = sorted(groups.items(), key=lambda pair: (-len(pair[1]), pair[0].casefold()))
    fields = ["group", "placing", "player", "record", "mega_stone_holders", "legendary_pokemon", "roster", "team", "team_url"]
    with grouped_path.open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for label, members in groups_sorted:
            for team in sorted(members, key=lambda row: int(row["placing"])):
                writer.writerow({field: team.get(field, "") for field in fields})

    lines = [
        f"# Team groups: {input_path.stem}",
        "",
        f"Grouped {len(teams)} teams into {len(groups)} signatures.",
        "",
        "Mega Stone holders are inferred from held items; this does not identify which Mega was selected in battle. Legendary classification here includes standard Legendary Pokemon and excludes Mythicals and Ultra Beasts.",
        "",
        "| Group signature | Teams | Players (placement) |",
        "|---|---:|---|",
    ]
    for label, members in groups_sorted:
        player_list = "; ".join(
            f"{row['player']} (#{row['placing']})"
            for row in sorted(members, key=lambda row: int(row["placing"]))
        )
        safe_label = label.replace("|", "\\|")
        safe_players = player_list.replace("|", "\\|")
        lines.append(f"| {safe_label} | {len(members)} | {safe_players} |")
    summary_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return grouped_path, summary_path, len(groups)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=Path("output/victoryroad_vr-dec26_top_50.csv"))
    parser.add_argument("--output-dir", type=Path, default=Path("output"))
    args = parser.parse_args()
    if not args.input.exists():
        parser.error(f"input CSV does not exist: {args.input}")
    try:
        grouped_path, summary_path, group_count = create_groupings(args.input, args.output_dir)
    except (OSError, ValueError, KeyError) as error:
        parser.error(str(error))
    print(f"Created {group_count} team groups.")
    print(f"Grouped CSV: {grouped_path}")
    print(f"Summary: {summary_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
