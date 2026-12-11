import os
from pathlib import Path


def _env_bool(key: str, default: bool) -> bool:
    raw = os.environ.get(key)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def _env_int(key: str, default: int) -> int:
    raw = os.environ.get(key)
    if raw is None or not raw.strip():
        return default
    return int(raw.strip())


def _env_float(key: str, default: float) -> float:
    raw = os.environ.get(key)
    if raw is None or not raw.strip():
        return default
    return float(raw.strip())


# Server
HOST: str = os.environ.get("NODE_A_HOST", "0.0.0.0")
PORT: int = _env_int("NODE_A_HTTP_PORT", 8001)
GRPC_PORT: int = _env_int("NODE_A_GRPC_PORT", 50052)

# Model and DB paths (relative to implementation/)
MODEL_PATH: str = os.environ.get("NODE_A_MODEL_PATH", "../llama3-awq")
DB_PATH: str = os.environ.get(
    "NODE_A_DB_PATH",
    str(Path(__file__).resolve().parent.parent / "corpus.sqlite"),
)

# Timing / ranking constants
T_THRESHOLD_MS: int = _env_int("NODE_A_T_THRESHOLD_MS", 160)
RRF_K: int = _env_int("NODE_A_RRF_K", 60)

# Generation params
MAX_TOKENS: int = _env_int("NODE_A_MAX_TOKENS", 512)
TEMPERATURE: float = _env_float("NODE_A_TEMPERATURE", 0.2)

# Generation backend: "external" (OpenAI-compatible endpoint) or "vllm" (in-process engine)
GENERATION_BACKEND: str = os.environ.get("NODE_A_GENERATION_BACKEND", "external")
EXTERNAL_ENDPOINT: str = os.environ.get("NODE_A_EXTERNAL_ENDPOINT", "http://127.0.0.1:18020/v1")
EXTERNAL_MODEL: str = os.environ.get("NODE_A_EXTERNAL_MODEL", "qwen3.8-27b")

# Mode
MOCK_MODE: bool = _env_bool("NODE_A_MOCK_MODE", False)

# vLLM options
# External backend (GENERATION_BACKEND="external") serves the AutoRound-derived
# compressed-tensors W4A16 checkpoint: born2bewild/Qwen3.8-27B-W4A16-AutoRound-fast.
# QUANTIZATION below applies only to the unused in-process vLLM branch and
# matches that checkpoint's quant_method.
GPU_MEMORY_UTILIZATION: float = 0.90
QUANTIZATION: str = "compressed-tensors"
MAX_MODEL_LEN: int = 4096
ENFORCE_EAGER: bool = True


# Small helper to allow env overrides
def env(key: str, default):
    return os.environ.get(key, default)
