# 나만의 용돈 기입장

터미널에서 수입과 지출을 기록하고, 월별 잔액과 예산 사용률을 확인하는 Python 프로그램입니다. Python 3.10 이상과 표준 라이브러리만 사용합니다. 별도로 설치할 패키지는 없습니다.

## 시작하기

`budget_app` 폴더와 이 README가 있는 디렉터리에서 실행합니다. 환경에 따라 `python3`를 `python`으로 바꿔도 됩니다.

```sh
python3 --version
python3 -m budget_app -help
python3 -m budget_app add
python3 -m budget_app list -limit 3
```

`add`에서 날짜, 타입, 카테고리, 금액, 메모, 태그를 차례로 입력합니다. 메모와 태그는 엔터로 건너뛸 수 있습니다.

```text
날짜(YYYY-MM-DD): 2024-01-15
타입(income/expense): expense
등록된 카테고리: food, transport, rent, salary, etc
카테고리: food
금액(양의 정수): 15000
메모(선택): 친구와 점심
태그(쉼표로 구분, 없으면 엔터): 점심,식사
[저장 완료] id=TX-8df477b8dc014aa7af9236cbfcd09f3b
```

모든 명령과 하위 명령에서 `-help`, `--help`, `-h`를 지원합니다. 다른 옵션도 `-month`와 `--month`처럼 두 표기를 모두 사용할 수 있습니다. `-data-dir`는 명령 앞이나 뒤에 지정할 수 있습니다.

## 예제 데이터로 확인하기

빈 `./data/demo` 폴더에서 [예제 CSV](examples/transactions.csv) 6건을 한 번 가져옵니다. 이 폴더는 기본 기입장과 별도로 관리됩니다.

```sh
python3 -m budget_app -data-dir ./data/demo import -from examples/transactions.csv
python3 -m budget_app -data-dir ./data/demo budget set -month 2024-01 -amount 200000
python3 -m budget_app -data-dir ./data/demo summary -month 2024-01 -top 3
```

1월의 거래 5건만 합산하므로 다음 결과가 나옵니다.

```text
[2024-01]
총 수입: 300000원
총 지출: 215000원
잔액: 85000원
예산: 200000원 (사용률 107.5%)
[경고] 예산 초과 15000원

지출 TOP 3
1) rent 150000원
2) food 45000원
3) transport 20000원
```

## 주요 명령

### 거래 조회와 검색

```sh
python3 -m budget_app list
python3 -m budget_app list -limit 20
python3 -m budget_app search -from 2024-01-01 -to 2024-01-31 -category food -type expense -q 점심 -tag 식사
```

- `list`는 기본 10건을 거래일 내림차순으로 보여 줍니다. 같은 날짜의 거래를 한 건씩 추가하면 나중에 추가한 거래가 먼저 나옵니다.
- `search`는 지정한 조건을 모두 만족하는 거래를 최신순으로 표시합니다. 시작일과 종료일을 포함하며 한쪽만 지정해도 됩니다.
- `-q`는 메모의 일부를 대소문자 구분 없이 찾습니다. `-tag`는 목록에서 태그 하나가 정확히 일치해야 합니다.

### 거래 수정과 삭제

`update`는 **옵션 방식**으로 동작합니다. 아래 `TX-...`를 `add` 또는 `list`에 표시된 실제 ID 전체로 바꾸세요.

```sh
python3 -m budget_app update -id TX-... -amount 14000 -memo "점심 할인 적용"
python3 -m budget_app update -id TX-... -date 2024-01-16 -type expense -category food -tags "식사,친구"
python3 -m budget_app update -id TX-... -memo "" -tags ""
python3 -m budget_app delete -id TX-...
```

수정할 항목을 하나 이상 입력합니다. 지정하지 않은 값과 ID는 유지되며, 메모나 태그는 빈 문자열로 지울 수 있습니다. 날짜를 바꾸면 거래 위치도 바뀝니다. 없는 ID를 지정하면 원본을 유지하고 오류를 알립니다.

### 월 예산과 요약

```sh
python3 -m budget_app budget set -month 2024-01 -amount 500000
python3 -m budget_app budget show -month 2024-01
python3 -m budget_app summary -month 2024-01 -top 3
```

