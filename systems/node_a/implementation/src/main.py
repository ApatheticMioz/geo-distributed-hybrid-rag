import os
os.environ["FLASHINFER_DISABLE_VERSION_CHECK"] = "1"
os.environ["VLLM_USE_V1"] = "0"
import asyncio
import logging
import sys
import time
import uuid
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import Any

import grpc
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import StreamingResponse
import uvicorn

from . import config
from .db import get_document_list, get_document_texts

# vLLM imports are guarded so the server can start even if vLLM is unavailable.
try:
    from vllm.engine.async_llm_engine import AsyncLLMEngine
    from vllm.engine.arg_utils import AsyncEngineArgs
    VLLM_AVAILABLE = True
except ImportError:
    VLLM_AVAILABLE = False

# Import gRPC stubs
sys.path.insert(0, str(Path(__file__).parent.parent / "generated"))
import hybrid_coordination_pb2
import hybrid_coordination_pb2_grpc

logger = logging.getLogger("node_a")
logging.basicConfig(level=logging.INFO)

# Global vLLM engine (None in mock mode)
engine: Any = None
_external_client: Any = None

# Background gRPC server task created during FastAPI startup.
grpc_task: asyncio.Task[None] | None = None

# Track which entrypoint owns the gRPC task so we do not double-bind port 50052.
grpc_task_owner: str | None = None

SYSTEM_INSTRUCTION = (
    "You are a helpful assistant. Answer strictly from the provided context. "
    "Do not use any knowledge outside the context. If the answer is not in the "
    "context, say so."
)


def _get_external_client():
    """Return a shared AsyncOpenAI client for Node A's external LLM backend."""
    global _external_client
    if _external_client is None:
        from openai import AsyncOpenAI
        _external_client = AsyncOpenAI(base_url=config.EXTERNAL_ENDPOINT, api_key="not-needed")
    return _external_client


def build_rag_messages(
    query: str,
    passages: list[str],
    trial_nonce: str = "",
) -> list[dict[str, str]]:
    """Build deterministic chat messages whose context prefix grows monotonically on delta append."""
    sys_msg = f"[Session: {trial_nonce}]\n{SYSTEM_INSTRUCTION}" if trial_nonce else SYSTEM_INSTRUCTION
    cleaned = [p.strip() for p in passages if p and p.strip()]
    numbered = "\n\n".join(f"[{i}] {p}" for i, p in enumerate(cleaned, 1))
    user_msg = f"Query: {query}\n\nContext:\n{numbered}"
    return [
        {"role": "system", "content": sys_msg},
        {"role": "user", "content": user_msg},
    ]


def assert_delta_prefix_invariant(
    query: str,
    sparse_passages: list[str],
    delta_passages: list[str],
    trial_nonce: str = "",
) -> None:
    """Assert that appending delta passages preserves the exact speculative message prefix."""
    spec_msgs = build_rag_messages(query, sparse_passages, trial_nonce=trial_nonce)
    delta_msgs = build_rag_messages(query, sparse_passages + delta_passages, trial_nonce=trial_nonce)
    if spec_msgs[0]["content"] != delta_msgs[0]["content"]:
        raise AssertionError("Delta system message diverged from speculative system message")
    if not delta_msgs[1]["content"].startswith(spec_msgs[1]["content"]):
        raise AssertionError("Delta user message does not start with speculative user message")


# ============================================================================
# LLM Engine
# ============================================================================

def create_engine():
    """Initialize the vLLM engine only for the "vllm" backend (or skip in mock mode).

    The "external" backend never initializes vLLM and never touches the GPU.
    """
    global engine
    if config.MOCK_MODE:
        logger.warning("MOCK MODE: Skipping vLLM/AWQ model loading. Responses will be simulated.")
        engine = None
        return
    if config.GENERATION_BACKEND != "vllm":
        logger.info(
            "Generation backend is '%s'; skipping vLLM engine init (no GPU).",
            config.GENERATION_BACKEND,
        )
        engine = None
        return
    if not VLLM_AVAILABLE:
        logger.warning("vLLM not available. Running in mock mode.")
        engine = None
        return
    logger.info(f"Loading vLLM engine from {config.MODEL_PATH}...")

    engine_args = AsyncEngineArgs(
        model=config.MODEL_PATH,
        quantization="awq",
        enforce_eager=True,  # Conserves VRAM as per your paper
        gpu_memory_utilization=0.90,
        max_model_len=config.MAX_MODEL_LEN
    )
    engine = AsyncLLMEngine.from_engine_args(engine_args)
    logger.info("vLLM engine loaded successfully.")


