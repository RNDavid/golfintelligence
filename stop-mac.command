#!/bin/bash
# Double-click to stop Golf Swing Analyzer. Your analyses are kept in the data folder.
cd "$(dirname "$0")"
docker compose down
read -r -p "Stopped. Press Enter to close."
