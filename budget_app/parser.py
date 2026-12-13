"""명령 트리와 각 명령의 도움말."""

import argparse
from pathlib import Path
from typing import Any

from .models import AppError


class Parser(argparse.ArgumentParser):
    def __init__(self, **kwargs: Any) -> None:
        super().__init__(add_help=False, allow_abbrev=False, **kwargs)
        self.add_argument("-h", "-help", "--help", action="help", help="사용법 보기")
        # 하위 명령의 기본값이 상위 명령에서 지정한 경로를 덮어쓰지 않게 한다.
        self.option("data-dir", type=Path, default=argparse.SUPPRESS, help="저장 폴더 (기본 ./data)")

    def option(self, name: str, **kwargs: Any) -> None:
        self.add_argument(f"-{name}", f"--{name}", **kwargs)

    def error(self, message: str) -> None:
        raise AppError(message, f"'{self.prog} -help'로 명령과 옵션을 확인하세요.")

    def commands(self, dest: str, descriptions: dict[str, str]) -> dict[str, "Parser"]:
        group = self.add_subparsers(dest=dest, title="명령", required=True)
        return {
            name: group.add_parser(name, help=description, description=description)
            for name, description in descriptions.items()
        }


def build_parser() -> Parser:
    root = Parser(prog="python -m budget_app", description="나만의 용돈 기입장")
    cmds = root.commands("command", {
        "add": "대화형으로 거래 추가",
        "list": "거래일이 최근인 순으로 조회",
        "search": "조건을 모두 만족하는 거래 검색",
        "summary": "월별 수입·지출과 예산 사용률 조회",
        "budget": "월 예산 관리",
        "category": "카테고리 관리",
        "update": "옵션으로 지정한 항목만 수정",
        "delete": "ID로 거래 삭제",
        "import": "UTF-8 CSV의 거래를 일괄 등록",
        "export": "한 달 또는 지정한 날짜 범위의 거래를 CSV로 저장",
        "backup": "저장 파일 전체를 ZIP으로 백업",
        "recurring": "매월 반복되는 거래 관리",
    })
    cmds["list"].option("limit", default="10", metavar="N", help="최대 출력 건수 (기본 10)")
    for name in ("search", "export"):
        cmds[name].option("from", dest="start", metavar="YYYY-MM-DD", help="시작일 포함")
        cmds[name].option("to", dest="end", metavar="YYYY-MM-DD", help="종료일 포함")
    for name in ("search", "update"):
        cmds[name].option("category", help="등록된 카테고리명")
        cmds[name].option("type", help="income 또는 expense")
    cmds["search"].option("q", help="메모에 포함된 문자열 (대소문자 무시)")
    cmds["search"].option("tag", help="태그 하나와 정확히 일치")
    cmds["summary"].option("top", default="3", metavar="N", help="지출 상위 카테고리 수 (기본 3)")
    cmds["update"].option("date", metavar="YYYY-MM-DD", help="변경할 거래일")
    cmds["update"].option("amount", help="변경할 금액 (양의 정수)")
    cmds["update"].option("memo", help="새 메모 (빈 문자열로 삭제)")
    cmds["update"].option("tags", help="쉼표로 구분한 새 태그 (빈 문자열로 삭제)")
    for name in ("update", "delete"):
        cmds[name].option("id", required=True, help="대상 거래 ID")
    cmds["import"].option("from", dest="source", required=True, type=Path, metavar="CSV", help="입력 파일")
    cmds["export"].option("out", required=True, type=Path, metavar="CSV", help="출력 파일 (기존 파일 교체)")
    cmds["export"].option("month", metavar="YYYY-MM", help="대상 월 (생략 시 -from과 -to 필수)")

    budget = cmds["budget"].commands("action", {"set": "월 예산 설정", "show": "월 예산 조회"})
    budget["set"].option("amount", required=True, help="월 예산 (양의 정수)")
    category = cmds["category"].commands("action", {
        "add": "카테고리 추가", "list": "카테고리 목록", "remove": "사용하지 않는 카테고리 삭제",
    })
    for name in ("add", "remove"):
        category[name].option("name", help="카테고리명 (생략 시 대화형 입력)")

    recurring = cmds["recurring"].commands("action", {
        "add": "매월 반복할 거래 등록", "list": "규칙 목록",
        "remove": "규칙 삭제", "generate": "지정한 월의 거래 생성",
    })
    recurring["remove"].option("id", required=True, help="반복 규칙 ID")
    for parser in (cmds["summary"], budget["set"], budget["show"], recurring["generate"]):
        parser.option("month", required=True, metavar="YYYY-MM", help="대상 월")
    return root
