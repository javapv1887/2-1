"""한 행씩 출력하는 콘솔 표와 월 요약."""

import unicodedata
from typing import Iterable

from .models import RecurringRule, Transaction
from .service import Summary


def pad(text: str, width: int, *, right: bool = False) -> str:
    cells = sum(
        2 if unicodedata.east_asian_width(char) in "WF" else 1
        for char in text if not unicodedata.combining(char)
    )
    spaces = " " * max(0, width - cells)
    return spaces + text if right else text + spaces


def print_rows(rows: Iterable[Transaction | RecurringRule], *, rules: bool = False) -> None:
    first = True
    for row in rows:
        if first:
            print(" | ".join([
                pad("규칙 ID" if rules else "거래 ID", 35), pad("반복일" if rules else "날짜", 10),
                pad("타입", 7), pad("카테고리", 12), pad("금액(원)", 10, right=True), "메모 / 태그",
            ]))
            first = False
        when = row.date if isinstance(row, Transaction) else f"매월 {row.day}일"
        notes = " ".join([row.memo, *(f"#{tag}" for tag in row.tags)]).strip()
        notes = notes.replace("\r", "\\r").replace("\n", "\\n")
        print(" | ".join([
            pad(row.id, 35), pad(when, 10), pad(row.type, 7), pad(row.category, 12),
            pad(str(row.amount), 10, right=True), notes,
        ]))
    if first:
        print("데이터 없음")


def print_summary(month: str, summary: Summary, top: int) -> None:
    print(f"[{month}]")
    if not summary.income and not summary.expense:
        print("데이터 없음")
    print(f"총 수입: {summary.income}원")
    print(f"총 지출: {summary.expense}원")
    print(f"잔액: {summary.balance}원")
    if summary.budget is not None:
        budget = summary.budget
        tenths = (summary.expense * 1000 + budget // 2) // budget
        print(f"예산: {budget}원 (사용률 {tenths // 10}.{tenths % 10}%)")
        if summary.expense > budget:
            print(f"[경고] 예산 초과 {summary.expense - budget}원")
        else:
            print(f"남은 예산: {budget - summary.expense}원")
    print(f"\n지출 TOP {top}")
    if not summary.top:
        print("지출 내역 없음")
    for rank, (name, amount) in enumerate(summary.top, 1):
        print(f"{rank}) {name} {amount}원")
