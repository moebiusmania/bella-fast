"""Generate the "zona industriale" loading screen with Flux.2 Klein via a running ComfyUI (localhost:8188).

Existing art is fed in as reference images (the Panda render, the sunny sky panorama, a poplar) so the
loading screen matches the game's look. The centre band is kept empty for the loading bar; no text.

Usage: python scripts/gen_loading.py [count]   (default 1; each run uses a new random seed)
Outputs land in drafts/loading/ as zona_industriale_<seed>.png; the game loads WebP copies from public/loading/
(magick in.png -quality 88 out.webp), listed in src/ui/menu.ts.
"""
import json, sys, time, urllib.request, urllib.parse, random, uuid
from pathlib import Path

API = "http://127.0.0.1:8188"
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "drafts" / "loading"
W, H = 1920, 1088  # ~16:9, multiples of 16
REFS = [ROOT / "drafts/car1_pixar.png", ROOT / "skyboxes/po_valley_sunny_minimal.png", ROOT / "drafts/trees/poplar_1.png"]

PROMPT = (
    "Loading screen illustration for an arcade racing game, wide 16:9. "
    "Stylized 3D animated movie style, Pixar-like CGI render, soft smooth shapes, soft global illumination, "
    "gentle pastel color grading, same look as the reference images. "
    "Scene: a small industrial zone in the flat Po Valley of northern Italy on a bright sunny afternoon, "
    "clear cyan-blue sky with a few soft puffy cartoon clouds like the reference sky. "
    "Along the bottom of the frame: a flat asphalt road with white lane markings, low boxy pastel warehouses "
    "and factory sheds with corrugated metal walls and flat roofs standing in open grass yards, a few tall slim "
    "poplar trees like the reference tree, grass verges. No fences, no gates, no railings. "
    "On the lower left the small white boxy hatchback car from the reference image speeding fast along the road, "
    "low dynamic camera angle, side three-quarter view, headlights on, wheels spinning with radial blur, "
    "strong horizontal motion blur streaks trailing behind the car and on the road surface, a little dust kicked up, "
    "sense of high speed like a racing game action shot. "
    "Composition: all scenery is kept to the bottom third and the far left and right edges; the whole centre "
    "of the image is a large calm empty area of plain soft sky, completely clear, with nothing in it. "
    "Absolutely no text, no letters, no words, no logos, no signs with writing, no watermark, no people."
)


def post(path, data):
    req = urllib.request.Request(API + path, json.dumps(data).encode(), {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req))


def upload(path: Path) -> str:
    """Multipart upload to ComfyUI's input folder; returns the stored name."""
    boundary = uuid.uuid4().hex
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"image\"; filename=\"bf_{path.name}\"\r\n"
            f"Content-Type: image/png\r\n\r\n").encode() + path.read_bytes() + \
           f"\r\n--{boundary}\r\nContent-Disposition: form-data; name=\"overwrite\"\r\n\r\ntrue\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(API + "/upload/image", body, {"Content-Type": f"multipart/form-data; boundary={boundary}"})
    return json.load(urllib.request.urlopen(req))["name"]


def workflow(prompt: str, seed: int, refs: list[str]) -> dict:
    g = {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": "flux-2-klein-4b-fp8.safetensors", "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": "qwen_3_4b_fp4_flux2.safetensors", "type": "flux2"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": "flux2-vae.safetensors"}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": prompt}},
        "5": {"class_type": "EmptyFlux2LatentImage", "inputs": {"width": W, "height": H, "batch_size": 1}},
        "6": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "euler"}},
        "7": {"class_type": "Flux2Scheduler", "inputs": {"steps": 4, "width": W, "height": H}},
        "8": {"class_type": "RandomNoise", "inputs": {"noise_seed": seed}},
    }
    cond = ["4", 0]
    for i, name in enumerate(refs):  # chain one ReferenceLatent per reference image
        b = 100 + 10 * i
        g[str(b)] = {"class_type": "LoadImage", "inputs": {"image": name}}
        g[str(b + 1)] = {"class_type": "ImageScaleToTotalPixels", "inputs": {
            "image": [str(b), 0], "upscale_method": "lanczos", "megapixels": 1.0, "resolution_steps": 16}}
        g[str(b + 2)] = {"class_type": "VAEEncode", "inputs": {"pixels": [str(b + 1), 0], "vae": ["3", 0]}}
        g[str(b + 3)] = {"class_type": "ReferenceLatent", "inputs": {"conditioning": cond, "latent": [str(b + 2), 0]}}
        cond = [str(b + 3), 0]
    g["9"] = {"class_type": "BasicGuider", "inputs": {"model": ["1", 0], "conditioning": cond}}
    g["10"] = {"class_type": "SamplerCustomAdvanced", "inputs": {
        "noise": ["8", 0], "guider": ["9", 0], "sampler": ["6", 0], "sigmas": ["7", 0], "latent_image": ["5", 0]}}
    g["11"] = {"class_type": "VAEDecode", "inputs": {"samples": ["10", 0], "vae": ["3", 0]}}
    g["12"] = {"class_type": "SaveImage", "inputs": {"images": ["11", 0], "filename_prefix": "loading_zona_industriale"}}
    return g


def run(refs: list[str]) -> Path:
    seed = random.randint(0, 2**32)
    pid = post("/prompt", {"prompt": workflow(PROMPT, seed, refs)})["prompt_id"]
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
    dest = OUT / f"zona_industriale_{seed}.png"
    dest.write_bytes(urllib.request.urlopen(f"{API}/view?{urllib.parse.urlencode(img)}").read())
    print(f"seed={seed} -> {dest}")
    return dest


if __name__ == "__main__":
    refs = [upload(p) for p in REFS]
    for _ in range(int(sys.argv[1]) if len(sys.argv) > 1 else 1):
        run(refs)
