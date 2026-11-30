"""audiocore: speech audio -> numbers an AI agent can read.

Measurement is done here, deterministically. Interpretation (is this anger or
excitement?) is left to the agent, which also sees the words.
"""

from .io import load_audio
from .analysis import analyze, Analysis, WordStats
from .baseline import Baseline

__all__ = ["load_audio", "analyze", "Analysis", "WordStats", "Baseline"]
__version__ = "0.1.0"
