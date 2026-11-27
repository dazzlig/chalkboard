# 보드 JSON 형식

보드 하나는 JSON 파일 하나다(`~/boards/<프로젝트>/<주제>.json`). `board.py build`가 이 파일을 검사해 같은 폴더에 `<주제>.html`(보드)과 `<주제>.data.js`(내용)를 만든다. 사람이 여는 것은 `.html`이다.

```json
{
  "title": "회원가입 요청이 지나가는 길",
  "project": "shop-app",
  "topic": "회원가입-흐름",
  "panes": [
    {"id": "map", "title": "① 코드 지도"},
    {"id": "one", "title": "② 요청 한 건"}
  ],
  "steps": [
    {"pane": "map",
     "say": "브라우저가 가입 정보를 서버로 보냅니다.",
     "draw": [
       {"type": "box", "id": "form", "col": 0, "row": 0, "label": "가입 정보 받기", "code": "SignupForm", "src": "apps/web/src/signup/SignupForm.tsx:18"}
     ]},
    {"pane": "map",
     "say": "서버의 `SignupView`가 가입 정보를 받습니다.",
     "ask": "서버는 가입 정보를 받은 뒤 가장 먼저 무엇을 할까요?",
     "draw": [
       {"type": "box", "id": "view", "col": 2, "row": 0, "label": "가입 요청 처리", "code": "SignupView.post", "src": "apps/api/modules/identity/views.py:31"},
       {"type": "arrow", "id": "a1", "from": "form", "to": "view", "label": "가입 정보", "code": "POST /signup"}
     ]}
  ]
}
```

## 획(step)

| 필드 | 뜻 |
|---|---|
| `pane` | 그릴 칸의 id |
| `say` | 자막. 필수. 두 문장까지 |
| `ask` | 이 획에서 멈추고 물을 예측 질문. 구간의 마지막 획에만 |
| `draw` | 이 획에서 그릴 것. 3개까지. 적은 순서대로 그려진다 |

획의 순서가 그리는 순서다. 새 구간은 `steps` 끝에 덧붙인다.

## 자리

칸 하나는 가로 6열(`col` 0~5) × 세로 4행(`row` 0~3)이다. 소수도 쓸 수 있다(`"row": 1.5`). `span`은 가로로 차지하는 열 수다.

- 상자는 한 열씩 띄워 놓는다(`col` 0, 2, 4). 그 사이에 화살표 글이 들어간다. 붙여 놓으면 검사가 "화살표가 짧다"고 막는다.
- 상자 줄은 `row` 0과 2에 두고, 값 쪽지와 판서는 그 사이 `row` 1과 3이나 빈 열에 둔다. 판서 자리를 처음부터 남겨 둔다.
- 길이 한 줄에 다 안 들어가면 아랫줄로 꺾는다. 비스듬한 화살표는 가로 거리가 세로 거리보다 길면 가로 화살표로 친다.
- 아래로 긴 것(값 쪽지, 목록)이 보드 밖으로 나가면 `row`를 올린다.
- 겹침, 보드 밖, 글 넘침은 `build`가 오류로 알려 준다. 알려 준 대로 `col`/`row`/`span`을 고친다.

## 그리는 것(`type`)

모든 것에 `id`(보드 전체에서 하나뿐인 이름)가 필요하다(`mark` 제외). 보이는 번호는 자동으로 붙는다. 사용자가 복사하는 표시는 `[보드 칸-번호 이름]` 꼴이고, 이름은 상자는 `code`, 화살표는 `label`이다.

| type | 필수 | 선택 | 뜻 |
|---|---|---|---|
| `box` | `col` `row` `label`, `src` 또는 `guess` | `code` `span` `state` | 하는 일 하나. `label`은 하는 일(두 줄까지), `code`는 코드 이름(함수·변수 이름만, 26자까지). 상자 아래에 `code`와 `src`가 한 줄씩 보인다. `tech`(선택)는 상자 위 오른쪽에 보이는 기술 이름 |
| `zone` | `col` `row` `span` `rows` `label`, `src` 또는 `guess` | `tech` `role` `state` | 큰 조각(서비스·서버·계층). 상자와 다른 구역을 안에 둔다. `rows`는 세로로 차지하는 행 수. `label`은 기술 이름 + 종류("Django API 서버"), `role`은 제목 아래 한 줄(맡은 일 · 폴더), `tech`는 제목 옆 판과 곁들인 도구 |
| `fork` | `col` `row` `label`, `src` 또는 `guess` | `code` `state` | 갈림길. `label`은 조건을 묻는 말. 나가는 화살표의 `label`에 "예"/"아니오"나 조건 값 |
| `arrow` | `from` `to`, `label` 또는 `code` | `bend` `state` `src` `guess` | 오가는 것. `label`은 데이터 이름, `code`는 코드 이름. `from`/`to`는 같은 칸에 이미 그린 id |
| `value` | `col` `row` `title` `lines` `origin` | `span` `src` `of` | 값 쪽지. `lines`는 `"필드: 값"` 8줄까지. `of`는 이 값이 붙는 화살표나 상자의 id |
| `note` | `col` `row` `text` | `kind` `span` `src` `of` | 판서. `kind`: `key`(핵심, 크게 쓰고 밑줄), `term`(용어 풀이), `why`(까닭), `fail`(실패하면), `warn`(주의), `info`(머리말 없음). 네 줄까지 |
| `list` | `col` `row` `title` `items` | `span`(기본 2) | 목록. 정리 칸에 쓴다 |
| `mark` | `target` | `how` | 이미 그린 것을 강조한다. `how`: `ring`(동그라미, 기본), `underline`(밑줄), `star`(별표) |

