
import json
import html
import re
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data" / "games"
INDEX_FILE = ROOT / "index.html"

START_MARKER = "<!-- AUTO-GENERATED GAME ARCHIVE START -->"
END_MARKER = "<!-- AUTO-GENERATED GAME ARCHIVE END -->"


def safe(value):
    return html.escape(str(value or ""))


def slugify(value):
    value = str(value).lower()
    value = re.sub(r"[^a-z0-9]+", "-", value)
    return value.strip("-")


def get_game_info(data, game_id):
    header = data["header"]
    competition = header["competitions"][0]

    competitors = competition["competitors"]

    away = next(
        team for team in competitors
        if team.get("homeAway") == "away"
    )

    home = next(
        team for team in competitors
        if team.get("homeAway") == "home"
    )

    away_team = away["team"]
    home_team = home["team"]

    away_name = away_team.get("location") or away_team["displayName"]
    home_name = home_team.get("location") or home_team["displayName"]

    # Use the same filename format as add_game.py.
    away_slug = slugify(away_name)
    home_slug = slugify(home_name)
    season = header["season"]["year"]

    filename = f"{away_slug}-{home_slug}-{season}.html"

    date = datetime.fromisoformat(
        competition["date"].replace("Z", "+00:00")
    ).astimezone(
        ZoneInfo("America/New_York")
    )

    date_display = date.strftime("%B %-d, %Y")

    def get_logo(team):
        if team.get("logo"):
            return team["logo"]
    
        logos = team.get("logos", [])
    
        if logos:
            return logos[0].get("href", "")
    
        return ""
    
    
    away_logo = get_logo(away_team)
    home_logo = get_logo(home_team)

    # Use ESPN's competition note when available.
    notes = competition.get("notes", [])
    round_name = ""

    if notes:
        round_name = notes[0].get("headline", "")

    if not round_name:
        round_name = "College Football Playoff"

    return {
        "season": season,
        "date": date,
        "date_display": date_display,
        "round": round_name,
        "away_name": away_name,
        "home_name": home_name,
        "away_logo": away_logo,
        "home_logo": home_logo,
        "filename": filename,
    }


def make_game_card(game):
    return f"""
        <a class="game-card" href="games/{safe(game['filename'])}">
            <div class="game-meta">
                {safe(game['date_display'])} | {safe(game['round'])}
            </div>

            <div class="matchup">
                <div class="team away">
                    <img src="{safe(game['away_logo'])}"
                         alt="{safe(game['away_name'])} logo">
                    <span>{safe(game['away_name'])}</span>
                </div>

                <div class="vs">vs.</div>

                <div class="team home">
                    <span>{safe(game['home_name'])}</span>
                    <img src="{safe(game['home_logo'])}"
                         alt="{safe(game['home_name'])} logo">
                </div>
            </div>

            <div class="view-link">View Box Score &raquo;</div>
        </a>
    """


def main():
    games = []

    for json_file in DATA_DIR.glob("*.json"):
        with json_file.open(encoding="utf-8") as file:
            data = json.load(file)

        games.append(get_game_info(data, json_file.stem))

    # Sort newest games first within each season.
    games.sort(
        key=lambda game: game["date"],
        reverse=True
    )

    archive_html = ""

    seasons = sorted(
        {game["season"] for game in games},
        reverse=True
    )

    for season in seasons:
        season_games = [
            game for game in games
            if game["season"] == season
        ]

        next_year = str(season + 1)[-2:]
        season_label = f"{season}–{next_year}"

        archive_html += (
            f'\n        <div class="season-heading">'
            f'{season_label} College Football Playoff'
            f'</div>\n'
        )

        for game in season_games:
            archive_html += make_game_card(game)

    index = INDEX_FILE.read_text(encoding="utf-8")

    if START_MARKER not in index or END_MARKER not in index:
        raise ValueError(
            "Could not find the archive markers in index.html."
        )

    before, remainder = index.split(START_MARKER, 1)
    _, after = remainder.split(END_MARKER, 1)

    updated_index = (
        before
        + START_MARKER
        + "\n"
        + archive_html
        + "\n        "
        + END_MARKER
        + after
    )

    INDEX_FILE.write_text(updated_index, encoding="utf-8")

    print(f"Updated homepage with {len(games)} games.")


if __name__ == "__main__":
    main()
