"""CLI DAW: a command-line recording studio."""

__version__ = "0.5.0"

import os

# The math library sets aside a lot of memory for every processor, for a kind of math that is not used here.
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
