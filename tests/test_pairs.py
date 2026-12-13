import json
from pathlib import Path
import subprocess
import sys
import unittest

from qospairs import audit, compare, parse

MIXED = Path("examples/mixed.txt").read_text()
PUB, SUB = parse(MIXED)
BASE = SUB[0]


class Tests(unittest.TestCase):
    def test_asymmetric(self):
        for key, lower, higher in [("Reliability", "BEST_EFFORT", "RELIABLE"),
                                   ("Durability", "VOLATILE", "TRANSIENT_LOCAL"),
                                   ("Liveliness", "AUTOMATIC", "MANUAL_BY_TOPIC"),
                                   ("Deadline", "Infinite", "10000 nanoseconds"),
                                   ("Liveliness lease duration", "500 nanoseconds", "2 nanoseconds")]:
            a, b = {**BASE, key: lower}, {**BASE, key: higher}
            self.assertEqual(compare(a, b)["blocking"], [key])
            self.assertEqual(compare(b, a)["status"], "compatible")

    def test_partial_and_latched(self):
        result = audit(MIXED)
        self.assertEqual(result["counts"], {"compatible": 1, "incompatible": 1})
        self.assertTrue(result["pairs"][1]["notes"])

    def test_unknown(self):
        for value in ("UNKNOWN", "SYSTEM_DEFAULT", "other"):
            self.assertEqual(compare({**BASE, "Durability": value}, BASE)["status"], "unknown")
        self.assertEqual(compare({**BASE, "Deadline": "0 nanoseconds"}, BASE)["status"], "unknown")

    def test_type(self):
        self.assertEqual(compare({**BASE, "Topic type": "other"}, BASE)["blocking"], ["Topic type"])

    def test_multiple_reasons(self):
        row = compare({**PUB[0], "Deadline": "Infinite"},
                      {**BASE, "Deadline": "123 nanoseconds", "Durability": "TRANSIENT_LOCAL"})
        self.assertEqual(row["blocking"], ["Reliability", "Durability", "Deadline"])

    def test_malformed(self):
        for text in ("", MIXED + "\n" + MIXED, MIXED.replace("count: 2", "count: 1"),
                     MIXED.replace("Endpoint type:", "Unknown:"),
                     MIXED.split("Subscription count")[0] + "Subscription count: 0"):
            with self.assertRaises(ValueError):
                audit(text)

    def test_hidden_identity(self):
        text = MIXED.replace("QoS profile:", "GID: PRIVATE\nQoS profile:")
        self.assertNotIn("PRIVATE", json.dumps(audit(text, show_names=True)))
        self.assertNotIn("camera", json.dumps(audit(text)))
        self.assertEqual(audit(text, show_names=True)["endpoints"][0]["node"], "/demo/camera")

    def test_cli(self):
        for raw, status in [(MIXED, 1), (MIXED.replace("BEST_EFFORT", "RELIABLE"), 0),
                            (MIXED.replace("BEST_EFFORT", "UNKNOWN"), 3), ("broken", 2)]:
            p = subprocess.run([sys.executable, "-m", "qospairs", "-", "--json",
                                "--try-reliability", "BEST_EFFORT"], input=raw, text=True, capture_output=True)
            self.assertEqual(p.returncode, status, p.stderr)
            if status == 1:
                row = json.loads(p.stdout)["pairs"][0]
                self.assertEqual(row["scenario"]["status"], "compatible")
                self.assertEqual(row["status"], "incompatible")
