import random
import unittest

from orbit_split.core import Share, allocate, invoice_digest

A, B, C = "G" + "A" * 55, "G" + "B" * 55, "G" + "C" * 55


class AllocateTests(unittest.TestCase):
    def test_exact_split(self):
        out = allocate(1_000_000_000, [Share(A, 5000), Share(B, 3000), Share(C, 2000)])
        self.assertEqual([o.stroops for o in out],
                         [500_000_000, 300_000_000, 200_000_000])

    def test_indivisible_total_largest_remainder(self):
        # 100.0000001 XLM at 50/30/20: the odd stroop goes to the largest
        # remainder (50% share, remainder .5) deterministically.
        out = allocate(1_000_000_001, [Share(A, 5000), Share(B, 3000), Share(C, 2000)])
        self.assertEqual(sum(o.stroops for o in out), 1_000_000_001)
        self.assertEqual(out[0].stroops, 500_000_001)

    def test_sum_always_exact_randomised(self):
        rng = random.Random(42)
        for _ in range(500):
            cuts = sorted(rng.sample(range(1, 10_000), 4))
            bps = [cuts[0], cuts[1] - cuts[0], cuts[2] - cuts[1],
                   cuts[3] - cuts[2], 10_000 - cuts[3]]
            shares = [Share(f"G{i}" + "X" * 54, b) for i, b in enumerate(bps)]
            total = rng.randint(10_000, 10**12)
            self.assertEqual(sum(o.stroops for o in allocate(total, shares)), total)

    def test_rejects_bad_weights(self):
        with self.assertRaises(ValueError):
            allocate(100, [Share(A, 5000), Share(B, 4000)])

    def test_rejects_duplicates_and_zero(self):
        with self.assertRaises(ValueError):
            allocate(100, [Share(A, 5000), Share(A, 5000)])
        with self.assertRaises(ValueError):
            allocate(2, [Share(A, 9999), Share(B, 1)])

    def test_xlm_formatting(self):
        out = allocate(1_234_567_891, [Share(A, 10_000)])
        self.assertEqual(out[0].xlm, "123.4567891")

    def test_invoice_digest_stable(self):
        self.assertEqual(invoice_digest({"b": 1, "a": 2}),
                         invoice_digest({"a": 2, "b": 1}))


if __name__ == "__main__":
    unittest.main()