같은 달에 `budget set`을 다시 실행하면 예산이 바뀝니다. 월 잔액은 수입에서 지출을 뺀 값이고, 사용률은 지출을 예산으로 나눈 백분율입니다. 지출이 예산을 넘으면 경고와 초과액을 표시합니다. `-top`은 기본 3이며, 거래가 없는 달에는 `데이터 없음`을 표시합니다.

### 카테고리

```sh
python3 -m budget_app category list
python3 -m budget_app category add -name 도서
python3 -m budget_app category remove -name 도서
```

`-name`을 생략하면 이름을 대화형으로 입력합니다. 빈 이름과 중복 이름은 등록할 수 없습니다. 거래나 반복 규칙에서 사용 중인 카테고리는 삭제할 수 없습니다. 마지막 카테고리까지 지우면 다음 실행 때 기본 목록이 다시 만들어집니다.

## CSV 가져오기와 내보내기

```sh
python3 -m budget_app import -from examples/transactions.csv
python3 -m budget_app export -out january.csv -month 2024-01
python3 -m budget_app export -out week.csv -from 2024-01-09 -to 2024-01-15
```

UTF-8 인코딩과 헤더가 필요합니다. 가져올 때 UTF-8 BOM도 허용합니다.

| 열 | 필수 | 값 |
| --- | --- | --- |
| `date` | 예 | 실제 달력에 있는 `YYYY-MM-DD` |
| `type` | 예 | `income` 또는 `expense` |
| `category` | 예 | 현재 기입장에 등록된 이름 |
| `amount` | 예 | 0보다 큰 원 단위 정수. 단위 기호와 자릿수 구분 쉼표는 생략 |
| `memo` | 선택 | 메모 문자열 |
| `tags` | 선택 | 쉼표로 구분한 태그 |

```csv
date,type,category,amount,memo,tags
2024-01-01,income,salary,300000,1월 용돈,
2024-01-15,expense,food,15000,"점심, 커피","점심,식사"
```

- 필수 열 4개만 있어도 가져올 수 있습니다. 쉼표나 줄바꿈이 있는 값은 큰따옴표로 감쌉니다.
- 가져오기는 전체 성공 또는 전체 취소 방식입니다. 한 행이라도 잘못되면 이번 파일의 거래는 한 건도 반영하지 않습니다. 사용자 지정 카테고리는 먼저 등록하세요.
- **가져올 때마다 새 ID를 발급합니다.** 같은 CSV를 다시 가져오면 거래도 다시 추가됩니다.
- 내보낼 때 `-month` 또는 `-from`과 `-to` 한 쌍이 필요합니다. 조건을 함께 지정하면 교집합을 내보냅니다. 결과가 없으면 헤더만 씁니다. 기존 출력 파일은 성공 시 교체됩니다.

## 반복 거래와 백업

```sh
python3 -m budget_app recurring add
python3 -m budget_app recurring list
python3 -m budget_app recurring generate -month 2024-02
python3 -m budget_app recurring remove -id RC-...
python3 -m budget_app backup
```

반복 규칙은 날짜 대신 매월 반복할 일자(1~31)를 입력합니다. `generate`를 실행하면 지정한 달에 각 규칙의 거래를 한 번씩 만듭니다. 그 달에 해당 일자가 없으면 말일을 사용합니다. 매월 31일로 지정한 규칙은 2024년 2월 29일에 기록됩니다.

규칙 ID와 월을 조합해 같은 거래 ID를 생성하므로 이미 생성된 거래는 다시 추가하지 않습니다. 생성한 거래를 삭제하고 같은 월을 다시 생성하면 복원됩니다. `RC-...`를 실제 규칙 ID로 바꾸어 규칙을 지워도 기존 거래는 남습니다.

`backup`은 저장 폴더의 `backups/budget-YYYYMMDD-HHMMSS-ffffff.zip`에 JSONL 네 파일을 보관합니다. 복원하려면 ZIP을 새 폴더에 풀고 `python3 -m budget_app -data-dir 새폴더 list`로 확인하세요. 이 방식으로 현재 데이터를 보존하면서 백업을 열 수 있습니다.

## JSONL과 CSV의 차이와 선택 이유

