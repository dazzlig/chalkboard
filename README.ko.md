<p align="center">
  <img src="docs/icon.svg" alt="" width="96">
</p>

<h1 align="center">chalkboard</h1>

<p align="center">
  코드를 <b>브라우저 칠판에 한 획씩 그리며 설명</b>하는 AI 코딩 도구용 스킬입니다.<br>
  칠판에서 바로 답하고, 가리키고, 물을 수 있습니다.
</p>

<p align="center">
  <a href="README.md">English</a> · <b>한국어</b>
</p>

![chalkboard가 자기 자신이 보드를 만드는 길을 그린 보드](docs/ko/screenshot.png)

AI가 쓴 코드, 처음 보는 저장소, 이번 브랜치의 변경을 따라잡을 때 씁니다.

- **실제 코드를 먼저 읽습니다.** 상자와 갈림길마다 근거 줄(`파일:줄`)이 붙고, 확인하지 못한 것은 "(추정)"으로 보입니다.
- **멈추고 묻습니다.** 5~9획을 그린 뒤 "이 값은 다음에 어디로 갈까요?" 같은 예측 질문을 하나 던지고, 답을 받은 뒤 다음 구간을 그립니다.
- **칠판에서 답하고 묻습니다.** 칠판에 답을 적거나, 그림을 눌러 "왜 이렇게?"를 묻거나, 아무 질문이나 적습니다. AI가 그것을 받아 같은 칠판에, 보고 있던 획 바로 다음에 답을 그립니다.
- **층을 나눠 그립니다.** ⓪ 시스템 구성 → ① 코드 지도 → ② 요청 한 건과 그 실제 값 → ③ 세부(갈림길·실패·까닭).
- **강의자처럼 판서합니다.** 핵심·용어·까닭·실패하면·주의가 칠판에 남습니다.
- **코드가 바뀌면 알려 줍니다.** 근거 파일이 바뀐 획에 ⚠가 붙습니다.
- **사용자의 언어로 씁니다.** 자막과 판서는 AI와 대화하는 언어로 나옵니다. 칠판의 고정 글은 한국어와 영어가 들어 있고, [언어 추가](CONTRIBUTING.md#adding-a-language)는 파일 하나입니다.

| 강의 | 예측 질문 | 내 질문의 답 |
|---|---|---|
| ![자막과 함께 한 획씩 그려지는 화면](docs/ko/shot-lecture.png) | ![답 입력란이 있는 예측 질문](docs/ko/shot-question.png) | ![답을 그린 질문 칸](docs/ko/shot-answer.png) |

## 설치

**파이썬 3.8 이상**이 필요합니다. 그 밖에 설치할 것은 없습니다.

### Claude Code

Claude Code 입력창에서:

```
/plugin marketplace add dazzlig/chalkboard
/plugin install chalkboard@dazzlig
```

### Codex

스킬 폴더를 Codex가 사용자 스킬을 읽는 자리에 복사하고 Codex를 다시 켭니다.

```bash
git clone https://github.com/dazzlig/chalkboard
mkdir -p ~/.agents/skills && cp -r chalkboard/skills/chalkboard ~/.agents/skills/chalkboard
```

플러그인으로는 `codex plugin marketplace add dazzlig/chalkboard` 다음 Codex 안에서 `/plugins`.

> Codex 지원은 **검증 중**입니다. 파일은 Codex 문서를 따라 만들었지만, 이 판을 Codex에서 돌려 본 사람은 아직 없습니다. [docs/design/codex-notes.md](docs/design/codex-notes.md)를 보세요.

### 여러 도구에 한 번에

```bash
npx skills add dazzlig/chalkboard -g
```

[skills](https://github.com/vercel-labs/skills) CLI가 설치된 도구를 찾아 고르게 해 줍니다. `-g`를 빼면 지금 프로젝트에만 설치됩니다.

## 쓰기

AI에게 이렇게 말합니다.

```
이번 브랜치에서 바뀐 코드 칠판에 그려줘
```

```
회원가입 요청이 어떻게 흘러가는지 그리면서 설명해줘
```

```
이 저장소 전체 구성을 보드에 그려줘. 질문 없이 끝까지.
```

첫 구간이 그려지면 브라우저에 보드가 열립니다.

| 하는 일 | 방법 |
|---|---|
| 다음 획 / 이전 획 | <kbd>Space</kbd> 또는 <kbd>→</kbd> / <kbd>←</kbd> |
| 처음 / 끝 | <kbd>Home</kbd> / <kbd>End</kbd> |
| 예측 질문에 답하기 | 자막 위에 뜨는 카드에 적거나 **모르겠음** |
| 그림에 대해 묻기 | 그림을 누르고 질문을 고르거나 직접 적기 |
| 아무 질문이나 하기 | 도구 막대의 말풍선 버튼 |
| 스스로 넘어가게 하기 | 재생 버튼. 획마다 쉬고, 질문에서는 늘 멈춥니다 |
| 강의를 글로 보기 | 오른쪽 위 **필기 노트** |

오른쪽 위의 점은 AI가 **듣는 중**인지, **답을 그리는 중**인지, **쉬는 중**인지 알려 줍니다. 쉬는 중에 보낸 것은 버려지지 않습니다. 채팅에 아무 말이나 보내면 AI가 이어서 받습니다.

<details>
<summary><b>동작 원리</b></summary>

```
AI 세션                                     브라우저
  <주제>.json에 획을 쓴다
  board.py build  ── 파일 ───────────────►  보드 화면
  board.py wait   ◄── 받은 편지함 ── 로컬 서버 ◄── 보드에서 한 행동
```

- `board.py build`가 보드 JSON을 검사하고(겹침, 넘치는 글, 없는 근거 줄) HTML 한 장과 내용 파일을 씁니다. 검사에 걸리면 아무것도 쓰지 않습니다.
- `127.0.0.1`의 작은 서버가 보드를 내보내고, 보드에서 한 행동을 보드 옆의 받은 편지함 파일에 적습니다. `build`가 필요할 때 띄우고, 마지막 보드를 닫은 뒤 두 시간이 지나면 스스로 끝납니다.
- `board.py wait`가 받은 편지함에 무언가 올 때까지 기다렸다가 AI에게 출력합니다.
- 서버를 띄울 수 없으면 보드는 파일로 열립니다. 넘겨 보고, 표시를 복사해 채팅에서 물을 수 있습니다.

보드는 `~/boards/<프로젝트>/<주제>.json`(Windows는 `C:\Users\<이름>\boards\…`)에 쌓입니다. 저장소 안에는 만들지 않습니다. 위치는 환경변수 `CHALKBOARD_HOME`으로 바꿉니다. 보드 JSON 형식은 [board-format.md](skills/chalkboard/board-format.md)에 있습니다.

</details>

<details>
<summary><b>요구 사항</b></summary>

- **파이썬 3.8 이상**, 표준 라이브러리만 씁니다. Windows에서 Microsoft Store의 `python` 바로가기만 있으면 동작하지 않습니다. [python.org](https://www.python.org/downloads/)에서 받거나 `winget install Python.Python.3.12`로 설치합니다.
- **Windows, macOS, Linux, WSL.** 최신 Chrome, Edge, Firefox, Safari.
- **인터넷(처음 한 번):** 손글씨 글꼴 두 개를 Google Fonts 저장소에서 받습니다. 받지 못하면 기본 글꼴로 보입니다.
- 손글씨 글꼴은 한글과 라틴 문자를 지원합니다. 다른 문자는 시스템 글꼴로 나오고, 글이 자리에 맞는지의 검사는 한글과 라틴 문자에 맞춰져 있습니다.

</details>

## 하지 않는 일

- 음성: 자막을 읽어 주거나 말을 듣지 않습니다.
- 다른 기기: 보드는 AI 도구가 도는 컴퓨터에서만 열립니다.
- 손그림 인식. 칠판에 펜으로 표시하기는 2.1, 내가 상자와 화살표를 그려 첨삭받기는 2.2에서 넣습니다.
- 빌드 단계, npm 패키지, 파이썬 패키지가 없습니다.

## 업데이트

- Claude Code 플러그인: `claude plugin marketplace update dazzlig` 다음 `claude plugin update chalkboard@dazzlig`
- `npx skills`: `npx skills update`

변경 내용은 [CHANGELOG.md](CHANGELOG.md)에 있습니다. 1.0으로 만든 보드는 그대로 열립니다.

## 기여

테스트 돌리기, 보드를 직접 띄워 보기, 언어 추가는 [CONTRIBUTING.md](CONTRIBUTING.md)에 있습니다. 보안 문제는 [SECURITY.md](SECURITY.md)를 따라 알려 주세요.

## 라이선스

[MIT](LICENSE). 보드가 받아 쓰는 글꼴 [Gaegu](https://fonts.google.com/specimen/Gaegu)와 [Nanum Pen Script](https://fonts.google.com/specimen/Nanum+Pen+Script)는 SIL Open Font License를 따르며, 이 저장소에 들어 있지 않습니다.
