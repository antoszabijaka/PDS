import unittest

from bs4 import BeautifulSoup

from uk2_parser import parse_table, table_records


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


if __name__ == "__main__":
    unittest.main()
