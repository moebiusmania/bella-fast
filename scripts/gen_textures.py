"""Generate tileable ground textures with Flux.2 Klein via a running ComfyUI (localhost:8188).

Usage: ~/ComfyUI/.venv/bin/python scripts/gen_textures.py [--reprocess] [grass|concrete|mud ...]
--reprocess re-runs only the seamless step on the latest image ComfyUI saved for each texture.
Outputs land in src/textures/ as seamless JPEGs. The asphalt is procedural: see gen_asphalt.py.

Klein doesn't tile, so each image is made seamless afterwards: large-scale shading is flattened (so repeats
don't show as a checkerboard), then the image is cross-faded with a copy shifted by half its size, weighted
so the copy only shows near the original's edges, where its own seams are not. The cross-fade is variance-preserving: a plain mix of two unrelated images
loses contrast mid-blend, which shows in game as a faint grid at the tile edges.
"""
import io, json, random, sys, time, urllib.parse, urllib.request
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

API = "http://127.0.0.1:8188"
OUT = Path(__file__).resolve().parent.parent / "src" / "textures"
SIZE = 1024
OUT_SIZE = 512
COMFY_OUTPUT = Path.home() / "ComfyUI" / "output"

STYLE = (
    "Seamless tileable game texture, photographed from directly above, orthographic top-down view, "
    "perfectly flat even overcast lighting, no shadows, no perspective, no horizon, uniform density "
    "of detail across the whole image, no objects, no text. Slightly stylized, soft and clean like a "
    "3D animated movie, but with believable real-world detail. "
)
SUBJECTS = {
    "grass": "Mowed lawn of a roadside verge in the Po Valley, northern Italy, in early summer: short dense "
             "fresh green grass blades with gentle variation in green tones, a few tiny clover leaves and "
             "very small daisies scattered sparsely.",
    "concrete": "Light grey weathered concrete yard slab of a warehouse: smooth trowelled concrete with "
                "fine pores, faint water stains, light tyre scuffs, a few small dark oil drips, "
                "evenly weathered everywhere, no joints.",
    "mud": "Muddy bank of a slow lowland stream in the Po Valley: damp brown-grey silt and clay with small "
           "rounded pebbles, a few dead reed stems and sparse tufts of green grass, evenly spread.",
}


def workflow(prompt: str, seed: int, prefix: str) -> dict:
    return {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": "flux-2-klein-4b-fp8.safetensors", "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": "qwen_3_4b_fp4_flux2.safetensors", "type": "flux2"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": "flux2-vae.safetensors"}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": prompt}},
        "5": {"class_type": "EmptyFlux2LatentImage", "inputs": {"width": SIZE, "height": SIZE, "batch_size": 1}},
        "6": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "euler"}},
        "7": {"class_type": "Flux2Scheduler", "inputs": {"steps": 4, "width": SIZE, "height": SIZE}},
        "8": {"class_type": "RandomNoise", "inputs": {"noise_seed": seed}},
        "9": {"class_type": "BasicGuider", "inputs": {"model": ["1", 0], "conditioning": ["4", 0]}},
        "10": {"class_type": "SamplerCustomAdvanced", "inputs": {
            "noise": ["8", 0], "guider": ["9", 0], "sampler": ["6", 0], "sigmas": ["7", 0], "latent_image": ["5", 0]}},
        "11": {"class_type": "VAEDecode", "inputs": {"samples": ["10", 0], "vae": ["3", 0]}},
        "12": {"class_type": "SaveImage", "inputs": {"images": ["11", 0], "filename_prefix": prefix}},
    }


def post(path, data):
    req = urllib.request.Request(API + path, json.dumps(data).encode(), {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req))


def generate(prompt: str, seed: int, prefix: str) -> Image.Image:
    pid = post("/prompt", {"prompt": workflow(prompt, seed, prefix)})["prompt_id"]
    while True:
        hist = json.load(urllib.request.urlopen(f"{API}/history/{pid}"))
        if pid in hist:
            entry = hist[pid]
            if entry["status"].get("status_str") == "error":
                raise RuntimeError(json.dumps(entry["status"]["messages"])[:2000])
            img = entry["outputs"]["12"]["images"][0]
            break
        time.sleep(1)
    data = urllib.request.urlopen(f"{API}/view?{urllib.parse.urlencode(img)}").read()
    return Image.open(io.BytesIO(data)).convert("RGB")


def make_seamless(img: Image.Image) -> Image.Image:
    # Flatten large-scale shading: divide out a heavy blur, keep the overall mean colour.
    a = np.asarray(img, dtype=np.float32)
    low = np.asarray(img.filter(ImageFilter.GaussianBlur(SIZE / 8)), dtype=np.float32)
    a = np.clip(a / np.maximum(low, 1) * a.mean(axis=(0, 1)), 0, 255)
    # Cross-fade with the half-shifted copy near the edges.
    b = np.roll(a, (SIZE // 2, SIZE // 2), axis=(0, 1))
    t = np.linspace(0, 1, SIZE)
    edge = np.minimum(t, 1 - t) * 2  # 0 at the edges, 1 in the middle
    w = np.clip(np.minimum.outer(edge, edge) * 2.5, 0, 1)
    w = (w * w * (3 - 2 * w))[..., None]
    mean = a.mean(axis=(0, 1))
    out = mean + (a * w + b * (1 - w) - mean) / np.sqrt(w * w + (1 - w) ** 2)
    out = np.clip(out, 0, 255)
    return Image.fromarray(out.astype(np.uint8)).resize((OUT_SIZE, OUT_SIZE), Image.LANCZOS)


def run(name: str, reprocess: bool) -> Path:
    if reprocess:
        src = sorted(COMFY_OUTPUT.glob(f"texture_{name}_*.png"))[-1]
        seed = src.name
        img = make_seamless(Image.open(src).convert("RGB"))
    else:
        seed = random.randint(0, 2**32)
        img = make_seamless(generate(STYLE + SUBJECTS[name], seed, f"texture_{name}"))
    OUT.mkdir(parents=True, exist_ok=True)
    dest = OUT / f"{name}.jpg"
    img.save(dest, quality=88)
    print(f"{name}: seed={seed} -> {dest}")
    return dest


if __name__ == "__main__":
    args = sys.argv[1:]
    reprocess = "--reprocess" in args
    names = [a for a in args if a != "--reprocess"]
    for n in names or list(SUBJECTS):
        run(n, reprocess)
