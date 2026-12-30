# PROTECTOR: a third car

The big family off-roader: a Defender-like box on wheels, for those who take everybody along.

**Goals.** Drivable, chosen in the garage right below the HOBBY-T. Name "PROTECTOR", words "Con 9 posti, nessuno resta a casa!",
one paint only: the dark green of the reference photo. Larger than the other two without towering over them. Recognisable at a
glance from the photo (upright box, round lamps in black panels, bull bar with two spot lamps, snorkel, silver roof rack, fat
tyres), drawn the way this game draws: rounded, soft, a little chubby.
**Not goals.** Different handling, separate records, real badges or trademarks, changes to the parked cars about town.

**Approaches.** (A) An image-to-3D model through ComfyUI: one fused lump with painted-on windows; the game needs paint, glass,
lamps, wheels and steering wheel as separate, clean parts, and ComfyUI wasn't running. (B) Modelling live through the Blender MCP:
same tool as C, but the result can't be rebuilt from the repository. (C) A Blender script, as for the UFO. Chosen: C.

**The model.** 3.9 m long with the spare wheel, 1.78 m across the arches, roof at 1.9 m, wheels of 40 cm radius (HOBBY-T: 3.64,
1.62, 1.6, 32 cm). The words are true: three rows of three seats, nine headrests to count through the windows. The rack is empty:
luggage on it drew the eye off the road. Spare wheel on the back door. Left-hand drive, snorkel on the right as in the photo.
Plates "PV 1990", the year the model's namesake got its name.

**How it moves.** The simulation is the same `Car`, untouched: one record for all. What differs is seen and heard: it leans and
pitches as far but more slowly, being heavy, its wheels turn slower for being larger, a diesel's voice and a deeper horn. The chase camera rides higher and
further back, or the rack would hide the road.

**In the code.** `models/shapes.py` holds what `ufo_build.py` and `protector_build.py` share, `art/hero.py` how a car built that
way becomes arrays. A `Build` says where its wheels are, how large, how quick its springs, what voice it has and how far away the
camera stays, so `Rig`, `Effects`, `Sound` and `ChaseCamera` need not know its name. `?car=protector` preselects it.
