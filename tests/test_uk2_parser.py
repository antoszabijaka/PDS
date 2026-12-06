import unittest

from bs4 import BeautifulSoup

from uk2_parser import norm, parse_table, parse_uk2_html, table_records


class ParseTableRowspanTests(unittest.TestCase):
    def setUp(self) -> None:
        html = """
        <table>
          <tr><th>lp</th><th>facts</th><th>evidence</th></tr>
          <tr>
            <td rowspan="2">1</td>
            <td>fact one</td>
            <td>evidence one</td>
          </tr>
          <tr>
            <td>fact two</td>
            <td>evidence two</td>
          </tr>
        </table>
        """
        table = BeautifulSoup(html, "html.parser").table
        self.rows = parse_table(table)

    def test_cells_after_rowspan_keep_their_table_columns(self) -> None:
        second_data_row = self.rows[2]
        self.assertEqual(
            [(cell.col, cell.flat) for cell in second_data_row.cells],
            [(1, "fact two"), (2, "evidence two")],
        )

    def test_records_keep_values_under_the_correct_headers(self) -> None:
        self.assertEqual(
            table_records(self.rows, ["lp", "facts", "evidence"]),
            [
                {"lp": "1", "facts": "fact one", "evidence": "evidence one"},
                {"lp": 2, "facts": "fact two", "evidence": "evidence two"},
            ],
        )

    def test_colspan_skips_every_column_occupied_by_rowspan(self) -> None:
        html = """
        <table>
          <tr><td rowspan="2">left</td><td rowspan="2">middle</td></tr>
          <tr><td colspan="2">right pair</td><td>last</td></tr>
        </table>
        """
        table = BeautifulSoup(html, "html.parser").table
        rows = parse_table(table)
        self.assertEqual(
            [(cell.col, cell.colspan, cell.flat) for cell in rows[1].cells],
            [(2, 2, "right pair"), (4, 1, "last")],
        )


class ParseUk2CheckboxTests(unittest.TestCase):
    def test_checkbox_in_own_cell_uses_adjacent_label_and_separates_annex(self) -> None:
        html = """
        <table>
          <tr><td>Formularz UK 2</td></tr>
          <tr><td>0.11.3. Granice zaskarżenia</td></tr>
          <tr><td>0.11.3.1. Kierunek i zakres zaskarżenia</td></tr>
          <tr><td>☒ na korzyść</td></tr>
          <tr><td>0.11.3.2. Podniesione zarzuty</td></tr>
          <tr>
            <td>☒</td>
            <td>art. 438 pkt 1 k.p.k. – obraza prawa materialnego</td>
          </tr>
          <tr>
            <td>☐</td>
            <td>art. 439 k.p.k.</td>
          </tr>
          <tr><td>0.11.4. Wnioski</td></tr>
          <tr>
            <td>☒</td><td>uchylenie</td>
            <td>☐</td><td>zmiana</td>
          </tr>
        </table>
        <table>
          <tr><td>0.11.3. Granice zaskarżenia</td></tr>
          <tr><td>Kolejny numer załącznika 1</td></tr>
          <tr><td>Podmiot wnoszący apelację</td><td>obrońca</td></tr>
        </table>
        """

        parsed = parse_uk2_html(html)
        self.assertIsNotNone(parsed)
        assert parsed is not None
        limits = parsed["czesc_wstepna"]["granice_zaskarzenia"]

        self.assertEqual(
            limits["zarzuty"]["opcje"],
            [
                {
                    "podstawa": "art. 438 pkt 1 k.p.k.",
                    "opis": "obraza prawa materialnego",
                    "zaznaczone": True,
                },
                {
                    "podstawa": "art. 439 k.p.k.",
                    "opis": None,
                    "zaznaczone": False,
                },
            ],
        )
        self.assertEqual(
            limits["wnioski"]["opcje"],
            [
                {"opis": "uchylenie", "zaznaczone": True},
                {"opis": "zmiana", "zaznaczone": False},
            ],
        )
        self.assertEqual(len(parsed["zalaczniki"]), 1)
        self.assertEqual(limits["zarzuty"]["podniesione"], [limits["zarzuty"]["opcje"][0]])


class DashPlaceholderTests(unittest.TestCase):
    def test_dash_only_placeholders_are_empty_but_text_hyphens_remain(self) -> None:
        for placeholder in ("---", "-----", "———", "−−−"):
            with self.subTest(placeholder=placeholder):
                self.assertEqual(norm(placeholder), "")

        self.assertEqual(norm("art. 438 pkt 1a k.p.k."), "art. 438 pkt 1a k.p.k.")
        self.assertEqual(norm("stan faktyczny — wniosek"), "stan faktyczny — wniosek")
        self.assertEqual(norm("-"), "-")


if __name__ == "__main__":
    unittest.main()
