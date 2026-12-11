# Systems Literature Analysis: Architecture Diagram Design in Top Venues (OSDI, ISCA, ASPLOS, FAST, MLSys 2024–2026)

**Author:** lit-researcher (Swarm Literature & Systems Architecture Analysis)  
**Date:** 2026-11-24  
**Scope:** Architectural figure conventions, visual signaling, abstraction levels, and bloat elimination based on direct analysis of recent flagship papers:
1. **Mooncake** (FAST / arXiv:2407.00079, 2024–2025) — *A KVCache-centric Disaggregated Architecture for LLM Serving*
2. **DistServe** (OSDI 2024 / arXiv:2401.09670) — *Disaggregating Prefill and Decoding for Goodput-optimized Large Language Model Serving*
3. **Splitwise** (ISCA 2024 / arXiv:2311.18677) — *Efficient Generative LLM Inference Using Phase Splitting*
4. **Helix** (ASPLOS 2025 / arXiv:2406.01566) — *Serving Large Language Models over Heterogeneous GPUs and Network via Max-Flow*
5. **PipeRAG** (KDD 2024 / arXiv:2403.05676) — *Fast Retrieval-Augmented Generation via Algorithm-System Co-design*
6. **Speculative RAG** (ICLR 2025 / arXiv:2407.08223) — *Enhancing Retrieval Augmented Generation through Drafting and Verification*

All source PDFs downloaded to `paper/literature/` for reference.

---

## 1. Executive Summary & Core Takeaway for SPHP Figure 1

Top systems conferences (OSDI, SOSP, ASPLOS, ISCA, EuroSys) enforce a strict separation of concerns in system architecture diagrams:
- **Architecture diagrams depict mechanisms, data/control topologies, and stage boundaries.**
- **Hardware testbed configurations belong in a dedicated Table (e.g. Table 1) or Section III setup text.**
- **Empirical performance numbers (hit rates, decode tok/s) belong in Section IV/V evaluation figures/tables, NOT inside architectural schematic boxes.**

The current SPHP Figure 1 (`paper/figures/fig1_arch.tex`) suffers from **"schematic overload"**:
1. **Machine Header Bloat**: Listing exact CPU part numbers, GPU models, and RAM amounts in machine headers forces sub-5.5pt fonts and crowds the canvas.
2. **Action/Payload Redundancy**: Repeating payload descriptions inside the producing component (e.g. Tantivy box stating *"Dispatches Top-5 Sparse Hint H"* while the outgoing arrow is also labeled *"Early Hint H (104 B)"*).
3. **Empirical Results Hardcoding**: Hardcoding evaluation results inside operational boxes (e.g. *"Spec. Hit Rate h ≈ 0.90"* inside the Verification Barrier, and *"35.3 tok/s"* inside the Decode box and return path).
4. **Arrow Routing Collisions**: The return token stream connects awkwardly into `c_sink.east` rather than routing cleanly along the bottom perimeter into `c_sink.south`.

---

## 2. Cross-Paper Comparative Analysis Matrix

