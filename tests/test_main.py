"""Unit tests for the livestream review agent (main.py).

Run from the repository root:

    python3 -m unittest
"""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import main


def make_session(date, gmv, viewers, orders, duration=5.0, spend=0.0,
                 start_time="19:00"):
    return main.Session(
        date=date,
        start_time=start_time,
        duration_hours=duration,
        gmv=gmv,
        viewers=viewers,
        orders=orders,
        ad_spend=spend,
    )


class TestComputeMetrics(unittest.TestCase):
    def setUp(self):
        self.sessions = [
            make_session("2026-02-01", 10000, 5000, 100, 5.0, 500),
            make_session("2026-02-02", 20000, 8000, 240, 5.0, 1000),
            make_session("2026-02-02", 5000, 4000, 60, 4.0, 0),
        ]
        self.m = main.compute_metrics(self.sessions)

    def test_totals(self):
        self.assertEqual(self.m["count"], 3)
        self.assertAlmostEqual(self.m["total_gmv"], 35000)
        self.assertAlmostEqual(self.m["avg_gmv"], 35000 / 3)
        self.assertEqual(self.m["total_viewers"], 17000)
        self.assertEqual(self.m["total_orders"], 400)

    def test_conversion(self):
        # 400 orders / 17000 viewers
        self.assertAlmostEqual(self.m["conversion"], 400 / 17000)

    def test_hourly_output(self):
        self.assertAlmostEqual(self.m["total_hours"], 14.0)
        self.assertAlmostEqual(self.m["gmv_per_hour"], 35000 / 14)

    def test_best_and_worst(self):
        self.assertEqual(self.m["best"].gmv, 20000)
        self.assertEqual(self.m["best"].date, "2026-02-02")
        self.assertEqual(self.m["worst"].gmv, 5000)

    def test_peak_day(self):
        # 2026-02-02 has 20000 + 5000 = 25000, more than 2026-02-01.
        self.assertEqual(self.m["peak_day"], "2026-02-02")
        self.assertAlmostEqual(self.m["peak_day_gmv"], 25000)

    def test_roi_with_spend(self):
        self.assertAlmostEqual(self.m["total_ad_spend"], 1500)
        self.assertAlmostEqual(self.m["roi"], 35000 / 1500)
        self.assertEqual(self.m["sessions_with_spend"], 2)

    def test_roi_without_spend(self):
        m = main.compute_metrics([make_session("2026-02-01", 8000, 4000, 80)])
        self.assertIsNone(m["roi"])
        self.assertEqual(m["sessions_with_spend"], 0)

    def test_empty_raises(self):
        with self.assertRaises(ValueError):
            main.compute_metrics([])


class TestReadSessions(unittest.TestCase):
    def test_read_sample_like_csv(self):
        csv_text = (
            "# synthetic example data\n"
            "date,start_time,duration_hours,gmv,viewers,orders,ad_spend\n"
            "2026-02-01,19:00,5.0,10000,5000,100,500\n"
            "2026-02-02,19:00,5.0,20000,8000,240,1000\n"
        )
        with tempfile.NamedTemporaryFile(
            "w", suffix=".csv", delete=False, encoding="utf-8"
        ) as f:
            f.write(csv_text)
            path = f.name
        try:
            sessions = main.read_sessions(path)
        finally:
            os.unlink(path)
        self.assertEqual(len(sessions), 2)
        self.assertEqual(sessions[0].date, "2026-02-01")
        self.assertAlmostEqual(sessions[1].gmv, 20000)

    def test_missing_column_raises(self):
        csv_text = "date,start_time,gmv\n2026-02-01,19:00,10000\n"
        with tempfile.NamedTemporaryFile(
            "w", suffix=".csv", delete=False, encoding="utf-8"
        ) as f:
            f.write(csv_text)
            path = f.name
        try:
            with self.assertRaises(ValueError):
                main.read_sessions(path)
        finally:
            os.unlink(path)


class TestReport(unittest.TestCase):
    def test_report_contains_metrics(self):
        sessions = [
            make_session("2026-02-01", 10000, 5000, 100, 5.0, 500),
            make_session("2026-02-02", 20000, 8000, 240, 5.0, 1000),
        ]
        m = main.compute_metrics(sessions)
        report = main.generate_report(m)
        self.assertIn("# 直播复盘报告", report)
        self.assertIn("30,000.00", report)  # total GMV
        self.assertIn("2.62%", report)  # 340 / 13000
        self.assertIn("## 关键结论", report)
        self.assertIn("## 下一步动作", report)

    def test_report_without_spend_has_no_roi_row(self):
        sessions = [make_session("2026-02-01", 8000, 4000, 80)]
        m = main.compute_metrics(sessions)
        report = main.generate_report(m)
        self.assertNotIn("| 投放 ROI", report)
        self.assertIn("没有投放花费", report)


class TestLlmHook(unittest.TestCase):
    def test_call_llm_without_key_returns_none(self):
        saved = os.environ.pop("OPENAI_API_KEY", None)
        try:
            self.assertIsNone(main.call_llm("test prompt"))
        finally:
            if saved is not None:
                os.environ["OPENAI_API_KEY"] = saved

    def test_build_llm_prompt_contains_metrics(self):
        sessions = [make_session("2026-02-01", 10000, 5000, 100, 5.0, 500)]
        m = main.compute_metrics(sessions)
        prompt = main.build_llm_prompt(m)
        self.assertIn("10,000.00", prompt)
        self.assertIn("2.00%", prompt)


if __name__ == "__main__":
    unittest.main()
