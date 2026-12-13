"""콘솔 입력, 명령 실행과 종료 코드 처리."""

import argparse
import csv
import sys
from functools import wraps
from itertools import islice
from pathlib import Path
from typing import Callable, ParamSpec

from .csv_io import COLUMNS
from .display import print_rows, print_summary
from .models import AppError, positive_int, valid_date, valid_day, valid_type
from .parser import build_parser
from .service import BudgetService, Filters
from .storage import LedgerStore, open_ledger

P = ParamSpec("P")


def handle_errors(command: Callable[P, int]) -> Callable[P, int]:
    @wraps(command)
    def wrapped(*args: P.args, **kwargs: P.kwargs) -> int:
        try:
            return command(*args, **kwargs)
        except AppError as exc:
            message, hint = str(exc), exc.hint
        except (EOFError, KeyboardInterrupt):
            message, hint = "입력이 중단되었습니다.", "명령을 다시 실행하고 입력을 마치세요."
        except OSError as exc:
            message, hint = str(exc), "파일 경로, 접근 권한 및 남은 저장 공간을 확인하세요."
        except (UnicodeError, csv.Error) as exc:
            message, hint = str(exc), "파일의 UTF-8 인코딩과 CSV 따옴표를 확인하세요."
        except (ValueError, OverflowError) as exc:
            message, hint = str(exc), "입력값의 형식과 크기를 확인하세요."
        print(f"[오류] {message}\n[힌트] {hint}", file=sys.stderr)
        return 1

    return wrapped


def prompt_entry(service: BudgetService, *, recurring: bool = False) -> dict[str, str]:
    fields: dict[str, str] = {}
    if recurring:
        fields["day"] = input("반복일(1~31): ").strip()
        valid_day(positive_int(fields["day"], "반복일"))
    else:
        fields["date"] = valid_date(input("날짜(YYYY-MM-DD): ").strip())
    fields["type"] = valid_type(input("타입(income/expense): ").strip())
    print("등록된 카테고리:", ", ".join(service.categories))
    fields["category"] = service.require_category(input("카테고리: ").strip())
    fields["amount"] = input("금액(양의 정수): ").strip()
    positive_int(fields["amount"])
    fields["memo"] = input("메모(선택): ")
    fields["tags"] = input("태그(쉼표로 구분, 없으면 엔터): ")
    return fields


def manage_category(service: BudgetService, args: argparse.Namespace) -> None:
    if args.action == "list":
        for name in service.categories:
            print(f"- {name}")
        return
    name = (args.name if args.name is not None else input("카테고리명: ")).strip()
    if args.action == "add":
        service.add_category(name)
        print(f"[저장 완료] category={name}")
    else:
        service.remove_category(name)
        print(f"[삭제 완료] category={name}")


def manage_recurring(service: BudgetService, args: argparse.Namespace) -> None:
    match args.action:
        case "add":
            rule = service.add_rule(prompt_entry(service, recurring=True))
            print(f"[반복 규칙 저장 완료] id={rule.id}")
        case "list":
            print_rows(service.store.rules, rules=True)
        case "remove":
            service.remove_rule(args.id)
            print(f"[반복 규칙 삭제 완료] id={args.id}")
        case "generate":
            count = service.generate(args.month)
            print(f"[완료] {args.month} 반복 거래 {count}건 생성")


@handle_errors
def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    with open_ledger(getattr(args, "data_dir", Path("data"))) as store:
        run_command(args, store)
    return 0


def run_command(args: argparse.Namespace, store: LedgerStore) -> None:
    service = BudgetService(store)
    match args.command:
        case "add":
            row = service.add(prompt_entry(service))
            print(f"[저장 완료] id={row.id}")
        case "list":
            print_rows(islice(store.transactions, positive_int(args.limit, "출력 건수")))
        case "search":
            filters = Filters(start=args.start, end=args.end, category=args.category,
                              type=args.type, query=args.q, tag=args.tag)
            print_rows(service.search(filters))
        case "update":
            changes = {key: vars(args)[key] for key in COLUMNS if vars(args)[key] is not None}
            service.update(args.id, changes)
            print(f"[수정 완료] id={args.id}")
        case "delete":
            service.delete(args.id)
            print(f"[삭제 완료] id={args.id}")
        case "category":
            manage_category(service, args)
        case "recurring":
            manage_recurring(service, args)
        case "summary":
            top = positive_int(args.top, "상위 개수")
            print_summary(args.month, service.summary(args.month, top), top)
        case "budget":
            if args.action == "set":
                amount = positive_int(args.amount)
                service.set_budget(args.month, amount)
                print(f"[저장 완료] {args.month} 예산 {amount}원")
            else:
                budget = service.get_budget(args.month)
                value = "미설정" if budget is None else f"{budget}원"
                print(f"{args.month} 예산 {value}")
        case "import":
            count = service.import_csv(args.source)
            print(f"[완료] imported={count}, skipped=0")
        case "export":
            filters = Filters(start=args.start, end=args.end, month=args.month)
            count = service.export_csv(args.out, filters)
            print(f"[완료] {args.out} ({count}건)")
        case "backup":
            print(f"[백업 완료] {store.backup()}")
