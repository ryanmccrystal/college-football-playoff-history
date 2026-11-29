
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

        boxscore_teams[team["abbreviation"]] = {
            "team": team,
            "statistics": item.get("statistics", [])
        }

    away_abbr = away_competitor["team"]["abbreviation"]
    home_abbr = home_competitor["team"]["abbreviation"]

    return (
        boxscore_teams[away_abbr],
        boxscore_teams[home_abbr],
        away_competitor,
        home_competitor
    )


def get_game_date(data):
    date_string = data["header"]["competitions"][0]["date"]

    date = datetime.fromisoformat(
        date_string.replace("Z", "+00:00")
    )

    return date.astimezone(
        ZoneInfo("America/New_York")
    ).strftime("%B %d, %Y")


def get_color(team):
    color = team.get("color", "777777").replace("#", "")
    return "#" + color


def get_coaches(data, abbreviation):
    """
    Use coach information only if ESPN supplies it.
    Do not invent missing coach names.
    """
    coaches = {
        "head": "",
        "offense": "",
        "defense": ""
    }

    for item in data.get("boxscore", {}).get("players", []):
        if item.get("team", {}).get("abbreviation") != abbreviation:
            continue

        for coach in item.get("coaches", []):
            role = str(coach.get("type", "")).lower()
            name = coach.get("displayName", "")

            if "head" in role:
                coaches["head"] = name
            elif "off" in role:
                coaches["offense"] = name
            elif "def" in role:
                coaches["defense"] = name

    return coaches


def make_scoring_rows(data, away_abbr, away_color, home_color):
    rows = []

    for play in data.get("scoringPlays", []):
        period = play.get("period", {}).get("number", "")
        clock = play.get("clock", {}).get("displayValue", "")
        team = play.get("team", {}).get("abbreviation", "")

        away_score = play.get("awayScore", "")
        home_score = play.get("homeScore", "")

        description = play.get("text", "")

        quarter_names = {
            1: "1st",
            2: "2nd",
            3: "3rd",
            4: "4th"
        }

        if isinstance(period, int) and period > 4:
            quarter = f"{period - 4}OT"
        else:
            quarter = quarter_names.get(period, str(period))

        color = away_color if team == away_abbr else home_color

        rows.append(
            "<tr>"
            f'<td class="quarter">{safe(quarter)}</td>'
            f'<td class="clock">{safe(clock)}</td>'
            f'<td class="scoring-team" style="background:{color};">'
            f'{safe(team)}</td>'
            f'<td class="play-description">{safe(description)}</td>'
            f'<td class="score">{safe(away_score)}</td>'
            f'<td class="score">{safe(home_score)}</td>'
            "</tr>"
        )

    if not rows:
        return (
            '<tr><td colspan="6">'
            "Scoring information unavailable"
            "</td></tr>"
        )

    return "\n".join(rows)




