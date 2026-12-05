"""Standard-library industry leadership research."""
__version__ = "0.1.0"

from .core import compute_mainline
from .io import dump_result, load_input
from .validation import MainlineInputError

__all__ = ["compute_mainline", "MainlineInputError", "load_input", "dump_result", "__version__"]
