# 데이터 저장 파일 형식

Consol-Budget이 디스크에 저장하는 파일과 CSV 가져오기/내보내기 형식을
정의한다. JSONL과 CSV 두 저장 방식은 **같은 논리 데이터**를 표현하며 모든
명령을 동일하게 지원한다. 한 번의 명령은 `--format`으로 선택한 장부 하나만
사용한다.

- [디렉토리 구조](#디렉토리-구조)
- [공통 규칙](#공통-규칙)
- [레코드와 필드](#레코드와-필드)
- [JSONL 저장 형식](#jsonl-저장-형식)
- [CSV 저장 형식](#csv-저장-형식)
- [같은 거래의 두 표현](#같은-거래의-두-표현)
- [교환용 CSV (import / export)](#교환용-csv-import--export)
- [저장 형식 변환 (convert)](#저장-형식-변환-convert)
- [손상된 파일 처리](#손상된-파일-처리)

## 디렉토리 구조

```text
<data-dir>/                    # 기본값: database/ (README 6장 참고)
├── jsonl/                     # --format jsonl (기본값)
│   ├── transactions.jsonl     # 거래
│   ├── categories.jsonl       # 카테고리
│   ├── budgets.jsonl          # 월 예산
│   └── recurring.jsonl        # 반복 규칙 (보너스)
├── csv/                       # --format csv
│   ├── transactions.csv
│   ├── categories.csv
│   ├── budgets.csv
│   └── recurring.csv          # (보너스)
└── backups/                   # (보너스) backup 명령의 스냅샷
    ├── jsonl/20261222-191447-009654/   # 4개 파일의 복사본
    └── csv/…
```

- 선택한 저장 방식의 파일은 도움말이 아닌 첫 명령 실행 시 생성. 사용하지 않는
  저장 방식의 디렉토리는 변경하지 않음
- 두 저장 방식은 **독립된 장부**로, `--format`만 바꾸면 자동으로 변환·동기화하지
  않음. 장부 전체(ID 유지)는 `convert`로 다른 형식에 복사하며
  ([저장 형식 변환](#저장-형식-변환-convert)), 거래만 옮길 때는 `export` →
  `import`를 사용 (대상 장부에 카테고리 선등록 필요, 예산·반복 규칙은 미포함)

## 공통 규칙

| 항목 | 규칙 |
| --- | --- |
| 인코딩 | UTF-8 (BOM 없음). 한글 등 유니코드를 그대로 저장 |
| 빈 파일 | JSONL: 0바이트. CSV: 헤더 한 줄만 |
| 거래 순서 | (날짜, ID) **내림차순**. 최신 거래가 파일 맨 앞. ID 중복 불가 |
| 카테고리·반복 규칙 순서 | 등록 순서 |
| 예산 순서 | 월 오름차순, 월당 하나 |
| 거래 ID | `uuid4` 문자열 (반복 거래로 생성된 거래는 `uuid5`, 아래 참고). 변경 불가, 장부 내에서만 유일 |
| 쓰기 | 쓰기 전 파일·디렉토리 쓰기 권한을 검사해 읽기 전용(잠긴) 파일·디렉토리는 거부. 같은 디렉토리 임시 파일에 쓰고 `fsync` 후 `os.replace`로 교체 (원자적). 새 파일은 POSIX에서 권한 0600, 기존 파일은 권한 유지 |
| 검증 | 읽을 때도 입력과 **같은 검증 규칙** 적용. 위반 시 빈 장부로 취급하지 않고 오류 보고 (아래 "손상된 파일 처리") |

## 레코드와 필드

### 거래 (transactions)

| 필드 | 타입 | 필수 | 규칙 | 예 |
| --- | --- | --- | --- | --- |
| `id` | 문자열 | 예 | 공백·쉼표·제어 문자 없음. 앞뒤 공백 불가 | `bd5f166b-506c-4118-9521-6a8033613dbd` |
| `date` | 문자열 | 예 | 실제 존재하는 날짜 `YYYY-MM-DD` | `2026-12-05` |
| `type` | 문자열 | 예 | `income` 또는 `expense` | `expense` |
| `category` | 문자열 | 예 | 등록된 카테고리 이름 (대소문자 구분) | `식비` |
| `amount` | 정수 | 예 | 양의 정수(원). 부호·쉼표·소수점·앞자리 0 없음 | `15000` |
| `memo` | 문자열 | 아니요 | 한 줄 텍스트, 앞뒤 공백 제거. 없으면 `""` | `점심 김밥` |
| `tags` | 문자열 목록 | 아니요 | 각 태그는 쉼표·제어 문자 없음, 중복 제거, 입력 순서 유지. 없으면 빈 목록 | `["meal", "lunch"]` |

### 카테고리 (categories)

| 필드 | 타입 | 필수 | 규칙 | 예 |
| --- | --- | --- | --- | --- |
| `name` | 문자열 | 예 | 비어 있지 않음, 앞뒤 공백 제거, 제어 문자 없음, 장부 내 유일 (대소문자 구분) | `식비` |

### 월 예산 (budgets)

| 필드 | 타입 | 필수 | 규칙 | 예 |
| --- | --- | --- | --- | --- |
| `month` | 문자열 | 예 | `YYYY-MM` (월 01–12), 월당 하나 | `2026-12` |
| `amount` | 정수 | 예 | 양의 정수(원) | `100000` |

### 반복 규칙 (recurring, 보너스)

| 필드 | 타입 | 필수 | 규칙 | 예 |
| --- | --- | --- | --- | --- |
| `id` | 문자열 | 예 | 규칙 ID (`uuid4`) | `b1213070-b63a-4480-8b38-8a9f8d40e924` |
| `type` | 문자열 | 예 | `income` 또는 `expense` | `expense` |
| `category` | 문자열 | 예 | 등록된 카테고리 | `식비` |
| `amount` | 정수 | 예 | 양의 정수(원) | `9900` |
| `day` | 정수 | 예 | 1–31. 짧은 달에는 말일로 보정 (31 → 2월 28일) | `15` |
| `memo` | 문자열 | 아니요 | 거래와 동일 | `넷플릭스` |
| `tags` | 문자열 목록 | 아니요 | 거래와 동일 | `["ott"]` |

`recurring generate --month M`이 생성하는 거래의 ID는
`uuid5(네임스페이스, "<규칙 ID>/<M>")`이다. 같은 규칙·같은 달은 항상 같은
ID가 되므로 재실행해도 중복 생성되지 않는다.

## JSONL 저장 형식

**한 줄에 JSON 객체 하나**를 기록한다. 파일 전체를 감싸는 배열은 없으며, 모든
줄은 줄바꿈(`\n`)으로 끝난다.

| 규칙 | 내용 |
| --- | --- |
| 필드 집합 | 객체의 키는 위 표의 필드와 **정확히 일치** (누락·추가 키는 오류) |
| 필드 순서 | 쓸 때 표의 순서대로 기록 (읽을 때는 순서 무관) |
| 자료형 | 문자열은 JSON 문자열, `amount`·`day`는 JSON 정수 (`"15000"`이나 `true`는 오류), `tags`는 문자열 배열 |
| 한글 | 이스케이프하지 않고 그대로 기록 (`ensure_ascii=False`) |
| 공백 | 구분자 공백 없이 압축 기록 (`separators=(",", ":")`) |
| 빈 줄 | 허용하지 않음 (오류) |

`transactions.jsonl` — 최신 거래가 맨 앞

```json
{"id":"e11813e9-50a4-4b28-a7bc-cf851ef94d6d","date":"2026-12-24","type":"expense","category":"식비","amount":12000,"memo":"케이크, 커피","tags":["party"]}
{"id":"c185f0a3-2b48-4d4b-9766-b8c8ab07e8ef","date":"2026-12-10","type":"expense","category":"교통","amount":38000,"memo":"택시 (심야)","tags":["transport"]}
{"id":"bd5f166b-506c-4118-9521-6a8033613dbd","date":"2026-12-05","type":"expense","category":"식비","amount":15000,"memo":"점심 김밥","tags":["meal","lunch"]}
{"id":"2a68041e-989c-4024-a5ad-41e724c078af","date":"2026-12-01","type":"income","category":"월급","amount":3000000,"memo":"12월 급여","tags":["salary"]}
```

메모와 태그가 없는 거래:

```json
{"id":"9b02e2bb-56d3-46fd-b01c-4df404a5afe5","date":"2026-12-31","type":"expense","category":"식비","amount":500,"memo":"","tags":[]}
```

`categories.jsonl`

```json
{"name":"식비"}
{"name":"교통"}
{"name":"월급"}
```

`budgets.jsonl`

```json
{"month":"2026-11","amount":80000}
{"month":"2026-12","amount":100000}
```

`recurring.jsonl` (보너스)

```json
{"id":"b1213070-b63a-4480-8b38-8a9f8d40e924","type":"expense","category":"식비","amount":9900,"day":15,"memo":"넷플릭스","tags":["ott"]}
```

## CSV 저장 형식

첫 줄은 **헤더**이고 이후 한 행이 레코드 하나이다. Python `csv` 모듈의 표준
인용 규칙을 따른다.

| 파일 | 헤더 (이 순서 그대로) |
| --- | --- |
| `transactions.csv` | `id,date,type,category,amount,memo,tags` |
| `categories.csv` | `name` |
| `budgets.csv` | `month,amount` |
| `recurring.csv` | `id,type,category,amount,day,memo,tags` |

| 규칙 | 내용 |
| --- | --- |
| 헤더 | 필수이며 위 표와 정확히 일치해야 함 (불일치 시 오류) |
| 열 수 | 모든 행이 헤더와 같은 열 수 |
| 줄 끝 | `csv` 모듈 기본값인 CRLF (`\r\n`) |
| 인용 | 쉼표·큰따옴표·줄바꿈이 있는 값은 큰따옴표로 감싸고, 내부의 `"`는 `""`로 기록 |
| 정수 | `amount`, `day`는 정규형 정수 텍스트만 허용 (`15000`. `+15000`, `015000`, `15000.0`은 오류) |
| 태그 | 목록을 쉼표로 연결해 **한 칸**에 저장 (`"meal,lunch"`). 빈 칸은 빈 목록 |
| 빈 메모 | 빈 칸 |

`transactions.csv`

```csv
id,date,type,category,amount,memo,tags
9b02e2bb-56d3-46fd-b01c-4df404a5afe5,2026-12-31,expense,식비,500,,
e11813e9-50a4-4b28-a7bc-cf851ef94d6d,2026-12-24,expense,식비,12000,"케이크, 커피",party
c185f0a3-2b48-4d4b-9766-b8c8ab07e8ef,2026-12-10,expense,교통,38000,택시 (심야),transport
bd5f166b-506c-4118-9521-6a8033613dbd,2026-12-05,expense,식비,15000,점심 김밥,"meal,lunch"
2a68041e-989c-4024-a5ad-41e724c078af,2026-12-01,income,월급,3000000,12월 급여,salary
```

첫 행은 메모와 태그가 비어 있는 거래이다 (빈 칸 두 개).

`categories.csv`

```csv
name
식비
교통
월급
```

`budgets.csv`

```csv
month,amount
2026-11,80000
2026-12,100000
```

`recurring.csv` (보너스)

```csv
id,type,category,amount,day,memo,tags
b1213070-b63a-4480-8b38-8a9f8d40e924,expense,식비,9900,15,넷플릭스,ott
```

## 같은 거래의 두 표현

| 필드 | JSONL | CSV |
| --- | --- | --- |
| `amount` | `15000` (JSON 정수) | `15000` (텍스트, 읽을 때 정수로 변환) |
| `memo` (쉼표 포함) | `"케이크, 커피"` (JSON 문자열) | `"케이크, 커피"` (CSV 인용) |
| `tags` | `["meal","lunch"]` (배열) | `"meal,lunch"` (한 칸, 읽을 때 분리) |
| 빈 `tags` | `[]` | 빈 칸 |

이러한 이유로 태그 하나에는 쉼표를 포함할 수 없다 (CSV에서 구분 불가).

## 교환용 CSV (import / export)

`import`/`export`가 사용하는 형식으로, 저장 방식(`--format`)과 관계없이
동일하다. 내부 ID는 포함하지 않는다.

| 열 | 필수 | 의미 |
| --- | --- | --- |
| `date` | 예 | `YYYY-MM-DD` |
| `type` | 예 | `income` 또는 `expense` |
| `category` | 예 | 활성 장부에 이미 등록된 카테고리 |
| `amount` | 예 | 양의 정수(원) |
| `memo` | 아니요 | 문자열 |
| `tags` | 아니요 | 한 칸 안의 쉼표 구분 태그 |

내보내기 결과 (항상 이 6열 헤더, 최신순):

```csv
date,type,category,amount,memo,tags
2026-12-10,expense,교통,38000,택시 (심야),transport
2026-12-05,expense,식비,15000,점심 김밥,"meal,lunch"
2026-12-01,income,월급,3000000,12월 급여,salary
```

가져오기 파일 예 (열 순서 자유, 선택 열 생략 가능):

```csv
amount,date,type,category,memo
8000,2027-01-10,expense,식비,"점심, 도시락"
3100000,2027-01-25,income,월급,
```

**가져오기 규칙**

- 필수 열 4개는 순서 무관, `memo`·`tags`는 생략 가능
- `id`나 알 수 없는 열, 중복된 열 이름은 거부. 맨 앞 인덱스 열도 허용하지
  않음
- UTF-8 BOM 허용 (Excel에서 저장한 파일)
- 모든 행을 먼저 검증하며, 하나라도 잘못되면 **아무것도 가져오지 않음**.
  잘못된 행은 실제 줄 번호와 함께 최대 20개까지 출력. 빈 행은 열 개수 오류로
  처리
- 한 번에 최대 100,000행 (초과 시 분할하여 가져오기)
- 각 행에 새 ID 부여. 내용이 같은 거래도 허용하므로, 같은 파일을 두 번
  가져오면 거래가 두 번 추가됨
- 검증 완료 후 원본을 닫고 한 번의 원자적 병합으로 정렬된 장부에 반영

**내보내기 규칙**

- `--month YYYY-MM` 또는 `--from`과 `--to`를 **함께** 지정 (혼용 불가)
- 결과가 0건이어도 헤더는 기록
- 이미 있는 파일과 두 저장 방식의 장부 파일로는 내보내지 않음 (덮어쓰기
  금지). 같은 디렉토리 임시 파일을 거쳐 원자적으로 생성

## 저장 형식 변환 (convert)

`budget_app [--format SOURCE] convert --to TARGET [--overwrite]`은 같은
`<data-dir>` 안에서 `SOURCE/` 장부의 파일 4개를 `TARGET/` 장부의 형식으로 다시
기록한다.

| 항목 | 규칙 |
| --- | --- |
| 범위 | 거래·카테고리·예산·반복 규칙 파일 전체 |
| ID·순서 | 모든 ID와 필드를 그대로 유지. 거래는 (날짜, ID) 내림차순 유지 |
| 필드 표현 | [같은 거래의 두 표현](#같은-거래의-두-표현)의 규칙대로 변환 (예: `tags` 배열 ↔ 쉼표 연결 문자열) |
| 손실 여부 | 무손실. 변환 후 반대 방향으로 다시 변환하면 원본 파일과 바이트 단위로 동일 |
| 원본 | 읽기만 함. 읽는 동안 저장 파일과 같은 검증 적용 (손상 시 중단, exit 1) |
| 대상에 데이터 존재 | 거부 (exit 2). `--overwrite` 지정 시 대상 장부를 `backups/<TARGET>/<타임스탬프>/`로 백업한 뒤 교체 |
| 빈 대상 | 파일이 없거나 레코드가 0건(JSONL 0바이트, CSV 헤더만)이면 빈 장부로 간주 |
| 같은 형식 | `--to`가 `--format`과 같으면 거부 (exit 2) |

**처리 절차**

1. `<data-dir>/.convert-XXXX/` 임시 스테이징 디렉토리 생성
2. 원본을 스트리밍으로 읽어 스테이징 디렉토리에 대상 형식으로 기록 (파일마다
   원자적 쓰기)
3. 스테이징 장부를 저장소 검증 규칙으로 다시 읽어 레코드 수 확인
4. `--overwrite`이고 대상에 데이터가 있으면 대상 장부 백업
5. 파일 4개를 `os.replace`로 대상 위치에 이동 (기존 파일의 권한 유지)
6. 스테이징 디렉토리 삭제 (성공·실패 모두)

1–4단계에서 실패하면 대상 장부는 변경되지 않는다. 5단계는 파일 4개를 하나씩
교체하므로 그 도중에 실패하면 일부 파일만 교체될 수 있으며, 이 경우 교체된
파일 수와 복원 방법(백업 경로 또는 재실행)을 오류로 안내한다.

## 손상된 파일 처리

저장 파일이 규칙을 위반하면 빈 장부로 취급하거나 자동으로 수정하지 않고,
**파일 경로와 줄 번호**를 포함한 오류(종료 코드 1)로 보고한다.

| 상황 | 오류 예 |
| --- | --- |
| JSON 문법 오류 | `transactions.jsonl:1: malformed JSON (Expecting ',' delimiter).` |
| 키 누락·추가 | `transactions.jsonl:3: fields must be exactly id, date, type, category, amount, memo, tags.` |
| 자료형 오류 | `field 'amount' has the wrong JSON type.` |
| CSV 헤더 불일치 | `transactions.csv: invalid header [...]; expected id,date,type,category,amount,memo,tags.` |
| CSV 열 수 불일치 | `transactions.csv:4: expected 7 columns, found 6.` |
| 값 검증 실패 | `transactions.jsonl:2: invalid stored record: Invalid date: '2026-02-30' does not exist.` |
| 정렬·중복 위반 | `transaction <id> is out of order or duplicated.` |
| UTF-8 아님 | `... is not valid UTF-8 text.` |

모든 오류에는 `hint:`로 해결 방법(해당 줄 수정·삭제 또는 백업에서 복원)이 함께
출력된다.
