# Consol-Budget

Python 표준 라이브러리만으로 구현한 콘솔 가계부(용돈 기입장) 프로그램이다.
패키지 이름은 `budget_app`이며, `console-budget`은 GitHub 저장소 이름이다.

## 미션 개요

B2-1 미션 **"나만의 용돈 기입장 프로그램 만들기"** 의 구현이다. 터미널에서
수입·지출을 기록하고 검색·요약·예산 관리와 CSV 가져오기/내보내기를 제공한다.

| 구분 | 내용 |
| --- | --- |
| 필수 기능 | 거래 대화형 추가, 최신순 목록, 조건 검색, 수정·삭제, 카테고리 관리, 월 예산, 월 요약(상위 N 카테고리, 예산 초과 경고), CSV import/export |
| 저장 | 거래·카테고리·예산을 각각 별도 파일로 영구 저장. JSONL과 CSV 두 저장 방식 지원, `convert`로 형식 간 변환 |
| 기술 조건 | Python 3.10+, 표준 라이브러리만 사용, dataclass, 타입 힌트, `yield` 기반 스트리밍, 공통 관심사용 데코레이터, 모든 명령 `--help` |
| 보너스 | 타임스탬프 백업, 월 반복 거래, 정렬 표 출력, 원자적 저장 |
| 검증 | unittest 286개, 실제 CLI를 실행하는 검증 스크립트 ([요구사항 매트릭스](docs/requirements-matrix.md)) |
| 시연 | 평가자용 시나리오 시연과 더미 데이터 시연 스크립트 ([시연 안내](docs/demo.md)) |

## 목차

