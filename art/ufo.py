"""Makes the game's UFO from models/ufo.blend: its parts as arrays, with baked shade.

    blender -b --factory-startup -P art/ufo.py      writes art/build/ufo.npz and src/render/ufo.json
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hero import built  # noqa: E402

built("ufo", "UFO", {"steer": "Steering_Wheel", "head": "Driver_Head"})