def make_team_stats_rows(away, home):
    away_stats = {
        stat.get("name"): stat
        for stat in away["statistics"]
    }

    home_stats = {
        stat.get("name"): stat
        for stat in home["statistics"]
    }

    rows = []

    # Calculate turnovers.
    away_interceptions = int(away_stats.get("interceptions", {}).get("displayValue", 0))
    away_fumbles = int(away_stats.get("fumblesLost", {}).get("displayValue", 0))

    home_interceptions = int(home_stats.get("interceptions", {}).get("displayValue", 0))
    home_fumbles = int(home_stats.get("fumblesLost", {}).get("displayValue", 0))

    away_turnovers = f"{away_interceptions + away_fumbles} ({away_interceptions}-{away_fumbles})"
    home_turnovers = f"{home_interceptions + home_fumbles} ({home_interceptions}-{home_fumbles})"

    # Calculate yards per play.
    def get_yards_per_play(stats):
        total_yards = float(
            stats.get("totalYards", {}).get("displayValue", "0").replace(",", "")
        )

        completion_attempts = stats.get("completionAttempts", {}).get("displayValue", "0/0")
        pass_attempts = int(completion_attempts.split("/")[-1])

        rush_attempts = int(
            stats.get("rushingAttempts", {}).get("displayValue", "0")
        )

        total_plays = pass_attempts + rush_attempts

        if total_plays == 0:
            return "0.0"

        return f"{total_yards / total_plays:.1f}"

    away_yards_per_play = get_yards_per_play(away_stats)
    home_yards_per_play = get_yards_per_play(home_stats)

    # Stats that should not appear in the comparison.
    excluded_names = {
        "interceptions",
        "fumblesLost",
        "turnovers",
        "netPassingYards",
        "completionAttempts",
        "rushingYards",
        "rushingAttempts",
        "yardsPerRushAttempt",
        "yardsPerPass"
    }

    excluded_labels = {
        "Passing",
        "Comp/Att",
        "Rushing",
        "Rushing Attempts",
        "Yards per Rush",
        "Yards per Pass"
    }

    for name, away_stat in away_stats.items():
        if name in excluded_names:
            continue

        home_stat = home_stats.get(name)

        if home_stat is None:
            continue

        label = away_stat.get("label", name)

        if label in excluded_labels:
            continue

        away_value = away_stat.get("displayValue", "")
        home_value = home_stat.get("displayValue", "")

        rows.append(
            "<tr>"
            f"<td>{safe(away_value)}</td>"
            f'<td class="stat-label">{safe(label)}</td>'
            f"<td>{safe(home_value)}</td>"
            "</tr>"
        )

        # Insert Yards/Play immediately after Total Yards.
        if name == "totalYards":
            rows.append(
                "<tr>"
                f"<td>{safe(away_yards_per_play)}</td>"
                '<td class="stat-label">Yards/Play</td>'
                f"<td>{safe(home_yards_per_play)}</td>"
                "</tr>"
            )

    # Add the combined turnover row.
    rows.append(
        "<tr>"
        f"<td>{safe(away_turnovers)}</td>"
        '<td class="stat-label">Turnovers (INT-FUM)</td>'
        f"<td>{safe(home_turnovers)}</td>"
        "</tr>"
    )

    return "\n".join(rows)




def get_player_sections(data):
    sections = {}

    for team_data in data["boxscore"]["players"]:
        abbreviation = team_data["team"]["abbreviation"]

        sections[abbreviation] = {}

        for section in team_data.get("statistics", []):
            section_name = section.get("name")

            if section_name in ("passing", "rushing", "receiving"):
                sections[abbreviation][section_name] = section

    return sections


def valid_player(player):
    athlete = player.get("athlete", {})
    name = athlete.get("displayName", "").strip()

    return bool(name) and name.casefold() != "team"


def get_players(sections, abbreviation, category):
    section = sections.get(abbreviation, {}).get(category, {})

    return [
        player for player in section.get("athletes", [])
        if valid_player(player)
    ]


def make_passing_rows(sections, abbreviation):
    rows = []

    for player in get_players(sections, abbreviation, "passing"):
        name = player["athlete"]["displayName"].strip()
        stats = player.get("stats", [])

        cmp_att = str(stats[0]) if len(stats) > 0 else ""
        yards = stats[1] if len(stats) > 1 else ""
        touchdowns = stats[3] if len(stats) > 3 else ""
        interceptions = stats[4] if len(stats) > 4 else ""

        percentage = ""

        if "/" in cmp_att:
            try:
                completions, attempts = map(
                    int, cmp_att.split("/", 1)
                )

                if attempts:
                    percentage = f"{completions / attempts * 100:.1f}%"

            except ValueError:
                pass

        td_int = f"{touchdowns}-{interceptions}"

        values = [
            name,
            cmp_att,
            percentage,
            yards,
            td_int
        ]

        rows.append(
            "<tr>"
            + "".join(
                f"<td>{safe(value)}</td>" for value in values
            )
            + "</tr>"
        )

    return "\n".join(rows)


def make_rushing_rows(sections, abbreviation):
    rows = []

    for player in get_players(sections, abbreviation, "rushing"):
        name = player["athlete"]["displayName"].strip()
        stats = player.get("stats", [])

        values = [
            name,
            stats[0] if len(stats) > 0 else "",
            stats[1] if len(stats) > 1 else "",
            stats[2] if len(stats) > 2 else "",
            stats[3] if len(stats) > 3 else ""
        ]

        rows.append(
            "<tr>"
            + "".join(
                f"<td>{safe(value)}</td>" for value in values
            )
            + "</tr>"
        )

    return "\n".join(rows)