1. [실행 환경](#1-실행-환경)
2. [설치 및 실행 방법](#2-설치-및-실행-방법)
3. [빠른 시작](#3-빠른-시작)
4. [명령 목록](#4-명령-목록)
5. [프로젝트 구조](#5-프로젝트-구조)
6. [데이터 영구 저장](#6-데이터-영구-저장)
7. [기능](#7-기능)
8. [에러 처리](#8-에러-처리)
9. [타입 힌트를 이용한 입출력 계약](#9-타입-힌트를-이용한-입출력-계약)
10. [대용량 파일 스트리밍 처리](#10-대용량-파일-스트리밍-처리)
11. [검증과 시연](#11-검증과-시연)

---

## 1. 실행 환경

- Python 3.10 이상 (3.10.20, 3.12.8에서 검증)
- 실행 시 외부 의존성 없음 (표준 라이브러리만 사용). `pip` 설치 시에만 빌드
  도구 setuptools를 자동으로 사용
- PEP 8, 타입 힌트, unittest
- macOS / Linux / Windows (UTF-8 터미널 권장)

## 2. 설치 및 실행 방법

### 설치

가상 환경에 설치하는 것을 권장한다.

```bash
# GitHub에서 바로 설치
pip install git+https://github.com/jangsoopark-codyssey/console-budget

# 저장소를 받은 뒤 편집 가능(editable) 모드로 설치
git clone https://github.com/jangsoopark-codyssey/console-budget
pip install -e console-budget         # console-budget: 클론한 저장소 디렉토리
```

- 설치되는 패키지 이름은 `budget_app` (`pip show budget_app`, `pip uninstall budget_app`)

### 실행

설치 후에는 어느 디렉토리에서든 다음 두 방법으로 실행할 수 있으며, 두 방법
모두 같은 프로그램을 실행한다.

```bash
python3 -m budget_app --help
budget_app --help                # pip가 만든 콘솔 명령
```

설치 없이 저장소에서 직접 실행하는 것도 가능하다.

```bash
PYTHONPATH=src python3 -m budget_app --help                # macOS / Linux
```

```powershell
$env:PYTHONPATH = "src"; python -m budget_app --help        # Windows
```

### 전역 옵션

전역 옵션은 명령 **앞**에 둔다.

```text
python -m budget_app [--data-dir PATH] [--format jsonl|csv] COMMAND ...
```

| 전역 옵션 | 의미 | 기본값 |
| --- | --- | --- |
| `--data-dir PATH` | 데이터 기본 디렉토리 (상대 경로는 현재 디렉토리 기준) | [6장](#저장-위치와-파일) 참고 |
| `--format jsonl\|csv` | 저장 방식 선택 | `jsonl` |
| `--version` | 버전 출력 | |

## 3. 빠른 시작

```bash
python3 -m budget_app category add       # 카테고리 이름: 식비
python3 -m budget_app category add       # 카테고리 이름: 월급
python3 -m budget_app add                # 날짜/유형/카테고리/금액/메모/태그 입력
python3 -m budget_app list --limit 10
python3 -m budget_app budget set --month 2026-12 --amount 500000
python3 -m budget_app summary --month 2026-12 --top 3
```

`add`는 항목을 하나씩 입력받으며, 날짜를 비우면 오늘 날짜를 사용한다.

```text
$ python -m budget_app add
Date (YYYY-MM-DD) [2026-12-22]: 2026-12-05
Type (income/expense): expense
Category (식비, 교통, 월급): 식비
Amount (KRW, positive integer): 15000
Memo (optional): 점심 김밥
Tags (optional, comma-separated): meal,lunch
Added transaction bd5f166b-506c-4118-9521-6a8033613dbd
  2026-12-05 expense 식비 15,000 KRW memo='점심 김밥' tags=meal,lunch
```

거래 ID는 `add`의 성공 메시지와 `list`/`search`의 ID 열에서 확인하며,
`update`/`delete`에 사용한다.

## 4. 명령 목록

전체 명령과 옵션은 `python -m budget_app --help`로 확인할 수 있다. 모든 하위
명령도
`--help`를 지원하며(예: `python -m budget_app search --help`), 도움말 출력은
데이터 파일을 생성하거나 변경하지 않는다.

```text
$ python -m budget_app --help
usage: python -m budget_app [-h] [--data-dir PATH] [--version]
                            [--format {jsonl,csv}]
                            COMMAND ...

Console personal budget (가계부).

positional arguments:
  COMMAND
    add                 add a transaction interactively
    list                list transactions, latest first
    search              search transactions by filters
    update              change fields of a transaction
    delete              delete a transaction
    budget              set or show a monthly budget
    summary             monthly income, expense, balance and budget
    import              import transactions from an interchange CSV
    export              export transactions to an interchange CSV
    convert             copy the active ledger into the other storage format
    backup              snapshot the active ledger (bonus)
    recurring           monthly recurring transactions (bonus)
    category            manage categories
...
```

| 명령 | 기능 |
| --- | --- |
| `category add` | 카테고리 대화형 등록 (빈 이름·중복 거부) |
| `category list` | 카테고리 조회 (없으면 안내 메시지) |
| `category remove` | 카테고리 대화형 삭제 (거래나 반복 규칙이 사용 중이면 거부) |
| `add` | 거래 대화형 추가, 생성된 ID 출력 |
| `list [--limit N]` | 최신순 조회 (기본 20건) |
| `search [--from DATE] [--to DATE] [--category NAME] [--type income\|expense] [--q TEXT] [--tag TAG]` | 조건 검색 (모든 조건 AND, 날짜 경계 포함) |
| `update --id ID [--date] [--type] [--category] [--amount] [--memo] [--tags]` | 지정한 항목만 수정, ID 유지 |
| `delete --id ID` | 거래 삭제 |
| `budget set --month YYYY-MM --amount INT` | 월 예산 설정 (기존 값은 교체) |
| `budget get --month YYYY-MM` | 월 예산 조회 |
| `summary --month YYYY-MM [--top N]` | 월 수입·지출·잔액, 지출 상위 N개 카테고리(기본 5), 예산 사용률·초과 경고 |
| `import --from PATH` | CSV 가져오기 (전체 성공 또는 전체 취소) |
| `export --out PATH --month YYYY-MM` | 월별 CSV 내보내기 |
| `export --out PATH --from DATE --to DATE` | 기간별 CSV 내보내기 |
| `convert --to jsonl\|csv [--overwrite]` | 현재 장부 전체를 다른 저장 형식으로 변환 (ID 유지) |
| `backup` | (보너스) 현재 저장 방식의 데이터 스냅샷 생성 |
| `recurring add` / `recurring list` | (보너스) 월 반복 규칙 대화형 등록 / 조회 |
| `recurring remove --id ID` | (보너스) 반복 규칙 삭제 (이미 생성된 거래는 유지) |
| `recurring generate --month YYYY-MM` | (보너스) 해당 월 반복 거래 생성 (재실행해도 중복 없음) |

### 입력 규칙

- 날짜는 실제 존재하는 `YYYY-MM-DD`, 월은 `YYYY-MM` 형식만 허용
- 유형은 `income` 또는 `expense`
- 금액과 예산은 부호·쉼표·소수점·앞자리 0이 없는 양의 정수(원)
- 카테고리는 `category add`로 먼저 등록해야 하며 대소문자를 구분
- 태그는 쉼표로 구분하며, 공백 제거·빈 항목 제외·중복 제거 후 입력 순서 유지.
  검색 `--tag`는 태그 하나와 정확히 일치, `--q`는 메모에서 대소문자 구분 없이
  부분 일치
- `update`에서 `--memo ""` 또는 `--tags ""`는 해당 값을 비움
- 옵션은 GNU 스타일 긴 옵션(`--limit`)만 사용

---

## 5. 프로젝트 구조

### 계층 구조

의존 방향은 **CLI → 서비스 → 저장소 → 모델**의 단방향이며, 하위 계층은 상위
계층을 참조하지 않는다.

```mermaid
flowchart TD
    CLI["CLI 계층<br/>cli.py · decorators.py · formatting.py"]
    SVC["서비스 계층<br/>services.py · interchange.py"]
    STO["저장소 계층<br/>storage/"]
    MOD["모델 계층<br/>models.py · validation.py · errors.py"]
    FILE[("database/<br/>jsonl/ · csv/ · backups/")]
    CLI --> SVC --> STO --> FILE
    CLI -.-> MOD
    SVC -.-> MOD
    STO -.-> MOD
```

```text
pyproject.toml           # 패키지 메타데이터 (패키지 이름 budget_app)
src/budget_app/
├── __init__.py          # __version__
├── __main__.py          # python -m budget_app 진입점
├── models.py            # [모델]   frozen dataclass 도메인 모델
├── validation.py        # [모델]   입력 → 모델 변환과 검증 (parse_*, build_*)
├── errors.py            # [모델]   예외 계층과 종료 코드
├── storage/             # [저장소]
│   ├── __init__.py      #   StorageFormat, Ledger, open_ledger, default_data_dir
│   ├── base.py          #   저장소 인터페이스(ABC)와 RecordFormat 계약
│   ├── repository.py    #   RecordFile[T]와 File*Repository (정렬·중복 규칙)
│   ├── schema.py        #   파일별 필드 순서, 모델 ↔ 레코드 변환
│   ├── jsonl_format.py  #   JsonlFormat: JSONL 읽기/쓰기
│   ├── csv_format.py    #   CsvFormat: CSV 읽기/쓰기
│   ├── atomic.py        #   atomic_write: 임시 파일 + os.replace
│   ├── convert.py       #   convert_ledger: JSONL ↔ CSV 장부 변환
│   └── backup.py        #   create_backup (보너스)
├── services.py          # [서비스] BudgetService 유스케이스
├── interchange.py       # [서비스] 교환용 CSV import/export
├── cli.py               # [CLI]    argparse, 대화형 입력, 명령 핸들러
├── decorators.py        # [CLI]    cli_errors 공통 오류 처리 데코레이터
└── formatting.py        # [CLI]    표·요약 렌더링 (전각 문자 폭 정렬)
tests/                   # unittest (두 저장 방식 공통 계약 테스트 포함)
scripts/                 # check.py (검증 게이트), validation.py (E2E 검증),
                         # demo.py·demo_dummy.py (시연), showcase.py (시연 공통)
```

### 계층별 책임

#### 모델 — "데이터가 무엇인가"

`models.py`의 모든 클래스는 `@dataclass(frozen=True)`로 정의한 **불변 값
객체**이다. 파일이나 화면에 대한 지식 없이 데이터의 형태와 간단한 계산만
담당한다.

| 클래스 | 역할 |
| --- | --- |
| `TransactionType` | `income` / `expense` 열거형 (`str, Enum`) |
| `Transaction` | 거래 1건: `id, date, type, category, amount, memo, tags`. `sort_key`는 저장 순서 `(date, id)` |
| `Category` | 등록된 카테고리 이름 |
| `Budget` | 월(`YYYY-MM`)별 예산 |
| `RecurringRule` | (보너스) 매월 반복 거래 템플릿 (`day` 1–31) |
| `SearchCriteria` | 검색 조건 묶음. `matches()`로 AND 판정, `is_past_range()`로 조기 종료 판단 |
| `CategoryTotal`, `MonthlySummary` | 월 요약 결과. `balance`, `budget_usage_percent`, `over_budget` 등은 계산 속성 |

- `validation.py`: 사용자 입력(문자열)을 검증해 모델로 변환하는 유일한 통로
  (`parse_date`, `parse_amount`, `build_transaction` 등). CLI 옵션, 대화형
  입력, CSV 가져오기, 저장 파일 읽기가 모두 **같은 검증 함수**를 사용
- `errors.py`: 예외 계층과 종료 코드 정의 ([8장](#8-에러-처리))

#### 저장소 — "어떻게 보관하는가"

서비스는 파일 형식을 알지 못하며 **저장소 인터페이스**만 사용한다. JSONL과
CSV의 차이는 `RecordFormat` 구현 하나로 격리된다 (전략 패턴).

```mermaid
classDiagram
    class TransactionRepository {
        <<abstract>>
        iter_all() Iterator~Transaction~
        get(transaction_id) Transaction
        add(transaction)
        add_many(transactions) int
        replace(transaction)
        delete(transaction_id)
    }
    class FileTransactionRepository
    class RecordFile~T~ {
        path
        schema
        format
        iter_models() Iterator
        rewrite(models)
    }
    class RecordFormat {
        <<abstract>>
        read(path, schema) Iterator
        write(handle, schema, records)
    }
    TransactionRepository <|-- FileTransactionRepository
    FileTransactionRepository --> RecordFile
    RecordFile --> RecordFormat
    RecordFormat <|-- JsonlFormat
    RecordFormat <|-- CsvFormat
```

| 구성 요소 | 역할 |
| --- | --- |
| `TransactionRepository`, `CategoryRepository`, `BudgetRepository`, `RecurringRepository` | 저장소 인터페이스 (ABC). 도메인 모델만 주고받음 |
| `FileTransactionRepository` 등 | 파일 기반 구현. 정렬 순서 검사, ID 중복 검사, 병합 재작성 규칙을 **형식과 무관하게 한 번만** 구현 |
| `RecordFile[T]` | 파일 하나 = 경로 + 스키마 + 형식 + 모델 변환기. 제네릭으로 네 종류 파일에 재사용 |
| `RecordFormat` → `JsonlFormat`, `CsvFormat` | 한 줄/한 행을 읽고 쓰는 직렬화만 담당 |
| `schema.py` | 파일별 필드 순서와 `encode_*`/`decode_*` 변환 |
| `atomic_write` | 같은 디렉토리 임시 파일에 쓰고 `fsync` 후 `os.replace`로 교체 |
| `convert_ledger()` | 한 장부의 모든 레코드를 다른 형식의 장부로 복사 (스테이징 → 검증 → 교체) |
| `Ledger`, `open_ledger()` | 한 저장 방식의 저장소 4개를 묶은 단위. `--format`에 따라 형식 선택 |

#### 서비스 — "무엇을 하는가"

`BudgetService`는 저장 방식과 무관한 **유스케이스** 계층이다. 카테고리 존재
확인, 사용 중인 카테고리 삭제 금지, ID 생성, 검색 조기 종료, 월 집계처럼
여러 저장소에 걸친 **업무 규칙**을 이 계층에서만 처리한다.

| 메서드 | 기능 |
| --- | --- |
| `add_transaction`, `get_transaction`, `update_transaction`, `delete_transaction` | 거래 CRUD |
| `list_transactions`, `search` | 최신순 지연 조회 (반복자 반환) |
| `add_category`, `list_categories`, `remove_category` | 카테고리 관리, 참조 무결성 |
| `set_budget`, `get_budget`, `monthly_summary` | 예산과 월 요약 |
| `import_csv`, `export_csv` | 교환용 CSV (`interchange.py` 사용) |
| `convert` | 저장 형식 변환 (`storage/convert.py` 사용) |
| `backup`, `add_recurring`, `generate_recurring` 등 | 보너스 기능 |

#### CLI — "사용자와 어떻게 상호작용하는가"

| 구성 요소 | 역할 |
| --- | --- |
| `build_parser()`, `BudgetArgumentParser` | argparse 명령 트리. 사용법 오류도 `error:` / `hint:` 형식으로 출력 |
| `arg_type(parse)` | `validation`의 함수를 argparse 타입으로 감싸, 잘못된 옵션 값을 저장소를 열기 전에 거부 |
| `prompt(label, parse)` | 대화형 입력. 잘못된 값이면 이유를 출력하고 다시 입력받음 |
| `handle_*` 함수 | 명령별 핸들러: 입력 수집 → 서비스 호출 → 출력 |
| `run()` + `@cli_errors` | 저장소를 열고 핸들러 실행. 모든 예외를 종료 코드로 변환 |
| `formatting.py` | 전각 문자 폭을 고려한 표, 50행 단위 페이지 출력, 요약 렌더링 |

#### 요청 흐름 예: `add`

```text
main(argv)
 ├─ build_parser().parse_args()           # CLI: 옵션 파싱
 └─ run(args)  ← @cli_errors              # CLI: 오류 경계
     ├─ open_ledger(data_dir, format)     # 저장소 선택 (JSONL/CSV)
     ├─ ledger.initialize()               # 없는 파일만 생성
     └─ handle_add(service, args)         # CLI: prompt()로 항목 입력
         └─ BudgetService.add_transaction()          # 서비스
             ├─ build_transaction()                  # 모델: 검증 + 생성
             ├─ require_category()                   # 업무 규칙
             └─ FileTransactionRepository.add()      # 저장소
                 └─ RecordFile.rewrite() → atomic_write() → JsonlFormat.write()
```

---

## 6. 데이터 영구 저장

### 저장 위치와 파일

| 실행 방식 | 기본 데이터 디렉토리 |
| --- | --- |
| 저장소에서 직접 실행 (`PYTHONPATH=src`) 또는 `pip install -e` | 저장소 루트의 `database/` |
| `pip install` (일반 설치) | `~/.budget_app/database/` (site-packages 내부 쓰기 방지) |
| `--data-dir PATH` 지정 | `PATH` |

| 파일 | JSONL (`--format jsonl`) | CSV (`--format csv`) |
| --- | --- | --- |
| 거래 | `jsonl/transactions.jsonl` | `csv/transactions.csv` |
| 카테고리 | `jsonl/categories.jsonl` | `csv/categories.csv` |
| 예산 | `jsonl/budgets.jsonl` | `csv/budgets.csv` |
| 반복 규칙 (보너스) | `jsonl/recurring.jsonl` | `csv/recurring.csv` |
| 백업 (보너스) | `backups/jsonl/<타임스탬프>/` | `backups/csv/<타임스탬프>/` |

- 첫 명령 실행 시 선택한 저장 방식의 파일만 생성하며, 기존 파일은 덮어쓰지
  않음
- 두 저장 방식은 **서로 독립된 장부**. `--format`만 바꾸면 다른 장부를 열 뿐
  데이터를 자동 변환하지 않으며, 장부 전체를 옮기려면 `convert` 명령을 사용
  ([저장 형식 변환](#저장-형식-변환-jsonl--csv))
- 거래는 (날짜, ID) **내림차순**으로 저장 ([10장](#10-대용량-파일-스트리밍-처리))
- 손상되었거나 정렬이 깨진 파일은 빈 장부로 취급하지 않고, 파일 경로와 줄
  번호를 포함한 오류로 보고

각 파일의 필드와 예시는 **[데이터 저장 파일 형식](docs/data-formats.md)** 에
정리되어 있다.

### JSONL이란? JSON과의 차이

**JSONL**(JSON Lines)은 **한 줄에 JSON 객체 하나**를 기록하는 형식이다.

```jsonl
{"id":"c185f0a3-2b48-4d4b-9766-b8c8ab07e8ef","date":"2026-12-10","type":"expense","category":"교통","amount":38000,"memo":"택시 (심야)","tags":["transport"]}
{"id":"bd5f166b-506c-4118-9521-6a8033613dbd","date":"2026-12-05","type":"expense","category":"식비","amount":15000,"memo":"점심 김밥","tags":["meal","lunch"]}
```

일반 JSON 파일은 파일 전체가 하나의 값(보통 배열 `[ {...}, {...} ]`)이다.

| | JSON (배열 하나) | JSONL (한 줄에 객체 하나) |
| --- | --- | --- |
| 읽기 | 파일 전체를 파싱해야 첫 레코드를 얻음 (`json.load`) | 한 줄씩 읽고 즉시 처리 (`for line in file`) |
| 메모리 | 전체 데이터 크기에 비례 | 한 줄 크기면 충분 |
| 추가 | 닫는 `]` 앞에 삽입해야 함 | 줄 단위로 다루기 쉬움 |
| 손상 범위 | 한 곳이 깨지면 파일 전체 파싱 실패 | 깨진 **줄 번호** 특정 가능 |
| 가독성 | 들여쓰기로 읽기 쉬움 | 한 줄이 길어짐 |

본 프로젝트는 거래를 제너레이터로 한 줄씩 읽으므로 JSONL이 적합하다.

### CSV란?

**CSV**(Comma-Separated Values)는 첫 줄이 **헤더**(열 이름)이고 이후 각 줄이
쉼표로 구분된 한 행인 표 형식이다. 값에 쉼표나 따옴표가 있으면 큰따옴표로
감싸며(`"meal,lunch"`), 모든 값이 문자열이므로 숫자·목록은 읽을 때 변환이
필요하다.

```csv
id,date,type,category,amount,memo,tags
e11813e9-50a4-4b28-a7bc-cf851ef94d6d,2026-12-24,expense,식비,12000,"케이크, 커피",party
```

### JSONL vs CSV — 선택 기준

| 기준 | JSONL | CSV |
| --- | --- | --- |
| 자료형 | 숫자·문자열·배열을 구분해 저장 (`"amount":15000`, `"tags":["meal"]`) | 모두 문자열. 태그 목록은 `"meal,lunch"`처럼 한 칸에 연결 |
| 구조 변경 | 필드 추가가 쉬움 (객체에 키 추가) | 헤더와 모든 행의 열 수를 맞춰야 함 |
| 스프레드시트 | 직접 열기 어려움 | Excel·Numbers·Google Sheets에서 바로 열림 |
| 파일 크기 | 매 줄 키 이름이 반복되어 큼 | 헤더 한 번, 값만 저장해 작음 |
| 특수 문자 | JSON 이스케이프로 안전 | 쉼표·따옴표·줄바꿈 인용 규칙에 주의 |
| 스트리밍 | 한 줄 = 한 레코드 | 대체로 한 줄 = 한 행 (인용된 줄바꿈은 예외) |

- **JSONL 선택**: 프로그램이 주로 읽고 쓰는 경우, 자료형과 목록(태그)을
  정확히 보존해야 하는 경우, 필드가 늘어날 가능성이 있는 경우. 본 프로그램의
  기본값
- **CSV 선택**: 사람이 스프레드시트로 직접 보거나 편집하는 경우, 다른 도구와
  데이터를 주고받는 경우, 구조가 고정된 표 데이터인 경우. 이러한 이유로
  가져오기/내보내기 교환 형식은 저장 방식과 관계없이 CSV를 사용

---

## 7. 기능

아래 출력은 빈 장부에서 순서대로 실행한 실제 결과이다 (ID는 실행마다 다름).
대화형 입력은 터미널에 표시되는 형태 그대로 기재하였다.

### 카테고리

```bash
$ python -m budget_app category add
Category name: 식비
Added category '식비'.

$ python -m budget_app category list      # 교통, 월급도 같은 방법으로 등록한 뒤
식비
교통
월급
3 category(ies).

$ python -m budget_app category remove
Category name to remove: 교통
error: Category '교통' is used by transactions.
hint: Update or delete those transactions first (find them with 'search --category').
```

### 거래 CRUD

**Create** — `add` (대화형)

```bash
$ python -m budget_app add
Date (YYYY-MM-DD) [2026-12-22]: 2026-12-10
Type (income/expense): expense
Category (식비, 교통, 월급): 교통
Amount (KRW, positive integer): 45000
Memo (optional): 택시
Tags (optional, comma-separated): transport
Added transaction c185f0a3-2b48-4d4b-9766-b8c8ab07e8ef
  2026-12-10 expense 교통 45,000 KRW memo='택시' tags=transport
```

**Read** — `list` (최신순, 기본 20건)

```bash
$ python -m budget_app list --limit 10
ID                                    Date        Type     Category     Amount  Memo       Tags
------------------------------------  ----------  -------  --------  ---------  ---------  -----------
4de49bfa-9461-4afc-8ad4-74164c23c722  2026-12-20  expense  식비         32,000  저녁 회식  meal,dinner
c185f0a3-2b48-4d4b-9766-b8c8ab07e8ef  2026-12-10  expense  교통         45,000  택시       transport
bd5f166b-506c-4118-9521-6a8033613dbd  2026-12-05  expense  식비         15,000  점심 김밥  meal,lunch
2a68041e-989c-4024-a5ad-41e724c078af  2026-12-01  income   월급      3,000,000  12월 급여  salary
4 transaction(s) shown, latest first.
```

**Update** — 지정한 항목만 변경, ID 유지

```bash
$ python -m budget_app update --id c185f0a3-2b48-4d4b-9766-b8c8ab07e8ef --amount 38000 --memo "택시 (심야)"
Updated transaction c185f0a3-2b48-4d4b-9766-b8c8ab07e8ef
  2026-12-10 expense 교통 38,000 KRW memo='택시 (심야)' tags=transport
```

**Delete**

```bash
$ python -m budget_app delete --id 4de49bfa-9461-4afc-8ad4-74164c23c722
Deleted transaction 4de49bfa-9461-4afc-8ad4-74164c23c722
  2026-12-20 expense 식비 32,000 KRW memo='저녁 회식' tags=meal,dinner
```

### 검색

- 모든 조건은 AND로 결합하며 날짜 경계는 포함
- `--q`: 메모 부분 일치 (대소문자 무시)
- `--tag`: 태그 정확히 일치

```bash
$ python -m budget_app search --type expense --category 식비 --q 점심
ID                                    Date        Type     Category  Amount  Memo       Tags
------------------------------------  ----------  -------  --------  ------  ---------  ----------
bd5f166b-506c-4118-9521-6a8033613dbd  2026-12-05  expense  식비      15,000  점심 김밥  meal,lunch
1 matching transaction(s), latest first.

$ python -m budget_app search --from 2026-12-06 --to 2026-12-31 --tag meal
ID                                    Date        Type     Category  Amount  Memo       Tags
------------------------------------  ----------  -------  --------  ------  ---------  -----------
4de49bfa-9461-4afc-8ad4-74164c23c722  2026-12-20  expense  식비      32,000  저녁 회식  meal,dinner
1 matching transaction(s), latest first.
```

### 예산과 월 요약

```bash
$ python -m budget_app budget set --month 2026-12 --amount 50000
Budget for 2026-12 set to 50,000 KRW.

$ python -m budget_app budget get --month 2026-12
Budget for 2026-12: 50,000 KRW

$ python -m budget_app summary --month 2026-12 --top 3
Summary for 2026-12

Item           KRW
-------  ---------
Income   3,000,000
Expense     53,000
Balance  2,947,000
Transactions: 3

Top 2 expense categories
Rank  Category  Amount  Share
----  --------  ------  -----
   1  교통      38,000  71.7%
   2  식비      15,000  28.3%

Budget        KRW
---------  ------
Budget     50,000
Used       53,000
Remaining  -3,000
Budget usage: 106.0%
WARNING: expenses exceed the budget by 3,000 KRW.
```

예산 이내인 경우 경고 없이 사용률만 표시한다.

```bash
$ python -m budget_app budget set --month 2026-12 --amount 100000
Budget for 2026-12 set to 100,000 KRW (was 50,000 KRW).

$ python -m budget_app summary --month 2026-12
...
Budget         KRW
---------  -------
Budget     100,000
Used        53,000
Remaining   47,000
Budget usage: 53.0%
```

### 입출력 (CSV import / export)

교환용 CSV는 저장 방식과 무관한 공통 형식이며, 열 구성은
`date,type,category,amount,memo,tags`이다
([상세 규칙](docs/data-formats.md#교환용-csv-import--export)).

```bash
$ python -m budget_app export --out dec.csv --month 2026-12
Exported 3 transaction(s) from 2026-12-01 to 2026-12-31 to dec.csv

$ cat dec.csv
date,type,category,amount,memo,tags
2026-12-10,expense,교통,38000,택시 (심야),transport
2026-12-05,expense,식비,15000,점심 김밥,"meal,lunch"
2026-12-01,income,월급,3000000,12월 급여,salary

$ python -m budget_app export --out dec.csv --month 2026-12
error: Output file already exists: dec.csv.
hint: Choose a new file name or remove the old file first.
```

가져오기는 모든 행을 먼저 검증하며, 하나라도 잘못되면 **아무것도 가져오지
않는다**.

```bash
$ cat in.csv
date,type,category,amount,memo,tags
2026-12-24,expense,식비,12000,"케이크, 커피",party

$ python -m budget_app import --from in.csv
Imported from in.csv: imported=1 skipped=0

$ cat bad.csv
date,type,category,amount
2026-12-25,spend,식비,1000
2026-02-30,expense,간식,-5

$ python -m budget_app import --from bad.csv
error: Import rejected: 2 invalid row(s) in bad.csv; nothing was imported.
  line 2: Invalid type: 'spend'.
  line 3: Invalid date: '2026-02-30' does not exist.
hint: Fix the listed rows (register missing categories with 'category add') and import the file again.
```

### 저장 형식 변환 (JSONL ↔ CSV)

**기능 설명**

- `convert --to jsonl|csv`는 `--format`으로 선택한 장부(원본)의 **모든 레코드**
  (거래·카테고리·예산·반복 규칙)를 같은 데이터 디렉토리의 다른 형식 장부(대상)로
  복사
- **ID를 그대로 유지**. 따라서 거래 ID, 정렬 순서, 반복 거래의 중복 방지(`uuid5`
  ID)가 변환 후에도 유지됨. 새 ID를 부여하고 거래만 옮기는 `import`와의 차이
- 원본은 읽기만 하며 변경하지 않음. 변환 결과를 다시 반대로 변환하면 원본과
  **바이트 단위로 동일**
- 대상 장부에 데이터가 있으면 기본적으로 거부. `--overwrite`를 지정하면 대상
  장부를 먼저 백업(`backups/<format>/…`)한 뒤 교체
- 처리 순서: ① 원본을 스트리밍으로 읽으며 데이터 디렉토리 안의 임시 스테이징
  디렉토리에 대상 형식으로 기록 → ② 스테이징 장부를 같은 검증 규칙으로 다시
  읽어 레코드 수 확인 → ③ (`--overwrite`인 경우) 대상 백업 → ④ `os.replace`로
  대상 파일 교체. ①–③에서 실패하면 대상은 전혀 변경되지 않음
- 원본이 손상된 경우 변환을 중단하고 오류(exit 1) 보고

| 구분 | `convert` | `export` → `import` |
| --- | --- | --- |
| 대상 | 같은 데이터 디렉토리의 다른 형식 장부 | 임의의 교환용 CSV 파일 |
| 범위 | 거래·카테고리·예산·반복 규칙 전체 | 거래만 (기간 지정) |
| ID | 유지 | 가져올 때 새로 부여 |
| 카테고리 | 함께 복사 | 대상 장부에 먼저 등록 필요 |
| 대상에 기존 데이터 | 거부 (`--overwrite` 시 백업 후 교체) | 기존 거래에 추가 |

**실행 예시**

```bash
$ python -m budget_app list                                    # 원본: JSONL
ID                                    Date        Type     Category     Amount  Memo         Tags
------------------------------------  ----------  -------  --------  ---------  -----------  ----------
1cd622ed-e1cb-456e-b428-fcc1b460993f  2026-12-10  expense  교통         38,000  택시 (심야)  transport
53c384ea-ab79-4e04-84d2-ec00df3ee09f  2026-12-05  expense  식비         15,000  점심 김밥    meal,lunch
07901b21-29d0-4130-94f9-db3719fc2975  2026-12-01  income   월급      3,000,000  12월 급여    salary
3 transaction(s) shown, latest first.

$ python -m budget_app convert --to csv                        # JSONL → CSV
Converted jsonl ledger to csv: transactions=3 categories=3 budgets=1 recurring=0
  Target: /…/database/csv

$ python -m budget_app --format csv list                       # 같은 ID로 조회
ID                                    Date        Type     Category     Amount  Memo         Tags
------------------------------------  ----------  -------  --------  ---------  -----------  ----------
1cd622ed-e1cb-456e-b428-fcc1b460993f  2026-12-10  expense  교통         38,000  택시 (심야)  transport
53c384ea-ab79-4e04-84d2-ec00df3ee09f  2026-12-05  expense  식비         15,000  점심 김밥    meal,lunch
07901b21-29d0-4130-94f9-db3719fc2975  2026-12-01  income   월급      3,000,000  12월 급여    salary
3 transaction(s) shown, latest first.

$ head -3 database/csv/transactions.csv
id,date,type,category,amount,memo,tags
1cd622ed-e1cb-456e-b428-fcc1b460993f,2026-12-10,expense,교통,38000,택시 (심야),transport
53c384ea-ab79-4e04-84d2-ec00df3ee09f,2026-12-05,expense,식비,15000,점심 김밥,"meal,lunch"
```

대상에 데이터가 있거나 원본과 대상 형식이 같으면 거부한다.

```bash
$ python -m budget_app convert --to csv
error: The csv ledger in /…/database/csv already contains data.
hint: Pass --overwrite to replace it (a backup is created first), or use another --data-dir.

$ python -m budget_app convert --to jsonl
error: The ledger is already stored as jsonl.
hint: Choose the other format with --to, or select the source with --format.
```

`--overwrite`는 대상 장부를 백업한 뒤 교체한다 (CSV → JSONL).

```bash
$ python -m budget_app --format csv convert --to jsonl --overwrite
Converted csv ledger to jsonl: transactions=3 categories=3 budgets=1 recurring=0
  Target: /…/database/jsonl
  Previous jsonl ledger backed up to: /…/database/backups/jsonl/20261222-195750-629930
```

### 보너스 기능

#### 백업

**기능 설명**

- `backup`은 현재 `--format`으로 선택한 장부의 파일 4개(거래·카테고리·예산·반복
  규칙)를 스냅샷으로 복사
- 저장 위치: `<data-dir>/backups/<format>/YYYYMMDD-HHMMSS-ffffff/`
  (마이크로초 단위 타임스탬프, 이름이 겹치면 `-1`, `-2` 접미사)
- 임시 스테이징 디렉토리에 모두 복사한 뒤 최종 이름으로 한 번에 변경. 복사
  도중 실패하면 불완전한 백업이 남지 않음
- 이전 백업은 덮어쓰지 않으며, 복원은 백업 디렉토리의 파일을 장부 디렉토리로
  직접 복사하여 수행

**실행 예시**

```bash
$ python -m budget_app backup
Backup created: /…/database/backups/jsonl/20261222-194210-678274
  4 file(s): budgets.jsonl, categories.jsonl, recurring.jsonl, transactions.jsonl

$ python -m budget_app backup
Backup created: /…/database/backups/jsonl/20261222-194210-760441
  4 file(s): budgets.jsonl, categories.jsonl, recurring.jsonl, transactions.jsonl

$ ls database/backups/jsonl
20261222-194210-678274
20261222-194210-760441

$ ls database/backups/jsonl/20261222-194210-678274
budgets.jsonl  categories.jsonl  recurring.jsonl  transactions.jsonl
```

#### 반복 거래

**기능 설명**

- `recurring add`로 매월 반복할 거래 규칙(유형·카테고리·금액·날짜 1–31·메모·
  태그)을 대화형으로 등록하고, `recurring generate --month YYYY-MM`으로 해당
  월의 거래를 명시적으로 생성
- 짧은 달에는 말일로 보정 (31일 규칙 → 2월 28일, 4월 30일)
- 생성되는 거래의 ID는 `uuid5(네임스페이스, "<규칙 ID>/<월>")`로 결정적으로
  생성. 같은 규칙·같은 달은 항상 같은 ID가 되므로 재실행해도 중복이 생기지 않음
  (멱등성). 생성된 거래를 삭제한 뒤 다시 실행하면 같은 ID로 복구
- 규칙이 사용 중인 카테고리는 삭제 불가. 규칙을 삭제해도 이미 생성된 거래는
  유지

**실행 예시**

```bash
$ python -m budget_app recurring add
Type (income/expense): expense
Category (식비, 주거, 구독, 교통): 주거
Amount (KRW, positive integer): 650000
Day of month (1-31): 31
Memo (optional): 월세
Tags (optional, comma-separated): home,fixed
Added recurring rule 0253ad1f-b8be-461c-a283-58e7155d4505
  day 31 expense 주거 650,000 KRW

$ python -m budget_app recurring list
ID                                    Day  Type     Category   Amount  Memo  Tags
------------------------------------  ---  -------  --------  -------  ----  ----------
0253ad1f-b8be-461c-a283-58e7155d4505  31   expense  주거      650,000  월세  home,fixed
1 rule(s).

$ python -m budget_app recurring generate --month 2027-02
Recurring transactions for 2027-02: created=1 already_existing=0

$ python -m budget_app recurring generate --month 2027-02      # 재실행: 중복 없음
Recurring transactions for 2027-02: created=0 already_existing=1

$ python -m budget_app search --from 2027-02-01 --to 2027-02-28  # 31일 → 2월 28일
ID                                    Date        Type     Category   Amount  Memo  Tags
------------------------------------  ----------  -------  --------  -------  ----  ----------
08120bca-5db2-5ef5-91ba-b8ddd4068afb  2027-02-28  expense  주거      650,000  월세  home,fixed
1 matching transaction(s), latest first.
```

생성된 거래 ID의 세 번째 묶음이 `5`로 시작하는 것(`5ef5`)은 uuid5, 즉 결정적
ID임을 나타낸다.

#### 정렬 표

**기능 설명**

- 외부 라이브러리 없이 `unicodedata.east_asian_width()`로 문자별 터미널 표시
  폭을 계산하여 열을 정렬 (한글 등 전각 문자는 2칸, 영문·숫자는 1칸, 결합
  문자는 0칸)
- `str.ljust()`는 문자 **개수** 기준이므로 한글이 섞이면 열이 어긋나지만,
  표시 **폭** 기준으로 공백을 채워 해결
- 금액·비율·순위 열은 오른쪽 정렬, 나머지는 왼쪽 정렬. 금액은 천 단위 쉼표
- 긴 결과는 50행 단위 페이지로 나누어 각 페이지를 즉시 출력 (전체를 메모리에
  모으지 않음, [10장](#10-대용량-파일-스트리밍-처리))

**실행 예시**

문자 개수와 표시 폭의 차이:

```bash
$ PYTHONPATH=src python3 -c "
from budget_app.formatting import display_width
for s in ['bus', '식비', '점심 Lunch']:
    print(repr(s), len(s), display_width(s))"
'bus' 3 3
'식비' 2 4
'점심 Lunch' 8 10
```

문자 개수 기준(`ljust`)으로 정렬하면 열이 어긋난다.

```text
식비    |  15,000
bus   |   1,250
```

표시 폭 기준으로 정렬한 실제 출력:

```bash
$ python -m budget_app list
ID                                    Date        Type     Category   Amount  Memo                   Tags
------------------------------------  ----------  -------  --------  -------  ---------------------  -----------
08120bca-5db2-5ef5-91ba-b8ddd4068afb  2027-02-28  expense  주거      650,000  월세                   home,fixed
c0aa7ba8-4bb8-490e-bc19-82cd82794fc0  2026-12-20  expense  식비       32,000  저녁 회식 (팀 송년회)  meal,dinner
65af4ef7-a3a1-4ee6-8bde-fded3a318ed2  2026-12-10  expense  교통        1,250  bus                    transport
609e2043-3d62-40eb-8760-9e918784c970  2026-12-05  expense  식비       15,000  점심 Lunch             meal
4 transaction(s) shown, latest first.
```

#### 원자적 저장

**저장 원자성이란?**

원자성(atomicity)은 하나의 연산이 **전부 수행되었거나 전혀 수행되지 않은
상태만** 외부에 보이고, 그 중간 상태는 절대 보이지 않는 성질이다. 파일 저장에
적용하면, 저장 도중 어떤 실패가 발생해도 파일은 **수정 전의 완전한 내용** 또는
**수정 후의 완전한 내용** 중 하나이며, 반쯤 쓰인 상태로 남지 않는다.

원자성이 없는 단순한 저장 방식(`open(path, "w")`)은 파일을 열자마자 기존 내용을
지운 뒤 새 내용을 쓴다. 이 과정에서 디스크 공간 부족, 권한 오류, 프로그램
강제 종료가 발생하면 파일이 비거나 일부만 남아 **기존 데이터 전체가 손실**된다.
본 프로그램은 거래 하나를 추가·수정·삭제할 때도 정렬을 유지하기 위해 파일
전체를 다시 쓰므로, 원자성이 없으면 작은 수정 하나가 전체 장부를 망가뜨릴 수
있다.

**기능 설명**

모든 저장은 `storage/atomic.py`의 `atomic_write()`를 거치며, 다음 순서로
수행한다 (아래 코드는 요약).

0. **쓰기 권한 사전 검사** (`check_writable()`): 대상 파일이 읽기 전용이거나
   잠겨 있으면, 또는 디렉토리에 쓰기 권한이 없으면 아무것도 기록하지 않고
   `StorageError`로 거부. 아직 없는 파일(최초 저장)은 검사 대상이 아님
1. 대상 파일과 **같은 디렉토리**에 임시 파일 생성 (`tempfile.mkstemp`,
   `.transactions.jsonl.XXXX.tmp`). 같은 파일 시스템이어야 다음 단계의 교체가
   원자적으로 동작
2. 임시 파일에 새 내용 전체를 기록한 뒤 `flush()`와 `os.fsync()`로 디스크에
   반영
3. 기존 파일의 권한을 임시 파일에 복사
4. `os.replace(임시 파일, 대상 파일)`로 교체. 이름 바꾸기는 운영체제가 원자적으로
   처리하므로, 다른 프로세스는 이전 파일 또는 새 파일 중 하나만 보게 됨
5. 1–4 중 어느 단계에서든 실패하면 임시 파일을 삭제하고 오류를 보고. 원본
   파일은 손대지 않은 상태로 유지

```python
check_writable(path)                                      # 0. 권한 사전 검사
fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp",
                                 dir=path.parent)        # 1. 같은 디렉토리
try:
    with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
        write(handle)                                     # 2. 새 내용 기록
        handle.flush()
        os.fsync(handle.fileno())                         #    디스크 반영
    _copy_mode(path, temp_path)                           # 3. 권한 유지
    os.replace(temp_path, path)                           # 4. 원자적 교체
    committed = True
finally:
    if not committed:
        temp_path.unlink()                                # 5. 실패 시 정리
```

- 적용 범위: 거래·카테고리·예산·반복 규칙의 모든 쓰기, 장부 초기화, CSV
  내보내기 파일 생성, CSV 가져오기(검증 후 한 번의 병합 쓰기), 저장 형식 변환의
  파일별 쓰기. 백업은 디렉토리 단위로 같은 원리(스테이징 후 이름 변경)를 적용
- 저장 형식 변환(`convert`)은 대상 장부의 4개 파일 권한을 **스테이징·백업 전에**
  모두 검사하므로, 대상이 읽기 전용이면 백업도 만들지 않고 거부한다

**왜 사전 검사가 필요한가**

POSIX(macOS·Linux)에서 파일 교체(`os.replace`)는 파일이 아닌 **디렉토리의 쓰기
권한**으로 결정된다. 본 프로그램은 기존 파일을 열어 쓰지 않고 새 파일로
교체하므로, 사전 검사가 없으면 `chmod 444`로 읽기 전용이 된 파일도 그대로
교체(수정)되고 기존 권한(444)까지 복사되어 겉보기에는 아무 일도 없었던 것처럼
보인다. 0단계 검사는 `os.access()`로 파일의 쓰기 권한(macOS `chflags uchg`,
Linux `chattr +i` 잠금 포함)과 디렉토리의 쓰기·탐색 권한을 확인해 "읽기 전용으로
수정을 막는다"는 사용자의 의도를 지킨다. 읽기 명령(`list`, `search`, `summary`
등)은 계속 동작한다.

**한계**

- **동시 쓰기**: 여러 프로세스가 같은 장부에 동시에 쓰는 경우의 잠금은 지원하지
  않음 (마지막 교체가 이전 교체를 덮어씀)
- **강제 종료**: 기록 도중 프로세스가 강제 종료(SIGKILL 등)되면
  쓰다 만 숨김 임시 파일(`.*.tmp`)이 남을 수 있음. 장부 파일은 이전 상태 그대로
  유효하며, 남은 임시 파일은 삭제해도 무방
- **정전**: 디렉토리 자체의 `fsync`는 수행하지 않으므로 정전·OS 충돌 상황에서
  교체 결과의 영속성까지는 보장하지 않음
- **읽기 전용 파일의 검사 단위**: 권한 검사는 **파일 단위**이다.
  `transactions.jsonl`만 읽기 전용이면 거래 추가·수정·삭제는 거부되지만, 쓰기
  가능한 `budgets.jsonl`에 대한 `budget set`은 정상 저장된다. 장부 전체를 막으려면
  디렉토리 쓰기 권한을 제거한다(`chmod 555 <data-dir>/jsonl`)
- **root 권한**: `os.access()`는 실제 사용자 권한을 기준으로 하므로 root는 권한
  비트를 무시하고 저장할 수 있다 (잠금 플래그는 root도 우회하지 못함)
- **검사와 교체 사이의 경쟁**: 0단계 검사와 4단계 교체 사이에 다른 프로세스가
  권한을 바꾸는 경우(TOCTOU)는 막지 못한다. 이때도 교체 실패는 5단계에서 정리되어
  원본이 유지된다
- **Windows**: `os.access()`는 읽기 전용 속성만 반영하며 ACL은 확인하지 않는다.
  Windows 환경의 동작은 검증하지 않았다

**원자적 저장 테스트 방법**

아래 절차는 macOS·Linux 셸 기준이다. 실제 데이터를 건드리지 않도록 **임시
데이터 디렉토리**를 따로 만들어 사용하며, 저장 실패 전후의 파일 해시
(`shasum -a 256`, Linux는 `sha256sum`)를 비교해 원본이 바이트 단위로 유지되는지
확인한다. 해시 값과 ID는 실행마다 다르므로 **전후 값이 같은지**만 보면 된다.

##### 준비

```bash
$ DATA=$(mktemp -d)                                    # 테스트 전용 디렉토리
$ budget() { python -m budget_app --data-dir "$DATA" "$@"; }
$ printf '식비\n' | budget category add > /dev/null
$ printf '2026-12-05\nexpense\n식비\n15000\n점심\n\n' | budget add > /dev/null
$ TX=$DATA/jsonl/transactions.jsonl
$ shasum -a 256 $TX                                    # 기준 해시
5e10f38d37284ada…  /…/jsonl/transactions.jsonl
```

대화형 입력은 `printf`로 미리 정한 답을 넘기고, 표준 출력(프롬프트)은 버려
오류 메시지(표준 오류)만 보이게 한다.

##### 테스트 1. 디렉토리 쓰기 권한 제거 (0단계 거부)

임시 파일을 만들 수 없는 디렉토리이므로 사전 검사에서 거부된다. 읽기 명령은
계속 동작한다.

```bash
$ chmod 555 $DATA/jsonl
$ printf '2026-12-24\nexpense\n식비\n9000\n케이크\n\n' | budget add > /dev/null; echo "exit=$?"
error: Cannot write in $DATA/jsonl: write permission is denied for the directory.
hint: Restore write permission (e.g. chmod u+w $DATA/jsonl) or choose another --data-dir; the original file was left unchanged.
exit=1
$ budget list | tail -1                                # 읽기는 정상
1 transaction(s) shown, latest first.

$ chmod 755 $DATA/jsonl
$ shasum -a 256 $TX                                    # 기준 해시와 동일
5e10f38d37284ada…  /…/jsonl/transactions.jsonl
$ ls -a $DATA/jsonl                                    # 임시 파일 없음
.  ..  budgets.jsonl  categories.jsonl  recurring.jsonl  transactions.jsonl
```

##### 테스트 2. 파일 잠금 플래그 (0단계 거부)

변경 불가 플래그가 설정된 파일은 `os.access()`가 쓰기 불가로 판단하므로 임시
파일을 만들기 전에 거부된다. Linux에서는 `sudo chattr +i $TX` /
`sudo chattr -i $TX`를 사용한다. (사전 검사를 통과한 뒤 4단계 교체가 실패하는
경우의 임시 파일 정리는 [테스트 5](#테스트-5-자동화-테스트)의 단위 테스트로
검증한다.)

```bash
$ chflags uchg $TX                                     # macOS: 변경 불가 플래그
$ printf '2026-12-24\nexpense\n식비\n9000\n케이크\n\n' | budget add > /dev/null; echo "exit=$?"
error: Cannot write $DATA/jsonl/transactions.jsonl: write permission is denied for the file (read-only or locked).
hint: Restore write permission (e.g. chmod u+w $DATA/jsonl/transactions.jsonl, and clear any lock flag) or choose another --data-dir; the original file was left unchanged.
exit=1

$ chflags nouchg $TX
$ shasum -a 256 $TX                                    # 기준 해시와 동일
5e10f38d37284ada…  /…/jsonl/transactions.jsonl
$ ls -a $DATA/jsonl                                    # 임시 파일 없음
.  ..  budgets.jsonl  categories.jsonl  recurring.jsonl  transactions.jsonl
```

##### 테스트 3. 읽기 전용 파일 (0단계 거부)

디렉토리는 쓰기 가능하지만 파일 자체가 읽기 전용이므로 사전 검사에서 거부된다
(위 "왜 사전 검사가 필요한가" 참고). 사전 검사가 없다면 이 저장은 성공한다.

```bash
$ chmod 444 $TX
$ printf '2026-12-24\nexpense\n식비\n9000\n케이크\n\n' | budget add > /dev/null; echo "exit=$?"
error: Cannot write $DATA/jsonl/transactions.jsonl: write permission is denied for the file (read-only or locked).
hint: Restore write permission (e.g. chmod u+w $DATA/jsonl/transactions.jsonl, and clear any lock flag) or choose another --data-dir; the original file was left unchanged.
exit=1

$ budget list | tail -1                                # 거래가 추가되지 않음
1 transaction(s) shown, latest first.
$ chmod 600 $TX
$ shasum -a 256 $TX                                    # 기준 해시와 동일
5e10f38d37284ada…  /…/jsonl/transactions.jsonl
```

##### 테스트 4. 저장 도중 강제 종료 (SIGKILL)

10만 행 가져오기를 실행하고 기록 도중 프로세스를 강제 종료한다. 함수 `budget`을
백그라운드로 실행하면 `$!`가 python이 아닌 셸 프로세스를 가리켜 python이 계속
실행되므로, **python을 직접 실행**해야 한다.

```bash
$ python3 -c 'print("date,type,category,amount,memo")
for i in range(100000): print(f"2026-{i%12+1:02d}-{i%28+1:02d},expense,식비,{i+1},row {i}")' > $DATA/big.csv
$ shasum -a 256 $TX                                    # 기준 해시 (테스트 1–3이 모두 거부되어 준비 단계와 동일)
5e10f38d37284ada…  /…/jsonl/transactions.jsonl

$ python -m budget_app --data-dir "$DATA" import --from $DATA/big.csv > /dev/null &
$ PID=$!; sleep 2; kill -9 $PID                        # 기록 도중 강제 종료
[1]  + killed     python -m budget_app --data-dir "$DATA" import --from $DATA/big.csv > /dev/null

$ shasum -a 256 $TX                                    # 기준 해시와 동일
5e10f38d37284ada…  /…/jsonl/transactions.jsonl
$ ls -a $DATA/jsonl                                    # 쓰다 만 임시 파일만 남음
.  ..  .transactions.jsonl.in_fkmof.tmp  budgets.jsonl  categories.jsonl  recurring.jsonl  transactions.jsonl
$ wc -l < $DATA/jsonl/.transactions.jsonl.*.tmp        # 10만 행 중 일부만 기록된 상태
   24135
$ budget list | tail -1                                # 장부는 이전 상태(1건)로 정상 동작
1 transaction(s) shown, latest first.

$ rm $DATA/jsonl/.transactions.jsonl.*.tmp             # 남은 임시 파일 정리
$ budget import --from $DATA/big.csv                   # 다시 실행하면 정상 완료
Imported from $DATA/big.csv: imported=100000 skipped=0
$ wc -l < $TX                                          # 기존 1건 + 100,000건
  100001
```

- 종료 시점이 검증 단계(파일 기록 전)이면 임시 파일도 생기지 않는다 (이 경우
  `wc`/`rm` 단계는 생략). 기록 중이면 위처럼 임시 파일만 남는다. 어느 경우든
  장부 파일은 이전 상태 그대로이다.
- 작업 종료 메시지(`killed`)의 형식은 셸에 따라 다르다 (위는 zsh).
- 전체 가져오기는 이 환경에서 약 2.5초가 걸렸다. 환경에 따라 `sleep` 시간을
  조정한다.

##### 테스트 5. 자동화 테스트

`os.replace`·`fsync` 실패처럼 CLI로 재현하기 어려운 경우는 단위 테스트로
검증한다. 실패를 주입한 뒤 원본 파일과 디렉토리가 변하지 않았는지, 임시 파일이
정리되었는지, 권한 비트가 유지되는지, 읽기 전용 파일·디렉토리가 거부되는지
확인한다.

```bash
$ PYTHONPATH=src python3 -m unittest -v \
    tests.test_atomic \
    tests.test_bonus.AtomicHardeningTests \
    tests.test_storage.JsonlStorageTests.test_failed_replace_preserves_original_and_cleans_temp \
    tests.test_storage.CsvStorageTests.test_failed_replace_preserves_original_and_cleans_temp \
    tests.test_storage.JsonlStorageTests.test_read_only_files_refuse_writes_but_allow_reads \
    tests.test_storage.CsvStorageTests.test_read_only_files_refuse_writes_but_allow_reads \
    tests.test_storage.JsonlStorageTests.test_read_only_directory_refuses_writes \
    tests.test_storage.CsvStorageTests.test_read_only_directory_refuses_writes \
    tests.test_convert.JsonlToCsvTests.test_read_only_target_is_refused_before_any_work \
    tests.test_convert.CsvToJsonlTests.test_read_only_target_is_refused_before_any_work \
    tests.test_cli.ReadOnlyLedgerCliTests
...
Ran 20 tests in 0.459s

OK
```

| 테스트 | 검증 내용 |
| --- | --- |
| `test_writer_exception_preserves_original` | 기록 중 예외 발생 시 원본 유지, 임시 파일 삭제 |
| `test_replace_failure_preserves_original` | `os.replace` 실패 시 원본 유지 |
| `test_fsync_failure_preserves_original` | `fsync` 실패 시 원본 유지 |
| `test_preserves_permission_bits` | 교체 후에도 기존 파일 권한 유지 |
| `test_failed_replace_preserves_original_and_cleans_temp` | 추가·수정·삭제·카테고리·예산 쓰기 각각에서 교체 실패 시 장부 전체 유지 (JSONL·CSV) |
| `test_read_only_file_is_refused` / `test_read_only_directory_is_refused` | 읽기 전용 파일(444)·디렉토리(555)에 대한 `atomic_write()` 거부, 원본 유지, 임시 파일 없음 |
| `test_writer_is_not_called_when_refused` | 거부 시 기록 함수가 호출되지 않음 (사전 검사가 기록보다 먼저 수행) |
| `test_read_only_files_refuse_writes_but_allow_reads` | 읽기 전용 장부에서 추가·수정·삭제·카테고리·예산 쓰기 거부, 조회는 정상 (JSONL·CSV) |
| `test_read_only_directory_refuses_writes` | 읽기 전용 장부 디렉토리에서 쓰기 거부, 장부 유지 (JSONL·CSV) |
| `test_read_only_target_is_refused_before_any_work` | 변환 대상이 읽기 전용이면 `--overwrite`여도 백업·스테이징 없이 거부 |
| `ReadOnlyLedgerCliTests` | CLI에서 쓰기는 종료 코드 1과 `error:`/`hint:`, `list`는 종료 코드 0 |

테스트가 끝나면 임시 디렉토리를 삭제한다 (`chflags`를 사용했다면 먼저 해제).

```bash
$ rm -rf "$DATA"
```

---

## 8. 에러 처리

모든 오류는 stderr에 **`error:` (원인)** 와 **`hint:` (해결 방법)** 두 줄로
출력하며, Python traceback은 표시하지 않는다.

### 발생 가능한 에러

`errors.py`의 예외 계층은 다음과 같다. 예상 가능한 실패는 모두
`BudgetAppError`의 하위 클래스이며, 각 클래스가 고유한 종료 코드를 가진다.

```text
BudgetAppError (message, hint, exit_code)
├── ValidationError    exit 2   입력 값이 규칙 위반
├── NotFoundError      exit 2   없는 거래 ID·반복 규칙
├── ConflictError      exit 2   중복 등록, 사용 중인 카테고리 삭제
└── StorageError       exit 1   파일 손상·읽기/쓰기 실패
    └── IdCollisionError        새 ID 충돌 (자동 재시도)
```

| 상황 | 예 | 종료 코드 |
| --- | --- | --- |
| 잘못된 옵션 값 (argparse 단계) | `--from 2026-13-01`, `--amount 1,000`, `--month 2026-1`, `--format xml` | 2 |
| 사용법 오류 | 필수 옵션 누락, 알 수 없는 명령, `update`에 변경 항목 없음 | 2 |
| 대화형 입력 오류 | 잘못된 유형·미등록 카테고리·음수 금액 → **다시 입력받음** (종료하지 않음) | — |
| 입력 중단 | 입력 도중 EOF → 저장하지 않음 | 2 |
| 없는 대상 | 없는 거래 ID 수정·삭제 | 2 |
| 충돌 | 카테고리 중복 등록, 사용 중인 카테고리 삭제, 이미 있는 파일로 내보내기, 데이터가 있는 장부로 변환 | 2 |
| CSV 가져오기 거부 | 잘못된 행 목록(줄 번호) 출력, 전체 취소 | 2 |
| 저장소 오류 | 깨진 JSON 줄, CSV 헤더 불일치, 정렬이 깨진 파일, 권한 없음, 읽기 전용(잠긴) 파일·디렉토리에 대한 쓰기 | 1 |
| 사용자 중단 | Ctrl-C → 저장하지 않음 | 130 |
| 예상치 못한 오류 (버그) | 위에 해당하지 않는 모든 예외 | 1 |

```bash
$ python -m budget_app delete --id 4de49bfa-9461-4afc-8ad4-74164c23c722
error: Transaction 4de49bfa-9461-4afc-8ad4-74164c23c722 does not exist.
hint: Check the ID with the list or search command.

$ python -m budget_app summary --month 2026-1
usage: python -m budget_app summary [-h] --month YYYY-MM [--top N]
error: argument --month: Invalid month: '2026-1'. Use YYYY-MM form with month 01-12, e.g. 2026-12.
hint: Run 'python -m budget_app summary --help' for usage.

$ python -m budget_app list          # transactions.jsonl 1번째 줄이 손상된 경우
error: /…/database/jsonl/transactions.jsonl:1: malformed JSON (Expecting ',' delimiter).
hint: Fix or remove the reported line (one JSON object per line), or restore the file from a backup.
```

대화형 입력에서는 잘못된 값을 거부하고 같은 항목을 다시 입력받는다.

```text
Type (income/expense): spend
error: Invalid type: 'spend'.
hint: Use 'income' or 'expense'.
Type (income/expense): expense
Category (식비, 교통, 월급): 간식
error: Category '간식' is not registered.
hint: Register it first with 'category add', or check 'category list' (names are case-sensitive).
```

### 데코레이터를 통한 처리

각 계층은 실패를 **예외로 던지기만** 하며, 출력과 종료 코드 결정은 CLI 경계의
데코레이터 `@cli_errors` 한 곳에서 처리한다 (`decorators.py`, 아래는 요약).

```python
F = TypeVar("F", bound=Callable[..., int])

def cli_errors(func: F) -> F:
    @functools.wraps(func)
    def wrapper(*args: object, **kwargs: object) -> int:
        try:
            return func(*args, **kwargs)
        except BudgetAppError as error:          # 예상된 실패
            report_error(error.message, error.hint)
            return error.exit_code
        except KeyboardInterrupt:                # Ctrl-C
            report_error("Interrupted; nothing was saved.")
            return EXIT_INTERRUPTED              # 130
        except EOFError:                         # 입력 도중 끝남
            report_error("Input ended before all fields were entered; ...")
            return EXIT_USAGE                    # 2
        except Exception as error:               # 버그: traceback 대신 요약
            report_error(f"Unexpected {type(error).__name__}: {error}", ...)
            return EXIT_OPERATIONAL              # 1
    return wrapper

@cli_errors
def run(args: argparse.Namespace) -> int:
    ...                                          # 저장소를 열고 핸들러 실행
```

- **관심사 분리**: 서비스·저장소 코드에는 `print`나 `sys.exit`가 없으며, 실패
  원인과 해결 방법을 예외에 담아 던지기만 함
- **일관성**: 모든 명령이 같은 출력 형식(`error:` / `hint:`)과 같은 종료 코드
  규칙을 따름. 새 명령을 추가해도 오류 처리 코드를 다시 작성할 필요가 없음
- **안전성**: 원자적 저장으로 인해 어느 지점에서 예외가 발생해도 파일은 이전
  상태를 유지. 따라서 데코레이터가 "nothing was saved"라고 안내할 수 있음
- `functools.wraps`로 원래 함수의 이름과 docstring 보존
- argparse 단계의 오류는 `BudgetArgumentParser.error()`가 같은 형식으로 출력

---

## 9. 타입 힌트를 이용한 입출력 계약

모든 함수와 메서드에 매개변수·반환 타입을 명시하였다 (Python 3.10의
`X | None`, `tuple[str, ...]` 문법). 타입 힌트는 "이 함수가 무엇을 받고 무엇을
반환하는가"라는 **계약**을 코드에 기술한 것이다.

```python
# 경계: 신뢰할 수 없는 값(object)을 받아 검증된 정확한 타입을 반환
def parse_amount(value: object, label: str = "amount") -> int: ...
def parse_date(value: object) -> datetime.date: ...

# 저장소 계약: 리스트가 아닌 지연 반복자를 반환
class TransactionRepository(ABC):
    def iter_all(self) -> Iterator[Transaction]: ...
    def get(self, transaction_id: str) -> Transaction | None: ...

# 형식 계약: 줄 번호와 원시 레코드 쌍을 지연 반환
class RecordFormat(ABC):
    def read(self, path: Path, schema: RecordSchema
             ) -> Iterator[tuple[int, RawRecord]]: ...

# 제네릭: 같은 파일 로직을 네 가지 모델에 재사용
class RecordFile(Generic[T]):
    def iter_models(self) -> Iterator[tuple[int, T]]: ...

# 고차 함수: 전달받은 파서의 반환 타입을 그대로 반환하는 대화형 입력
def prompt(label: str, parse: Callable[[str], T],
           default: str | None = None) -> T: ...
```

**본 프로젝트에서의 이점**

1. **명확한 검증 경계**: `validation.py`의 함수는 `object`를 받아 `int`,
   `datetime.date`, `TransactionType` 같은 정확한 타입을 반환한다. 경계를
   통과한 값은 이미 검증된 값이므로 서비스와 저장소에서 재검사하지 않는다.
2. **"없음"의 명시**: `get()`이 `Transaction | None`을 반환하므로, 호출 측이
   값이 없는 경우를 처리해야 한다는 사실이 시그니처에 드러난다
   (`get_transaction`은 `None`이면 `NotFoundError`를 발생).
3. **지연 처리의 보장**: `Iterator[Transaction]` 반환 타입은 "전체 목록을
   생성하지 않는다"는 약속이다. 호출 측은 `islice`로 잘라 쓰거나 중간에 멈출
   수 있다.
4. **저장 방식의 교체 가능성**: `JsonlFormat`과 `CsvFormat`이 같은
   `RecordFormat` 시그니처를 구현하므로, 서비스 코드 수정 없이 `--format`만으로
   교체된다. 공통 계약 테스트가 두 구현에 동일하게 실행된다.
5. **불변 모델**: `frozen=True` dataclass와 `tuple[str, ...]` 태그로 검증된
   모델의 변경을 막는다. 수정은 `dataclasses.replace`로 새 객체를 생성한다.
6. **문서로서의 역할**: 시그니처만으로 계층 간에 주고받는 데이터를 설명할 수
   있다.

> 참고: 표준 라이브러리만 사용한다는 조건에 따라 mypy 같은 정적 타입 검사기는
> 검증 게이트에 포함하지 않았다. 타입 힌트는 계약 문서 역할을 하며, 실제 값
> 검사는 `validation.py`와 테스트가 담당한다.

---

## 10. 대용량 파일 스트리밍 처리

### yield 기반 제너레이터가 필요한 이유

가계부 파일은 시간이 지날수록 커진다. 파일 전체를 리스트로 읽으면 메모리
사용량이 데이터 크기에 비례하고, 10건만 조회하더라도 전체를 읽어야 한다.
본 프로젝트는 읽기 경로 전체를 **제너레이터 파이프라인**으로 연결하였다.

```text
파일 ──▶ JsonlFormat.read / CsvFormat.read   한 줄씩 yield (line, record)
     ──▶ RecordFile.iter_models               레코드 → 모델 변환, yield
     ──▶ FileTransactionRepository.iter_all   정렬 순서 검사, yield
     ──▶ BudgetService.list / search          islice로 자르기 / 조건 필터, yield
     ──▶ formatting.iter_table_pages          50행씩 정렬해 yield
     ──▶ print                                첫 페이지를 즉시 출력
```

- 각 단계는 다음 단계가 값을 요청할 때만 한 건씩 처리. 화면 출력을 위해
  메모리에 유지하는 것은 최대 한 페이지(50행)
- **거래를 (날짜, ID) 내림차순으로 저장**하므로 최신순 출력에 정렬이 필요
  없으며, 다음과 같이 **조기 종료**가 가능
  - `list --limit 10`: `itertools.islice`로 10건만 읽고 파일 읽기 중단
  - `search --from D`: 날짜가 `D`보다 이전인 거래를 만나면 이후는 모두 더
    오래된 거래이므로 스캔 종료 (`SearchCriteria.is_past_range`)
  - `summary --month M`: 더 최근 달은 건너뛰고, 더 오래된 달을 만나면 종료.
    누적 합계와 카테고리별 합계(`Counter`)만 유지
- 쓰기(추가·수정·삭제)도 기존 파일을 스트리밍으로 읽으면서 `heapq.merge`로 새
  거래를 정렬된 위치에 병합하고, 임시 파일에 바로 기록

해당 동작은 테스트로 검증한다 (`test_list_reads_at_most_limit_records`,
`test_search_stops_after_from_bound`, `test_summary_stops_before_older_months`,
`test_pages_are_lazy_and_bounded` 등).

### 현 구조에서 검색·요약 시 손해는 없는가?

정렬된 순차 파일과 제너레이터의 조합은 메모리를 절약하고 최근 데이터 조회를
빠르게 하지만, 다음과 같은 비용이 따른다.

| 항목 | 현 구조의 특성 | 영향 |
| --- | --- | --- |
| 오래된 기간 검색·요약 | 인덱스가 없어 최신 거래부터 해당 기간까지 **순차로 건너뛰며** 읽음 | 최근 데이터는 빠르나, 오래된 달일수록 느림 (O(n)) |
| `--from` 없는 검색 (`--q`, `--tag`, `--category`만) | 끝까지 읽어야 함 | 항상 파일 전체 스캔 (메모리는 일정) |
| ID로 수정·삭제 | ID 인덱스가 없어 순차 탐색 후 **파일 전체 재작성** | 한 건 수정도 O(n) 쓰기. 대신 원자성과 정렬 유지 |
| 쓰기 중 중복 검사 | 이미 읽은 ID 집합을 유지 | 메모리가 ID 개수에 비례 (거래 본문은 보관하지 않음) |
| 일회성 반복 | 제너레이터는 한 번만 소비 가능 | 같은 결과를 두 번 사용하려면 다시 읽어야 함 |
| 출력 도중 오류 | 첫 페이지 출력 후 뒤쪽에서 손상된 줄을 만날 수 있음 | 일부 결과가 출력된 뒤 오류(exit 1)로 종료될 수 있음 |
| 가져오기 | 전체 행을 먼저 검증해야 "전부 아니면 전무"가 가능 | 가져오기 파일은 메모리에 적재 (최대 100,000행으로 제한) |
| 정렬 순서 의존 | 파일이 내림차순이라는 전제 | 수동 편집으로 순서가 깨지면 재정렬하지 않고 오류로 보고 |

**정리**: 개인 가계부 규모(수천~수만 건)에서는 순차 스캔 비용이 체감되지 않으며,
일정한 메모리 사용과 빠른 최근 데이터 조회라는 이점이 더 크다. 데이터가 수백만
건으로 증가하거나 오래된 기간 조회가 잦아지면 월별 파일 분할 또는
`sqlite3`(표준 라이브러리)처럼 인덱스를 갖춘 저장소로의 전환이 다음 단계가 된다.
저장소 인터페이스가 분리되어 있으므로 이 경우에도 서비스와 CLI는 변경하지 않아도
된다.

---

## 11. 검증과 시연

스크립트는 목적에 따라 **검증**과 **시연**으로 나뉜다. 모두 실제 CLI를
subprocess로 실행하며, 데이터는 새 임시 디렉토리에만 만든다.

| 스크립트 | 목적 | 출력 |
| --- | --- | --- |
| `scripts/check.py` | 정적 검사 + 전체 단위 테스트 (286개) | unittest 결과 |
| `scripts/validation.py` | 필수·보너스 기능의 E2E 검증 (231개 단언) | 단계별 명령·기대값·종료 코드·PASS/FAIL |
| `scripts/demo.py` | 평가자용 시나리오 시연 (13개 장면) | 설명 한두 줄 + 명령 + 실제 출력 |
| `scripts/demo_dummy.py` | 더미 데이터 시연 (월별 분석, 10만 건 대용량) | 설명 + 명령 + 출력 + 비교 표·소요 시간 |

```bash
python3 scripts/check.py                    # 정적 검사 + 전체 테스트
python3 scripts/validation.py               # E2E 검증 (JSONL + CSV + 상호 변환)
python3 scripts/demo.py --pause             # 시나리오 시연, 장면마다 Enter
python3 scripts/demo_dummy.py --pause       # 더미 데이터 시연, 장면마다 Enter
```

- 시연 스크립트는 단언 결과를 출력하지 않는다. 각 명령의 종료 코드만 조용히
  확인하고, 예상과 다르면 마지막 요약에 표시한 뒤 종료 코드 1을 반환한다
- 표의 UUID는 앞 8자리만 보인다 (`--full-ids`로 전체 표시). 색상은 터미널에서만
  쓰며 `--no-color` 또는 `NO_COLOR`로 끈다
- 사용법과 장면 구성: [시연 안내](docs/demo.md), 검증 단계 구성:
  [검증 안내](docs/validation.md)

테스트, 검증, 시연 모두 임시 디렉토리만 사용하며 `database/`의 실제 데이터를
변경하지 않는다.

### 참고 문서

- [데이터 저장 파일 형식](docs/data-formats.md)
- [요구사항 매트릭스](docs/requirements-matrix.md)
- [시연 안내](docs/demo.md)
- [검증 안내](docs/validation.md)
- [터미널 인수 테스트 보고서](docs/terminal-test-report.md)
- [표준 라이브러리 참고](docs/python-standard-library.md)
- 개발 규칙과 작업 기록: [agent guide index](agent/guides/README.md), `agent/handoff/`
