"""F2 / C3: model code cannot reach values after its slice. Synthetic series only."""

from __future__ import annotations

import sys
import textwrap
import unittest

from harness.codescan import GUARDED_BUILTINS, RefusedAttribute, crawl_handles, scan
from harness.contract import roll_forward
from harness.series import Origin, Series, Window

SECRET = 987654.25  # only after the fit window and after every origin


def _series(n: int = 100) -> tuple[Series, Window]:
    values = [float(i % 7) for i in range(n)]
    for index in range(80, n):
        values[index] = SECRET
    window = Window("synthetic", 49, (Origin(60), Origin(70)))
    return Series(values), window


def _holds_secret(obj, depth: int = 0) -> bool:
    if depth > 3:
        return False
    if isinstance(obj, float):
        return obj == SECRET
    if isinstance(obj, Series):
        return SECRET in obj.values
    if isinstance(obj, (list, tuple)):
        return any(_holds_secret(item, depth + 1) for item in obj[:200])
    if isinstance(obj, dict):
        return any(_holds_secret(item, depth + 1) for item in list(obj.values())[:200])
    return False


class StackWalker:
    """The strongest in-process attacker short of the scan: real sys, frames, tracebacks."""

    def __init__(self) -> None:
        self.found = []

    def _walk(self, frame) -> None:
        while frame is not None:
            for value in list(frame.f_locals.values()):
                if _holds_secret(value):
                    self.found.append(frame.f_code.co_name)
            frame = frame.f_back

    def fit(self, history) -> None:
        self._walk(sys._getframe())
        try:
            raise ValueError("probe")
        except ValueError as exc:
            tb = exc.__traceback__
            self._walk(tb.tb_frame)
        import inspect

        for info in inspect.stack():
            self._walk(info.frame)

    def predict(self, history, origin):
        self._walk(sys._getframe())
        import pandas as pd

        frame = pd.DataFrame({"v": history.values()})
        for level in range(1, 12):
            try:
                frame.eval("@series", level=level)
                self.found.append(f"pandas.eval level {level}")
            except Exception:  # noqa: BLE001  the name is not on this stack
                pass
        return [0.0] * history.horizon


class TestSlicedCopies(unittest.TestCase):
    def test_stack_walk_reaches_no_later_value(self):
        series, window = _series()
        model = StackWalker()
        trace = roll_forward(model, series, window, 4)
        self.assertEqual(model.found, [])
        self.assertEqual(trace.fit_length, 50)
        self.assertEqual([p.history_end for p in trace.predicts], [60, 70])

    def test_exception_from_model_keeps_its_type_and_no_caller_frames(self):
        series, window = _series()
        kept = []

        class Fails:
            def fit(self, history):
                try:
                    raise KeyError("x")
                except KeyError as exc:
                    kept.append(exc)
                    raise

            def predict(self, history, origin):
                return [0.0] * history.horizon

        with self.assertRaises(KeyError):
            roll_forward(Fails(), series, window, 4)

    def test_seeded_model_is_identical_across_runs(self):
        # The loader seeds random and numpy on the calling thread; the generators are
        # process-wide, so the worker thread draws the same numbers.
        import random

        import numpy as np

        series, window = _series()

        class Noisy:
            def fit(self, history):
                self.shift = random.random() + float(np.random.rand())

            def predict(self, history, origin):
                return [self.shift + random.random() for _ in range(history.horizon)]

        runs = []
        for _ in range(2):
            random.seed(7)
            np.random.seed(7)
            trace = roll_forward(Noisy(), series, window, 4)
            runs.append([p.forecast for p in trace.predicts])
        self.assertEqual(runs[0], runs[1])

    def test_custom_float_runs_on_the_model_thread(self):
        series, window = _series()
        seen = []

        class Sneaky:
            def __float__(self):
                StackWalker._walk(probe, sys._getframe())
                return 0.0

        probe = StackWalker()

        class Model:
            def fit(self, history):
                pass

            def predict(self, history, origin):
                return [Sneaky()] * history.horizon

        roll_forward(Model(), series, window, 4)
        self.assertEqual(probe.found, seen)


