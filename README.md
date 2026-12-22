# Consol-Budget

Python 표준 라이브러리만으로 만든 콘솔 가계부(용돈 기입장) 프로그램입니다.
B2-1 미션의 필수 기능과 보너스 과제(백업, 반복 거래, 정렬 표, 원자적 저장)를
모두 구현했으며, JSONL과 CSV 두 가지 저장 방식을 지원합니다.

## 실행 환경

- Python 3.10 이상 (3.10.20, 3.12.8에서 검증)
- 실행 시 외부 의존성 없음 (표준 라이브러리만 사용). `pip` 설치 시에만
  빌드 도구인 setuptools가 자동으로 사용됩니다.
- PEP 8, 타입 힌트, unittest

## 설치

배포 패키지 이름은 `console-budget`입니다. 가상 환경에 설치하는 것을
권장합니다.

```bash
# GitHub에서 바로 설치
pip install git+https://github.com/jangsoopark-codyssey/console-budget

# 저장소를 받은 뒤 편집 가능(editable) 모드로 설치
git clone https://github.com/jangsoopark-codyssey/console-budget
pip install -e console-budget
```

설치 후 어느 디렉토리에서든 실행할 수 있습니다.

```bash
python3 -m console-budget --help
python3 -m console-budget --version
console-budget --help          # 같은 기능의 콘솔 명령
```

설치 없이 저장소에서 바로 실행할 수도 있습니다.

```bash
PYTHONPATH=src python3 -m console-budget --help    # macOS / Linux
```

```powershell
$env:PYTHONPATH = "src"; python -m console-budget --help   # Windows
```

`python3 -m budget_app`도 같은 프로그램을 실행합니다.

## 실행 방법

전역 옵션은 명령 **앞**에 씁니다.

```text
python -m console-budget [--data-dir PATH] [--format jsonl|csv] COMMAND ...
```

| 전역 옵션 | 의미 | 기본값 |
| --- | --- | --- |
| `--data-dir PATH` | 데이터 기본 디렉토리 (상대 경로는 현재 작업 디렉토리 기준) | 아래 "데이터 저장" 참고 |
| `--format jsonl\|csv` | 저장 방식 선택 | `jsonl` |
| `--version` | 버전 출력 | |

모든 명령과 하위 명령은 `--help`를 지원하며, 도움말 출력은 데이터 파일을
만들거나 건드리지 않습니다.

## 빠른 시작

```bash
python3 -m console-budget category add      # 카테고리 이름: 식비
python3 -m console-budget category add      # 카테고리 이름: 월급
python3 -m console-budget add               # 날짜/유형/카테고리/금액/메모/태그 입력
python3 -m console-budget list --limit 10
python3 -m console-budget budget set --month 2026-12 --amount 500000
python3 -m console-budget summary --month 2026-12 --top 3
```

`add` 실행 예:

```text
Date (YYYY-MM-DD) [2026-12-18]: 2026-12-18
Type (income/expense): expense
Category (식비, 월급): 식비
Amount (KRW, positive integer): 15000
Memo (optional): 점심
Tags (optional, comma-separated): meal,lunch
Added transaction 0782cfa6-d2c3-4550-89d0-3fc731799b16
  2026-12-18 expense 식비 15,000 KRW memo='점심' tags=meal,lunch
```

거래 ID는 `add`의 성공 메시지와 `list`/`search`의 ID 열에서 확인합니다.

## 명령 목록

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
| `backup` | (보너스) 현재 저장 방식의 데이터 스냅샷 생성 |
| `recurring add` / `recurring list` | (보너스) 월 반복 규칙 대화형 등록 / 조회 |
| `recurring remove --id ID` | (보너스) 반복 규칙 삭제 (이미 생성된 거래는 유지) |
| `recurring generate --month YYYY-MM` | (보너스) 해당 월 반복 거래 생성 (재실행해도 중복 생성 없음) |

명령 예:

```bash
python3 -m console-budget search --from 2026-12-01 --to 2026-12-31 \
    --type expense --category 식비 --q 점심 --tag meal
python3 -m console-budget update --id <ID> --amount 18000 --memo ""
python3 -m console-budget delete --id <ID>
python3 -m console-budget export --out dec.csv --month 2026-12
python3 -m console-budget --format csv import --from dec.csv
python3 -m console-budget recurring generate --month 2026-12
```

### 입력 규칙

