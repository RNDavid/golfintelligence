#!/bin/bash
# Double-click to start Golf Swing Analyzer; it opens in your browser.
# Videos and results are kept in the "data" folder next to this file.
cd "$(dirname "$0")"
IMAGE=golf-analyzer:latest
NAME=golf-analyzer
VERSION='{{.Config.Labels.golf_analyzer_version}}'
if ! docker info >/dev/null 2>&1; then
  echo "Docker isn't running. Open Docker Desktop, wait until it says it's running, then try again."
  read -r -p "Press Enter to close."
  exit 1
fi
# Load the app the first time, and again when these files are a newer version.
WANT=$(cat image-version.txt 2>/dev/null)
HAVE=$(docker image inspect -f "$VERSION" "$IMAGE" 2>/dev/null)
if [ -f golf-analyzer-image.tar.xz ] && { [ -z "$HAVE" ] || { [ -n "$WANT" ] && [ "$HAVE" != "$WANT" ]; }; }; then
  echo "Loading the app into Docker (about a minute) ..."
  if ! docker load -i golf-analyzer-image.tar.xz; then
    read -r -p "Couldn't load the app (see above). Press Enter to close."
    exit 1
  fi
fi
# Still running an older version? Replace it (saved swings in "data" are kept).
if [ "$(docker inspect -f "$VERSION" "$NAME" 2>/dev/null)" != "$(docker image inspect -f "$VERSION" "$IMAGE" 2>/dev/null)" ]; then
  docker rm -f "$NAME" >/dev/null 2>&1
fi
if [ "$(docker inspect -f '{{.State.Running}}' "$NAME" 2>/dev/null)" != "true" ]; then
  docker rm -f "$NAME" >/dev/null 2>&1
  mkdir -p data
  echo "Starting Golf Swing Analyzer ..."
  if ! docker run -d --name "$NAME" -p 127.0.0.1:8081:8081 -v "$PWD/data:/data" \
       --restart unless-stopped "$IMAGE" >/dev/null; then
    read -r -p "Something went wrong (see above). Press Enter to close."
    exit 1
  fi
fi
printf "Waiting for it to be ready"
for _ in $(seq 1 90); do
  curl -fs http://localhost:8081/api/health >/dev/null 2>&1 && break
  printf "."
  sleep 1
done
echo
open http://localhost:8081
echo "Golf Swing Analyzer is running at http://localhost:8081 — you can close this window."