두 형식 모두 거래를 한 건씩 읽을 수 있습니다. **내부 저장에는 JSONL을 선택했습니다.** 각 줄에 필드 이름을 반복해서 써야 하므로 같은 거래를 CSV로 저장할 때보다 파일이 커질 수 있습니다. 대신 금액은 `15000`처럼 숫자로, 태그는 `["점심", "식사"]`처럼 배열로 기록할 수 있습니다. 덕분에 거래를 읽을 때마다 금액을 정수로 변환하거나 태그를 구분자로 나눌 필요가 없습니다.

**가져오기와 내보내기에는 CSV를 선택했습니다.** 열 이름을 헤더에 한 번만 쓰므로 표 형태의 거래 내역을 간결하게 담을 수 있고, 엑셀이나 구글 스프레드시트에서 바로 열어 편집하기도 쉽습니다. 다만 CSV에는 배열을 표현하는 표준 자료형이 없어 이 프로그램은 여러 태그를 `"점심,식사"`처럼 한 칸에 담고, 가져올 때 쉼표를 기준으로 다시 나눕니다.

## 저장 구조와 오류 처리

첫 실행 때 현재 작업 디렉터리의 `./data`에 파일을 자동 생성합니다. 네 파일 모두 UTF-8 JSONL 형식이며 한 줄이 JSON 객체 하나입니다.

| 파일 | 한 행의 내용 |
| --- | --- |
| `transactions.jsonl` | `id`, `date`, `type`, `category`, `amount`, `memo`, `tags`. ID는 `TX-`로 시작하고 태그는 문자열 배열 |
| `categories.jsonl` | `name`. 파일이 비면 `food`, `transport`, `rent`, `salary`, `etc` 자동 등록 |
| `budgets.jsonl` | `month`, `amount`. 월별 한 행 |
| `recurring.jsonl` | `id`, `day`, `type`, `category`, `amount`, `memo`, `tags`. ID는 `RC-`로 시작 |

같은 폴더에 대한 동시 실행은 `.budget.lock` 파일 잠금으로 막습니다. 명령이 종료되면 잠금은 자동으로 풀립니다. 저장할 때 원본과 같은 폴더의 임시 파일에 먼저 쓰고, 성공한 경우에만 `os.replace`로 교체합니다. 오류는 표준 오류에 원인과 해결 힌트를 출력합니다. 종료 코드는 성공 시 0, 오류 시 1입니다.

## 코드 구성과 검증

| 모듈 | 역할 |
| --- | --- |
| `models.py` | `dataclass`로 거래, 카테고리, 예산, 반복 규칙을 정의하고 입력값 검증 |
| `storage.py` | JSONL 읽기와 쓰기, 정렬된 거래 병합, 파일 잠금과 백업 |
| `csv_io.py` | CSV 헤더와 열 수 검사, 인용 부호 및 인코딩 처리 |
| `service.py` | 거래 관리, 검색, 월별 집계, 카테고리 참조 검사, 반복 거래 생성 |
| `parser.py`, `cli.py`, `display.py` | 명령 해석, 대화형 입력, 오류 처리, 한글 표시 폭을 고려한 표 출력 |

`BudgetService.search(filters: Filters) -> Iterator[Transaction]`의 타입 힌트는 조건을 받아 거래를 한 건씩 돌려준다는 계약을 명시합니다. 저장소는 거래일 내림차순을 유지합니다. `yield`로 한 줄씩 읽고 `list`는 `islice`로 요청 건수에서 멈춥니다. 새 거래 저장 시에는 기존 파일을 순차적으로 다시 쓰므로 거래 수에 비례해 시간이 듭니다. 대용량 CSV는 최대 4,096건씩 나누어 정렬한 뒤 `heapq.merge`로 병합합니다.

`cli.py`의 `@handle_errors` 데코레이터가 명령 실행 중 발생한 입력 및 파일 오류를 공통 형식으로 바꾸므로 각 명령에서 예외 처리 코드를 반복하지 않습니다.

자동 테스트는 임시 폴더에서 실행합니다. 실제 기입장은 변경하지 않습니다.

```sh
python3 -m unittest discover -v
```

<!-- codyssey webhook test -->
