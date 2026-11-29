"""Origin counts for the calendar rules, before any series values are read."""

import unittest

from data.lib.windows import TASKS, build_windows, full_index


class WindowCountTest(unittest.TestCase):
    def _scored(self, task: str):
        spec = TASKS[task]
        built = build_windows(full_index(spec), spec, disruption=(task == "FLUNET"))
        windows = built["windows"]
        return {name: windows[name]["n_scored"] for name in ("D1_eval", "D1_sel", "D1_score", "D0")}

    def test_hourly_daily_weekly_counts(self):
        self.assertEqual(self._scored("ENERGINET"), {"D1_eval": 37, "D1_sel": 27, "D1_score": 27, "D0": 12})
        self.assertEqual(self._scored("STACKEX"), {"D1_eval": 35, "D1_sel": 26, "D1_score": 26, "D0": 12})
        self.assertEqual(self._scored("BFE"), {"D1_eval": 26, "D1_sel": 19, "D1_score": 19, "D0": 12})

    def test_flunet_disruption_reduces_scored_counts(self):
        # Sel starts inside the disruption, so scored sel is below the unscored count of 29.
        self.assertEqual(self._scored("FLUNET"), {"D1_eval": 30, "D1_sel": 21, "D1_score": 29, "D0": 12})

    def test_forecast_windows_stay_inside_and_gaps_hold(self):
        spec = TASKS["STACKEX"]
        index = full_index(spec)
        built = build_windows(index, spec, disruption=False)
        d1 = [t for t in index if t.strftime("%Y-%m-%d") < "2025-07-01"]
        previous_end = None
        for name in ("D1_train", "D1_eval", "D1_sel", "D1_score"):
            window = built["windows"][name]
            end = window["end"]
            for origin in window["origins"]:
                start = d1.index(next(t for t in d1 if t.strftime("%Y-%m-%dT%H:%M:%SZ") == origin["timestamp"]))
                self.assertLessEqual(d1[start + spec.H - 1].strftime("%Y-%m-%dT%H:%M:%SZ"), end)
            if previous_end is not None and window["origins"]:
                self.assertGreater(window["origins"][0]["timestamp"], previous_end)
            previous_end = end


if __name__ == "__main__":
    unittest.main()
