"""
GAM - Git-Native Agent Memory

Verifiable, auditable memory for AI agents using git primitives.
"""

from .core import (
    GAMRepository,
    Memory, 
    MemoryMetadata,
    VerificationResult,
    init_gam,
    open_gam,
)
from .index import (
    GAMIndex,
    TemporalIndex,
    SemanticIndex,
    ScoredMemory,
    HAS_EMBEDDINGS,
)

__version__ = "0.1.0"
__all__ = [
    "GAMRepository",
    "Memory", 
    "MemoryMetadata",
    "VerificationResult",
    "init_gam",
    "open_gam",
    "GAMIndex",
    "TemporalIndex",
    "SemanticIndex",
    "ScoredMemory",
    "HAS_EMBEDDINGS",
]
