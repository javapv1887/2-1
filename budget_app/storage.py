"""JSONL 순차 읽기, 날짜순 병합, 원자적 파일 교체."""

import heapq
import json
import os
from contextlib import contextmanager
from dataclasses import asdict
from datetime import datetime
from itertools import islice
from operator import attrgetter
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from typing import Generic, Iterable, Iterator, TypeVar
from zipfile import ZIP_DEFLATED, ZipFile

from .models import AppError, Budget, Category, RecurringRule, Transaction

Record = TypeVar("Record", Transaction, Category, Budget, RecurringRule)
DEFAULT_CATEGORIES = ("food", "transport", "rent", "salary", "etc")
LOCK_NAME = ".budget.lock"
CHUNK_SIZE = 4096
DATE_KEY = attrgetter("date")


@contextmanager
def atomic_target(path: Path) -> Iterator[Path]:
    """같은 디렉터리에서 완성한 파일만 원본과 교체한다."""
    with NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}.", delete=False) as tmp:
        temp_path = Path(tmp.name)
    try:
        yield temp_path
        os.replace(temp_path, path)
    finally:
        temp_path.unlink(missing_ok=True)


class JsonlFile(Generic[Record]):
    def __init__(self, path: Path, model: type[Record]) -> None:
        self.path = path
        self.model = model

    def __iter__(self) -> Iterator[Record]:
        with self.path.open("rb") as file:
            for number, line in enumerate(file, 1):
                if not line.strip():
                    continue
                try:
                    data = json.loads(line.decode("utf-8"))
                    if not isinstance(data, dict):
                        raise ValueError("JSON 객체가 필요합니다.")
                    if isinstance(data.get("tags"), list):
                        data["tags"] = tuple(data["tags"])
                    record = self.model(**data)
                except (ValueError, TypeError, AppError, RecursionError) as exc:
                    raise AppError(
                        f"{self.path}의 {number}행을 읽을 수 없습니다 ({exc}).",
                        "해당 행의 형식과 값을 확인하거나 백업을 복원하세요.",
                    ) from exc
                yield record

    def write(self, records: Iterable[Record]) -> None:
        with atomic_target(self.path) as temp:
            with temp.open("w", encoding="utf-8") as file:
                for record in records:
                    file.write(json.dumps(asdict(record), ensure_ascii=False) + "\n")
                file.flush()
                os.fsync(file.fileno())


def merge_by_date(*sources: Iterable[Transaction]) -> Iterator[Transaction]:
    # 각 입력이 이미 내림차순이므로 입력당 한 건만 미리 읽으면 된다.
    return heapq.merge(*sources, key=DATE_KEY, reverse=True)


class TransactionFile(JsonlFile[Transaction]):
    def __init__(self, path: Path) -> None:
        super().__init__(path, Transaction)

    def __iter__(self) -> Iterator[Transaction]:
        previous = None
        for row in super().__iter__():
            if previous is not None and row.date > previous:
                raise AppError(
                    f"{self.path}의 거래 순서가 잘못되었습니다 ({row.id}).",
                    "거래일 내림차순으로 복구한 뒤 다시 시도하세요.",
                )
            previous = row.date
            yield row

    def _excluding(self, target: str) -> Iterator[Transaction]:
        found = False
        for row in self:
            if row.id == target:
                if found:
                    raise AppError(f"중복 ID입니다 ({target}).", "거래 파일의 중복을 확인하세요.")
                found = True
            else:
                yield row
        if not found:
            raise missing_transaction(target)

    def change(self, new: Iterable[Transaction] = (), remove_id: str | None = None) -> None:
        """기존 한 건을 선택적으로 빼고 날짜 내림차순의 새 거래를 끼워 넣는다."""
        original = self if remove_id is None else self._excluding(remove_id)
        self.write(merge_by_date(new, original))

    def import_many(self, rows: Iterator[Transaction]) -> int:
        """입력 순서가 일정하지 않은 대용량 CSV도 작은 단위로 정렬한다."""
        count = 0
        runs: list[TransactionFile] = []
        with TemporaryDirectory(dir=self.path.parent) as scratch:
            while batch := list(islice(rows, CHUNK_SIZE)):
                count += len(batch)
                batch.sort(key=DATE_KEY, reverse=True)
                if not runs and len(batch) < CHUNK_SIZE:
                    self.change(batch)
                    return count
                run = TransactionFile(Path(scratch) / f"{count}.jsonl")
                run.write(batch)
                runs.append(run)
                # 한 번에 열리는 임시 파일 수를 제한한다.
                if len(runs) == 32:
                    combined = TransactionFile(Path(scratch) / f"merged-{count}.jsonl")
                    combined.write(merge_by_date(*runs))
                    for part in runs:
                        part.path.unlink()
                    runs = [combined]
            if runs:
                self.change(merge_by_date(*runs))
        return count


def missing_transaction(target: str) -> AppError:
    return AppError(f"없는 데이터입니다 (id={target}).", "list 또는 search에서 거래 ID를 확인하세요.")


class LedgerStore:
    def __init__(self, directory: Path) -> None:
        self.directory = directory
        directory.mkdir(parents=True, exist_ok=True)
        self.transactions = TransactionFile(directory / "transactions.jsonl")
        self.categories = JsonlFile(directory / "categories.jsonl", Category)
        self.budgets = JsonlFile(directory / "budgets.jsonl", Budget)
        self.rules = JsonlFile(directory / "recurring.jsonl", RecurringRule)
        self.files = (self.transactions, self.categories, self.budgets, self.rules)
        for store in self.files:
            if not store.path.exists():
                store.path.touch()
        if next(iter(self.categories), None) is None:
            self.categories.write(Category(name) for name in DEFAULT_CATEGORIES)

    def protects(self, path: Path) -> bool:
        if not path.exists():
            return False
        lock = self.directory / LOCK_NAME
        return any(path.samefile(store.path) for store in self.files) or (
            lock.exists() and path.samefile(lock)
        )

    def backup(self) -> Path:
        folder = self.directory / "backups"
        folder.mkdir(exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        target = folder / f"budget-{stamp}.zip"
        with atomic_target(target) as temp:
            with ZipFile(temp, "w", compression=ZIP_DEFLATED) as archive:
                for store in self.files:
                    archive.write(store.path, arcname=store.path.name)
        return target


@contextmanager
def open_ledger(directory: Path) -> Iterator[LedgerStore]:
    """동시에 실행한 두 명령이 서로의 변경을 덮어쓰는 것을 막는다."""
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / LOCK_NAME).open("a+b") as lock:
        try:
            if os.name == "nt":
                import msvcrt

                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except (BlockingIOError, PermissionError) as exc:
            raise AppError(
                f"저장 폴더를 잠글 수 없습니다 ({directory}).",
                "같은 기입장을 쓰는 다른 명령이 끝난 뒤 다시 시도하세요.",
            ) from exc
        # 정상 종료와 예외 발생 모두 파일이 닫힐 때 잠금이 풀린다.
        yield LedgerStore(directory)
