# FGCS & Edge-KV Exemplar Deconstruction Blueprint
## edgefirst_llm2025.pdf (6 pages, ~4654 words, 24 refs)
### Section Structure

### Figure Captions (4)
- Fig. 1: Top: Timeline of sub-4B SLMs designed for on-device deployments. Only the smallest version per model family is shown. Bottom: Average network latency to cloud-based LLM services (ChatGPT, Claude, Perplexity) from various global regions. Error bars indicate variability. demands without requiring user intervention, simplifying end-
- Fig. 2: Pass@1 accuracy of LMs with varying parameter sizes on OpenAI gsm8k. Blue bars indicate general-purpose models; the red bar (m-1.5) shows a 1.5B fine-tuned model, highlighting accuracy gains from specialization. Lastly, recent examples of prolonged service downtime [12] for popular LLM services highlight another critical limitation
- Fig. 3: Top: Token generation speed (bars) and time-to-first-token (dots) on Jetson Nano (blue) and AGX (orange). The red dashed line marks human reading speed. Bottom: Power (dots) and energy per query (bars) on Nano and AGX. 32B, and 72B. We evaluated the performance of the model by comparing the model response to the correct answer. In Figure 2, the x-axis represents the number of parameters
- Fig. 4: Performance comparison of device selection strategies under steady and bursty workloads with the sliding window rate- limiting approach. (Left) Number of requests processed and rejected. (Middle) Tokens redirected to the cloud and associated costs. (Right) Device utilization under bursty workloads, comparing the Random and Load-Aware strategies. Random. In bursty workloads, the Load-Aware leads to the

### Table Captions (0)

### Page 1 Opening Snippet
```
arXiv:2505.16508v2  [cs.DC]  29 May 2025
Edge-First Language Model Inference:
Models, Metrics, and Tradeoffs
SiYoung Jang
Nokia Bell Labs
Cambridge, United Kingdom
siyoung.jang@nokia-bell-labs.com
Roberto Morabito
EURECOM
Biot, France
roberto.morabito@eurecom.fr
Abstract—The widespread adoption of Language Models
(LMs) across industries is driving interest in deploying these
services across the computing continuum, from the cloud to the
network edge. This shift aims to reduce costs, lower latency,
and improve reliability and privacy. Small Language Models
(SLMs), enabled by advances in model compression, are central
to this shift, offering a path to on-device inference on resource-
constrained edge platforms. This work examines the interplay
between edge and cloud deployments, starting from detailed
benchmarking of SLM capabilities on single edge devices, and
extending to distributed edge clusters. We identify scenarios
where edge inference offers comparable performance with lower
costs, and others where cloud fallback becomes essential due to
limits in scalability or model capacity. Rather than proposing a
one-size-fits-all solution, we present platform-level comparisons
and design insights for building efficient, adaptive LM inference
systems across heterogeneous environments.
Index Terms—Edge Computing, Language Model Inference,
Small Language Models (SLMs), Distributed AI, Performance-
Cost Tradeoffs.
I. INTRODUCTION
In recent years, Large Language Models (LLMs) have
demonstrated remarkable capabilities in handling a wide ar-
ray of language comprehension tasks, including answering
complex queries, arithmetic reasoning, contextual understand-
ing, sentiment analysis, text categorization, factual retrieval,
and code generation. These models have revolutionized nu-
merous applications by showcasing unprecedented accuracy
and contextual awareness in natural language processing
(NLP) tasks. However, their computational intensity—driven
by self-attention mechanisms and large-scale training require-
ments—makes them best suited for cloud-hosted deployment,
where storage, compute, and scalability are readily available.
Despite their success, cloud-based LLMs come with signif-
```

## edgeflow_kv2026.pdf (11 pages, ~9410 words, 50 refs)
### Section Structure
- `1 Transform problem P1 into problem P3 only regarding`
- `2 Obtain model partition point Pk the migration time`
- `3 Construct a relaxation of the P3 problem, called P3-R,`
- `26.9 TFLOPS`
- `26 TFLOPS`
- `35.58 TFLOPS`
- `82.58 TFLOPS`
- `91.06 TFLOPS`

