from pypdf import PdfReader

def get_page_snippet(pdf_path, page_num, start_phrase=None, max_chars=3000):
    reader = PdfReader(pdf_path)
    text = reader.pages[page_num - 1].extract_text() or ""
    if start_phrase and start_phrase.lower() in text.lower():
        idx = text.lower().find(start_phrase.lower())
        return text[max(0, idx - 200): idx + max_chars]
    return text[:max_chars]

outputs = []

# DistServe Figure 6
outputs.append("=== DISTSERVE FIGURE 6 (p.8) ===")
outputs.append(get_page_snippet("paper/literature/distserve.pdf", 8, "Figure 6"))

# Mooncake Figure 1
outputs.append("\n=== MOONCAKE FIGURE 1 (p.2 & p.3) ===")
outputs.append(get_page_snippet("paper/literature/mooncake.pdf", 2, "Figure 1"))
outputs.append(get_page_snippet("paper/literature/mooncake.pdf", 3, "architecture"))

# Splitwise Figure 10
outputs.append("\n=== SPLITWISE FIGURE 10 (p.5 & p.6) ===")
outputs.append(get_page_snippet("paper/literature/splitwise.pdf", 5, "Figure 10"))
outputs.append(get_page_snippet("paper/literature/splitwise.pdf", 6, "Fig. 10"))

# Helix Figure 3
outputs.append("\n=== HELIX FIGURE 3 (p.7 & p.8) ===")
outputs.append(get_page_snippet("paper/literature/helix.pdf", 7, "Fig 3"))

# PipeRAG Figure 1 & 2/3
outputs.append("\n=== PIPERAG (p.2 & p.3) ===")
outputs.append(get_page_snippet("paper/literature/piperag.pdf", 2, "Figure 1"))

# Speculative RAG Figure 1
outputs.append("\n=== SPECULATIVE RAG (p.2) ===")
outputs.append(get_page_snippet("paper/literature/speculativerag.pdf", 2, "Figure 1"))

with open("paper/literature/systems_fig_deepdive.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(outputs))

print("Wrote systems_fig_deepdive.txt successfully.")
