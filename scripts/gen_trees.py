"""Generate Po Valley tree concept art with Flux.2 Klein via a running ComfyUI (localhost:8188).

Each image is one isolated tree on a plain background, so it can feed an image-to-3D tool.

Usage: python scripts/gen_trees.py [poplar|plane|willow ...] [-n VARIANTS]
Outputs land in drafts/trees/.
"""
import argparse, json, time, urllib.request, urllib.parse, random
from pathlib import Path

API = "http://127.0.0.1:8188"
OUT = Path(__file__).resolve().parent.parent / "drafts" / "trees"
W, H = 1024, 1024

STYLE = (
    "Stylized 3D animated movie style, Pixar-like CGI render of a single game asset, soft smooth chunky shapes, "
    "foliage as a few big soft rounded leaf clumps instead of individual leaves, simple readable silhouette, "
    "soft global illumination, warm bright summer afternoon light, gentle saturated pastel colors. "
    "One whole tree, fully visible from the base of the trunk to the top of the crown, centered, "
    "three-quarter view from slightly above eye level, standing on a tiny patch of grass, "
    "isolated on a plain flat light grey studio background, no shadows on the background, "
    "no other objects, no people, no text. "
)
TREES = {
    "poplar": "A Lombardy poplar (pioppo cipressino) typical of the Po Valley in northern Italy: an extremely tall, "
              "thin, upright columnar tree, the crown is a single slim vertical spindle about five times taller "
              "than it is wide, the same narrow width from near the bottom to a pointed top, branches growing "
              "straight upwards hugging the trunk, never wide or bushy at the bottom, short visible slender pale "
              "grey trunk, fresh bright green foliage with a slight silvery shimmer.",
    "plane": "A big old plane tree (platano) like the ones lining country roads in the Po Valley in northern Italy: "
             "a broad rounded umbrella-shaped crown of lush green foliage, thick short trunk with the typical "
             "camouflage patchwork bark of cream, olive and grey patches.",
    "willow": "A weeping willow (salice piangente) growing by a ditch in the Po Valley in northern Italy: "
              "a soft dome crown with long flowing curtains of pale yellow-green drooping branches reaching "
              "almost to the ground, short gnarled brown-grey trunk.",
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


def run(name: str, variant: int) -> Path:
    seed = random.randint(0, 2**32)
    pid = post("/prompt", {"prompt": workflow(STYLE + TREES[name], seed, f"tree_{name}")})["prompt_id"]
    while True:
        hist = json.load(urllib.request.urlopen(f"{API}/history/{pid}"))
        if pid in hist:
            entry = hist[pid]
            if entry["status"].get("status_str") == "error":
                raise RuntimeError(json.dumps(entry["status"]["messages"])[:2000])
            img = entry["outputs"]["12"]["images"][0]
            break
        time.sleep(1)
    OUT.mkdir(parents=True, exist_ok=True)
    dest = OUT / f"{name}_{variant}.png"
    dest.write_bytes(urllib.request.urlopen(f"{API}/view?{urllib.parse.urlencode(img)}").read())
    print(f"{name} #{variant}: seed={seed} -> {dest}")
    return dest


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("trees", nargs="*", help=f"any of {list(TREES)} (default: all)")
    ap.add_argument("-n", type=int, default=2, help="variants per tree")
    args = ap.parse_args()
    for t in args.trees or list(TREES):
        for v in range(1, args.n + 1):
            run(t, v)