# ============================================================================
# FastAPI Lifespan
# ============================================================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    """FastAPI lifespan: startup & shutdown."""
    global grpc_task, grpc_task_owner

    logger.info("Starting Node A...")
    create_engine()
    if grpc_task is None:
        grpc_task = asyncio.create_task(run_grpc_server())
        grpc_task_owner = "lifespan"
    yield
    if grpc_task is not None and grpc_task_owner == "lifespan":
        grpc_task.cancel()
        with suppress(asyncio.CancelledError):
            await grpc_task
        grpc_task = None
        grpc_task_owner = None
    logger.info("Shutting down Node A...")


app = FastAPI(title="Node A — Core Generation Engine", lifespan=lifespan)


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "node": "A",
        "mock_mode": config.MOCK_MODE,
        "backend": config.GENERATION_BACKEND,
        "model": config.EXTERNAL_MODEL,
        "db_exists": Path(config.DB_PATH).exists(),
        "grpc_port": config.GRPC_PORT,
    }


@app.post("/generate")
async def generate(request: Request):
    """HTTP endpoint for backwards compatibility."""
    payload = await request.json()
    fused_doc_ids = payload.get("fused_doc_ids", [])
    query = payload.get("query")

    if not isinstance(fused_doc_ids, list):
        raise HTTPException(status_code=400, detail="`fused_doc_ids` must be a list")
    if query is None:
        raise HTTPException(status_code=400, detail="`query` is required")

    top_docs = fused_doc_ids[:5]
    passages = await get_document_list(top_docs)
    context_text = "\n\n".join(passages)

    system_instruction = (
        "You are a helpful assistant. Use the provided context to answer the user's question."
    )
    prompt = f"System:\n{system_instruction}\n\nContext:\n{context_text}\n\nUser Query:\n{query}\n\nAssistant:"

    return StreamingResponse(
        _llm_stream_generator(prompt, context_text, query, passages=passages),
        media_type="text/plain",
    )


def _extract_usage_counts(usage_obj: Any) -> tuple[int, int]:
    """Extract (prompt_tokens, cached_tokens) safely from an OpenAI usage object."""
    if usage_obj is None:
        return 0, 0
    prompt_tokens = int(getattr(usage_obj, "prompt_tokens", 0) or 0)
    details = getattr(usage_obj, "prompt_tokens_details", None)
    cached_tokens = int(getattr(details, "cached_tokens", 0) or 0) if details is not None else 0
    return prompt_tokens, cached_tokens


async def _external_prefill_only(
    passages: list[str],
    query: str,
    trial_nonce: str = "",
) -> dict[str, Any]:
    """Populate vLLM APC prefix cache with a 1-token prefill request (or simulate in MOCK_MODE)."""
    messages = build_rag_messages(query, passages, trial_nonce=trial_nonce)
    t0 = time.perf_counter()

    if config.MOCK_MODE:
        await asyncio.sleep(0.005)
        approx_words = len(messages[0]["content"].split()) + len(messages[1]["content"].split())
        prompt_tokens = max(1, int(approx_words * 4 / 3))
        return {
            "prompt_tokens": prompt_tokens,
            "cached_tokens": 0,
            "prefill_ms": (time.perf_counter() - t0) * 1000.0,
        }

    client = _get_external_client()
    resp = await client.chat.completions.create(
        model=config.EXTERNAL_MODEL,
        messages=messages,
        temperature=0.0,
        max_tokens=1,
        stream=False,
        extra_body={"chat_template_kwargs": {"enable_thinking": False}},
    )
    prompt_tokens, cached_tokens = _extract_usage_counts(getattr(resp, "usage", None))
    return {
        "prompt_tokens": prompt_tokens,
        "cached_tokens": cached_tokens,
        "prefill_ms": (time.perf_counter() - t0) * 1000.0,
    }


