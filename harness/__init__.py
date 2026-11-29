"""Plain-code referee for the L0-L1 protocol.

The harness slices every window, scores, checks, selects, and elects.
Models expose fit(history) and predict(history, origin). They do not choose rows.
"""

from harness.checkpoints import checkpoint_iterations
from harness.scoring import FAILURE_S, TIE_EPS

__all__ = ["FAILURE_S", "TIE_EPS", "checkpoint_iterations"]