def make_receiving_rows(sections, abbreviation):
    rows = []

    for player in get_players(sections, abbreviation, "receiving"):
        name = player["athlete"]["displayName"].strip()
        stats = player.get("stats", [])

        values = [
            name,
            stats[0] if len(stats) > 0 else "",
            stats[1] if len(stats) > 1 else "",
            stats[3] if len(stats) > 3 else "",
            stats[4] if len(stats) > 4 else ""
        ]

        rows.append(
            "<tr>"
            + "".join(
                f"<td>{safe(value)}</td>" for value in values
            )
            + "</tr>"
        )

    return "\n".join(rows)


def generate_boxscore(data, game_id):
    if not TEMPLATE_FILE.exists():
        raise FileNotFoundError(
            f"Could not find template: {TEMPLATE_FILE}"
        )

    away, home, away_competitor, home_competitor = get_game_teams(data)

    away_team = away["team"]
    home_team = home["team"]

    away_abbr = away_team["abbreviation"]
    home_abbr = home_team["abbreviation"]

    away_color = get_color(away_team)
    home_color = get_color(home_team)

    season = data["header"]["season"]["year"]

    away_slug = slugify(away_team["location"])
    home_slug = slugify(home_team["location"])

    filename = f"{away_slug}-{home_slug}-{season}.html"
    output_file = OUTPUT_DIR / filename

    sections = get_player_sections(data)

    away_coaches = get_coaches(data, away_abbr)
    home_coaches = get_coaches(data, home_abbr)

    replacements = {
        "{{GAME_TITLE}}": safe(
            f"{away_team['displayName']} vs. "
            f"{home_team['displayName']}"
        ),

        "{{PLAYOFF_YEAR}}": safe(season),
        "{{GAME_DATE}}": safe(get_game_date(data)),

        "{{AWAY_TEAM}}": safe(away_team["displayName"]),
        "{{HOME_TEAM}}": safe(home_team["displayName"]),

        "{{AWAY_ABBR}}": safe(away_abbr),
        "{{HOME_ABBR}}": safe(home_abbr),

        "{{AWAY_LOGO}}": safe(away_team.get("logo", "")),
        "{{HOME_LOGO}}": safe(home_team.get("logo", "")),

        "{{AWAY_COLOR}}": safe(away_color),
        "{{HOME_COLOR}}": safe(home_color),

        "{{AWAY_COACH}}": safe(away_coaches["head"] or "—"),
        "{{HOME_COACH}}": safe(home_coaches["head"] or "—"),

        "{{AWAY_OC}}": safe(away_coaches["offense"] or "—"),
        "{{HOME_OC}}": safe(home_coaches["offense"] or "—"),

        "{{AWAY_DC}}": safe(away_coaches["defense"] or "—"),
        "{{HOME_DC}}": safe(home_coaches["defense"] or "—"),

        "{{SCORING_ROWS}}": make_scoring_rows(
            data, away_abbr, away_color, home_color
        ),

        "{{TEAM_STATS_ROWS}}": make_team_stats_rows(
            away, home
        ),

        "{{AWAY_PASSING_ROWS}}": make_passing_rows(
            sections, away_abbr
        ),

        "{{HOME_PASSING_ROWS}}": make_passing_rows(
            sections, home_abbr
        ),

        "{{AWAY_RUSHING_ROWS}}": make_rushing_rows(
            sections, away_abbr
        ),

        "{{HOME_RUSHING_ROWS}}": make_rushing_rows(
            sections, home_abbr
        ),

        "{{AWAY_RECEIVING_ROWS}}": make_receiving_rows(
            sections, away_abbr
        ),

        "{{HOME_RECEIVING_ROWS}}": make_receiving_rows(
            sections, home_abbr
        )
    }

    template = TEMPLATE_FILE.read_text(encoding="utf-8")

    for placeholder, value in replacements.items():
        template = template.replace(placeholder, value)

    remaining = re.findall(r"\{\{[^{}]+\}\}", template)

    if remaining:
        raise ValueError(
            "Unfilled template placeholders: "
            + ", ".join(remaining)
        )

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    output_file.write_text(template, encoding="utf-8")

    print(f"Created or updated box-score page: {output_file}")


def main():
    if len(sys.argv) < 2:
        raise ValueError("Please provide an ESPN game URL.")

    game_id = get_game_id(sys.argv[1])
    json_file = DATA_DIR / f"{game_id}.json"

    data = download_game(game_id, json_file)

    generate_boxscore(data, game_id)


if __name__ == "__main__":
    main()
