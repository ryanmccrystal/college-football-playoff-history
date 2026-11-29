
import json
from pathlib import Path

from add_game import DATA_DIR, generate_boxscore


def main():
    json_files = sorted(DATA_DIR.glob("*.json"))

    if not json_files:
        print("No archived games were found.")
        return

    print(f"Found {len(json_files)} archived games.")

    for json_file in json_files:
        print(f"Rebuilding {json_file.name}...")

        with json_file.open(encoding="utf-8") as file:
            data = json.load(file)

        generate_boxscore(data, json_file.stem)

    print(f"Successfully rebuilt {len(json_files)} box scores.")


if __name__ == "__main__":
    main()
