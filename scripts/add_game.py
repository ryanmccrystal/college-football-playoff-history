import json
import re
import sys
import html
import urllib.request
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data" / "games"
TEMPLATE_FILE = ROOT / "templates" / "boxscore.html"
OUTPUT_DIR = ROOT / "games"

ESPN_SUMMARY_URL = (
    "https://site.api.espn.com/apis/site/v2/sports/"
    "football/college-football/summary?event={}"
)


def safe(value):
    if value is None:
        return ""
    return html.escape(str(value).strip())


def slugify(value):
    value = str(value).lower()
    value = re.sub(r"[^a-z0-9]+", "-", value)
    return value.strip("-")


def get_game_id(url):
    match = re.search(r"/gameId/(\d+)", url)

    if not match:
        match = re.search(r"[?&]gameId=(\d+)", url)

    if not match:
        raise ValueError("Could not find an ESPN game ID in the URL.")

    return match.group(1)


def download_game(game_id, json_file):
    """Reuse archived JSON; download only when it does not exist."""
    if json_file.exists():
        print(f"Using archived JSON: {json_file}")

        with json_file.open(encoding="utf-8") as file:
            return json.load(file)

    url = ESPN_SUMMARY_URL.format(game_id)

    print(f"Downloading game {game_id} from ESPN...")

    request = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0"}
    )

    with urllib.request.urlopen(request, timeout=30) as response:
        data = json.loads(response.read().decode("utf-8"))

    if not data.get("header") or not data.get("boxscore"):
        raise ValueError("ESPN did not return the expected game data.")

    json_file.parent.mkdir(parents=True, exist_ok=True)

    with json_file.open("w", encoding="utf-8") as file:
        json.dump(data, file, indent=2, ensure_ascii=False)

    print(f"Archived JSON: {json_file}")

    return data


def get_game_teams(data):
    competitors = data["header"]["competitions"][0]["competitors"]

    away_competitor = next(
        team for team in competitors
        if team.get("homeAway") == "away"
    )

    home_competitor = next(
        team for team in competitors
        if team.get("homeAway") == "home"
    )

    boxscore_teams = {}

    for item in data["boxscore"]["teams"]:
        team = item["team"]