### Figure Captions (10)
- Fig. 1. CEC-enabled distributed LLM inference. Each edge server in different regions holds a LLM shard and its associated KV cache to perform collaborative inference. KV cache migration is essential when hosting servers are overloaded or plan to exit the edge network. in Fig. 1, CEC-enable distributed LLM inference involves
- Fig. 2. Transformer architecture and KV cache. • After proving the superiority of our scheme, we formulate the optimization problem of multi-node hybrid KV cache migration, to minimize the migration time for quick system recovery. An efficient and effective algorithm is designed based on the LP-relaxation and bipartite graph
- Fig. 3. Workflow of EdgeFlow. where W k j and W v j are the linear projection parameters of layer j, and Hi j is the input activations of layer j, Ki
- Fig. 4. Hybrid KV Cache migration mechanism. T comp ACT is a constant value. It indicates that all the activations should be transmitted first, as Ta is the end time to transmit the activations of the last act-layer. □
- Fig. 5. Testbed of geo-distributed heterogeneous GPUs. TABLE II SPECIFICATIONS OF HETEROGENEOUS DEVICES Device Memory Budget AI Performance
- Fig. 6. KV cache migration time under varying bandwidth. 32 64 128 256 512
- Fig. 7. KV cache migration time under varying token length. to minimize migration time. Compared to EdgeFlow-G, Edge- Flow avoid randomly traget nodes selection to yield optimized decision. For LLama3.1-70B, EdgeFlow achieves 40%, 18%, and 26.4% less migration time than baseline methods (i.e., DKV, ACT, and EdgeFlow-G) when the token length is 512.
- Fig. 8. KV cache migration time under heterogeneous source nodes. TABLE III CONFIGURATIONS OF HETEROGENEOUS TARGET NODES Env. Configurations A
- Fig. 9. KV cache migration time under heterogeneous target nodes. 5 10 20 30 40
- Fig. 10. KV cache migration time under varying number of target nodes. time to recompute KV cache as the benchmark and set the recompute time of other target nodes as 1x to 10x of the benchmark. For Qwen2.5-32B, we set the number of migration node as 5. For LLama3.1-70B, we set it as 8. The number of layers on each node is randomly set between 5 and 10. We

### Table Captions (0)

### Page 1 Opening Snippet
```
Efficient KV Cache Migration for Geo-Distributed
LLM Inference in Collaborative Edge Computing
Mingjin Zhang§, Jiannong Cao§, Tao Wu†, Xiangchun Chen§, Ne Wang‡
§The Hong Kong Polytechnic University, †National University of Defense Technology, ‡Wuhan University
§{csmzhang, csjcao, csxcchen}@comp.polyu.edu.hk, †wutao20@nudt.edu.cn, ‡ne.wang@whu.edu.cn
Abstract—Large Language Models (LLMs) have shown ex-
ceptional capabilities but rely heavily on centralized cloud GPU
clusters, leading to high bandwidth costs, latency, and privacy
issues. Edge computing offers a solution by deploying LLMs
closer to users on edge servers, yet single edge servers often
cannot meet LLMs’ heavy computational demands. Collaborative
Edge Computing (CEC) address this challenge by integrating
resources of multiple geo-distributed heterogeneous edge servers,
which jointly host small model shards and associated Key-Value
(KV) cache for distributed inference. However, edge servers
may disconnect or easily become overloaded, making it essential
to migrate stateful KV cache to other servers for ensuring
continuous service. Existing cloud-based KV cache management
methods, such as direct cross-GPUs transmission and recompu-
tation from input tokens are ill-suited for bandwidth-constrained
and resource-limited edge environments. In this work, we propose
EdgeFlow, a novel hybrid KV cache migration scheme that
integrates direct KV cache transmission with activation-based
recomputation, leveraging parallel computation and communica-
tion to minimize migration time. On this basis, we formulate a
multi-node KV migration optimization problem and design a 2-
approximation algorithm based on improved linear programming
relaxation and bipartite graph techniques. Extensive experiments
on a real-world distributed LLM inference platform demonstrate
that EdgeFlow reduces migration time by up to 45%, significantly
enhancing the robustness and efficiency of distributed LLM
inference in collaborative edge environments.
Index Terms—Edge Computing, LLM Inference, KV Cache
I. INTRODUCTION
Large Language Models (LLMs) have demonstrated re-
markable capabilities across diverse domains, including natural
language processing, creative content generation, and intelli-
gent assistants [1], [2]. Their widespread adoption promises
significant societal and economic benefits. However, current
LLM inference predominantly relies on centralized cloud
infrastructures with powerful, dedicated GPU clusters, leading
to high bandwidth cost, long response time, and privacy con-
cerns [3]. Edge computing is a promising solution to address
these issues by deploying LLMs at the network edge (e.g.,
personal workstations, edge servers, community clusters) [4],
```

