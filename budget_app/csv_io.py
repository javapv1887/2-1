"""CSV 교환 형식. 내부 ID는 다른 기입장으로 옮기지 않는다."""

import csv
from pathlib import Path
from typing import Iterable, Iterator

from .models import AppError, Transaction
from .storage import atomic_target

COLUMNS = ("date", "type", "category", "amount", "memo", "tags")
REQUIRED = set(COLUMNS[:4])


def read_csv(path: Path) -> Iterator[tuple[int, dict[str, str]]]:
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file, strict=True)
        header = reader.fieldnames or []
        if (not REQUIRED.issubset(header) or set(header).difference(COLUMNS)
                or len(set(header)) != len(header)):
            raise AppError(
                "CSV 헤더가 잘못되었습니다.",
                "date,type,category,amount,memo,tags를 사용하세요. memo와 tags는 생략 가능합니다.",
            )
        for row in reader:
            if None in row or None in row.values():
                raise AppError(
                    f"CSV {reader.line_num}행의 열 수가 헤더와 다릅니다.",
                    '쉼표가 있는 메모나 태그는 큰따옴표로 감싸세요. 예) "food,lunch"',
                )
            yield reader.line_num, row


def write_csv(path: Path, rows: Iterable[Transaction]) -> int:
    count = 0
    with atomic_target(path) as temp:
        with temp.open("w", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=COLUMNS)
            writer.writeheader()
            for row in rows:
                writer.writerow(row.csv_row())
                count += 1
    return count