async def _external_stream_generator(
    context_text: str,
    query: str,
    passages: list[str] | None = None,
    trial_nonce: str = "",
    temperature: float | None = None,
    usage_out: dict[str, int] | None = None,
):
    """Stream text chunks from an external OpenAI-compatible endpoint.

    Uses the `openai` python package against `config.EXTERNAL_ENDPOINT` with
    `stream=True` and `stream_options={"include_usage": True}`.

    Fail-fast: connection/HTTP errors propagate as exceptions. We never
    synthesize tokens, and there are no retries, fallbacks, or masking.
    """
    client = _get_external_client()
    if passages is None:
        passages = [p.strip() for p in context_text.split("\n\n") if p.strip()]
    messages = build_rag_messages(query, passages, trial_nonce=trial_nonce)
    temp = config.TEMPERATURE if temperature is None else float(temperature)

    stream = await client.chat.completions.create(
        model=config.EXTERNAL_MODEL,
        messages=messages,
        temperature=temp,
        max_tokens=config.MAX_TOKENS,
        stream=True,
        stream_options={"include_usage": True},
        # Qwen3 emits <think> reasoning by default; suppress per request so
        # TTFT measures the answer stream, not deliberation tokens.
        extra_body={"chat_template_kwargs": {"enable_thinking": False}},
    )

    async for event in stream:
        usage = getattr(event, "usage", None)
        if usage is not None and usage_out is not None:
            pt, ct = _extract_usage_counts(usage)
            usage_out["prompt_tokens"] = pt
            usage_out["cached_tokens"] = ct
        if getattr(event, "choices", None):
            delta = event.choices[0].delta
            if delta and delta.content:
                yield delta.content
                await asyncio.sleep(0)


async def _llm_stream_generator(
    prompt: str,
    context_text: str = "",
    query: str = "",
    passages: list[str] | None = None,
    trial_nonce: str = "",
    temperature: float | None = None,
    usage_out: dict[str, int] | None = None,
):
    """Yield text chunks from the active generation backend (or mock response)."""
    if config.MOCK_MODE:
        logger.info("MOCK MODE: Returning simulated response.")
        msgs = build_rag_messages(
            query,
            passages if passages is not None else [p.strip() for p in context_text.split("\n\n") if p.strip()],
            trial_nonce=trial_nonce,
        )
        approx_words = len(msgs[0]["content"].split()) + len(msgs[1]["content"].split())
        if usage_out is not None:
            usage_out["prompt_tokens"] = max(1, int(approx_words * 4 / 3))
            usage_out.setdefault("cached_tokens", 0)
        n_passages = len(passages) if passages is not None else 0
        mock_response = (
            f"[MOCK RESPONSE] Query processed cleanly with {n_passages} context passages "
            f"and prompt length {len(msgs[1]['content'])} chars."
        )
        for chunk in mock_response:
            yield chunk
            await asyncio.sleep(0.001)
        return

    if config.GENERATION_BACKEND == "external":
        async for chunk in _external_stream_generator(
            context_text,
            query,
            passages=passages,
            trial_nonce=trial_nonce,
            temperature=temperature,
            usage_out=usage_out,
        ):
            yield chunk
            await asyncio.sleep(0)
        return

    # vLLM in-process engine branch.
    if engine is None:
        logger.info("vLLM engine unavailable; returning simulated response.")
        mock_response = (
            "[MOCK RESPONSE] This is a simulated response from Node A. "
            "The AWQ model was not loaded (vLLM unavailable).\n"
            f"Query processed at: {time.strftime('%Y-%m-%d %H:%M:%S')}\n"
            f"Context length: {len(prompt)} characters"
        )
        for chunk in mock_response:
            yield chunk
            if chunk == '\n':
                continue
            await asyncio.sleep(0.01)
        return

    try:
        from vllm import SamplingParams

        temp = config.TEMPERATURE if temperature is None else float(temperature)
        sampling_params = SamplingParams(
            temperature=temp,
            max_tokens=config.MAX_TOKENS,
        )

        previous_text = ""
        request_id = uuid.uuid4().hex

        async for event in engine.generate(prompt, sampling_params, request_id):
            try:
                current_text = ""
                if hasattr(event, "outputs") and event.outputs:
                    output = event.outputs[0]
                    current_text = getattr(output, "text", str(output))
                else:
                    current_text = str(event)

                if current_text.startswith(previous_text):
                    chunk = current_text[len(previous_text):]
                else:
                    chunk = current_text

                previous_text = current_text

                if chunk:
                    yield chunk
                    await asyncio.sleep(0)
            except Exception:
                yield str(event)
                await asyncio.sleep(0)
    except Exception as exc:
        logger.exception("Error during LLM streaming: %s", exc)
        yield f"[error] {exc}"


