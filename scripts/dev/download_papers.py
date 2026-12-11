import os
import time
import urllib.request

papers = {
    "mooncake": "https://arxiv.org/pdf/2407.00079.pdf",
    "distserve": "https://arxiv.org/pdf/2401.09670.pdf",
    "splitwise": "https://arxiv.org/pdf/2311.18677.pdf",
    "helix": "https://arxiv.org/pdf/2406.01566.pdf",
    "piperag": "https://arxiv.org/pdf/2403.05676.pdf",
}

out_dir = "paper/literature"
os.makedirs(out_dir, exist_ok=True)

headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}

for name, url in papers.items():
    dest = os.path.join(out_dir, f"{name}.pdf")
    if os.path.exists(dest) and os.path.getsize(dest) > 10000:
        print(f"{dest} already exists ({os.path.getsize(dest)} bytes). Skipping.")
        continue
    print(f"Downloading {name} from {url}...")
    try:
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=30) as resp, open(dest, "wb") as out:
            out.write(resp.read())
        print(f"Saved {dest} ({os.path.getsize(dest)} bytes)")
    except Exception as e:
        print(f"Error {name}: {e}")
    time.sleep(1)

print("All downloads finished.")