## mosaic_fgcs2025.pdf (18 pages, ~13355 words, 55 refs)
### Section Structure
- `Abstract`
- `1. Introduction`
- `2. Background and Motivation`
- `2.1. LLM Architecture`
- `2.2. LLM Pruning Reduces Resource Footprint`
- `2.3. Opportunities in LLM Pruning`
- `2.4. Leveraging the Opportunities`
- `3. Design of Mosaic`
- `3.1. Pruning LLMs Across Projections`
- `3.2. Composite Projection Pruning`
- `3.3. Mosaic System`
- `3.4. Implementation`
- `4. Experiments`
- `4.1. Experimental Setup`
- `4.1.1. Testbed`
- `4.1.2. Evaluated Models`
- `4.1.3. Pruning Methods`
- `4.1.4. Dataset Metrics and Evaluation`
- `4.1.5. Other Metrics`
- `4.2. Results`
- `4.2.1. Projection Pruning Performance (E1)`
- `4.2.2. Projection Pruning Control (E2)`
- `4.2.3. Composite Projection Pruning Performance (E3)`
- `4.2.4. Fine-tuning Performance (E4)`
- `4.2.5. End-to-End Overheads (E5)`
- `5. Related Work`
- `5.1. Model Quantization`
- `5.2. Knowledge Distillation`
- `5.3. Model Pruning`
- `6. Conclusion`
- `Acknowledgments`
- `References`
- `1935 GB/s`
- `768 GB/s`
- `760 GB/s`
- `205 GB/s`
- `15 GB/s`

### Figure Captions (11)
- Figure 1: Simplified overview of LLM architecture. projections. We leverage non-uniform pruning and apply it to different components of the LLM to selectively retain critical model parts. In addition, Mosaic synergistically combines un- structured and structured pruning in LLMs for the first time to create ‘composite projection pruning’. This pruning approach
- Figure 2: GPU memory required and inference time of LLaMa-2-7B, LLaMa- 2-13B, and the variants of these LLMs uniformly pruned by 50% for varying input sizes. Metrics were collected on an Nvidia A100 GPU using PyTorch
- Figure 3: Normalized accuracy (higher is better) and perplexity (lower is bet- ter) of LLaMa-3-8B as parameters are removed via uniform and non-uniform pruning. pruning achieves a 40% lower perplexity of 25 compared to uniform pruning that has 40. Opportunity 1: Non-uniform pruning improves accuracy
- Figure 4: Example of combining unstructured and structured pruning in com- posite projection pruning.
- Figure 5: Overview of the Mosaic Parameter Ranking Controller. A global rank (RLLM) captures the importance of each projection in every layer which is calculated using a combination of activations and the projection weights. projection for every sample and transfers the resulting activa- tions to the CPU. The activations are a proxy for the l2 norm term in Equation 5.
- Figure 6: Overview of the Mosaic Parameter Pruning Controller. The RLLM from the Mosaic RC acts as a look-up table to scale the pruning target to a sparsity target per projection. ability of sparsity accelerators such as NVIDIA CUTLASS can leverage the sparsity from unstructured pruning. (b) Structured Projection Pruning is chosen for low-end
- Figure 7: Perplexity (lower is better) on WikiText-2 and PTB for LLMs as parameters are removed using different pruning methods. Dashed line is perplexity of the foundation model. 1 2 3 4
- Figure 8: Pruning targets across all layers and projections for LLaMa-3.1-8B pruned by 80%. For projection pruning, green bars represent the attention block projections, whereas purple bars represent the feed-forward block projections. P3 and P5 is lower than the foundation model of LLaMa-7B. Therefore, model layers are offloaded to storage, and only a subset is loaded into memory.
- Figure 9: Inference latency and GPU memory use of pruned LLaMa-7B for varying pruning targets (measured as % of removed parameters) on different hardware platforms shown in Table 1. The dashed gray line is GPU memory capacity (for P3 and P5), and the foundation model and unstructured pruned models cannot be run on P5 due to limited resources.
- Figure 10: Training and evaluation loss of fine-tuning an 80% pruned LLaMa-
- Figure 11: End-to-end overhead (pruning time in white font and fine-tuning in black font) for LLaMa-3.1-8B and LLaMa-2-13B pruned by 80% and fine- tuned. for the model parameters in FP16 precision, software libraries, 128 samples from the calibration dataset, and model activations from calibration. Layer and projection pruning requires addi-

