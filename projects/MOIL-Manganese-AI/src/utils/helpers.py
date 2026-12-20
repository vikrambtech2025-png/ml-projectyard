"""Core utility helpers."""

import random
import numpy as np
import tensorflow as tf


def reset_random_seeds(seed=42):
    """Reset all random seeds for reproducibility."""
    random.seed(seed)
    np.random.seed(seed)
    try:
        tf.random.set_seed(seed)
    except Exception:
        pass
