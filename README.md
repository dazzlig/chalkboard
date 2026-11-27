# <img src=".claude-plugin/icon.png" alt="" width="44" align="top"> chalkboard

코드와 시스템을 **브라우저 칠판에 한 획씩 그리며 설명**하는 AI 코딩 도구용 스킬입니다. AI가 쓴 코드, 처음 보는 저장소, 이번 브랜치의 변경을 따라잡을 때 씁니다.

![chalkboard가 자기 자신이 보드를 만드는 길을 그린 보드](docs/screenshot.png)

- **실제 코드를 읽고 그립니다.** 상자와 갈림길마다 근거 줄(`파일:줄`)이 붙고, 확인하지 못한 것은 "(추정)"으로 보입니다.
- **구간마다 멈추고 묻습니다.** 5~9획을 그린 뒤 "이 값은 다음에 어디로 갈까요?" 같은 예측 질문을 하나 던지고, 답을 들은 뒤 같은 칠판에 다음 구간을 덧그립니다.
- **보는 중에 물으면 답도 칠판에 그립니다.** 답의 획이 지금 보고 있는 획 바로 다음에 끼워집니다.
- **층을 나눠 그립니다.** ⓪ 시스템 구성(큰 조각·도는 곳·기술 이름) → ① 코드 지도 → ② 요청 한 건이 지나가는 길(실제 값 쪽지) → ③ 세부(갈림길·실패·까닭).
- **강의자처럼 판서합니다.** 핵심·용어·까닭·실패하면·주의를 칠판에 남깁니다.
- **코드가 바뀌면 알려 줍니다.** 근거 파일이 바뀐 획에 ⚠가 붙습니다.

설명과 자막은 한국어로 씁니다.

## 설치

### 여러 도구에 한 번에 (Claude Code, Codex, Cursor 등)

```bash
npx skills add dazzlig/chalkboard -g
```

`-g`를 빼면 지금 프로젝트에만 설치됩니다. [skills](https://github.com/vercel-labs/skills) CLI가 설치된 도구를 찾아 고르게 해 줍니다.

### Claude Code 플러그인

Claude Code 입력창에서:

```
/plugin marketplace add dazzlig/chalkboard
/plugin install chalkboard@dazzlig
```

터미널에서는 `claude plugin marketplace add dazzlig/chalkboard` 다음 `claude plugin install chalkboard@dazzlig`.

## 쓰기

AI에게 이렇게 말하면 됩니다.

- "이번 브랜치에서 바뀐 코드 칠판에 그려줘"
- "회원가입 요청이 어떻게 흘러가는지 그리면서 설명해줘"
- "이 저장소 전체 구성을 보드에 그려줘"
- "질문 없이 끝까지 그려줘"

첫 구간이 그려지면 브라우저에 보드가 열립니다. **Space**(또는 →)로 한 획씩 넘기고, **←**로 되돌립니다. 그림을 누르면 `[보드 1-3 이름]` 같은 표시가 복사되니, 채팅에 붙여 넣고 물어보세요. 보드는 열어 둔 채로 두면 새 획을 스스로 받습니다.

## 요구 사항

- **파이썬 3.8 이상.** 표준 라이브러리만 씁니다. 설치할 패키지는 없습니다.
- **운영체제:** Windows, macOS, Linux, WSL. 보드를 만들면 기본 브라우저로 엽니다.
  - Windows에 파이썬이 없으면 [python.org](https://www.python.org/downloads/)에서 받거나 `winget install Python.Python.3.12`로 설치합니다. Microsoft Store의 `python` 바로가기만 있으면 동작하지 않습니다.
- **인터넷(처음 한 번):** 손글씨 글꼴 두 개를 Google Fonts 저장소에서 받습니다. 받지 못해도 보드는 기본 글꼴로 열립니다.

## 보드가 저장되는 곳

보드는 `~/boards/<프로젝트>/<주제>.json`(Windows는 `C:\Users\<이름>\boards\…`)에 쌓이고, 같은 자리에 보드 화면 `<주제>.html`이 생깁니다. 위치를 바꾸려면 환경변수 `CHALKBOARD_HOME`을 지정합니다. 보드는 저장소 안에 만들지 않습니다.

## 구성

```
skills/chalkboard/
  SKILL.md            AI가 따르는 절차
  board-format.md     보드 JSON 형식
  scripts/board.py    보드 검사·생성 (path · build · stale · open)
  assets/board.html   보드 화면 틀
.claude-plugin/       Claude Code 플러그인·마켓플레이스 정보
docs/                 README 그림과 그 보드 JSON, 아이콘 원본(icon.svg)
```

위 그림의 보드는 [docs/example-board.json](docs/example-board.json)입니다. 다시 만들려면 이 파일을 `~/boards/chalkboard/`에 복사하고 저장소 최상위에서 `python3 skills/chalkboard/scripts/board.py build ~/boards/chalkboard/example-board.json --open`을 실행합니다.

## 업데이트

- `npx skills`로 설치했다면: `npx skills update`
- Claude Code 플러그인: 터미널에서 `claude plugin marketplace update dazzlig` 다음 `claude plugin update chalkboard@dazzlig`

변경 내용은 [CHANGELOG.md](CHANGELOG.md)에 적습니다.

## 라이선스

[MIT](LICENSE). 보드가 받아 쓰는 글꼴 [Gaegu](https://fonts.google.com/specimen/Gaegu)와 [Nanum Pen Script](https://fonts.google.com/specimen/Nanum+Pen+Script)는 SIL Open Font License를 따르며, 이 저장소에 들어 있지 않습니다.
