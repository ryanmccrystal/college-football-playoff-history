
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
    """Escape text before inserting it into HTML."""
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
        raise ValueError("Could not find an ESPN game ID in that URL.")

    return match.group(1)


def download_game(game_id, json_file):
    """
    Reuse the archived JSON when available.
    Download and archive it only when it does not exist.
    """
    if json_file.exists():
        print(f"Using existing archived JSON: {json_file}")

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


def get_team_data(data):
    teams = {}

    for item in data["boxscore"]["teams"]:
        team = item["team"]
        abbreviation = team["abbreviation"]

        teams[abbreviation] = {
            "team": team,
            "statistics": item.get("statistics", [])
        }

    competitors = data["header"]["competitions"][0]["competitors"]
    scores = {}

    for competitor in competitors:
        abbreviation = competitor["team"]["abbreviation"]
        scores[abbreviation] = competitor.get("score", "")

    away_competitor = next(
        item for item in competitors
        if item.get("homeAway") == "away"
    )

    home_competitor = next(
        item for item in competitors
        if item.get("homeAway") == "home"
    )

    away_abbr = away_competitor["team"]["abbreviation"]
    home_abbr = home_competitor["team"]["abbreviation"]

    return (
        teams[away_abbr],
        teams[home_abbr],
        scores
    )


def get_game_date(data):
    date_string = data["header"]["competitions"][0]["date"]

    date = datetime.fromisoformat(
        date_string.replace("Z", "+00:00")
    )

    return date.astimezone(
        ZoneInfo("America/New_York")
    ).strftime("%B %d, %Y")


def make_scoring_rows(data):
    rows = []

    for play in data.get("scoringPlays", []):
        period = play.get("period", {}).get("number", "")
        clock = play.get("clock", {}).get("displayValue", "")
        team = play.get("team", {}).get("abbreviation", "")

        away_score = play.get("awayScore", "")
        home_score = play.get("homeScore", "")

        description = play.get("text", "")

        quarter = f"Q{period}" if period else ""

        if clock:
            description = f"{clock} – {description}"

        rows.append(
            "<tr>"
            f"<td>{safe(quarter)}</td>"
            f"<td>{safe(away_score)}</td>"
            f"<td>{safe(home_score)}</td>"
            f"<td>{safe(team)}</td>"
            f"<td>{safe(description)}</td>"
            "</tr>"
        )

    if not rows:
        return (
            '<tr><td colspan="5">'
            "Scoring information unavailable"
            "</td></tr>"
        )

    return "\n".join(rows)


def make_team_stats_rows(away, home):
    """
    Produces columns in this order:
    Away value | Statistic | Home value
    """
    away_stats = {
        stat.get("name"): stat
        for stat in away["statistics"]
    }

    home_stats = {
        stat.get("name"): stat
        for stat in home["statistics"]
    }

    rows = []

    for name, away_stat in away_stats.items():
        home_stat = home_stats.get(name)

        if home_stat is None:
            continue

        label = away_stat.get("label", name)
        away_value = away_stat.get("displayValue", "")
        home_value = home_stat.get("displayValue", "")

        rows.append(
            "<tr>"
            f"<td>{safe(away_value)}</td>"
            f"<td>{safe(label)}</td>"
            f"<td>{safe(home_value)}</td>"
            "</tr>"
        )

    return "\n".join(rows)


def get_player_sections(data):
    sections = {}

    for team_data in data["boxscore"]["players"]:
        abbreviation = team_data["team"]["abbreviation"]

        for section in team_data.get("statistics", []):
            section_name = section.get("name")

            if section_name in (
                "passing",
                "rushing",
                "receiving"
            ):
                sections.setdefault(section_name, [])

                sections[section_name].append(
                    (abbreviation, section)
                )

    return sections


def valid_player(player):
    """
    Exclude ESPN's aggregate Team rows.
    Strip whitespace before checking the player name.
    """
    athlete = player.get("athlete", {})
    name = athlete.get("displayName", "").strip()

    return bool(name) and name.casefold() != "team"


def player_cell(value):
    return f"<td>{safe(value)}</td>"


def make_passing_rows(sections):
    rows = []

    for abbreviation, section in sections.get("passing", []):
        for player in section.get("athletes", []):
            if not valid_player(player):
                continue

            name = player["athlete"]["displayName"].strip()
            stats = player.get("stats", [])

            completion_attempts = (
                str(stats[0]) if len(stats) > 0 else ""
            )

            completions = ""
            attempts = ""

            if "/" in completion_attempts:
                completions, attempts = completion_attempts.split(
                    "/", 1
                )

            values = [
                name,
                abbreviation,
                completions,
                attempts,
                stats[1] if len(stats) > 1 else "",
                stats[3] if len(stats) > 3 else "",
                stats[4] if len(stats) > 4 else "",
                stats[5] if len(stats) > 5 else ""
            ]

            rows.append(
                "<tr>"
                + "".join(player_cell(value) for value in values)
                + "</tr>"
            )

    return "\n".join(rows)


