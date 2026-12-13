"""거래와 설정에 공통으로 적용되는 입력 규칙."""

import re
from calendar import monthrange
from dataclasses import dataclass
from datetime import date
from uuid import NAMESPACE_URL, uuid5


class AppError(Exception):
    def __init__(self, message: str, hint: str) -> None:
        super().__init__(message)
        self.hint = hint


def valid_date(value: str) -> str:
    try:
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
            raise ValueError
        date.fromisoformat(value)
    except ValueError:
        raise AppError(f"올바르지 않은 날짜입니다 ({value}).", "실제 날짜를 YYYY-MM-DD로 입력하세요.") from None
    return value


def valid_month(value: str) -> str:
    try:
        valid_date(value + "-01")
    except AppError:
        raise AppError(f"올바르지 않은 월입니다 ({value}).", "YYYY-MM 형식으로 입력하세요. 예) 2024-01") from None
    return value


def valid_type(value: str) -> str:
    if value not in ("income", "expense"):
        raise AppError(f"거래 타입이 잘못되었습니다 ({value}).", "income 또는 expense를 입력하세요.")
    return value


def require_positive(value: int, label: str = "금액") -> int:
    if type(value) is not int or value <= 0:
        raise AppError(f"잘못된 {label}입니다.", "0보다 큰 정수를 단위나 쉼표 없이 입력하세요.")
    return value


def positive_int(value: str, label: str = "금액") -> int:
    if not value.isascii() or not value.isdecimal():
        raise AppError(f"잘못된 {label}입니다.", "0보다 큰 정수를 단위나 쉼표 없이 입력하세요.")
    return require_positive(int(value), label)


def valid_day(day: int) -> int:
    require_positive(day, "반복일")
    if day > 31:
        raise AppError("반복일이 31을 넘습니다.", "1부터 31까지의 정수를 입력하세요.")
    return day


def parse_tags(value: str) -> tuple[str, ...]:
    return tuple(tag.strip() for tag in value.split(",") if tag.strip())


@dataclass(frozen=True)
class Category:
    name: str

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip() or not self.name.isprintable():
            raise AppError("잘못된 카테고리명입니다.", "공백만 입력하거나 제어 문자를 쓰지 마세요.")


@dataclass(frozen=True)
class Budget:
    month: str
    amount: int

    def __post_init__(self) -> None:
        valid_month(self.month)
        require_positive(self.amount, "예산")


@dataclass(frozen=True, kw_only=True)
class Entry:
    type: str
    category: str
    amount: int
    memo: str = ""
    tags: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        valid_type(self.type)
        Category(self.category)
        require_positive(self.amount)
        if not isinstance(self.memo, str) or not isinstance(self.tags, tuple) or not all(
            isinstance(tag, str) and "," not in tag for tag in self.tags
        ):
            raise AppError("잘못된 메모 또는 태그입니다.", "메모는 문자열, 태그는 문자열 목록으로 저장하세요.")


@dataclass(frozen=True, kw_only=True)
class Transaction(Entry):
    id: str
    date: str

    def __post_init__(self) -> None:
        super().__post_init__()
        valid_date(self.date)
        if not isinstance(self.id, str) or not self.id.strip():
            raise AppError("거래 ID가 없습니다.", "거래 파일을 확인하세요.")

    def csv_row(self) -> dict[str, str]:
        return {
            "date": self.date, "type": self.type, "category": self.category,
            "amount": str(self.amount), "memo": self.memo, "tags": ",".join(self.tags),
        }


@dataclass(frozen=True, kw_only=True)
class RecurringRule(Entry):
    id: str
    day: int

    def __post_init__(self) -> None:
        super().__post_init__()
        valid_day(self.day)
        if not isinstance(self.id, str) or not self.id.strip():
            raise AppError("반복 규칙 ID가 없습니다.", "반복 규칙 파일을 확인하세요.")

    def for_month(self, month: str) -> Transaction:
        year, number = map(int, month.split("-"))
        day = min(self.day, monthrange(year, number)[1])
        # 같은 규칙과 월은 언제 생성해도 같은 ID를 사용한다.
        key = uuid5(NAMESPACE_URL, f"budget_app/{self.id}/{month}")
        return Transaction(
            id=f"TX-{key.hex}", date=f"{month}-{day:02}", type=self.type,
            category=self.category, amount=self.amount, memo=self.memo, tags=self.tags,
        )
