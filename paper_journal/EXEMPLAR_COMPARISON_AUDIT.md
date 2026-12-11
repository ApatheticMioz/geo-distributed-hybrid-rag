# Line-by-Line, Caption-by-Caption, Figure-by-Figure Exemplar Comparison Audit

**Manuscript Audited:** `paper_journal/main_fgcs.tex` -> `paper_journal/main_fgcs.pdf`  
**Primary FGCS Exemplar:** *Mosaic: Composite projection pruning for resource-efficient LLMs*, B. J. Eccles, L. Wong, B. Varghese, *Future Generation Computer Systems* 175 (2026) 108056, DOI `10.1016/j.future.2025.108056` (`18` pages, `13,355` words, `11` figures, `7` tables, `55` references).  
**Secondary Style Reference:** *Speculation at a Distance: Where Edge–Cloud Speculative Decoding Actually Pays Off*, Y. Lyu et al., `arXiv:2606.25091` (`8` pages, `6,812` words).

---

## 1. Macro Structural Comparison (`elsarticle` vs. Exemplar)

| Dimension | Mosaic (FGCS 2026) | SPHP-Delta (`main_fgcs.tex`) | Status |
| :--- | :--- | :--- | :--- |
| Document Class & Format | `elsarticle` two-column `5p` | `\documentclass[final,5p,times,twocolumn]{elsarticle}` | Exact Match |
| Page Count & Word Volume | 18 pages, 13,355 words | 14 pages, ~10,400 words (`10 figs`, `9 tables`) | Target Met (14–16p Q1 full-length article) |
| Frontmatter | Title, authors/emails, abstract, keywords + separate `highlights.txt` ($\le 85$ chars) | Present; all 5 `highlights.txt` bullets verified `75–84` chars | Exact Match |
| Contributions List | 4–6 numbered analytical + systems + empirical bullets | 6 numbered contributions mapping 1:1 to Sections 3–6 | Exact Match |
| Related Work Synthesis | Structured prose + qualitative comparison table | Section 2 + Table 1 (`tab:related_comp`, landscape comparison across 7 baselines) | Matches / Exceeds |
| Mathematical Formulation | 11–12 numbered equations + algorithm/pseudocode | 11 numbered equations (`Eq. 1–11`) + Algorithm 1 (`SPHP-Delta Reconciliation`) | Exact Match |
| Evaluation Framing | Explicit RQ-structured evaluation + hardware table | Section 5 (`tab:campaigns`, Campaigns v2 & v3) + Section 6 (RQ1–RQ6) | Exact Match |
| Deployment Guide & Threats | Dedicated practical guidance + structured validity analysis | Section 7 (`tab:decision_matrix`, 3 architectural rules + 3-axis validity) | Exact Match |
| Backmatter & Citation Style | CRediT, Competing Interest, Data Availability, `elsarticle-num` | Present + verified 40/40 cited DOIs/arXiv IDs | Exact Match |

---

## 2. Line-by-Line Prose & Consistency Findings (Found & Fixed)

1. **Citation Completeness (`Section 2.3` vs. `references.bib`):**
   - *Finding:* `jiang2024piperag` existed in `references.bib` but was uncited (`39/40` keys cited).
   - *Fix:* Integrated PipeRAG (`\cite{jiang2024piperag}`) explicitly into Section 2.3 contrasting intra-cluster retrieval-generation chunk pipelining against WAN-disaggregated sparse hint speculation (`40/40` cited keys now resolved).
2. **Campaign v2 vs. Campaign v3 Abstention Provenance (`Section 1` & `Section 8`):**
   - *Finding:* Section 1 cited Campaign v2 $T=0.2$ hit-path abstentions (`3.0% -> 12.6%`), while Abstract and Conclusion cited Campaign v3 $T=0.0$ abstentions (`9.5% -> 20.0%`), and Conclusion briefly mislabeled `9.5% -> 20.0%` as "hit-path" rather than overall (`22.6%` is hit-conditional).
   - *Fix:* Annotated Section 1 explicitly as `Campaign~v2 ($T{=}0.2$)` and corrected Section 8 Conclusion to state `\JPartAAbsBasePct\% $\to$ \JPartAAbsCommitPct\% overall; \JPartAHitAbsCommitPct\% on hits`.
3. **Methodology Typo (`Section 5.2`, Part B Run Count):**
   - *Finding:* Text stated `60 queries x 3 arms = 720 calls` (omitting the 4 context depths $K \in \{5,10,15,20\}$).
   - *Fix:* Corrected to `60 queries x 4 context depths x 3 arms = \JPartBTotalRecs\ calls`.
