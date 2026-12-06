import unittest

from saos_karne.analysis import _judgment_matches_filters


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


if __name__ == "__main__":
    unittest.main()