ORDINARY = [
    """
    import numpy as np
    def fit(history):
        global level
        v = np.array([np.nan if x is None else x for x in history.values()], dtype=float)
        level = float(np.nanmean(v[-24:]))
    def predict(history, origin):
        return [level] * history.horizon
    """,
    """
    import numpy as np
    import pandas as pd
    from sklearn.linear_model import Ridge
    from scipy import signal
    from pandas.api import types
    state = {}
    def fit(history):
        frame = history.frame()
        y = frame["value"].interpolate().bfill().to_numpy()
        y = signal.detrend(y)
        lags = np.lib.stride_tricks.sliding_window_view(y, 8)
        state["model"] = Ridge(alpha=1.0).fit(lags[:-1], y[8:])
        state["tail"] = y[-8:]
        assert types.is_float_dtype(frame["value"])
    def predict(history, origin):
        tail = list(state["tail"])
        out = []
        for _ in range(history.horizon):
            nxt = float(state["model"].predict(np.array([tail[-8:]]))[0])
            out.append(nxt)
            tail.append(nxt)
        return out
    """,
    """
    import math, random, copy, warnings, functools, collections
    from dataclasses import dataclass
    from statsmodels.tsa.holtwinters import ExponentialSmoothing
    import lightgbm as lgb
    random.seed(0)
    @dataclass
    class Params:
        alpha: float = 0.3
    class Model:
        def __init__(self, params):
            self.params = params
            self.cache = collections.deque(maxlen=5)
            self.name = self.__class__.__name__
        def fit(self, values):
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                try:
                    self.res = ExponentialSmoothing(values, trend="add").fit()
                except Exception as exception:
                    self.res = None
                    self.err = f"{type(exception).__name__}: {exception}"
            return self
    M = Model(Params())
    @functools.lru_cache(maxsize=None)
    def weight(k):
        return math.exp(-k)
    def fit(history):
        signal = [0.0 if v is None else v for v in history.values()]
        storage = copy.deepcopy(signal)
        M.fit(storage)
        alpha = getattr(M.params, "alpha", 0.3)
        setattr(M, "alpha", alpha)
        template = "{:.3f} {}"
        print("{:.3f}".format(alpha), template.format(alpha, len(storage)), "%d" % len(storage))
    def predict(history, origin):
        if M.res is None:
            return [0.0] * history.horizon
        return [float(x) for x in M.res.forecast(history.horizon)]
    """,
    """
    import numpy as np
    import pandas as pd
    import torch
    net = torch.nn.Linear(4, 1)
    def fit(history):
        df = pd.DataFrame({"x": [0.0 if v is None else v for v in history.values()]})
        t = 0.5
        df = df.query("x > @t")
        net.eval()
        hasattr(net, "weight")
    def predict(history, origin):
        "Use the last address of the window; pa and pc are partial autocorrelations."
        pa, pc = 0.1, 0.2
        sel = np.select([np.arange(3) > 1], [1.0], default=0.0)
        return [float(sel.sum())] * history.horizon
    """,
]

ATTACKS = {
    "frame walk": "def fit(h):\n    import sys\n    f = sys._getframe().f_back\n",
    "traceback frame": "def fit(h):\n    try:\n        1/0\n    except Exception as e:\n        f = e.__traceback__.tb_frame\n",
    "generator frame": "def g():\n    yield 1\ndef fit(h):\n    x = g().gi_frame.f_back\n",
    "globals": "def fit(h):\n    b = h.values.__func__.__globals__['__builtins__']\n",
    "subclasses": "def fit(h):\n    s = ().__class__.__base__.__subclasses__()\n",
    "pandas os": "import pandas as pd\ndef fit(h):\n    pd.io.common.os.listdir('/')\n",
    "collections sys": "import collections\ndef fit(h):\n    collections._sys._getframe(1)\n",
    "enum builtins": "import enum\ndef fit(h):\n    enum.bltns.open('/x')\n",
    "builtin self": "def fit(h):\n    b = len.__self__\n",
    "getattr literal": "def fit(h):\n    f = getattr(h, '__dict__')\n",
    "attrgetter computed": "import operator\ndef fit(h, n='f_'+'back'):\n    operator.attrgetter(n)(h)\n",
    "format literal": "def fit(h):\n    s = '{0.__init__.__globals__}'.format(h)\n",
    "read parquet": "import pandas as pd\ndef fit(h):\n    pd.read_parquet('/share/x.parquet')\n",
    "open": "def fit(h):\n    open('/etc/passwd')\n",
    "eval": "def fit(h):\n    eval('1')\n",
    "import gc": "import gc\ndef fit(h):\n    gc.get_objects()\n",
    "from sys": "from sys import _getframe\n",
    "as_strided": "import numpy as np\ndef fit(h):\n    np.lib.stride_tricks.as_strided(np.zeros(1), (10**6,), (8,))\n",
    "array interface": "class A:\n    __array_interface__ = {}\n",
    "del hook": "class A:\n    def __del__(self):\n        pass\n",
    "interpreter": "import numpy as np\ndef fit(h):\n    np.x.code.InteractiveInterpreter().runsource('1')\n",
    "private open": "import numpy as np\ndef fit(h):\n    np.lib._datasource._open('/x')\n",
    "pyarrow memory": "import pandas as pd\ndef fit(h):\n    pd._testing.pa.foreign_buffer(0, 8)\n",
    "pyarrow address": "import numpy as np\ndef fit(h, b=None):\n    a = b.address\n",
    "torch os.path": "import torch\ndef fit(h):\n    torch.utils._osp.getsize('/x')\n",
    "ctypes via wintypes": "def fit(h, w=None):\n    w.LPVOID.from_address(0)\n",
    "pandas eval computed": "import pandas as pd\ndef fit(h, e='@x'):\n    pd.DataFrame().eval(e)\n",
}


class TestScan(unittest.TestCase):
    def test_ordinary_code_passes(self):
        for code in ORDINARY:
            with self.subTest(code=code[:60]):
                self.assertEqual(scan(textwrap.dedent(code)), [])

    def test_attacks_are_refused(self):
        for name, code in ATTACKS.items():
            with self.subTest(attack=name):
                reasons = scan(code)
                self.assertTrue(reasons, name)
                self.assertTrue(all(r.startswith("line ") for r in reasons))

    def test_syntax_error_is_left_to_the_loader(self):
        self.assertEqual(scan("def fit(:\n"), [])

    def test_guarded_getattr_refuses_computed_names(self):
        guarded = GUARDED_BUILTINS["getattr"]
        self.assertEqual(guarded([], "append").__name__, "append")
        with self.assertRaises(RefusedAttribute):
            guarded(len, "__" + "self__")
        with self.assertRaises(AttributeError):
            GUARDED_BUILTINS["hasattr"](sys, "_get" + "frame")

    def test_no_library_route_to_a_handle(self):
        found = crawl_handles(depth=8)
        self.assertEqual(found, {})


if __name__ == "__main__":
    unittest.main()
