import csv
import json
import tempfile
import unittest
from pathlib import Path

from saos_karne.cli import (
    explore_uk2_json,
    match_lower_court_in_saos,
    organize_uk2_json,
    parse_cached_appeals,
    parse_results_file,
    write_uk2_json,
)
from saos_karne.api import API_URL, SaosClient


class Uk2JsonOutputTests(unittest.TestCase):
    def test_match_lower_court_in_saos_deduplicates_and_writes_csv(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            uk2_dir = root / "uk2"
            uk2_dir.mkdir()
            cache_dir = root / "cache"
            cache_dir.mkdir()
            form = {
                "metadane": {
                    "id": 42,
                    "sygnatura": "II AKa 10/24",
                },
                "formularz_uk2": {
                    "czesc_wstepna": {
                        "wyrok_sadu_pierwszej_instancji": {
                            "sad": "Sądu Okręgowego w Warszawie",
                            "sygnatura": "IV K 20/23",
                            "data": "2023-01-02",
                        }
                    }
                },
            }
            (uk2_dir / "42.json").write_text(
                json.dumps(form),
                encoding="utf-8",
            )
            (uk2_dir / "duplicate.json").write_text(
                json.dumps(form),
                encoding="utf-8",
            )

            client = SaosClient(cache_dir=cache_dir)
            search_url = f"{API_URL}/search/judgments"
            search_file = client._cache_file(
                search_url,
                {"caseNumber": "IV K 20/23", "pageSize": 50},
            )
            search_file.write_text(
                json.dumps({
                    "items": [{
                        "id": 99,
                        "judgmentType": "SENTENCE",
                        "division": {
                            "court": {"name": "Sąd Okręgowy w Warszawie"}
                        },
                    }]
                }),
                encoding="utf-8",
            )

            count, csv_path, summary_path = match_lower_court_in_saos(
                uk2_dir,
                cache_dir,
                root / "results",
                workers=1,
            )
            csv_text = csv_path.read_text(encoding="utf-8")
            summary_text = summary_path.read_text(encoding="utf-8")

            self.assertEqual(count, 1)
            self.assertIn("IV K 20/23", csv_text)
            self.assertIn("Found directly in SAOS: 1", summary_text)
            self.assertTrue(summary_path.is_file())

    def test_organize_uk2_json_copies_only_forms_by_year(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            uk2_dir = root / "uk2"
            uk2_dir.mkdir()
            (uk2_dir / "42.json").write_text(
                json.dumps(
                    {
                        "metadane": {"data_orzeczenia": "2024-01-02"},
                        "formularz_uk2": {"typ": "UK 2"},
                    }
                ),
                encoding="utf-8",
            )
            (uk2_dir / "43.json").write_text(
                json.dumps(
                    {
                        "metadane": {"data_orzeczenia": "2023-01-02"},
                        "blad": "Nie znaleziono formularza",
                    }
                ),
                encoding="utf-8",
            )

            processed, summary_path = organize_uk2_json(
                uk2_dir,
                root / "results",
            )

            copied = root / "results" / "uk2_by_year" / "2024" / "42.json"
            not_copied = root / "results" / "uk2_by_year" / "2023" / "43.json"
            summary_text = summary_path.read_text(encoding="utf-8")
            self.assertEqual(processed, 1)
            self.assertTrue(copied.is_file())
            self.assertFalse(not_copied.exists())
            self.assertTrue((uk2_dir / "42.json").is_file())
            self.assertIn("2024", summary_text)

    def test_explore_uk2_json_writes_csv_and_summary(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            uk2_dir = root / "uk2"
            uk2_dir.mkdir()
            (uk2_dir / "42.json").write_text(
                json.dumps(
                    {
                        "metadane": {
                            "id": 42,
                            "sygnatura": "II AKa 10/24",
                            "data_orzeczenia": "2024-01-02",
                            "sad": "Sąd Apelacyjny w Warszawie",
                        },
                        "formularz_uk2": {
                            "typ": "UK 2",
                            "czesc_wstepna": {
                                "podmiot_wnoszacy_apelacje": {
                                    "wybrane": ["oskarżony"]
                                },
                                "granice_zaskarzenia": {
                                    "kierunek": "na korzyść",
                                    "zakres": "w całości",
                                    "zarzuty": {
                                        "podniesione": [
                                            {"podstawa": "art. 438 pkt 2 k.p.k."}
                                        ]
                                    },
                                    "wnioski": {"wybrane": ["zmiana"]},
                                },
                            },
                        },
                    }
                ),
                encoding="utf-8",
            )
            (uk2_dir / "43.json").write_text("{not-json", encoding="utf-8")

            processed, csv_path, summary_path = explore_uk2_json(
                uk2_dir,
                root / "results",
            )

            csv_text = csv_path.read_text(encoding="utf-8")
            summary_text = summary_path.read_text(encoding="utf-8")

        self.assertEqual(processed, 2)
        self.assertIn("II AKa 10/24", csv_text)
        self.assertNotIn("niepoprawny JSON", csv_text)
        self.assertIn("Wykluczone z tabeli: 1", summary_text)
        self.assertIn("Pliki z formularzem UK 2: 1", summary_text)

    def test_writes_parser_result_to_file_named_by_saos_id(self) -> None:
        class FakeClient:
            def judgment(self, judgment_id):
                return {
                    "data": {
                        "id": judgment_id,
                        "courtCases": [{"caseNumber": "II AKa 10/24"}],
                        "judgmentDate": "2024-01-02",
                        "judgmentType": "JUDGMENT",
                        "division": {
                            "court": {"name": "Sąd Apelacyjny"},
                            "name": "II Wydział",
                        },
                        "textContent": "<html><body>No form</body></html>",
                    }
                }

        with tempfile.TemporaryDirectory() as temporary_directory:
            output_dir = Path(temporary_directory)
            output_file = write_uk2_json(FakeClient(), 42, output_dir)
            result = json.loads(output_file.read_text(encoding="utf-8"))

        self.assertEqual(output_file.name, "42.json")
        self.assertEqual(result["metadane"]["sygnatura"], "II AKa 10/24")
        self.assertIn("blad", result)

    def test_parse_cache_processes_only_matching_full_aka_judgments(self) -> None:
        def judgment(
            judgment_id: int,
            case_number: str,
            date: str,
            court: str,
        ) -> dict:
            return {
                "data": {
                    "id": judgment_id,
                    "courtCases": [{"caseNumber": case_number}],
                    "judgmentDate": date,
                    "judgmentType": "JUDGMENT",
                    "division": {
                        "court": {"name": court},
                        "name": "II Wydział",
                    },
                    "textContent": "<html><body>No form</body></html>",
                }
            }

        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            cache_dir = root / "cache"
            cache_dir.mkdir()
            (cache_dir / "aka-match.json").write_text(
                json.dumps(judgment(42, "II AKa 10/24", "2024-01-02", "Sąd Apelacyjny w Warszawie")),
                encoding="utf-8",
            )
            (cache_dir / "aka-other-year.json").write_text(
                json.dumps(judgment(43, "II AKa 11/23", "2023-01-02", "Sąd Apelacyjny w Warszawie")),
                encoding="utf-8",
            )
            (cache_dir / "other-repertory.json").write_text(
                json.dumps(judgment(44, "II ACa 12/24", "2024-01-02", "Sąd Apelacyjny w Warszawie")),
                encoding="utf-8",
            )
            (cache_dir / "search-page.json").write_text(
                json.dumps({"items": [{"id": 42}]}),
                encoding="utf-8",
            )

            count = parse_cached_appeals(
                cache_dir,
                root / "parsed",
                years=(2024,),
                courts=("Warszawa",),
            )
            result = json.loads(
                (root / "parsed" / "42.json").read_text(encoding="utf-8")
            )

        self.assertEqual(count, 1)
        self.assertEqual(result["metadane"]["id"], 42)

    def test_parse_results_uses_only_unique_ids_from_csv_and_cache(self) -> None:
        def judgment(judgment_id: int) -> dict:
            return {
                "data": {
                    "id": judgment_id,
                    "courtCases": [{"caseNumber": f"II AKa {judgment_id}/24"}],
                    "judgmentDate": "2024-01-02",
                    "judgmentType": "JUDGMENT",
                    "division": {
                        "court": {"name": "Sąd Apelacyjny"},
                        "name": "II Wydział",
                    },
                    "textContent": "<html><body>No form</body></html>",
                }
            }

        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            cache_dir = root / "cache"
            cache_dir.mkdir()
            results_file = root / "results.csv"
            with results_file.open("w", encoding="utf-8", newline="") as file:
                writer = csv.writer(file)
                writer.writerow(["id", "appeal_case_number"])
                writer.writerow([42, "II AKa 42/24"])
                writer.writerow([42, "II AKa 42/24"])

            client = SaosClient(cache_dir=cache_dir)
            cache_file = client._cache_file(
                f"{API_URL}/judgments/42",
                None,
            )
            cache_file.write_text(
                json.dumps(judgment(42)),
                encoding="utf-8",
            )

            count = parse_results_file(results_file, cache_dir, root / "parsed")
            result = json.loads(
                (root / "parsed" / "42.json").read_text(encoding="utf-8")
            )

        self.assertEqual(count, 1)
        self.assertEqual(result["metadane"]["id"], 42)
        self.assertFalse((root / "parsed" / "43.json").exists())


if __name__ == "__main__":
    unittest.main()