def make_rushing_rows(sections):
    rows = []

    for abbreviation, section in sections.get("rushing", []):
        for player in section.get("athletes", []):
            if not valid_player(player):
                continue

            name = player["athlete"]["displayName"].strip()
            stats = player.get("stats", [])

            values = [
                name,
                abbreviation,
                stats[0] if len(stats) > 0 else "",
                stats[1] if len(stats) > 1 else "",
                stats[2] if len(stats) > 2 else "",
                stats[3] if len(stats) > 3 else "",
                stats[4] if len(stats) > 4 else ""
            ]

            rows.append(
                "<tr>"
                + "".join(player_cell(value) for value in values)
                + "</tr>"
            )

    return "\n".join(rows)


def make_receiving_rows(sections):
    rows = []

    for abbreviation, section in sections.get("receiving", []):
        for player in section.get("athletes", []):
            if not valid_player(player):
                continue

            name = player["athlete"]["displayName"].strip()
            stats = player.get("stats", [])

            values = [
                name,
                abbreviation,
                stats[0] if len(stats) > 0 else "",
                stats[1] if len(stats) > 1 else "",
                stats[2] if len(stats) > 2 else "",
                stats[3] if len(stats) > 3 else "",
                stats[4] if len(stats) > 4 else ""
            ]

            rows.append(
                "<tr>"
                + "".join(player_cell(value) for value in values)
                + "</tr>"
            )

    return "\n".join(rows)


def generate_boxscore(data, game_id):
    if not TEMPLATE_FILE.exists():
        raise FileNotFoundError(
            f"Could not find template: {TEMPLATE_FILE}"
        )

    away, home, scores = get_team_data(data)

    away_team = away["team"]
    home_team = home["team"]

    away_abbr = away_team["abbreviation"]
    home_abbr = home_team["abbreviation"]

    season = data["header"]["season"]["year"]

    away_slug = slugify(
        away_team.get("slug") or away_team["displayName"]
    )

    home_slug = slugify(
        home_team.get("slug") or home_team["displayName"]
    )

    filename = (
        f"{away_slug}-{home_slug}-{season}.html"
    )

    output_file = OUTPUT_DIR / filename

    game_date = get_game_date(data)

    game_note = (
        data["header"].get("gameNote")
        or "College Football Playoff"
    )

    venue = (
        data.get("gameInfo", {})
        .get("venue", {})
        .get("fullName", "")
    )

    sections = get_player_sections(data)

    replacements = {
        "{{GAME_TITLE}}": safe(
            f"{away_team['displayName']} vs. "
            f"{home_team['displayName']}"
        ),

        "{{PLAYOFF_ROUND}}": safe(game_note),
        "{{GAME_DATE}}": safe(game_date),
        "{{GAME_BOWL}}": safe(venue),

        "{{AWAY_COLOR}}": safe(
            "#" + away_team.get("color", "990000")
        ),
        "{{AWAY_LOGO}}": safe(away_team.get("logo", "")),
        "{{AWAY_TEAM}}": safe(away_team["displayName"]),
        "{{AWAY_RECORD}}": "",
        "{{AWAY_SCORE}}": safe(scores.get(away_abbr, "")),

        "{{HOME_COLOR}}": safe(
            "#" + home_team.get("color", "0c2340")
        ),
        "{{HOME_LOGO}}": safe(home_team.get("logo", "")),
        "{{HOME_TEAM}}": safe(home_team["displayName"]),
        "{{HOME_RECORD}}": "",
        "{{HOME_SCORE}}": safe(scores.get(home_abbr, "")),

        "{{AWAY_ABBR}}": safe(away_abbr),
        "{{HOME_ABBR}}": safe(home_abbr),

        "{{SCORING_ROWS}}": make_scoring_rows(data),

        "{{TEAM_STATS_ROWS}}": make_team_stats_rows(
            away, home
        ),

        "{{PASSING_ROWS}}": make_passing_rows(sections),
        "{{RUSHING_ROWS}}": make_rushing_rows(sections),
        "{{RECEIVING_ROWS}}": make_receiving_rows(sections)
    }

    template = TEMPLATE_FILE.read_text(encoding="utf-8")

    for placeholder, value in replacements.items():
        template = template.replace(placeholder, value)

    remaining = re.findall(
        r"\{\{[^{}]+\}\}",
        template
    )

    if remaining:
        raise ValueError(
            "Unfilled template placeholders: "
            + ", ".join(remaining)
        )

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # Intentionally regenerate the page when the workflow is run again.
    output_file.write_text(template, encoding="utf-8")

    print(f"Created or updated box-score page: {output_file}")


def main():
    if len(sys.argv) < 2:
        raise ValueError("Please provide an ESPN game URL.")

    espn_url = sys.argv[1]
    game_id = get_game_id(espn_url)

    json_file = DATA_DIR / f"{game_id}.json"

    data = download_game(game_id, json_file)

    generate_boxscore(data, game_id)


if __name__ == "__main__":
    main()