| Dimension | DistServe (OSDI '24) | Splitwise (ISCA '24) | Mooncake (FAST '24/'25) | Helix (ASPLOS '25) | SPHP Fig 1 (Current) | SPHP Fig 1 (Proposed SOTA) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Figure Role** | Fig 6: Runtime System Architecture | Fig 10: High-level System Diagram | Fig 1: Mooncake Architecture; Fig 4: Workflow | Fig 3: System Overview; Fig 4: Topology Graph | Fig 1: SPHP Architecture & Speculative Pipelining | Fig 1: SPHP Architecture & Speculative Pipelining |
| **Machine Headers** | Abstract role: "Prefill Instance", "Decoding Instance" | Abstract pool: "Prompt Pool", "Token Pool", "Mixed Pool" | Functional pool: "Prefill Pool", "Decoding Pool", "KVCache Pool" | Functional tier: "Coordinator", "Compute Node" (Types 1-3) | "Physical Server: Neural Retrieval Host (Node B) Intel i7-10750H, GTX 1660 Ti..." | **Clean Machine Role + Tier**: e.g. "Neural Retrieval Host (Node B) / Datacenter LAN Cluster" |
| **Hardware Specs Placement** | Exclusively in Sec 6.1 & Table 1 | Exclusively in Sec V & Table II | Exclusively in Sec 5 & Table 2 | Exclusively in Sec 6.1 & Table 3 | Cluttered inside machine headers (5.4pt font) | **Moved entirely to Section III-A / Table 1** |
| **Fast vs Standard Path Signaling** | Solid arrows for dataflow; dashed for controller | Solid arrows for KV-transfer; Gantt chart in Fig 11 | Thick solid RDMA arrows for KV-cache; thin for control | Solid for request tensors; dashed for control | Orange dashed (Hint) vs Blue solid (Verified Context) | **Retain Orange (Speculative Fast-Path) vs Blue (Verified Context)** with enhanced visual hierarchy |
| **Payload / Protocol Tags** | "KV Cache Transfer", "Requests" | "KV-cache transfer", "InfiniBand" | "KVCache", "RDMA", "Block IDs" | "Request Tensor", "Output Token" | "Query q", "Early Hint H (104 B)", "Verified Context F (144 B)" | **Keep compact payload tags on arrows ($104$ B, $144$ B)**; remove redundant text inside boxes |
| **Empirical Metrics in Boxes** | None (pure architecture) | None (pure architecture) | None (pure architecture) | None (pure architecture) | Hardcodes "h ≈ 0.90", "35.3 tok/s" inside boxes | **Remove empirical metrics from boxes**; show only logic: $\operatorname{Overlap}(\mathcal{H}, \mathcal{F}) \ge \theta$ |
| **Return Stream Routing** | Returns via controller | Returns via token machine | Handled by continuous batching | Return to coordinator via dedicated edge | Connects awkwardly into `c_sink.east` | **Route around bottom perimeter cleanly into `c_sink.south`** |

---

## 3. Deep-Dive Systems Paper Analysis

### 3.1 DistServe (USENIX OSDI 2024, Figure 6)
- **Granularity & Style**: DistServe's Figure 6 ("DistServe Runtime System Architecture") is a model of OSDI clarity. It separates the global `Controller` from `Prefill Instance` and `Decoding Instance`.
- **Hardware Abstraction**: Inside each instance, it shows identical abstract boxes: `Parallel Runtime`, `LLM Model`, and `GPU`. It does not attempt to specify whether the GPU is an A100 SXM, PCIe, 40GB, or 80GB in the diagram.
- **Signaling**: Arrows show clear directionality: incoming requests arrive from client, are routed to prefill, and a distinct wide arrow marks the inter-instance boundary: *"KV Cache Transfer"*.
- **Takeaway for SPHP**: An architecture diagram should communicate the *runtime execution model*, not an invoice of purchased PC components.

### 3.2 Splitwise (ISCA 2024, Figures 10 & 11)
- **Granularity**: Figure 10 depicts three cluster pools: Prompt Pool, Token Pool, and Mixed Pool, managed by the Cluster-Level Scheduler (CLS) and Machine-Level Scheduler (MLS).
- **Decoupling Timing from Architecture**: Instead of cramming timelines, queuing latencies, or token generation rates into Figure 10, the authors created Figure 11 specifically as a Gantt chart comparing serialized vs layer-by-layer KV-cache transfer.
- **Takeaway for SPHP**: Do not try to make Figure 1 do the job of both an architecture diagram and a latency waterfall chart. Remove throughput numbers ($35.3$ tok/s) and hit rates ($h \approx 0.90$) from Figure 1; they belong in Section IV-C and Section V evaluation figures.

### 3.3 Mooncake (FAST 2024 / 2025, Figures 1 & 4)
- **Granularity**: Figure 1 presents the high-level decoupled architecture: Conductor (Prefill/Balance/Decoding Schedulers) and three disaggregated memory/compute pools (Prefill Pool, KVCache Pool, Decoding Pool).
- **Network Annotation**: It explicitly labels the transport protocol ("RDMA") directly on the interconnect highway without cluttering the node cards.
- **Workflow Representation**: Figure 4 details the step-by-step request workflow (1: KVCache Reuse, 2: Chunk Prefill, 3: KV Transfer, 4: Continuous Batching Decode).
- **Takeaway for SPHP**: Labeling network corridors with the technology and RTT (e.g. `WireGuard WAN (15 ms RTT)` and `Datacenter LAN (<1 ms RTT, 0–80 ms netem)`) is standard and effective in disaggregated systems papers, but should remain in the corridor/gap, not inside the server headers.

### 3.4 Helix (ASPLOS 2025, Figures 3 & 4)
- **Handling Heterogeneity**: Helix explicitly tackles heterogeneous GPUs across networks. Yet, in Figure 3, it abstracts GPU nodes as `Type-1`, `Type-2`, `Type-3 Model Layer` and `Compute Node`, using color-coded layer slices.
- **Hardware Details**: Machine specifications (RTX 4090, RTX 3090, V100, T4, PCIe bandwidths) are presented in a comprehensive table (Table 3), keeping Figure 3 clean and mathematically rigorous.
- **Takeaway for SPHP**: The heterogeneity of Node A (High-VRAM GPU generator), Node B (Mid-VRAM GPU dense retriever), and Node C (CPU edge gateway) should be signaled by **functional role and memory tier**, not by consumer product brand strings.

### 3.5 PipeRAG (KDD 2024, Figures 1 & 3) & Speculative RAG (ICLR 2025, Figure 1)
- **Pipelining & Speculation**: PipeRAG illustrates pipeline parallelism across retrieval and generation subsystems. Speculative RAG contrasts standard RAG against draft-and-verify RAG using compact notation ($Q, \delta_i, \alpha_i, \beta_i$).
- **Takeaway for SPHP**: Use standardized mathematical notation on dataflow arrows ($q$, provisional hint $\mathcal{H}$, verified ranking $\mathcal{F}$, threshold $\theta$). This aligns Figure 1 directly with Section III and Section IV equations.

---

## 4. Concrete Recommendations for SPHP Figure 1 Redesign

### Recommendation 1: Eliminate Machine Header Bloat
- **Current Node C Header**:
  - Title: `Edge Gateway (Node C)`
  - Subtitle: `Intel Core i7 · 16 GB RAM · Remote Site`
- **Current Node B Header**:
  - Title: `Physical Server: Neural Retrieval Host (Node B)`
  - Subtitle: `Intel Core i7-10750H · GTX 1660 Ti (6 GB) · 24 GB RAM · LAN Cluster`
- **Current Node A Header**:
  - Title: `Physical Server: LLM Generation Host (Node A)`
  - Subtitle: `AMD Ryzen 7 7700 · RTX 3090 (24 GB) · 32 GB RAM · LAN Cluster`
- **Recommended SOTA Redesign**:
  - Drop the wordy prefix `"Physical Server:"` (already evident from visual enclosure).
  - Move exact CPU, GPU, RAM part numbers to Table 1 / Section III-A.
  - Replace subtitles with clean systems tier roles:
    - Node C: **Edge Ingress Gateway (Node C)** | Subtitle: *Edge Tier · Remote Client Site*
    - Node B: **Neural Retrieval Host (Node B)** | Subtitle: *Datacenter LAN Cluster · Vector Tier*
    - Node A: **LLM Generation Host (Node A)** | Subtitle: *Datacenter LAN Cluster · Accelerator Tier*
  - **Benefit**: Reclaims vertical space, eliminates 5.4pt micro-text, improves readability to 7pt bold and 6pt subtitle.

### Recommendation 2: Strip Redundant Box Text & Hardcoded Empirical Metrics
- **Node C**:
  - `c_ingress`: Replace `"HTTP SSE Endpoint · Query Parse (q)"` with `"Client Ingress Gateway"` / `"HTTP SSE & Query Parsing ($q$)"`.
  - `c_bm25`: Delete `"Dispatches Top-5 Sparse Hint H"` (redundant with Arrow 2). Keep `"Tantivy BM25 Lexical Index"` / `"$8.84\,\mathrm{M}$ Passages"`.
  - `c_sink`: Replace `"Response Sink"` / `"Continuous SSE Token Stream to Client"` with `"Client Egress Sink"` / `"Continuous Token Streaming"`.
- **Node B**:
  - `b_dense`: `"Dense Encoder (BGE-M3)"` / `"$1024$-dim Embeddings"`.
  - `b_vector`: `"Vector Index (Qdrant HNSW)"` / `"$8.84\,\mathrm{M}$ Vectors"`.
  - `b_rrf`: Delete `"Verified Top-10 Candidate Set F"` (redundant with Arrow 3). Keep `"Rank Fusion (RRF)"` / `"Reciprocal Rank ($k=60$)"`.
- **Node A**:
  - `a_hydrate`: `"Passage Hydration"` / `"SQLite In-Memory Store ($O(1)$)"`.
  - `a_prefill`: Keep highlighted orange card: `"Speculative Prefill (vLLM)"` / `"[Fast Path on Hint $\mathcal{H}$]"`.
  - `a_verify`: Delete `"Spec. Hit Rate h ≈ 0.90"` (belongs in paper evaluation). Keep `"Verification Barrier"` / `"Test: $\operatorname{Overlap}(\mathcal{H}, \mathcal{F}) \ge \theta$"`.
  - `a_decode`: Delete `"35.3 tok/s"`. Keep `"Autoregressive Decode"` / `"Qwen-27B (W4A16 Quantized)"`.

### Recommendation 3: Fix Arrow Routing & Physical Clearances
- **Return Token Stream (Flow 4)**:
  - *Current flaw*: Currently connects into `c_sink.east` `(a_decode.south) -- ++(0, -0.65) -| (c_sink.east)`. This causes the long horizontal line to cross the network corridor at $y=0.25$ and enter the side of Node C, crowding the gap between Node C and Node A.
  - *SOTA Solution*: Route from `a_decode.south` along the bottom gutter, turning up into `c_sink.south`:
    `(a_decode.south) -- ++(0, -0.70) -| (c_sink.south)` with pill `"Token Stream Return (Link C)"` centered at $x=8.5, y=-0.15$. This cleanly separates the forward data paths from the return path.
- **Verified Context $\mathcal{F}$ (Flow 3)**:
  - Perfectly aligned direct vertical arrow across the LAN boundary from `b_rrf.south` to `a_verify.north` with pill `Verified Context $\mathcal{F}$ ($144$\,B)`. Maintain clear clearance from the Node A chassis header.
- **Early Hint $\mathcal{H}$ (Flow 2)**:
  - Prominent high-contrast orange dashed highway: `(c_bm25.east) -- ++(1.10, 0) |- (a_hydrate.west)`. The pill should read: `Early Hint $\mathcal{H}$ ($104$\,B · Fast Path over Link C)`.

### Recommendation 4: Visual Contrast & IEEE Compliance
- Ensure CVD (Color Vision Deficiency) safety: Orange (`#C2410C` / `#D97706`) and Blue (`#1D4ED8`) form a high-contrast palette fully compliant with IEEE visualization standards.
- Maintain consistent card corner radiuses (2pt-3pt) and line widths ($0.75$pt for data paths, $0.95$pt for speculative path).
- Minimum font size: strictly $\ge 5.8$pt (body) and $\ge 6.8$pt (titles), ensuring legibility in print and on 100% zoom screens.

---
*Report generated and validated by lit-researcher against OSDI/ISCA/ASPLOS/MLSys literature.*
