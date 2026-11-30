"""Measure the hallucination detector on hand-written faithful and fabricated answers.

Run from the backend folder:  python ../scripts/calibrate_grounding.py
Add your own examples to see how the check behaves on your domain before trusting it.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.evaluators import grounding_report  # noqa: E402
from app.seed import POLICY  # noqa: E402
from tests.grounding_fixtures import FAITHFUL, HALLUCINATED, HARD_HALLUCINATIONS  # noqa: E402

for min_support in (0.5, 0.6, 0.7):
    fp = sum(grounding_report(t, POLICY, min_support)["ratio"] < 0.9 for t in FAITHFUL)
    miss = sum(grounding_report(t, POLICY, min_support)["ratio"] >= 0.9 for t in HALLUCINATED)
    hard = sum(grounding_report(t, POLICY, min_support)["ratio"] < 0.9 for t in HARD_HALLUCINATIONS)
    print(f"min_support={min_support}: false alarms {fp}/{len(FAITHFUL)}, missed hallucinations {miss}/{len(HALLUCINATED)}, subtle fabrications caught {hard}/{len(HARD_HALLUCINATIONS)}")
