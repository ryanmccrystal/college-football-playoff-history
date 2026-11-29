
name: Add College Football Playoff Game

on:
  workflow_dispatch:
    inputs:
      espn_url:
        description: "ESPN game URL"
        required: true
        type: string

permissions:
  contents: write

jobs:
  add-game:
    runs-on: ubuntu-latest

    steps:
      - name: Check out repository
        uses: actions/checkout@v4

      - name: Set up Python
        uses: actions/setup-python@v5
        with:
          python-version: "3.11"

      - name: Download game and generate box score
        env:
          ESPN_URL: ${{ inputs.espn_url }}
        run: |
          python scripts/add_game.py "$ESPN_URL"

      - name: Update homepage
        run: |
          python scripts/update_index.py

      - name: Commit game, box score, and homepage
        run: |
          git config user.name "github-actions[bot]"
          git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
          git add data/games/ games/ index.html
          git diff --cached --quiet || (git commit -m "Add playoff game and update homepage" && git push)