# ============================================================================
# gRPC Servicer — receives HybridContextRequest from Node B
# ============================================================================

class GenerationOrchestratorServicer(hybrid_coordination_pb2_grpc.GenerationOrchestratorServicer):
    r"""
    Implements bidirectional stream for Node B -> Node A coordination.

    Supports three modes:
      - Baseline: single final HybridContextRequest with fused top-k doc IDs.
      - SPHP-Commit ("commit"): speculative full generation on H_{1:K}; keep if overlap >= threshold else abort & restart on F_{1:K}.
      - SPHP-Delta ("delta"): speculative KV-cache prefill on H_{1:K} via APC; on hit (overlap >= threshold), append only delta = F_{1:K} \ H_{1:K} and reuse prefix KV blocks; on miss, fall back to F_{1:K}.
    """

    async def GenerateStream(self, request_iterator, context):
        """Streams LLM tokens, supporting baseline, SPHP-Commit, and SPHP-Delta."""
        query_id = None
        tokens_sent = 0
        spec_task = None
        spec_queue = None
        spec_start = 0.0
        provisional_docs: list[str] = []
        sparse_passages: list[str] = []
        spec_usage_out: dict[str, int] = {}
        spec_mode = "commit"
        sphp_hit = False
        sphp_overlap = 0.0
        wasted_prefill_ms = 0.0
        spec_prefill_ms = 0.0
        spec_prompt_tokens = 0
        delta_docs_count = 0
        context_docs_count = 0

        try:
            async for request in request_iterator:
                query_id = request.query_id
                query_text = request.query_text
                t_sparse_ms = request.t_sparse_ms

                req_mode = (getattr(request, "sphp_mode", "") or "commit").strip().lower()
                if req_mode not in ("commit", "delta"):
                    req_mode = "commit"
                k = request.context_k if getattr(request, "context_k", 0) > 0 else 5
                threshold = (
                    float(request.overlap_threshold)
                    if getattr(request, "has_overlap_threshold", False)
                    else (float(request.overlap_threshold) if getattr(request, "overlap_threshold", 0.0) > 0.0 else 0.5)
                )
                trial_nonce = getattr(request, "trial_nonce", "") or ""
                temp = float(request.temperature) if getattr(request, "has_temperature", False) else None

                if request.is_sparse_hint:
                    spec_mode = req_mode
                    provisional_docs = [doc.doc_id for doc in request.fused_docs[:k]]
                    spec_start = time.perf_counter()
                    logger.info(
                        "[%s] SPHP(%s) sparse_hint received: %d docs (k=%d th=%.2f t_sparse=%.1fms)",
                        query_id, spec_mode, len(provisional_docs), k, threshold, t_sparse_ms,
                    )

                    sparse_passages = await get_document_list(provisional_docs)
                    sparse_context = "\n\n".join(sparse_passages)

                    if spec_mode == "delta":
                        spec_task = asyncio.create_task(
                            _external_prefill_only(sparse_passages, query_text, trial_nonce=trial_nonce)
                        )
                    else:
                        system_instruction = SYSTEM_INSTRUCTION
                        sparse_prompt = (
                            f"System:\n{system_instruction}\n\nContext:\n{sparse_context}"
                            f"\n\nUser Query:\n{query_text}\n\nAssistant:"
                        )
                        spec_queue = asyncio.Queue()

                        async def _spec_worker(p, c, q, p_list, nonce, t_val, u_out):
                            try:
                                async for chunk in _llm_stream_generator(
                                    p, c, q, passages=p_list, trial_nonce=nonce, temperature=t_val, usage_out=u_out
                                ):
                                    await spec_queue.put(("chunk", chunk))
                            except asyncio.CancelledError:
                                raise
                            except Exception as exc:
                                await spec_queue.put(("error", exc))
                            finally:
                                await spec_queue.put(("done", None))

                        spec_task = asyncio.create_task(
                            _spec_worker(
                                sparse_prompt,
                                sparse_context,
                                query_text,
                                sparse_passages,
                                trial_nonce,
                                temp,
                                spec_usage_out,
                            )
                        )
                    continue

                # Message 2 (or single baseline message): Final fused context
                fused_doc_ids = [doc.doc_id for doc in request.fused_docs]
                top_docs = fused_doc_ids[:k]

                if spec_task is not None:
                    spec_mode = req_mode
                    intersection = set(provisional_docs) & set(top_docs)
                    sphp_overlap = len(intersection) / float(max(1, k))

                    if spec_mode == "delta":
                        if sphp_overlap >= threshold:
                            sphp_hit = True
                            spec_res = await spec_task
                            spec_prefill_ms = float(spec_res.get("prefill_ms", 0.0))
                            spec_prompt_tokens = int(spec_res.get("prompt_tokens", 0))
                            logger.info(
                                "[%s] SPHP-Delta HIT! overlap=%.2f spec_prefill=%.1fms spec_tokens=%d",
                                query_id, sphp_overlap, spec_prefill_ms, spec_prompt_tokens,
                            )
                        else:
                            sphp_hit = False
                            wasted_prefill_ms = (time.perf_counter() - spec_start) * 1000.0
                            if not spec_task.done():
                                spec_task.cancel()
                            with suppress(asyncio.CancelledError, Exception):
                                spec_res = await spec_task
                                if isinstance(spec_res, dict):
                                    spec_prefill_ms = float(spec_res.get("prefill_ms", 0.0))
                                    spec_prompt_tokens = int(spec_res.get("prompt_tokens", 0))
                            spec_task = None
                            logger.info(
                                "[%s] SPHP-Delta MISS! overlap=%.2f < %.2f. Falling back after %.1fms",
                                query_id, sphp_overlap, threshold, wasted_prefill_ms,
                            )
                    else:
                        if sphp_overlap >= threshold:
                            sphp_hit = True
                            logger.info(
                                "[%s] SPHP-Commit HIT! overlap=%.2f (%d/%d docs)",
                                query_id, sphp_overlap, len(intersection), k,
                            )
                        else:
                            sphp_hit = False
                            wasted_prefill_ms = (time.perf_counter() - spec_start) * 1000.0
                            if not spec_task.done():
                                spec_task.cancel()
                            with suppress(asyncio.CancelledError):
                                await spec_task
                            spec_task = None
                            spec_queue = None
                            logger.info(
                                "[%s] SPHP-Commit MISS! overlap=%.2f < %.2f. Aborted prefill after %.1fms",
                                query_id, sphp_overlap, threshold, wasted_prefill_ms,
                            )

                start_time = time.perf_counter()
                first_token = True
                ttft_ms = 0.0
                node_a_gen_ttft_ms = 0.0
                usage_out: dict[str, int] = {}

                if spec_task is not None and spec_mode == "commit" and sphp_hit and spec_queue is not None:
                    # Stream tokens out of speculative commit queue
                    context_docs_count = len(sparse_passages)
                    while True:
                        msg_type, val = await spec_queue.get()
                        if msg_type == "done":
                            break
                        if msg_type == "error":
                            logger.error("[%s] Error in speculative LLM stream: %s", query_id, val)
                            break
                        if first_token:
                            ttft_ms = (time.perf_counter() - start_time) * 1000.0
                            node_a_gen_ttft_ms = ttft_ms
                            first_token = False
                        else:
                            ttft_ms = 0.0

                        token_msg = hybrid_coordination_pb2.GenerationToken(
                            query_id=query_id,
                            token=val,
                            is_final=False,
                            ttft_ms=ttft_ms,
                            sphp_hit=True,
                            sphp_overlap=sphp_overlap,
                            wasted_prefill_ms=0.0,
                        )
                        await context.write(token_msg)
                        tokens_sent += 1
                    usage_out = dict(spec_usage_out)
                    spec_prompt_tokens = int(spec_usage_out.get("prompt_tokens", 0))
                else:
                    if spec_mode == "delta" and sphp_hit:
                        sparse_set = set(provisional_docs)
                        delta_ids = [d for d in top_docs if d not in sparse_set]
                        delta_passages = await get_document_list(delta_ids) if delta_ids else []
                        assert_delta_prefix_invariant(
                            query_text, sparse_passages, delta_passages, trial_nonce=trial_nonce
                        )
                        final_passages = sparse_passages + delta_passages
                        delta_docs_count = len(delta_passages)
                    else:
                        final_passages = await get_document_list(top_docs)
                        delta_docs_count = 0

                    context_docs_count = len(final_passages)
                    context_text = "\n\n".join(final_passages)
                    prompt = (
                        f"System:\n{SYSTEM_INSTRUCTION}\n\nContext:\n{context_text}"
                        f"\n\nUser Query:\n{query_text}\n\nAssistant:"
                    )

                    async for chunk in _llm_stream_generator(
                        prompt,
                        context_text,
                        query_text,
                        passages=final_passages,
                        trial_nonce=trial_nonce,
                        temperature=temp,
                        usage_out=usage_out,
                    ):
                        if first_token:
                            ttft_ms = (time.perf_counter() - start_time) * 1000.0
                            node_a_gen_ttft_ms = ttft_ms
                            first_token = False
                        else:
                            ttft_ms = 0.0

                        token_msg = hybrid_coordination_pb2.GenerationToken(
                            query_id=query_id,
                            token=chunk,
                            is_final=False,
                            ttft_ms=ttft_ms,
                            sphp_hit=sphp_hit,
                            sphp_overlap=sphp_overlap,
                            wasted_prefill_ms=wasted_prefill_ms,
                        )
                        await context.write(token_msg)
                        tokens_sent += 1

                total_gen_ms = (time.perf_counter() - start_time) * 1000.0
                decode_ms = max(total_gen_ms - node_a_gen_ttft_ms, 0.001)
                tps = (tokens_sent - 1) / (decode_ms / 1000.0) if tokens_sent > 1 else 0.0
                prompt_tokens = int(usage_out.get("prompt_tokens", 0))
                cached_tokens = int(usage_out.get("cached_tokens", 0))

                # Send final sentinel token with complete telemetry
                final_token = hybrid_coordination_pb2.GenerationToken(
                    query_id=query_id,
                    token="",
                    is_final=True,
                    ttft_ms=0.0,
                    sphp_hit=sphp_hit,
                    sphp_overlap=sphp_overlap,
                    wasted_prefill_ms=wasted_prefill_ms,
                    prompt_tokens=prompt_tokens,
                    cached_tokens=cached_tokens,
                    delta_docs_count=delta_docs_count,
                    spec_prefill_ms=spec_prefill_ms,
                    context_docs_count=context_docs_count,
                    node_a_gen_ttft_ms=node_a_gen_ttft_ms,
                    spec_prompt_tokens=spec_prompt_tokens,
                )
                await context.write(final_token)

                logger.info(
                    "[%s] complete mode=%s tokens=%d gen_ttft=%.1fms prompt_tok=%d cached_tok=%d delta_docs=%d sphp_hit=%s ov=%.2f",
                    query_id, spec_mode, tokens_sent, node_a_gen_ttft_ms, prompt_tokens, cached_tokens, delta_docs_count, sphp_hit, sphp_overlap,
                )
                break  # Process only the first request sequence

        except Exception as e:
            logger.error("[%s] GenerateStream error: %s", query_id, e, exc_info=True)
            if spec_task and not spec_task.done():
                spec_task.cancel()
                with suppress(asyncio.CancelledError, Exception):
                    await spec_task
            raise


