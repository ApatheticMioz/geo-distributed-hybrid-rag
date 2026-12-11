import os
import re
from pypdf import PdfReader

lit_dir = "paper/literature"
papers = [
    "mooncake.pdf",
    "distserve.pdf",
    "splitwise.pdf",
    "helix.pdf",
    "piperag.pdf",
    "speculativerag.pdf",
]

report_lines = []

for p in papers:
    path = os.path.join(lit_dir, p)
    if not os.path.exists(path):
        continue
    reader = PdfReader(path)
    num_pages = len(reader.pages)
    text = ""
    # read first 5 pages for intro/overview/fig1/fig2
    pages_to_read = min(6, num_pages)
    page_texts = [reader.pages[i].extract_text() or "" for i in range(pages_to_read)]
    full_first_pages = "\n---PAGE BREAK---\n".join(page_texts)

    # also search all pages for Figure 1 caption
    fig_captions = []
    table_captions = []
    for idx, page in enumerate(reader.pages):
        p_text = page.extract_text() or ""
        # search for Figure / Fig.
        matches = re.findall(r"(?:Figure|Fig\.)\s*(\d+)[:\.\s]+([^\n]+(?:\n[^\n]+){1,4})", p_text, re.IGNORECASE)
        for m in matches:
            fig_captions.append((f"p.{idx+1}", f"Fig {m[0]}", m[1].strip()[:200]))
        t_matches = re.findall(r"(?:Table)\s*(\d+)[:\.\s]+([^\n]+(?:\n[^\n]+){1,3})", p_text, re.IGNORECASE)
        for tm in t_matches:
            table_captions.append((f"p.{idx+1}", f"Table {tm[0]}", tm[1].strip()[:150]))

    report_lines.append(f"==================================================")
    report_lines.append(f"PAPER: {p} (Total Pages: {num_pages})")
    report_lines.append(f"==================================================")
    report_lines.append("FIGURE CAPTIONS FOUND:")
    for fc in fig_captions[:10]:
        report_lines.append(f"  [{fc[0]}] {fc[1]}: {fc[2]}")
    report_lines.append("TABLE CAPTIONS FOUND:")
    for tc in table_captions[:5]:
        report_lines.append(f"  [{tc[0]}] {tc[1]}: {tc[2]}")
    report_lines.append("")

out_file = "paper/literature/extracted_captions.txt"
with open(out_file, "w", encoding="utf-8") as f:
    f.write("\n".join(report_lines))

print(f"Extraction complete. Wrote {len(report_lines)} lines to {out_file}")
