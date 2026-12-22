import unittest
from wn3pg.rank_audit import contributions, paired_range, shortlist


class RankTests(unittest.TestCase):
    def test_ties(self):
        r = dict(n=5, event_ranks={"a": [1, 1], "b": [2, 4]}, triangle_auc=5 / 6)
        self.assertEqual(shortlist(r, 2), (1, 2))
        self.assertEqual(contributions(r), {"a": 1, "b": 1 - 1 / 3})
        self.assertEqual(paired_range(r, r), (0, 0))

    def test_sensitivity(self):
        a = dict(n=4, event_ranks={"a": [1, 1], "b": [4, 4]}, free_auc=0.5)
        b = dict(n=4, event_ranks={"a": [1, 1], "b": [2, 2]}, free_auc=1)
        self.assertEqual(paired_range(a, b), (0, 1))
        self.assertEqual(shortlist(b, 2), (2, 2))
