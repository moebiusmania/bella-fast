"""Makes the game's PROTECTOR from models/protector.blend: its parts as arrays, with baked shade.

    blender -b --factory-startup -P art/protector.py      writes art/build/protector.npz and src/render/protector.json
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hero import built  # noqa: E402

built("protector", "Protector", {"steer": "Steering_Wheel"} | {k: "Wheel_" + k.upper() for k in ("fl", "fr", "rl", "rr")})
