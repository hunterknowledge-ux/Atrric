import os
from pathlib import Path

def get_model(task: str = "default") -> str:
    """Resolusi model: ATRRIC_MODEL_<TASK> > ATRRIC_MODEL. Zero vendor assumption."""
    specific = os.environ.get(f"ATRRIC_MODEL_{task.upper()}")
    if specific:
        return specific
    base = os.environ.get("ATRRIC_MODEL")
    if base:
        return base
    raise RuntimeError(
        "Tiada model. Set ATRRIC_MODEL dalam .env "
        "(atau ATRRIC_MODEL_EXTRACT / ATRRIC_MODEL_REPORT untuk cost routing)."
    )
