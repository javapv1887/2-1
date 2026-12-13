"""콘솔에 의존하지 않는 거래 관리, 집계, 가져오기 규칙."""

from collections import Counter
from dataclasses import dataclass
from itertools import chain
from pathlib import Path
from typing import Iterator, Mapping, TypedDict
from uuid import uuid4

from .csv_io import read_csv, write_csv
from .models import (
    AppError, Budget, Category, RecurringRule, Transaction,
    parse_tags, positive_int, valid_date, valid_month, valid_type,
)
from .storage import LedgerStore, missing_transaction


@dataclass(frozen=True)
class Filters:
    start: str | None = None
    end: str | None = None
    month: str | None = None
    category: str | None = None
    type: str | None = None
    query: str | None = None
    tag: str | None = None

    def __post_init__(self) -> None:
        if self.month is not None:
            valid_month(self.month)
        if self.start is not None:
            valid_date(self.start)
        if self.end is not None:
            valid_date(self.end)
        if self.start and self.end and self.start > self.end:
            raise AppError("시작일이 종료일보다 늦습니다.", "-from과 -to의 순서를 확인하세요.")
        if self.type is not None:
            valid_type(self.type)

    def matches(self, row: Transaction) -> bool:
        return (
            (self.month is None or row.date[:7] == self.month)
            and (self.start is None or self.start <= row.date)
            and (self.end is None or row.date <= self.end)
            and (self.category is None or row.category == self.category)
            and (self.type is None or row.type == self.type)
            and (self.query is None or self.query.casefold() in row.memo.casefold())
            and (self.tag is None or self.tag in row.tags)
        )


@dataclass(frozen=True)
class Summary:
    income: int
    expense: int
    top: list[tuple[str, int]]
    budget: int | None

    @property
    def balance(self) -> int:
        return self.income - self.expense


class EntryFields(TypedDict):
    type: str
    category: str
    amount: int
    memo: str
    tags: tuple[str, ...]


class BudgetService:
    def __init__(self, store: LedgerStore) -> None:
        self.store = store
        self.categories = [item.name for item in store.categories]

    def require_category(self, name: str) -> str:
        if name not in self.categories:
            raise AppError(
                f"등록되지 않은 카테고리입니다 ({name}).",
                "category list로 확인하거나 category add로 먼저 등록하세요.",
            )
        return name

    def add_category(self, name: str) -> None:
        if name in self.categories:
            raise AppError(f"이미 등록된 카테고리입니다 ({name}).", "다른 이름을 입력하세요.")
        self.store.categories.write(Category(item) for item in [*self.categories, name])
        self.categories.append(name)

    def remove_category(self, name: str) -> None:
        self.require_category(name)
        if any(row.category == name for row in chain(self.store.rules, self.store.transactions)):
            raise AppError(
                f"사용 중인 카테고리입니다 ({name}).",
                "이 카테고리를 쓰는 거래와 반복 규칙을 먼저 수정하거나 삭제하세요.",
            )
        self.store.categories.write(Category(item) for item in self.categories if item != name)
        self.categories.remove(name)

    def _fields(self, values: Mapping[str, str]) -> EntryFields:
        return EntryFields(
            type=values["type"].strip(),
            category=self.require_category(values["category"].strip()),
            amount=positive_int(values["amount"].strip()),
            memo=values.get("memo", ""),
            tags=parse_tags(values.get("tags", "")),
        )

    def _transaction(self, values: Mapping[str, str], target: str | None = None) -> Transaction:
        return Transaction(
            id=target or f"TX-{uuid4().hex}",
            date=values["date"].strip(),
            **self._fields(values),
        )

    def add(self, values: Mapping[str, str]) -> Transaction:
        row = self._transaction(values)
        self.store.transactions.change([row])
        return row

    def update(self, target: str, changes: dict[str, str]) -> None:
        if not changes:
            raise AppError("수정할 항목이 없습니다.", "-amount 15000처럼 바꿀 값을 지정하세요.")
        current = next((row for row in self.store.transactions if row.id == target), None)
        if current is None:
            raise missing_transaction(target)
        updated = self._transaction(current.csv_row() | changes, target)
        self.store.transactions.change([updated], remove_id=target)

    def delete(self, target: str) -> None:
        self.store.transactions.change(remove_id=target)

    def search(self, filters: Filters) -> Iterator[Transaction]:
        if filters.category is not None:
            self.require_category(filters.category)
        for row in self.store.transactions:
            if filters.start and row.date < filters.start:
                break
            if filters.month and row.date[:7] < filters.month:
                break
            if filters.matches(row):
                yield row

    def set_budget(self, month: str, amount: int) -> None:
        budget = Budget(month, amount)
        others = (row for row in self.store.budgets if row.month != month)
        self.store.budgets.write(chain(others, [budget]))

    def get_budget(self, month: str) -> int | None:
        valid_month(month)
        return next((row.amount for row in self.store.budgets if row.month == month), None)

    def summary(self, month: str, top: int) -> Summary:
        spending: Counter[str] = Counter()
        income = 0
        for row in self.search(Filters(month=month)):
            if row.type == "income":
                income += row.amount
            else:
                spending[row.category] += row.amount
        return Summary(income, sum(spending.values()), spending.most_common(top), self.get_budget(month))

    def import_csv(self, path: Path) -> int:
        def transactions() -> Iterator[Transaction]:
            for line, fields in read_csv(path):
                try:
                    yield self._transaction(fields)
                except AppError as exc:
                    raise AppError(f"CSV {line}행 오류. {exc}", exc.hint) from exc

        return self.store.transactions.import_many(transactions())

    def export_csv(self, path: Path, filters: Filters) -> int:
        if not filters.month and not (filters.start and filters.end):
            raise AppError("내보낼 기간이 필요합니다.", "-month 또는 -from과 -to를 함께 지정하세요.")
        if self.store.protects(path):
            raise AppError("저장 파일에 덮어쓸 수 없습니다.", "-out에 다른 CSV 경로를 지정하세요.")
        return write_csv(path, self.search(filters))

    def add_rule(self, values: Mapping[str, str]) -> RecurringRule:
        rule = RecurringRule(
            id=f"RC-{uuid4().hex}", day=positive_int(values["day"], "반복일"), **self._fields(values)
        )
        self.store.rules.write(chain(self.store.rules, [rule]))
        return rule

    def remove_rule(self, target: str) -> None:
        rules = list(self.store.rules)
        if not any(rule.id == target for rule in rules):
            raise AppError(f"없는 반복 규칙입니다 ({target}).", "recurring list로 규칙 ID를 확인하세요.")
        self.store.rules.write(rule for rule in rules if rule.id != target)

    def generate(self, month: str) -> int:
        valid_month(month)
        pending: dict[str, Transaction] = {}
        for rule in self.store.rules:
            self.require_category(rule.category)
            row = rule.for_month(month)
            pending[row.id] = row
        for row in self.store.transactions:
            pending.pop(row.id, None)
            if not pending:
                return 0
        if pending:
            self.store.transactions.change(sorted(pending.values(), key=lambda row: row.date, reverse=True))
        return len(pending)
