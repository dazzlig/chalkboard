# Changelog

The version is the `version` in `.claude-plugin/plugin.json` and `plugin.json`. A release is tagged `v<version>`.

## 2.0.0 — 2026-11-28

The board now talks back: what you do on it reaches the AI, and the answer is drawn there.

### Added

- **Answer and ask on the board.** Type your answer to a prediction question, click a drawing to ask about it, or type any question. `board.py wait` hands these to the AI, which draws the answer on the same board.
- **A local server** (`board.py serve`, started by `build`) on `127.0.0.1`, with cookie sign-in and origin checks. See [SECURITY.md](SECURITY.md).
- **A new page around the board:** caption inside the board, a floating toolbar with a stroke timeline, a pane strip that groups question panes, a notes drawer with the lecture as text, a status dot (Listening / Drawing the answer… / Paused), and auto-advance.
- **Languages.** Boards have a `lang`. The board's fixed words come from dictionaries (English and Korean included; one file adds a language). Captions and notes are written in the user's language.
- **Board JSON:** `lang`, `panes[].of` (the pane a question pane came from), `answers[].re` (the board action an answer replies to).
- `#stroke=N` in a board's address opens it at that stroke.
- Tests (`unittest`) and CI on Windows, macOS and Linux.
- Codex packaging (`plugin.json`, `.agents/plugins/marketplace.json`). Not yet verified in Codex.

### Changed

- `SKILL.md` and `board-format.md` are in English. The AI now runs `build` → `wait` → draw in a loop on a live board.
- Everything `board.py` prints is in English.
- The caption length warning depends on the script: 110 characters for Latin text, 70 for Korean, Japanese and Chinese.
- The page is built from parts in `assets/board/` into one HTML file. `assets/board.html` is gone.

### Unchanged

- Boards made with 1.0 open without changes. A board with no `lang` is Korean.
- When the server cannot run, a board opens as a plain file, read-only, as in 1.0.

## 1.0.0 — 2026-11-27

- First release. The board JSON format, `board.py` (path · build · stale · open), and the board page: one stroke at a time, prediction questions, answers to questions inserted where the viewer is, and a mark on strokes whose source file changed.
