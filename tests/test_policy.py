import json
import unittest
from itertools import product
from pathlib import Path
from policy import Facts, decide


class PolicyTests(unittest.TestCase):
    def test_cases(self):
        cases = Path(__file__).resolve().parents[1] / "cases.json"
        for message, flags, tier, action in json.loads(cases.read_text()):
            with self.subTest(message=message):
                result = decide(Facts(**dict.fromkeys(flags, True)))
                self.assertEqual((result["tier"], result["action"]), (tier, action))

    def test_invariants(self):
        keys = Facts.__dataclass_fields__
        for values in product([False, True], repeat=len(keys)):
            facts = Facts(*values)
            result = decide(facts)
            if facts.opted_out or facts.sensitive or facts.uncertain:
                self.assertTrue(result["suppress_outbound"])
            if facts.sensitive or facts.uncertain:
                self.assertEqual(result["action"], "review")
            if result["action"] == "book":
                self.assertTrue(facts.fit and facts.need and facts.intent)
                self.assertGreaterEqual(result["points"], 70)
            self.assertNotEqual(decide(facts, timed_out=True)["action"], "clarify")

    def test_invalid_input(self):
        with self.assertRaises(ValueError):
            Facts(budget="false")
