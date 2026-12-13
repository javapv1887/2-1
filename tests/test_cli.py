import csv
import io
import json
import subprocess
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from budget_app.cli import main
from budget_app.service import BudgetService, Filters
from budget_app.storage import LedgerStore, open_ledger


class LedgerTest(unittest.TestCase):
    def setUp(self) -> None:
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.data = self.root / "my ledger"
        self.transactions = self.data / "transactions.jsonl"
        self.csv = self.root / "거래.csv"

    def cli(self, *args: str, stdin: str = "", fail: bool = False) -> str:
        out, err = io.StringIO(), io.StringIO()
        with patch("sys.stdin", io.StringIO(stdin)), redirect_stdout(out), redirect_stderr(err):
            code = main(["-data-dir", str(self.data), *args])
        if fail:
            self.assertNotEqual(code, 0, args)
            self.assertIn("[오류]", err.getvalue())
            self.assertIn("[힌트]", err.getvalue())
            self.assertNotIn("Traceback", err.getvalue())
            return err.getvalue()
        self.assertEqual(code, 0, err.getvalue())
        self.assertEqual(err.getvalue(), "")
        return out.getvalue()

    def add(self, date: str, amount: int = 1000, category: str = "food",
            kind: str = "expense", memo: str = "점심", tags: str = "식사, meal") -> str:
        values = [date, kind, category, str(amount), memo, tags]
        result = self.cli("add", stdin="\n".join(values) + "\n")
        self.assertIn("[저장 완료] id=TX-", result)
        return result.split("id=")[-1].strip()

    def test_entrypoint_and_exit_status(self) -> None:
        for command, expected in [(["category", "list"], 0), (["delete", "--id", "none"], 1)]:
            result = subprocess.run(
                [sys.executable, "-m", "budget_app", *command, "--data-dir", str(self.data)],
                capture_output=True, text=True, cwd=Path(__file__).resolve().parents[1],
            )
            self.assertEqual(result.returncode, expected, result.stderr)
            self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(
            {path.name for path in self.data.glob("*.jsonl")},
            {"transactions.jsonl", "categories.jsonl", "budgets.jsonl", "recurring.jsonl"},
        )
        (self.data / "categories.jsonl").write_text("", encoding="utf-8")
        self.assertIn("food", self.cli("category", "list"))

    def test_help_at_all_levels_does_not_create_files(self) -> None:
        commands = ["", "add", "list", "search", "summary", "update", "delete", "import", "export",
                    "backup", "category", "category add", "category list", "category remove",
                    "budget", "budget set", "budget show", "recurring", "recurring add",
                    "recurring list", "recurring remove", "recurring generate"]
        for command in commands:
            with self.subTest(command=command), redirect_stdout(io.StringIO()) as out:
                with self.assertRaises(SystemExit) as exit_result:
                    main(["--data-dir", str(self.data), *command.split(), "-help"])
                self.assertEqual(exit_result.exception.code, 0)
                self.assertIn("--help", out.getvalue())
        self.assertFalse(self.data.exists())

    def test_latest_first_and_combined_search(self) -> None:
        first = self.add("2024-01-04", memo="Cafe 점심")
        last = self.add("2024-01-31", memo="CAFE 저녁")
        self.add("2024-01-15", memo="Cafe", tags="meals")
        self.add("2024-01-28", category="etc", memo="Cafe")
        self.add("2024-01-30", kind="income", memo="Cafe")
        self.add("2024-02-01", memo="Cafe")
        output = self.cli("list", "--limit", "2")
        self.assertEqual(output.count("TX-"), 2)
        self.assertLess(output.index("2024-02-01"), output.index(last))
        result = self.cli("search", "-from", "2024-01-04", "--to", "2024-01-31",
                          "-category", "food", "--type", "expense", "-q", "cafe", "-tag", "meal")
        self.assertEqual(result.count("TX-"), 2)
        self.assertLess(result.index(last), result.index(first))
        self.assertIn("데이터 없음", self.cli("search", "-q", "찾는 단어 없음"))

    def test_update_keeps_id_and_reorders_then_delete(self) -> None:
        target = self.add("2024-01-05")
        other = self.add("2024-01-06")
        self.cli("update", "-id", target, "-date", "2024-02-29", "--type", "income",
                 "-category", "salary", "--amount", "20000", "-memo", "", "--tags", "")
        output = self.cli("list")
        self.assertLess(output.index(target), output.index(other))
        row = json.loads(self.transactions.read_text(encoding="utf-8").splitlines()[0])
        self.assertEqual(row, dict(id=target, date="2024-02-29", type="income", category="salary",
                                   amount=20000, memo="", tags=[]))
        self.cli("update", "--id", target, "--memo", "수정")
        self.assertIn("20000", self.cli("search", "-q", "수정"))
        self.cli("delete", "--id", target)
        original = self.transactions.read_bytes()
        self.assertNotIn(target, self.cli("list"))
        self.assertIn("없는 데이터", self.cli("delete", "-id", target, fail=True))
        self.assertIn("없는 데이터", self.cli("update", "-id", target, "-amount", "1", fail=True))
        self.assertEqual(original, self.transactions.read_bytes())

    def test_invalid_inputs_do_not_modify_transactions(self) -> None:
        target = self.add("2024-01-15")
        original = self.transactions.read_bytes()
        for line in ("2023-02-29", "2024-1-01", "2024-01-01\nunknown",
                     "2024-01-01\nexpense\nnone", "2024-01-01\nexpense\nfood\n0", ""):
            self.cli("add", stdin=line, fail=True)
        for key, value in [("amount", "-1"), ("amount", "0"), ("amount", "1.5"), ("date", "2024-02-30"),
                           ("category", "미등록"), ("type", "other")]:
            self.cli("update", "-id", target, "-" + key, value, fail=True)
        self.cli("update", "-id", target, fail=True)
        self.cli("list", "-limit", "0", fail=True)
        self.cli("summary", "-month", "2024-13", fail=True)
        self.cli("summary", "-month", "2024-01", "-top", "-1", fail=True)
        self.cli("budget", "set", "-month", "2024-01", "-amount", "0", fail=True)
        self.cli("search", "-from", "2024-02-01", "-to", "2024-01-01", fail=True)
        self.cli("search", "-type", "wrong", fail=True)
        self.cli("delete", fail=True)
        self.assertEqual(original, self.transactions.read_bytes())

    def test_categories_and_references(self) -> None:
        self.cli("category", "add", stdin="교육\n")
        self.assertIn("교육", self.cli("category", "list"))
        self.cli("category", "add", "-name", "교육", fail=True)
        self.cli("category", "add", "-name", "   ", fail=True)
        target = self.add("2024-03-01", category="교육")
        self.assertIn("사용 중", self.cli("category", "remove", "--name", "교육", fail=True))
        self.cli("delete", "--id", target)
        self.cli("category", "remove", stdin="교육\n")
        self.assertNotIn("교육", self.cli("category", "list"))

    def test_summary_top_budget_and_empty_month(self) -> None:
        self.add("2024-01-01", 2000, "salary", "income")
        self.add("2024-01-01", 600)
        self.add("2024-01-15", 400)
        self.add("2024-01-31", 500, "rent")
        self.add("2024-02-01", 10000, "rent")
        self.cli("budget", "set", "--month", "2024-01", "--amount", "1200")
        self.assertIn("1200원", self.cli("budget", "show", "-month", "2024-01"))
        summary = self.cli("summary", "--month", "2024-01", "-top", "1")
        for text in ("총 수입: 2000원", "총 지출: 1500원", "잔액: 500원", "125.0%",
                     "[경고] 예산 초과 300원", "1) food 1000원"):
            self.assertIn(text, summary)
        self.assertNotIn("rent", summary)
        self.cli("budget", "set", "-month", "2024-01", "-amount", "1500")
        self.assertNotIn("경고", self.cli("summary", "-month", "2024-01"))
        self.assertIn("데이터 없음", self.cli("summary", "--month", "2024-03"))

    def test_csv_round_trip_new_id_and_selection(self) -> None:
        target = self.add("2024-01-01", memo='점심, "국수"')
        self.add("2024-01-31")
        self.add("2024-02-01")
        self.assertIn("2건", self.cli("export", "-out", str(self.csv), "-month", "2024-01"))
        self.cli("export", "--out", str(self.csv), "-from", "2024-01-01", "--to", "2024-01-01")
        with self.csv.open(encoding="utf-8", newline="") as file:
            rows = list(csv.reader(file))
        self.assertEqual(rows, [["date", "type", "category", "amount", "memo", "tags"],
                                ["2024-01-01", "expense", "food", "1000", '점심, "국수"', "식사,meal"]])
        self.cli("delete", "-id", target)
        self.assertIn("imported=1", self.cli("import", "--from", str(self.csv)))
        found = self.cli("search", "-tag", "식사", "-q", "국수")
        self.assertNotIn(target, found)
        self.assertIn("TX-", found)

    def test_bad_csv_is_rejected_as_a_unit(self) -> None:
        self.add("2024-01-01")
        original = self.transactions.read_bytes()
        valid = "date,type,category,amount\n2024-03-04,income,salary,123\n"
        for text in ("", "type,category,amount\n", valid + "2024-01-02,expense,food,0\n",
                     valid + "2024-02-01,expense,books,500\n", valid + "a,b,c,d,e\n", valid + '"foo'):
            self.csv.write_text(text, encoding="utf-8")
            with patch("budget_app.storage.CHUNK_SIZE", 1):
                self.cli("import", "-from", str(self.csv), fail=True)
            self.assertEqual(self.transactions.read_bytes(), original)
        self.csv.write_bytes(b"\xff\xff")
        self.cli("import", "--from", str(self.csv), fail=True)
        self.cli("export", "--out", str(self.csv), fail=True)
        self.cli("export", "--out", str(self.csv), "--from", "2024-01-01", fail=True)
        self.cli("export", "--out", str(self.transactions), "-month", "2024-01", fail=True)
        self.assertEqual(self.transactions.read_bytes(), original)
        self.assertEqual(self.csv.read_bytes(), b"\xff\xff")

    def test_merge_batches_with_unsorted_dates(self) -> None:
        self.add("2024-01-12")
        with self.csv.open("w", encoding="utf-8-sig") as file:
            file.write("date,type,category,amount\n")
            for i in range(67):
                file.write(f"2024-01-{i % 31 + 1:02},expense,food,1000\n")
        with patch("budget_app.storage.CHUNK_SIZE", 2):
            self.assertIn("imported=67", self.cli("import", "--from", str(self.csv)))
        stored = list(LedgerStore(self.data).transactions)
        self.assertEqual(len({row.id for row in stored}), 68)
        dates = [row.date for row in stored]
        self.assertEqual(dates, sorted(dates, reverse=True))

    def test_lazy_read_and_corruption_protection(self) -> None:
        target = self.add("2024-01-15")
        with self.transactions.open("ab") as file:
            file.write(b"{invalid}\n")
        original = self.transactions.read_bytes()
        self.assertIn(target, self.cli("list", "-limit", "1"))
        service = BudgetService(LedgerStore(self.data))
        self.assertEqual(next(service.search(Filters(tag="meal"))).id, target)
        self.assertIn("2행", self.cli("list", fail=True))
        self.cli("delete", "-id", target, fail=True)
        self.cli("update", "--id", target, "--amount", "1", fail=True)
        self.assertEqual(self.transactions.read_bytes(), original)
        self.csv.write_text("원본", encoding="utf-8")
        self.cli("export", "--out", str(self.csv), "--month", "2024-01", fail=True)
        self.assertEqual(self.csv.read_text(encoding="utf-8"), "원본")

    def test_failed_replace_leaves_no_partial_file(self) -> None:
        target = self.add("2024-01-01")
        before = {path: path.read_bytes() for path in self.data.iterdir()}
        with patch("budget_app.storage.os.replace", side_effect=OSError("교체 실패")):
            self.cli("delete", "--id", target, fail=True)
        self.assertEqual(before, {path: path.read_bytes() for path in self.data.iterdir()})

    def test_simultaneous_writer_cannot_overwrite_data(self) -> None:
        target = self.add("2024-01-01")
        with open_ledger(self.data):
            self.cli("delete", "--id", target, fail=True)
        self.assertIn(target, self.cli("list"))
        self.cli("delete", "--id", target)
        self.assertIn("데이터 없음", self.cli("list"))

    def test_recurring_month_end_dedup_and_backup(self) -> None:
        output = self.cli("recurring", "add", stdin="31\nexpense\nrent\n700\n월세\n고정\n")
        self.assertIn("id=RC-", output)
        rule_id = output.split("id=")[-1].strip()
        self.assertIn(rule_id, self.cli("recurring", "list"))
        self.cli("category", "remove", "-name", "rent", fail=True)
        for month in ("2024-02", "2025-02"):
            self.assertIn("1건", self.cli("recurring", "generate", "-month", month))
            self.assertIn("0건", self.cli("recurring", "generate", "-month", month))
        self.cli("recurring", "remove", "-id", rule_id)
        result = self.cli("list")
        self.assertIn("2024-02-29", result)
        self.assertIn("2025-02-28", result)
        self.cli("backup")
        archive, = (self.data / "backups").glob("budget-*.zip")
        with ZipFile(archive) as backup:
            self.assertEqual(len(backup.namelist()), 4)
            for path in self.data.glob("*.jsonl"):
                self.assertEqual(backup.read(path.name), path.read_bytes())
