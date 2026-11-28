
import json
import re
import sys
import urllib.request
from pathlib import Path
from datetime import datetime, timezone
from urllib.parse import urlparse, parse_qs

# Repository locations
ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data" / "games"

ESPN_API = (
    "https://site.api.espn.com/apis/site/v2/"
    "sports/football/college-football/summary"
)


def get_game_id(url):
    """Extract the ESPN game ID from an ESPN game URL."""

    parsed = urlparse(url)
    query = parse_qs(parsed.query)

    # ESPN game pages commonly use /gameId/123456789
    match = re.search(r"/gameId/(\d+)", parsed.path)

    if match:
        return match.group(1)

    # Also support URLs containing ?gameId=123456789
    if "gameId" in query:
        return query["gameId"][0]

    raise ValueError("Could not find an ESPN game ID in that URL.")


def download_game(game_id):
    """Download the ESPN game summary."""

    url = f"{ESPN_API}?event={game_id}"

    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 CollegeFootballPlayoffHistory/1.0"
        }
    )

    with urllib.request.urlopen(request, timeout=30) as response:
        if response.status != 200:
            raise RuntimeError(
                f"ESPN returned HTTP status {response.status}."
            )

        data = json.loads(response.read().decode("utf-8"))

    # Basic validation before saving anything
    if not isinstance(data, dict) or not data.get("header"):
        raise ValueError(
            "ESPN did not return a valid game summary. Nothing was saved."
        )

    return data


def save_game(game_id, data):
    """Save a permanent copy of the ESPN response."""

    DATA_DIR.mkdir(parents=True, exist_ok=True)

    output_file = DATA_DIR / f"{game_id}.json"

    # Never silently overwrite a previously archived game
    if output_file.exists():
        raise FileExistsError(
            f"Game {game_id} is already archived: {output_file}"
        )

    with output_file.open("w", encoding="utf-8") as file:
        json.dump(data, file, indent=2, ensure_ascii=False)

    print(f"Game data saved: {output_file}")


def main():
    if len(sys.argv) < 2:
        print("Usage: python scripts/add_game.py ESPN_GAME_URL")
        sys.exit(1)

    espn_url = sys.argv[1]

    try:
        game_id = get_game_id(espn_url)

        print(f"ESPN game ID: {game_id}")
        print("Downloading game information...")

        data = download_game(game_id)

        save_game(game_id, data)

        print("Game data successfully archived.")
        print("The original ESPN response has been preserved.")

    except Exception as error:
        print(f"ERROR: {error}")
        sys.exit(1)


if __name__ == "__main__":
    main()