# ============================================================================
# gRPC Server
# ============================================================================

async def run_grpc_server():
    """Start async gRPC server."""
    server = grpc.aio.server()
    hybrid_coordination_pb2_grpc.add_GenerationOrchestratorServicer_to_server(
        GenerationOrchestratorServicer(), server
    )

    port = server.add_insecure_port(f"0.0.0.0:{config.GRPC_PORT}")
    if port == 0:
        raise RuntimeError(f"Failed to bind Node A gRPC server to port {config.GRPC_PORT}")
    await server.start()
    logger.info("gRPC server listening on 0.0.0.0:%s", config.GRPC_PORT)
    try:
        await server.wait_for_termination()
    finally:
        await server.stop(0)


def run_servers():
    """Run both HTTP and gRPC servers in async context."""
    async def main():
        global grpc_task, grpc_task_owner

        if grpc_task is None:
            grpc_task = asyncio.create_task(run_grpc_server())
            grpc_task_owner = "run_servers"

        config_uvicorn = uvicorn.Config(
            app=app,
            host=config.HOST,
            port=config.PORT,
            log_level="info",
        )
        server = uvicorn.Server(config_uvicorn)

        try:
            await server.serve()
        finally:
            if grpc_task is not None and grpc_task_owner == "run_servers":
                grpc_task.cancel()
                with suppress(asyncio.CancelledError):
                    await grpc_task
                grpc_task = None
                grpc_task_owner = None

    asyncio.run(main())


if __name__ == "__main__":
    run_servers()
