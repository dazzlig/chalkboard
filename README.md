<p align="center">
  <img src="docs/icon.svg" alt="" width="96">
</p>

<h1 align="center">chalkboard</h1>

<p align="center">
  A skill for AI coding tools that <b>explains code by drawing it on a chalkboard, one stroke at a time</b> —<br>
  and lets you answer, point, and ask on the board itself.
</p>

<p align="center">
  <b>English</b> · <a href="README.ko.md">한국어</a>
</p>

<p align="center">
  <a href="CHANGELOG.md"><img alt="version 2.0.0" src="https://img.shields.io/badge/version-2.0.0-ffd75e?style=flat-square"></a>
  <a href="LICENSE"><img alt="MIT license" src="https://img.shields.io/badge/license-MIT-e9eeeb?style=flat-square"></a>
  <a href="https://github.com/dazzlig/chalkboard/actions/workflows/test.yml"><img alt="tests" src="https://img.shields.io/github/actions/workflow/status/dazzlig/chalkboard/test.yml?style=flat-square&label=tests"></a>
  <img alt="works with Claude Code and Codex" src="https://img.shields.io/badge/works%20with-Claude%20Code%20·%20Codex-20392f?style=flat-square">
</p>

![A chalkboard board explaining how chalkboard builds a board](docs/screenshot.png)

Use it to catch up on code an AI wrote, a repository you have never seen, or what changed on a branch.

- **It reads the real code first.** Every box and branch carries its source line (`file:line`). What could not be confirmed is marked "(guess)".
- **It stops and asks.** After 5–9 strokes it asks one prediction question — "Where does this value go next?" — and draws the next section after you answer.
- **You answer and ask on the board.** Type your answer on the board, click a drawing and ask "why this way?", or type any question. The AI receives it and draws the answer on the same board, right after the stroke you were looking at.
- **It draws in layers.** ⓪ system layout → ① code map → ② one real request with its values → ③ details: branches, failures, reasons.
- **It writes on the board like a lecturer.** Key points, terms, reasons, failure paths and warnings stay on the board as notes.
- **It tells you when the code moved on.** A stroke whose source file changed gets a ⚠.
- **It speaks your language.** Captions and notes are written in the language you talk to the AI in. The board's own words ship in English and Korean; [adding a language](CONTRIBUTING.md#adding-a-language) is one file.

| The lecture | A prediction question | An answer to your question |
|---|---|---|
| ![Strokes drawn one at a time with a caption](docs/shot-lecture.png) | ![A prediction question with an answer field](docs/shot-question.png) | ![An answer drawn on its own pane](docs/shot-answer.png) |

## Install

Requires **Python 3.8 or later**. Nothing else to install.

### Claude Code

In Claude Code:

```
/plugin marketplace add dazzlig/chalkboard
/plugin install chalkboard@dazzlig
```

### Codex

Copy the skill folder to where Codex reads user skills, then restart Codex:

```bash
git clone https://github.com/dazzlig/chalkboard
mkdir -p ~/.agents/skills && cp -r chalkboard/skills/chalkboard ~/.agents/skills/chalkboard
```

Or as a plugin: `codex plugin marketplace add dazzlig/chalkboard`, then `/plugins` inside Codex.

> Codex support is **unverified**: the files follow the Codex documentation, but nobody has run this release in Codex yet. See [docs/design/codex-notes.md](docs/design/codex-notes.md). Reports are welcome.

### Several tools at once

```bash
npx skills add dazzlig/chalkboard -g
```

The [skills](https://github.com/vercel-labs/skills) CLI finds the tools you have installed and lets you choose. Without `-g` it installs for the current project only.

## Use

Ask your AI tool:

```
Draw what changed on this branch on the chalkboard.
```

```
Explain how a signup request flows, drawing as you go.
```

```
Draw the whole system layout of this repository on the board. No questions, draw to the end.
```

The board opens in your browser when the first section is drawn.

| Do | How |
|---|---|
| Next stroke / previous stroke | <kbd>Space</kbd> or <kbd>→</kbd> / <kbd>←</kbd> |
| First / last stroke | <kbd>Home</kbd> / <kbd>End</kbd> |
| Answer the prediction question | Type in the card that appears above the caption, or press **Not sure** |
| Ask about a drawing | Click it, then pick a question or type your own |
| Ask anything | The speech-bubble button on the toolbar |
| Let it advance by itself | The play button. It rests after each stroke and always stops at a question |
| See the lecture as text | **Notes** (top right) |

The dot at the top right says whether the AI is **Listening**, **Drawing the answer…**, or **Paused**. When it is paused, what you send is kept; send any message in the chat and the AI picks it up.

<details>
<summary><b>How it works</b></summary>

```
AI session                                  Browser
  writes strokes into <topic>.json
  board.py build  ── files ──────────────►  the board page
  board.py wait   ◄── inbox file ── local server ◄── what you do on the board
```

- `board.py build` checks the board JSON (overlaps, text that does not fit, source lines that do not exist) and writes one self-contained HTML page plus its content file. Nothing is written when a check fails.
- A small server on `127.0.0.1` serves the board and writes your actions into an inbox file next to the board. `build` starts it when needed, and it stops by itself two hours after the last board is closed.
- `board.py wait` blocks until something arrives in the inbox and prints it for the AI.
- If the server cannot run, the board still opens as a plain file: you can step through it and copy references into the chat.

Boards are kept in `~/boards/<project>/<topic>.json` (on Windows `C:\Users\<you>\boards\…`), never inside your repository. Set `CHALKBOARD_HOME` to move them. The board JSON format is in [board-format.md](skills/chalkboard/board-format.md).

</details>

<details>
<summary><b>Requirements and notes</b></summary>

- **Python 3.8+**, standard library only. On Windows, the Microsoft Store `python` shortcut alone does not work; install Python from [python.org](https://www.python.org/downloads/) or with `winget install Python.Python.3.12`.
- **Windows, macOS, Linux, WSL.** A current Chrome, Edge, Firefox or Safari.
- **Internet, once:** two handwriting fonts are downloaded from the Google Fonts repository on the first build. Without them the board uses a default font.
- The handwriting fonts cover Latin and Korean. Other scripts are drawn with a system font, and text-fit checks are tuned for Latin and Korean.

</details>

## What it does not do

- No voice: it does not read captions aloud or listen to speech.
- No other devices: the board opens only on the computer the AI tool runs on.
- No freehand recognition. Pen marks on the board come in 2.1, and drawing your own boxes and arrows for the AI to correct in 2.2.
- No build step, no npm packages, no Python packages.

## Updating

- Claude Code plugin: `claude plugin marketplace update dazzlig`, then `claude plugin update chalkboard@dazzlig`
- `npx skills`: `npx skills update`

Changes are listed in [CHANGELOG.md](CHANGELOG.md). Boards made with 1.0 open unchanged.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for running the tests, trying a board locally, and adding a language. Security reports: [SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE). The fonts the board downloads, [Gaegu](https://fonts.google.com/specimen/Gaegu) and [Nanum Pen Script](https://fonts.google.com/specimen/Nanum+Pen+Script), are under the SIL Open Font License and are not part of this repository.