- `src`: `"경로:줄"`. 경로는 프로젝트 최상위 기준이다. `build`가 파일과 줄이 있는지 확인한다.
- `origin`(값 쪽지): `read`·`run`은 `src` 필수. `example`은 "(예시)", `guess`는 "(추정)"으로 보인다.
- `state`: `new`(노랑), `changed`(주황), `removed`(빨강, 줄 그음). 안 적으면 흰색.
- `bend`: 화살표를 휘게 한다. 가로 화살표는 양수면 아래로, 세로 화살표는 양수면 오른쪽으로. 돌아오는 길은 100~150.
- 다른 칸의 상자로는 화살표를 그을 수 없다. 새 칸에서 그 상자가 필요하면 새 id로 다시 그린다.

## 구역(`zone`) 놓는 법

- 구역의 맨 위는 제목 자리다. 구역 안의 상자·판서는 구역의 `row`보다 0.25 이상, `role`이 있으면 0.4 이상 아래에 둔다(구역이 `row` 0이고 `role`이 있으면 상자는 `row` 0.45).
- 안쪽 구역은 바깥 구역보다 `col` +0.1, `row` +0.3에서 시작하고 `span` -0.2, `rows` -0.4만큼 작게 잡는다.
- 구역은 상자 6개 한도에 들지 않는다. 화살표의 `from`/`to`로 구역을 쓸 수 있다.
- 구역을 먼저 그리고(한 획), 그 안의 상자를 다음 획들에서 그린다.

```json
{"type": "zone", "id": "z_api", "col": 2, "row": 0, "span": 2, "rows": 2, "label": "Django API 서버", "role": "업무 데이터를 처리 · apps/api", "tech": "5.2 · gunicorn", "src": "apps/api/pyproject.toml:7"},
{"type": "box", "id": "signup", "col": 2.5, "row": 0.5, "label": "가입 요청 처리", "code": "SignupView", "src": "apps/api/modules/identity/views.py:31"}
```

## 질문의 답(`answers`)

보는 중에 받은 질문의 답은 `steps`가 아니라 맨 위의 `answers`에 넣는다. 보드가 답의 획을 사용자가 보던 자리 바로 다음에 끼운다(한 번 끼운 자리는 그 브라우저가 기억한다).

```json
"answers": [
  {"q": "gunicorn과 uvicorn을 왜 둘 다 쓰나?",
   "about": "t_server",
   "steps": [
     {"pane": "where", "say": "물으신 것은 이 판서입니다.", "draw": [{"type": "mark", "target": "t_server"}]},
     {"pane": "qa1", "say": "`gunicorn`은 작업 프로세스를 띄웁니다.", "draw": [ ... ]}
   ]}
]
```

| 필드 | 뜻 |
|---|---|
| `q` | 사용자가 물은 것을 한 문장으로. 답의 획마다 자막 위에 보인다 |
| `about` | 물은 것의 id(선택). 처음 여는 브라우저에서는 답이 이 id를 그린 획 다음에 놓인다 |
| `steps` | 답의 획. 형식은 본 순서의 획과 같다. `ask`는 쓰지 않는다 |

답에서 새 칸을 쓰면 `panes`에 그 칸을 덧붙인다. 새 답은 `answers` 끝에 덧붙이고, 이미 보여 준 답은 고치지 않는다(고치면 새 답으로 취급되어 다시 끼워진다).

## 값 쪽지 쓰는 법

- 그 자리에서 뜻이 있는 필드만 적는다. 긴 값은 `…`로 줄인다.
- 앞 단계의 값 쪽지와 비교해 바뀐 필드가 드러나게 같은 필드 순서를 지킨다.
- 실제 사람의 개인정보나 실제 비밀값은 적지 않는다. 가린 값(`"010-****-1234"`)을 쓴다. 테스트 데이터에 있는 가짜 값은 그대로 적는다.

## 명령

```
python3 board.py path  <프로젝트> <주제>     경로와 있는지 여부
python3 board.py build <보드.json> [--open] [--refresh] [--root DIR]
python3 board.py stale <보드.json>           근거 파일이 바뀌었는지
python3 board.py open  <보드.json>
```

`build`와 `stale`은 프로젝트 폴더에서 돌린다(근거 파일을 그 폴더 기준으로 찾는다). `--refresh`는 낡은 획을 고친 뒤 근거 기록을 지금 상태로 새로 잡을 때만 쓴다.
