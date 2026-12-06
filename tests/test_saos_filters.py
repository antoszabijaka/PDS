import unittest
from threading import Barrier

from saos_karne.analysis import _judgment_matches_filters, scan_appeals


class JudgmentFilterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.judgment = {
            "judgmentDate": "2024-05-17",
            "division": {
                "court": {"name": "Sąd Apelacyjny w Warszawie"}
            },
        }

    def test_matches_selected_year(self) -> None:
        self.assertTrue(
            _judgment_matches_filters(
                self.judgment,
                years=(2024,),
                courts=(),
            )
        )

    def test_rejects_different_year(self) -> None:
        self.assertFalse(
            _judgment_matches_filters(
                self.judgment,
                years=(2023,),
                courts=(),
            )
        )

    def test_matches_court_name_substring(self) -> None:
        self.assertTrue(
            _judgment_matches_filters(
                self.judgment,
                years=(),
                courts=("Warszawa",),
            )
        )

    def test_combines_year_and_court_filters(self) -> None:
        self.assertTrue(
            _judgment_matches_filters(
                self.judgment,
                years=(2024, 2023),
                courts=("Warszawa", "Kraków"),
            )
        )
        self.assertFalse(
            _judgment_matches_filters(
                self.judgment,
                years=(2024,),
                courts=("Kraków",),
            )
        )


class ScanDateQueryTests(unittest.TestCase):
    def test_sends_year_range_to_saos_and_keeps_exact_year_filter(self) -> None:
        class FakeClient:
            params = None

            def search(self, **params):
                self.params = params
                return {"info": {"totalResults": 0}, "items": []}

        client = FakeClient()
        scan = scan_appeals(
            client,
            years=(2023, 2025),
            scan_all_pages=True,
            count_only=True,
        )

        self.assertEqual(client.params["judgmentDateFrom"], "2023-01-01")
        self.assertEqual(client.params["judgmentDateTo"], "2025-12-31")
        self.assertEqual(scan.years, (2023, 2025))

    def test_fetches_all_scan_pages_concurrently(self) -> None:
        barrier = Barrier(2)

        class FakeClient:
            def search(self, **params):
                page_number = params["pageNumber"]
                if page_number == 0:
                    return {"info": {"totalResults": 3}, "items": []}
                barrier.wait(timeout=3)
                return {"items": [{"courtCases": [{"caseNumber": "I AC 1/24"}]}]}

        scan_appeals(
            FakeClient(),
            page_size=1,
            scan_all_pages=True,
            count_only=True,
            workers=2,
        )


if __name__ == "__main__":
    unittest.main()