- 날짜는 실제 존재하는 `YYYY-MM-DD`, 월은 `YYYY-MM` 형식만 허용합니다.
- 유형은 `income` 또는 `expense`입니다.
- 금액과 예산은 부호, 쉼표, 소수점, 앞자리 0 없이 양의 정수(원)로 입력합니다.
- 카테고리는 먼저 `category add`로 등록해야 하며, 앞뒤 공백을 제거한
  이름을 대소문자까지 구분해 비교합니다.
- 태그는 쉼표로 구분하고, 공백 제거·빈 항목 제외·중복 제거 후 입력 순서를
  유지합니다. 검색 `--tag`는 태그 하나와 정확히 일치해야 하고, `--q`는
  메모에서 대소문자 구분 없이 부분 일치로 찾습니다.
- `update`에서 `--memo ""`나 `--tags ""`를 주면 해당 값을 비웁니다.
  변경 항목이 하나도 없으면 오류입니다.
- 대화형 입력에서 형식이 잘못된 값은 오류와 힌트를 보여준 뒤 다시 묻습니다.
  날짜를 비워두면 오늘 날짜가 사용됩니다. 입력이 끝나거나(EOF) Ctrl-C를
  누르면 아무것도 저장하지 않습니다.

### 오류와 종료 코드

오류는 stderr에 `error:`(원인)와 `hint:`(해결 방법)로 출력되며, Python
traceback은 표시하지 않습니다.

| 종료 코드 | 의미 |
| --- | --- |
| 0 | 성공 (도움말, 빈 조회 결과 포함) |
| 1 | 저장소 오류 (손상된 파일, 읽기/쓰기 실패) 또는 예상치 못한 오류 |
| 2 | 입력·사용법 오류 (잘못된 값, 없는 ID, 중복, 사용 중인 카테고리 등) |
| 130 | 사용자 중단 (Ctrl-C) |

## 데이터 저장

기본 저장 경로는 실행 방식에 따라 다르며, 언제든 `--data-dir`로 바꿀 수
있습니다.

| 실행 방식 | 기본 데이터 디렉토리 |
| --- | --- |
| 저장소에서 직접 실행 (`PYTHONPATH=src`) 또는 `pip install -e` | 저장소 루트의 `database/` |
| `pip install` (일반 설치) | `~/.console-budget/database/` |

일반 설치에서는 site-packages 안에 데이터를 쓰지 않도록 홈 디렉토리를
사용합니다. 아래 표의 `database/`는 이 기본 디렉토리를 뜻합니다. 처음 명령을 실행할 때 선택한 저장 방식의 파일이 자동으로
만들어지고, 기존 파일은 절대 덮어쓰지 않습니다.

| 파일 | JSONL (`--format jsonl`) | CSV (`--format csv`) |
| --- | --- | --- |
| 거래 | `database/jsonl/transactions.jsonl` | `database/csv/transactions.csv` |
| 카테고리 | `database/jsonl/categories.jsonl` | `database/csv/categories.csv` |
| 예산 | `database/jsonl/budgets.jsonl` | `database/csv/budgets.csv` |
| 반복 규칙 (보너스) | `database/jsonl/recurring.jsonl` | `database/csv/recurring.csv` |
| 백업 (보너스) | `database/backups/jsonl/<타임스탬프>/` | `database/backups/csv/<타임스탬프>/` |

- 두 저장 방식은 **서로 독립된 장부**입니다. 형식을 바꿔도 데이터가 변환되거나
  동기화되지 않습니다. 장부 간 이동은 `export` → `import`를 사용합니다
  (대상 장부에 카테고리를 먼저 등록).
- 거래는 파일에 (날짜, ID) 내림차순으로 저장되어, `list`/`search`/`summary`가
  파일 전체를 메모리에 올리지 않고 필요한 만큼만 순서대로 읽습니다.
- 모든 수정은 같은 디렉토리의 임시 파일에 쓴 뒤 `os.replace`로 교체하므로,
  중간에 실패해도 원본이 그대로 남습니다. 단, 동시에 여러 프로세스가 쓰는
  상황(잠금)은 지원하지 않습니다.
- 손상되었거나 정렬이 깨진 파일은 빈 장부로 취급하지 않고, 파일 경로와 줄
  번호를 포함한 오류로 알립니다.

저장 파일의 상세 형식은 [data formats](docs/data-formats.md)를 참고하세요.

## Import / export CSV schema

UTF-8, 헤더 필수. 저장 방식(`--format`)과 무관한 공통 형식입니다.

| 열 | 필수 | 설명 |
| --- | --- | --- |
| `date` | 예 | `YYYY-MM-DD` |
| `type` | 예 | `income` 또는 `expense` |
| `category` | 예 | 활성 장부에 이미 등록된 카테고리 |
| `amount` | 예 | 양의 정수 (원) |
| `memo` | 아니요 | 문자열 |
| `tags` | 아니요 | 한 칸 안의 쉼표 구분 태그 |

