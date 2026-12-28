"""Generate Po Valley skybox panoramas with Flux.2 Klein via a running ComfyUI (localhost:8188).

Usage: python scripts/gen_skyboxes.py [sunny|morning|night|fog ...]
Outputs land in skyboxes/: the PNG is the master (art/sky.py bakes from it), the WebP beside it is what the game loads.
"""
import json, sys, time, urllib.request, urllib.parse, random
from pathlib import Path

from PIL import Image

API = "http://127.0.0.1:8188"
OUT = Path(__file__).resolve().parent.parent / "skyboxes"
W, H = 2048, 1024  # 2:1 equirectangular-style panorama

STYLE = (
    "Stylized 3D animated movie style, Pixar-like CGI render, soft smooth shapes, soft global illumination, "
    "gentle pastel color grading, very simple and minimal, uncluttered, no people, no cars, no roads, no text. "
    "Wide 360 degree equirectangular panorama skybox for a racing game background, flat horizon line exactly at "
    "the vertical middle, the sky is the main subject and fills the upper half, large empty calm areas. "
)
SCENE = (
    "Standing in the very middle of the Po Valley in northern Italy: a perfectly flat empty plain stretching "
    "for tens of kilometers in every direction, the lower half is just soft smooth green and golden field colors "
    "with no detail, on the horizon only a thin low band of a few tiny distant poplar silhouettes. "
    "No hills. Nothing in the foreground. "
)
MOODS = {
    "sunny": "Seen from the middle of the plain the mountains are over 100 km away: just a tiny, very low, barely visible pale hazy sliver of distant Alps along part of the horizon, no taller than the distant trees. Bright sunny summer afternoon, clear cyan-blue sky gradient with only two or three soft puffy "
             "cartoon clouds, warm golden light, slight warm haze near the horizon.",
    "morning": "Seen from the middle of the plain the mountains are over 100 km away: just a tiny, very low, barely visible pale hazy sliver of distant Alps along part of the horizon, no taller than the distant trees. Fresh early summer morning, soft pale blue sky turning to a warm peach-gold glow low on the eastern horizon, "
               "a thin layer of white morning mist lying over the fields, two or three small soft pinkish cartoon clouds.",
    "night": "Seen from the middle of the plain the mountains are over 100 km away: just a tiny, very low, barely visible pale hazy sliver of distant Alps along part of the horizon, no taller than the distant trees. Calm summer night, smooth deep navy-indigo sky gradient with soft stars, a glowing full moon, "
             "a few tiny warm orange village lights on the horizon, fields dark blue.",
    "fog":   "Dense Po Valley winter fog (nebbia): almost everything is a uniform milky grey-white mist, "
             "the horizon dissolves completely, only the faintest ghostly hint of poplar silhouettes, "
             "diffuse flat light, muted desaturated pastel colors, no sun, no mountains.",
}


def workflow(prompt: str, seed: int, prefix: str) -> dict:
    return {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": "flux-2-klein-4b-fp8.safetensors", "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": "qwen_3_4b_fp4_flux2.safetensors", "type": "flux2"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": "flux2-vae.safetensors"}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": prompt}},
        "5": {"class_type": "EmptyFlux2LatentImage", "inputs": {"width": W, "height": H, "batch_size": 1}},
        "6": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "euler"}},
        "7": {"class_type": "Flux2Scheduler", "inputs": {"steps": 4, "width": W, "height": H}},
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


def pack(png: Path) -> Path:
    """The copy the game loads. Below this quality the smooth skies start to break into blocks."""
    webp = png.with_suffix(".webp")
    Image.open(png).convert("RGB").save(webp, quality=100, method=6, use_sharp_yuv=True)
    return webp


def run(name: str) -> Path:
    seed = random.randint(0, 2**32)
    pid = post("/prompt", {"prompt": workflow(STYLE + SCENE + MOODS[name], seed, f"skybox_{name}")})["prompt_id"]
    while True:
        hist = json.load(urllib.request.urlopen(f"{API}/history/{pid}"))
        if pid in hist:
            entry = hist[pid]
            if entry["status"].get("status_str") == "error":
                raise RuntimeError(json.dumps(entry["status"]["messages"])[:2000])
            img = entry["outputs"]["12"]["images"][0]
            break
        time.sleep(1)
    q = urllib.parse.urlencode(img)
    OUT.mkdir(parents=True, exist_ok=True)
    dest = OUT / f"po_valley_{name}_minimal.png"
    dest.write_bytes(urllib.request.urlopen(f"{API}/view?{q}").read())
    pack(dest)
    print(f"{name}: seed={seed} -> {dest}")
    return dest


if __name__ == "__main__":
    for n in sys.argv[1:] or list(MOODS):
        run(n)
