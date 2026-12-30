# UFO: a second car

A joke among friends, played straight: the garage offers a flying saucer as if it were any other car.

**Goals.** A 1950s film saucer, drivable, chosen in the garage next to the HOBBY-T. Name "UFO", plates "SPAZIO". It must look
made for this game: fat rounded shapes, soft shading, pastel lamps.
**Not goals.** Flying, different handling, separate records, changes to the parked cars about town.

**Approaches.** (A) a saucer in the HOBBY-T's own style, with its bumpers and lamps; (B) a pure film saucer with a little green
driver. Chosen: B. Built by a Blender script and taken through the car's own steps, so that paint, glass, lamps and driver stay
separate parts; drawn straight in the game's code it would lack the baked shade, and an AI mesh would be one fused lump.

**The model.** Disc 2.8 m across, 1.6 m tall, floating 25 cm up. Lacquered shell with a chrome rim, sixteen coloured bulbs that
chase each other, glass dome, three round pods and a glowing ring underneath, two rocket pipes for the nitro, headlamps and tail
lamps on the rim, plates front and back. Inside: seat, dashboard, steering wheel, a mirror,
and the driver: mint green, big black eyes, red racing scarf.

**How it moves.** The simulation is the same `Car`, untouched, so times are comparable and share one record. Only the look
differs: it bobs, banks into bends, dips its nose to speed up, and the driver looks where it steers. Where the car stops for a
second to fold its wheels at the water, the saucer stops to rise and brighten its ring. No skid marks, tyre smoke or gears: a glow on
the ground, sparks of light when it slides, a wavering hum, a horn to match. Dust, spray and nitro stay.

**In the code.** `art/hero.py` holds what `art/car.py` and `art/ufo.py` share. `CarModel` takes a description of the car it is;
`Rig`, `Effects` and `Sound` ask it whether it has wheels. `?car=ufo` preselects it, as `?mode` and `?light` do.
