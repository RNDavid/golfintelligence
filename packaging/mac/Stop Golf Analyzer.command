#!/bin/bash
# Double-click to stop Golf Swing Analyzer. Your analyses stay in the data folder.
docker rm -f golf-analyzer >/dev/null 2>&1
read -r -p "Stopped. Press Enter to close."
