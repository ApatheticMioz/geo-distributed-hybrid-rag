import os
import re
from pypdf import PdfReader

lit_dir = "paper/literature"
papers = {
    "mooncake": "mooncake.pdf",
    "distserve": "distserve.pdf",
    "splitwise": "splitwise.pdf",
    "helix": "helix.pdf",
    "piperag": "piperag.pdf",
    "speculativerag": "speculativerag.pdf",
}

results = {}

for name, fname in papers.items():
    path = os.path.join(lit_dir, fname)
    if not os.path.exists(path):
        continue
    reader = PdfReader(path)
    paper_info = {"pages": len(reader.pages), "arch_mentions": [], "captions": []}
    
    for i, page in enumerate(reader.pages):
        text = page.extract_text() or ""
        # Search for Fig/Figure with Architecture or Overview or System
        for m in re.finditer(r"(?:Figure|Fig\.)\s*(\d+)[\.:\s]+([^\n]+(?:\n[^\n]+){1,5})", text, re.IGNORECASE):
            cap_num = m.group(1)
            cap_text = m.group(2).strip()
            if any(k in cap_text.lower() for k in ["arch", "overview", "workflow", "system", "disaggregat", "pipeline", "framework"]):
                paper_info["captions"].append((i+1, f"Fig {cap_num}", cap_text))
        
        # Search for discussion of Figure 1 / architecture
        for line in text.split("\n"):
            if any(k in line.lower() for k in ["figure 1", "fig. 1", "fig 1"]):
                paper_info["arch_mentions"].append((i+1, line.strip()))
                
    results[name] = paper_info

out_path = "paper/literature/arch_analysis_raw.txt"
with open(out_path, "w", encoding="utf-8") as f:
    for name, info in results.items():
        f.write(f"=== {name.upper()} (Pages: {info['pages']}) ===\n")
        f.write("KEY ARCHITECTURE/OVERVIEW CAPTIONS:\n")
        for p, fig, cap in info["captions"]:
            f.write(f"  [Page {p}] {fig}: {cap}\n\n")
        f.write("FIGURE 1 MENTIONS IN BODY TEXT:\n")
        for p, line in info["arch_mentions"][:8]:
            f.write(f"  [Page {p}] {line}\n")
        f.write("\n" + "="*50 + "\n\n")

print("Deep extraction written to", out_path)
