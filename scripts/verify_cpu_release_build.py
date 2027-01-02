#!/usr/bin/env python3
"""Fail closed unless a generic native release build uses CPU-only PyTorch."""
from __future__ import annotations

import importlib.metadata

try:
    import torch
except ImportError as exc:
    raise SystemExit(f"CPU-only PyTorch is required in native release build: {exc}") from exc

if torch.version.cuda is not None:
    raise SystemExit(f"native release build unexpectedly contains CUDA-enabled PyTorch: {torch.__version__} / CUDA {torch.version.cuda}")

forbidden = []
for distribution in importlib.metadata.distributions():
    name = (distribution.metadata.get("Name") or "").lower().replace("_", "-")
    if name.startswith(("nvidia-", "cuda-")):
        forbidden.append(f'{name}=={distribution.version}')
if forbidden:
    raise SystemExit("generic native release build must not include CUDA/NVIDIA runtime distributions: " + ", ".join(sorted(set(forbidden))))

print(f"CPU-only PyTorch verified: {torch.__version__}")