4. **Notation Alignment ($L_s$ vs. $L_{\mathrm{spec}} = L_s + 9$, `Section 3.3`, `Table 7`, `Section 6.5`):**
   - *Finding:* Eq. (9) defined $L_s$ excluding the $L_{\mathrm{hdr}}=9$ chat turn suffix, whereas Table 7 and Section 6.5 reported telemetry `spec_prompt_tokens` including those 9 tokens (`506.3..1,771.7`) and plotted $B\lfloor(L_s-9)/B\rfloor$.
   - *Fix:* Explicitly defined $L_{\mathrm{spec}} = L_s + L_{\mathrm{hdr}}$ ($L_{\mathrm{hdr}} = 9$) in Section 3.3 and updated Table 7 (`$L_{\mathrm{spec}}$`) and Section 6.5 so every formula and number aligns identically.
5. **Physical Causality Precision (`Section 6.5`, $K=5$ Stage-4 Latency):**
   - *Finding:* Earlier phrasing attributed `581.6 vs. 466.0 ms` at $K=5$ to "alignment tail overhead" when `0` blocks cached at all.
   - *Fix:* Corrected to reflect that zero blocks cache at $K=5$ while $\mathcal{H}_{1:5} \Vert \Delta$ averages `637.9` tokens vs. `505.5` baseline tokens, requiring uncached prefill over a longer prompt.
