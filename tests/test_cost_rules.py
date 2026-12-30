"""Check that cost/prometheusrule.yaml holds the same rules as the plain file.

promtool can only read the plain rules file, but the Prometheus Operator
wants a PrometheusRule object. I keep both and let this test catch drift.
"""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLAIN = ROOT / "cost" / "rules" / "team-cost.rules.yml"
WRAPPED = ROOT / "cost" / "prometheusrule.yaml"


class CostRulesInSyncTest(unittest.TestCase):

    def test_same_groups(self):
        plain = PLAIN.read_text(encoding="utf-8").splitlines()
        plain = plain[plain.index("groups:"):]

        wrapped = WRAPPED.read_text(encoding="utf-8").splitlines()
        wrapped = wrapped[wrapped.index("spec:") + 1:]
        # Undo the two-space indent under "spec:".
        wrapped = [line[2:] for line in wrapped]

        self.assertEqual(plain, wrapped)


if __name__ == "__main__":
    unittest.main()