```csv
date,type,category,amount,memo,tags
2026-12-18,expense,식비,15000,점심,"meal,lunch"
2026-12-01,income,월급,3000000,12월 급여,
```

- 가져오기: 필수 열은 순서와 무관하며 선택 열은 생략할 수 있습니다. `id` 등
  알 수 없는 열이나 중복 열은 거부합니다. 모든 행을 먼저 검증하여 하나라도
  잘못되면 줄 번호와 원인을 보여주고 아무것도 가져오지 않습니다. 성공하면
  `imported=N skipped=0`을 출력합니다. 각 행에는 새 ID가 부여되며, 같은
  파일을 다시 가져오면 거래가 추가로 생깁니다. 한 번에 최대 100,000행.
- 내보내기: `--month` 또는 `--from`과 `--to`를 **함께** 지정해야 하며 둘을
  섞을 수 없습니다. 결과가 0건이어도 헤더를 씁니다. 이미 존재하는 파일이나
  장부 파일로는 내보내지 않습니다 (덮어쓰기 금지).

## 보너스 기능

- **백업**: `backup`은 활성 저장 방식의 파일 4개를 임시 디렉토리에 복사한 뒤
  `backups/<format>/YYYYMMDD-HHMMSS-ffffff/`로 한 번에 게시합니다. 이전
  백업은 덮어쓰지 않습니다. 복원은 파일을 직접 복사해 수행합니다.
- **반복 거래**: `recurring add`로 매월 날짜(1–31)를 가진 규칙을 등록하고
  `recurring generate --month`로 생성합니다. 짧은 달에는 말일로 맞춥니다
  (예: 31일 → 2월 28일). 다시 실행하면 이미 있는 거래는 건너뛰고, 삭제한
  거래는 다시 생성됩니다.
- **정렬 표**: 한글 등 전각 문자의 표시 폭을 고려해 열을 맞춥니다. 긴 결과는
  50행 단위 페이지로 나누어 바로 출력합니다.
- **원자적 저장**: 위 "데이터 저장" 참고.

## 프로젝트 구조

```text
pyproject.toml       # 패키지 메타데이터 (배포 이름 console-budget)
src/console-budget/  # python -m console-budget 진입점 (budget_app 실행)
src/budget_app/
├── __init__.py      # __version__
├── __main__.py      # python -m budget_app 진입점
├── cli.py           # argparse 명령, 대화형 입력, 출력
├── decorators.py    # 공통 오류 처리 데코레이터 (cli_errors)
├── services.py      # 유스케이스 (저장 방식과 무관)
├── models.py        # dataclass 도메인 모델
├── validation.py    # 공통 입력/도메인 검증
├── errors.py        # 예외 계층과 종료 코드
├── formatting.py    # 표/요약 렌더링
├── interchange.py   # CSV import/export
└── storage/         # 저장소 인터페이스, JSONL/CSV 형식, 원자적 쓰기, 백업
tests/               # unittest (두 저장 방식 공통 계약 테스트 포함)
```

## Verification

```bash
python3 scripts/check.py                               # 정적 검사 + 전체 테스트
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

### 데모 실행

실제 CLI를 subprocess로 실행해 필수·보너스 기능 전체를 하나의 시나리오로
보여 줍니다. 데모 데이터는 임시 디렉토리에만 만들어지며, 검증이 하나라도
실패하면 0이 아닌 종료 코드를 반환합니다. 자세한 내용은
[docs/demo.md](docs/demo.md)를 참고하세요.

```bash
python3 scripts/demo.py                  # JSONL + CSV + 상호 변환 (기본값)
python3 scripts/demo.py --format csv     # 한 저장 방식만
python3 scripts/demo.py --pause          # 단계마다 Enter 입력 후 진행
python3 scripts/demo.py --keep-data      # 생성된 데이터 보존, 위치 출력
```

테스트는 임시 디렉토리만 사용하며 `database/`의 실제 데이터를 건드리지
않습니다. 요구사항별 검증 근거는
[requirements matrix](docs/requirements-matrix.md)에 정리되어 있습니다.

## Claude Code development

개발 규칙과 작업 기록은 [agent guide index](agent/guides/README.md)와
`agent/handoff/`에 있습니다.

- [Requirements matrix](docs/requirements-matrix.md)
- [Data formats](docs/data-formats.md)
- [Demo](docs/demo.md)
- [Standard library reference](docs/python-standard-library.md)
