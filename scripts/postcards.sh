#!/bin/sh
# Turns three screenshots of the game (1200x800, no interface: see ?eye in src/main.ts) into the postcards of the menu.
#   scripts/postcards.sh day.png night.png fog.png
set -e
cd "$(dirname "$0")/.."
mkdir -p public/postcards
for mood in day night fog; do
  magick "$1" -resize 1200x800^ -gravity center -extent 1200x800 -quality 86 "public/postcards/$mood.webp"
  shift
done
