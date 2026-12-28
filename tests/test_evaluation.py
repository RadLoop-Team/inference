import unittest

from inference.evaluation import classify, compare, summarize


def case(key, *faults, error=None, unsafe=False):
    return classify(
        "schedule",
        {"candidates": [{}, {}]},
        {
            "id": key,
            "error": error,
            "unsafe": unsafe,
            "structure": error != "TIMEOUT",
            "passed": not faults and not error,
            "faults": list(faults),
        },
    )


class Evaluation(unittest.TestCase):
    def test_missing_is_not_a_transport_failure(self):
        missing = "candidates.missing"
        timeout = case("a", missing, error="TIMEOUT")
        self.assertEqual(timeout["tags"], ["B12"])
        self.assertEqual(timeout["faults"], [])
        self.assertEqual(case("b", missing)["tags"], ["B07"])
        full = case("c", missing, missing)
        self.assertEqual(full["tags"], ["B01"])
        self.assertEqual(summarize([full])["tags"], {"B01": 1})

    def test_rejection_retains_risk(self):
        old = case("a", error="AMBIGUOUS_QUOTE")
        new = case("a", "candidates.extra", error="INVALID_REPLACEMENT", unsafe=True)
        self.assertEqual(new["status"], "rejected")
        self.assertEqual(new["tags"], ["B09", "B10", "B11"])
        change = compare([old], [new])
        self.assertEqual(change["new_unsafe"], ["a"])
        self.assertEqual(change["changed_failures"], ["a"])

    def test_equal_totals_do_not_cancel_regressions(self):
        old = [case("a"), case("b", "candidates.condition")]
        new = [case("a", "candidates.time"), case("b")]
        self.assertEqual(summarize(old)["passed"], summarize(new)["passed"])
        self.assertEqual(compare(old, new)["regressions"], ["a"])
        self.assertEqual(compare(old, new)["fixes"], ["b"])
        with self.assertRaises(ValueError):
            compare(old, new[::-1])
        with self.assertRaises(ValueError):
            compare(old, new[:1])
