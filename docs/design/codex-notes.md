# Codex 지원: 공식 문서에서 읽은 것

- 읽은 날: 2026-11-28
- 상태: **Codex에서 실제로 돌려 보지 않았다.** 이 컴퓨터에는 `codex` 명령이 없다. 아래는 문서에서 읽은 것과, 그에 맞춰 저장소에 넣은 파일이다.

## 읽은 문서

| 주소 | 내용 |
|---|---|
| https://learn.chatgpt.com/docs/build-skills.md (`developers.openai.com/codex/skills.md`가 여기로 넘어간다) | 스킬의 위치와 형식 |
| https://developers.openai.com/plugins/build/plugins.md | 플러그인 구성 파일, 마켓플레이스, CLI |
| https://learn.chatgpt.com/docs/plugins | 플러그인 설치(화면 설명) |
| https://learn.chatgpt.com/docs/long-running-work | 오래 걸리는 작업 |

## 문서가 말한 것

### 스킬을 읽는 위치

- 저장소: 지금 폴더부터 저장소 최상위까지의 모든 `.agents/skills`
- 사용자: `$HOME/.agents/skills`
- 관리자: `/etc/codex/skills`
- `~/.codex/skills`는 읽은 문서에 없다.
- 스킬 폴더의 꼴: `SKILL.md`(필수: `name`, `description`), 선택으로 `scripts/`, `references/`, `assets/`, `agents/openai.yaml`. 우리 `skills/chalkboard/`가 이 꼴이다.

### 플러그인

- 구성 파일은 플러그인 최상위의 `plugin.json`이고, Agent Plugins 스키마(`https://agent-plugins.org/schemas/1.0.0/plugin.schema.json`)를 적는다. `.codex-plugin/plugin.json`은 선택이고 호환용이다.
- 스킬은 최상위 `skills/` 폴더에서 스스로 찾는다. 구성 파일에 `skills` 필드가 필요 없다.
- 마켓플레이스 파일: 저장소의 `.agents/plugins/marketplace.json`. 문서는 `.claude-plugin/marketplace.json`도 "호환되는 옛 위치"로 읽는다고 하지만, 이것은 ChatGPT 데스크톱 앱에 대한 설명이다.
- 항목의 `source`: 플러그인이 저장소 최상위에 있으면 `"source": "url"`, 하위 폴더에 있으면 `"source": "git-subdir"`.
- CLI: `codex plugin marketplace add owner/repo`. 설치는 Codex 안에서 `/plugins`.

### 문서에서 찾지 못한 것

- **명령 하나를 기다리는 시간의 한도.** 그래서 지침은 "도구가 그만큼 기다리지 못하면 `--timeout`을 줄여 다시 돌린다"로만 적었다.
- 스킬이 자기 폴더의 스크립트를 어떤 경로로 부르는지. 지침은 "이 스킬 폴더의 `scripts/board.py`"라고 적는다.
- `"source": "url"` 항목의 **정확한 필드**. 문서에 예시가 없다. `git-subdir` 예시의 `url` 필드를 따라 `{"source": "url", "url": "…"}`로 적었다. **추정이다.**
- `codex plugin marketplace add`가 저장소의 어느 파일을 읽는지. 문서는 데스크톱 앱이 읽는 경로만 말한다.

## 저장소에 넣은 것

| 파일 | 근거 |
|---|---|
| `plugin.json` (최상위) | 문서의 구성 파일 예시 그대로의 필드 |
| `.agents/plugins/marketplace.json` | 문서의 마켓플레이스 예시의 꼴. `source`의 `url` 필드는 추정 |
| `.claude-plugin/` (기존) | Claude Code용. 그대로 둔다 |

## Codex에서 확인할 것

사용자가 Codex에서 아래를 한 번 해 보고, 되면 README의 Codex 줄에서 "unverified"를 뺀다.

1. **스킬 폴더를 직접 두는 방법**(문서로 확인된 위치): 이 저장소를 받은 뒤 `skills/chalkboard` 폴더를 `~/.agents/skills/chalkboard`로 복사하거나 링크한다. Codex를 다시 켜고 "draw the signup flow on the chalkboard"처럼 요청한다.
2. **플러그인으로 설치**: `codex plugin marketplace add dazzlig/chalkboard` → Codex에서 `/plugins` → chalkboard 설치. 마켓플레이스가 보이지 않으면 `source`의 꼴이 틀린 것이다. `codex plugin marketplace list`의 출력을 보고 고친다.
3. 보드가 열린 뒤 `board.py wait … --timeout 600`이 끝까지 기다리는지 본다. 중간에 끊기면 그 시간보다 짧은 `--timeout`을 지침에 적는다.
