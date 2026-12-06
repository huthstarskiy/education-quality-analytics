"""Сверка базы с объемами и показателями исходного эксперимента."""

from tests.common import ApplicationTest


class MonitoringDataTest(ApplicationTest):
    def test_import_counts_and_integrity(self):
        counts = self.services["repo"].summary_counts()
        self.assertEqual(counts["organizations"], 2378)
        self.assertEqual(counts["annual"], 13956)
        self.assertEqual(counts["raw"], 9316)
        self.assertEqual(counts["models"], 8)
        self.assertTrue(self.db.integrity())

    def test_head_scores_and_counters(self):
        current = self.services["repo"].annual(1943, 2025)
        self.assertAlmostEqual(current["admission_score"], 55.92)
        self.assertAlmostEqual(current["peer_median"], 60.36)
        self.assertAlmostEqual(current["score_gap"], -4.44)
        self.assertEqual(current["student_count"], 15716)
        self.assertAlmostEqual(current["degree_share"], 77.78)
        self.assertEqual(current["practice_partners"], 120)

    def test_historical_branch_count(self):
        self.assertEqual(len(self.services["repo"].branches()), 9)
        self.assertEqual(len(self.services["repo"].university_rows(2025)), 6)
        self.assertEqual(len(self.services["repo"].history(1943)), 11)

    def test_comparison_matches_experiment(self):
        result = self.services["analytics"].comparison(1943, 2025, "admission_score")
        self.assertAlmostEqual(result["summary"]["median"], 60.36)
        self.assertAlmostEqual(result["summary"]["gap"], -4.44)
        self.assertGreater(result["summary"]["count"], 20)
        self.assertEqual(sum(row["selected"] for row in result["full_rows"]), 1)

    def test_raw_filters_and_pagination(self):
        repo = self.services["repo"]
        first = repo.raw_page(page=1)
        second = repo.raw_page(page=2)
        self.assertEqual(first.total, 9316)
        self.assertEqual(len(first.rows), 30)
        self.assertNotEqual(first.rows[0]["record_id"], second.rows[0]["record_id"])
        filtered = repo.raw_page(1943, 2025, "СТУДЕНТ", True)
        self.assertGreater(filtered.total, 0)
        self.assertTrue(all(row["id"] == 1943 and row["year"] == 2025 for row in filtered.rows))

    def test_directory_cyrillic_search(self):
        rows = self.services["repo"].select_organizations(2025, "all", "ВИТТЕ")
        self.assertEqual(len(rows), 6)

    def test_missing_score_not_zero(self):
        row = self.services["repo"].annual(12012792, 2025)
        self.assertIsNone(row["admission_score"])
        self.assertIsNone(row["peer_median"])
