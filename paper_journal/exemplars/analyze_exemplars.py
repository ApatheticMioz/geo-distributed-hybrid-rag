#!/usr/bin/env python3
"""Deconstruct downloaded FGCS and edge-LLM exemplar PDFs into a structural blueprint."""
from __future__ import annotations

import json
from pathlib import Path
import re
import sys


EXEMPLARS_DIR = Path(__file__).resolve().parent


def extract_pdf_text(pdf_path: Path) -> list[str]:
    try:
        import fitz  # PyMuPDF
        doc = fitz.open(pdf_path)
        return [page.get_text("text") for page in doc]
    except ImportError:
        import pypdf
        reader = pypdf.PdfReader(str(pdf_path))
        return [page.extract_text() or "" for page in reader.pages]


def analyze_paper(pdf_path: Path) -> dict:
    pages = extract_pdf_text(pdf_path)
    full = "\n".join(pages)
    lines = [ln.strip() for ln in full.splitlines() if ln.strip()]

    # Capture section headings
    headings = []
    for ln in lines:
        if re.match(r"^(?:\d+(?:\.\d+)*\.?\s+[A-Z][A-Za-z0-9 ,:\-()/]{3,80}|(?:Abstract|Highlights|Keywords|Introduction|Conclusion|Conclusions|References|Acknowledgments?|CRediT.*|Data [Aa]vailability))$", ln):
            headings.append(ln)

    # Capture figure & table captions
    fig_captions = []
    tab_captions = []
    for i, ln in enumerate(lines):
        if re.match(r"^(?:Fig\.|Figure)\s*\d+[\.:]", ln):
            cap = ln
            for j in range(i + 1, min(i + 6, len(lines))):
                if re.match(r"^(?:Fig\.|Figure|Table|\d+\.)", lines[j]) or len(cap) > 380:
                    break
                cap += " " + lines[j]
            fig_captions.append(cap.strip())
        elif re.match(r"^Table\s*\d+[\.:]", ln):
            cap = ln
            for j in range(i + 1, min(i + 5, len(lines))):
                if re.match(r"^(?:Fig\.|Figure|Table|\d+\.)", lines[j]) or len(cap) > 340:
                    break
                cap += " " + lines[j]
            tab_captions.append(cap.strip())

    # Count references
    ref_matches = re.findall(r"^\[\d+\]", full, flags=re.M)
    words = len(full.split())

    return {
        "file": pdf_path.name,
        "pages": len(pages),
        "total_words": words,
        "headings_sample": headings[:40],
        "n_figure_captions": len(fig_captions),
        "figure_captions": fig_captions[:20],
        "n_table_captions": len(tab_captions),
        "table_captions": tab_captions[:20],
        "n_numbered_refs": len(ref_matches),
        "first_page_snippet": "\n".join(pages[0].splitlines()[:45]) if pages else "",
    }


def main() -> int:
    pdfs = sorted(EXEMPLARS_DIR.glob("*.pdf"))
    reports = []
    md_lines = ["# FGCS & Edge-KV Exemplar Deconstruction Blueprint\n"]

    for p in pdfs:
        info = analyze_paper(p)
        reports.append(info)
        md_lines.append(f"## {info['file']} ({info['pages']} pages, ~{info['total_words']} words, {info['n_numbered_refs']} refs)\n")
        md_lines.append("### Section Structure\n")
        for h in info["headings_sample"]:
            md_lines.append(f"- `{h}`\n")
        md_lines.append(f"\n### Figure Captions ({info['n_figure_captions']})\n")
        for c in info["figure_captions"]:
            md_lines.append(f"- {c}\n")
        md_lines.append(f"\n### Table Captions ({info['n_table_captions']})\n")
        for c in info["table_captions"]:
            md_lines.append(f"- {c}\n")
        md_lines.append("\n### Page 1 Opening Snippet\n```\n" + info["first_page_snippet"] + "\n```\n\n")

    out_json = EXEMPLARS_DIR / "exemplar_blueprint.json"
    out_md = EXEMPLARS_DIR / "exemplar_blueprint.md"
    out_json.write_text(json.dumps(reports, indent=2, ensure_ascii=False), encoding="utf-8")
    out_md.write_text("".join(md_lines), encoding="utf-8")
    print(f"Wrote {out_md} and {out_json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