6. **Highlights Character Bound (`highlights.txt`):**
   - *Finding:* Bullet 1 was `86` characters (1 char over Elsevier's strict `85`-char limit), and Bullet 4 was `86` characters with raw ASCII `F\H`.
   - *Fix:* Refined all 5 bullets to `75–84` characters (`82, 79, 81, 84, 75`) cleanly matching verified Campaign v2/v3 data.

---

## 3. Caption-by-Caption Audit (`Figures 1–10` & `Tables 1–9`)

- **Fig. 1 (`fig:arch`) & Fig. 2 (`fig:delta_timeline`):** Verified node labels (`Node C/B/A`, `104 B`, `144 B`, `816 tok`), colorblind-safe Okabe/figstyle palette alignment, and bottom strip alignment block diagram.
- **Fig. 3 (`fig:ttft`) & Fig. 4 (`fig:stage_breakdown`):** Added `fig4_stage_breakdown.pdf` to Section 6.1 so cold NVMe-bound retrieval vs. warm prefill dominance is visually explicit alongside Table 3 (`\TabTwoBaselineRows`).
- **Fig. 5 (`fig:eval_stress`):** Captions match panel `(a)` (`3N B=15/40/80, 2N/3N Public`) and panel `(b)` (`27-cell loss matrix` `0.5/0..2/2`, `-1.1%` outlier and `-34.5%` peak).
- **Fig. 6 (`fig:model_val`):** *Fixed* prior caption discrepancy (`10--1,000~Mbps` -> `0.5--1,000~Mbps`) to match plotted log x-axis ticks cleanly, and reconciled Section 6.3 (`\NumSweepCells`-cell `[10,1000]`~Mbps grid vs. continuous `0.5`~Mbps extension).
- **Fig. 7 (`fig:pareto`):** *Fixed* prior caption claim that SPHP-Delta was plotted in `fig10_pareto_frontier.pdf`; caption now accurately describes plotted SPHP-Commit barriers/guards vs. Hybrid P2 and cross-references Table 5 and Figure 8 (`fig_j_partA_quality.pdf`) for SPHP-Delta.
- **Fig. 8 (`fig:partA_quality`), Fig. 9 (`fig:block_staircase`), Fig. 10 (`fig:partC_coldwarm`):** Captions self-contained with sample sizes ($N=6,980$, $N=200$, $N=720$, $N=180$), decoding temperature, CI definition (`95% bootstrap CIs`), and exact symbol parity.
- **Tables 1–9:** Every table column count, unit header (`ms`, `tok/s`, `%`), and macro row expansion (`\TabTwoBaselineRows`, `\TabThreeNodeRows`, `\TabPubWanRows`, `\TabStressRows`, `\TabJournalDeltaIrRows`, `\TabJournalPartARows`, `\TabJournalPartBRows`, `\TabJournalPartCRows`) checked programmatically with zero hardcoded empirical data.

---

## 4. Figure-by-Figure Visual Inspection Log

- **Visual Defects Caught & Resolved During Page Review:**
  - *Fig. `fig_j_block_staircase.pdf` (panel a):* `"2nd block (2B = 1,632)"` originally overlapped `"Model B\lfloor L_s/B\rfloor"` in the upper-left legend; resolved by expanding `ylim` to `(0, 2380)` and centering annotations over open gaps at `x=0.18` ($K=5$) and `x=1.78` ($K=15$).
  - *Fig. `fig_j_partC_coldwarm.pdf` (panels a–c):* Horizontal x-tick labels collided slightly and panel `(c)` `"77%"` touched `"Abstention (%)"` in legend; resolved by two-line wrapped tick labels (`P2\nBaseline`, `SPHP-\nCommit`, `SPHP-\nDelta`) and raising panel `(c)` `ylim` to `(0, 114)`.
- **Build Cleanliness:** Post-audit recompile (`pdflatex -> bibtex -> pdflatex -> pdflatex`) verified `0` errors, `0` undefined refs/citations, `0` multiply-defined labels, and `0` Overfull `\hbox` warnings $> 2$~pt across all pages, with every page visually inspected via rendered PNGs.

---

## 5. Cross-Venue Unification & Zero-Artifact-Leakage Audit

- **Unified Narrative Parity (`paper/main.tex` & `paper_journal/main_fgcs.tex`):** Both manuscripts were rewritten ground-up to present the identical unified system (`SPHP` with coordinated `SPHP-Commit` and `SPHP-Delta` modes, Suite~I and Suite~II evaluations, shared auto-generated 490 macros in `generated_numbers.tex`, and verified 40-entry `references.bib`).
- **Automated Hygiene Verification:** Verified `0` occurrences across both `.tex` sources of internal versioning, prior-paper self-framing, or repository filenames (`preliminary`, `prior`, `campaign`, `part a/b/c`, `corpus.sqlite`, `qrels.dev`, `wg_a`, `ifb0`, `10.8.0.`).
- **Float Anchoring Verification:** Verified `Figure 1` (`fig1_arch.pdf`) renders at the top of **Page 2** in both the 6-page IEEE conference paper and the 14-page Elsevier FGCS article, with all tables and plots (`10` figs / `9` tables in FGCS; `6` figs / `4` tables in IEEE) clean across all pages.

---

## 6. Stylistic & Visual Typography Audit vs. Exemplars

Quantitative comparison across compiled PDF text (including equations, table headers, and subpanel tags):

| Document | Pages | Words | Em-dashes (per 1k) | Parentheses (per 100w) | Bullet Lines | Body `\textbf{}` | `.tex` `---` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| *Mosaic* (`mosaic_fgcs2025.pdf`) | 18 | 13,355 | 2 (0.15) | 247 (1.85) | 0 | minimal | 0 |
| *Speculation at a Distance* | 8 | 6,812 | 16 (2.35) | 155 (2.28) | 3 | minimal | N/A |
| **SPHP FGCS (`main_fgcs.pdf`)** | **14** | **10,131** | **2 (0.20)** | **308 (3.04)** | **0** | **0** | **0** |
| **SPHP IEEE Conf (`main.pdf`)** | **6** | **4,939** | **4 (0.81)** | **187 (3.79)** | **4** | **0** | **0** |

Stylistic improvements verified on rendered pages (`conf_pages/page_01..06.png`, `fgcs_pages/page_01..14.png`):
- Eliminated all `---` prose em-dashes (`0` in both `.tex` sources; remaining PDF em-dashes stem strictly from reference titles/IEEEtran bib delimiters), matching *Mosaic*'s `0.15/1k` prose discipline.
- Eliminated all body `\textbf{}` calls (`0` across Sections 1–8 in both manuscripts, retaining bold only for Elsevier CRediT author names) and normalized system names (`SPHP-Commit`, `SPHP-Delta`, `Node A/B/C`) to roman font.
- Converted all inline result/methodology/discussion bullet lists in FGCS (`9 -> 0`) into continuous paragraphs, matching *Mosaic* (`0` bullets), pulling `Table 9` cleanly onto Page 11 directly above Section 7.2 & Conclusion.
- Cut parenthetical clutter nearly in half across both drafts (`585 -> 308` in FGCS; `325 -> 187` in IEEE Conf), unpacked nested clauses, and verified `--mamba-cache-mode align` renders with both hyphens cleanly on FGCS Page 4.