### Table Captions (7)
- Table 1: Hardware platforms used in the evaluation. Platform CPU (Arch.) GPU (Per GPU: Mem., Bandwidth) P1
- Table 2: LLM architecture and training details. The model size is for parameters in FP16 half precision. Attention Dimensions and Feed-Forward Dimensions are the number of channels in the innermost dimension of each projection. Model Params. Layers
- Table 3: Datasets used in the evaluation. Batch size (BS) is fixed per dataset. Task Dataset Metric BS
- Table 3. Each model is evaluated for varying sparsities up to 80% as the model collapses beyond this range [12, 42]. Per- plexity is reported per dataset, whereas accuracy is the mean across the seven datasets shown in Table 3. Observation 1: Projection pruning achieves up to 84.2%
- Table 4: Mean zero-shot accuracy of two LLMs as parameters are removed using global, layer and projection pruning. Removed Parameters Model Method
- Table 5: Perplexity of LLaMa-7B for unstructured, composite, and structured projection pruning for five pruning targets. Removed Parameters Perplexity Method
- Table 6: Perplexity and accuracy achieved before and after fine-tuning an 80% pruned LLaMa-3.1-8B on Alpaca. Before Fine-tuning After Fine-tuning Method

### Page 1 Opening Snippet
```
Mosaic: Composite Projection Pruning for Resource-efficient LLMs
Bailey J. Ecclesa,∗, Leon Wongb, Blesson Varghesea
aSchool of Computer Science, University of St Andrews, Jack Cole Building, St Andrews, KY16 9SX, Fife, Scotland, United Kingdom
bAutonomous Networking Research & Innovation Department, Rakuten Mobile, Inc., Rakuten Crimson House, 1-14-1 Tamagawa,
Setagaya-ku, Tokyo, 158-0094, Tokyo, Japan
Abstract
Extensive compute and memory requirements limit the deployment of large language models (LLMs) on any hardware. Compres-
sion methods, such as pruning, can reduce model size, which in turn reduces resource requirements. State-of-the-art pruning is
based on coarse-grained methods. They are time-consuming and inherently remove critical model parameters, adversely impacting
the quality of the pruned model. This paper introduces projection pruning, a novel fine-grained method for pruning LLMs. In
addition, LLM projection pruning is enhanced by a new approach we refer to as composite projection pruning - the synergistic
combination of unstructured pruning that retains accuracy and structured pruning that reduces model size. We develop Mosaic, a
novel system to create and deploy pruned LLMs using composite projection pruning. Mosaic is evaluated using a range of per-
formance and quality metrics on multiple hardware platforms, LLMs, and datasets. Mosaic is 7.19× faster in producing models
than existing approaches. Mosaic models achieve up to 84.2% lower perplexity and 31.4% higher accuracy than models obtained
from coarse-grained pruning. Up to 67% faster inference and 68% lower GPU memory use is noted for Mosaic models. Mosaic is
available for public use from https://github.com/blessonvar/Mosaic
Keywords: Composite projection pruning, Edge computing, Model compression, Large language models, Model pruning,
Resource-efficient LLM
1. Introduction
Large language models (LLMs), such as GPT-4 [1], have
found applications in chatbots [2] and generating content [3].
LLMs consist of several billion [4] to hundreds of billions [3] of
parameters. Consequently, training and deploying these LLMs
on even state-of-the-art hardware is challenging due to their
high memory and compute demands. For example, GPT-3, a
175 billion parameter LLM, is over 350 GB in size and requires
3.14×1023 flops to train [3] and five 80 GB Nvidia A100 GPUs
to deploy. LLMs, such as ChatGPT [1] and Gemini [5], are
hosted on clusters with tens of thousands of GPUs. Hence,
LLMs are trained and served from cloud data centers where
their resource demands can be met.
In this context, we note the following two avenues within
LLM research:
(1) Lowering resource demands for LLM inference.
Serving LLMs on relatively resource-limited edge/mobile envi-
ronments is challenging [6, 7], given the substantial resource re-
quirements of LLMs that exceed the available hardware in these
environments. Running LLMs suited for such environments
will reduce the need to send queries outside a user-device [8]
and can offer offline capabilities so that LLMs are served even
under limited network connectivity [9].
∗Corresponding author
Email addresses: bje1@st-andrews.ac.uk (Bailey J. Eccles),
leon.wong@rakuten.com (Leon Wong), blesson@st-andrews.ac.uk
```

