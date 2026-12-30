#!/bin/sh
# Rebuilds the game's art after a change. Blender and Python only; the steps in between stay in art/build.
#   sh art/make.sh car              the car (after bun run export:car), parked cars included
#   sh art/make.sh protector        the PROTECTOR (after a change to models/protector.blend)
#   sh art/make.sh ufo              the UFO (after a change to models/ufo.blend)
#   sh art/make.sh garage           the workshop of the menus
#   sh art/make.sh town             plan, buildings, roads, props; then relight: `light` as well
#   sh art/make.sh light [mood...]  bake day, night, fog (or only those named): a few minutes of GPU
#   sh art/make.sh all
set -e
cd "$(dirname "$0")"
mkdir -p build ../public/zona
b() { # runs a Blender script, shows only what it has to say
  blender -b --factory-startup --python-exit-code 1 -P "$@" > "build/$1.log" 2>&1 || { tail -20 "build/$1.log"; exit 1; }
  grep -E '^(ART|CAR|GLYPHS|TREES)' "build/$1.log" | grep -v HIP | tail -3 || true
}
car() { b car.py; b light.py -- props 256; }
protector() { b protector.py; }
ufo() { b ufo.py; }
garage() { b garage.py -- 256; }
town() { python3 plan.py; python3 ground.py ../public/zona/ground.webp; b basin.py; python3 zone.py; b light.py -- props 256; }
light() {
  for m in "$@"; do
    case $m in day) n=48 ;; night) n=96 ;; *) n=32 ;; esac
    b light.py -- bake "$m" $n
    python3 pack.py light "$m"
  done
}
what=${1:-help}
[ $# -gt 0 ] && shift
case $what in
  car) car; python3 pack.py models ;;
  protector) protector; python3 pack.py models ;;
  ufo) ufo; python3 pack.py models ;;
  garage) garage; python3 pack.py garage ;;
  town) town; python3 pack.py town models ;;
  light) [ $# -gt 0 ] || set -- day night fog; light "$@" ;;
  all)
    python3 textures.py ../public/zona
    b glyphs.py; b trees.py; b clouds.py; python3 sky.py
    b car.py; protector; ufo; town; garage
    python3 pack.py town models garage
    light day night fog ;;
  *) sed -n '2,10p' make.sh ;;
esac
