# Contributing

Thanks for helping. This project has two hard limits; a change that breaks one will not be merged:

- **Python standard library only.** No `pip install`, and it must run on Python 3.8.
- **No build step for the page.** No npm packages, no bundler, no framework. `board.py build` writes one self-contained HTML file.

## Run the tests

```bash
python -m unittest discover -s tests -v
```

The tests use no network and their own temporary boards folder. CI runs them on Windows, macOS and Linux with Python 3.13, and with Python 3.8 (the oldest supported version) on Windows, the only runner that still offers it.

## Try a board by hand

```bash
python tests/dev_board.py            # builds the fixture board into .dev-home and prints the address to open
python tests/dev_board.py --lang en  # the same board with English fixed words
```

It prints two lines: `open:` is the address for your browser, and `wait:` is the command that stands in for the AI — run it in a second terminal, do something on the board, and see what the AI would receive.

To open the board at a given stroke, add `#stroke=6` to the address.

Before a release, go through [docs/manual-checks.md](docs/manual-checks.md) in each browser. The page has no automated tests.

## Where things are

```
skills/chalkboard/
  SKILL.md, board-format.md     what the AI follows
  scripts/board.py              command line and the board checker (Builder)
  scripts/chalk/                i18n, page assembly, inbox + wait, the local server
  assets/board/                 the page: board.html, style.css, core/draw/play/link/shell.js, i18n/
tests/                          unittest suites, the fixture board and its tiny project
docs/design/                    the design and what was read about Codex
```

- `draw.js` draws the chalk shapes. `play.js` owns the stroke sequence. `link.js` talks to the server. `shell.js` is everything around the board. They share one global, `Chalk`, defined in `core.js`.
- Hand-drawn looks (handwriting fonts, wobbly lines) belong inside the board SVG only. The page around it stays plain.
- The server and `wait` never talk to each other. They only share the files next to the board JSON.

## Adding a language

The words the board itself shows (buttons, note headings, messages) live in `skills/chalkboard/assets/board/i18n/<code>.json`.

1. Copy `en.json` to `<code>.json` (for example `ja.json`) and translate the values. Keep the keys and the `{placeholders}`.
2. Run the tests. They fail if a key is missing or a placeholder differs.
3. Build a board with `"lang": "<code>"` and look at it: `python tests/dev_board.py --lang <code>`.

Two limits to know about:

- The handwriting fonts cover Latin and Korean. Other scripts are drawn with a system font.
- The checker estimates text width to catch overlaps (`tw` in `board.py`). It is tuned for Latin and Korean (it treats every character above U+2E7F as wide). For a script where that is wrong, say so in the pull request; the estimate may need a case for it.

What the AI writes on a board (captions, notes) is not in these files. The AI writes it in the user's language.

## Changing the instructions

`SKILL.md` and `board-format.md` are what the AI reads. After changing them, have an agent that sees only the new text explain `tests/fixtures/project` on a board, and check that it still builds one section, runs `wait`, and draws answers into `answers` with `re`. Say in the pull request what you ran and what happened.

## Pull requests

- One change per pull request, with tests for Python changes.
- For page changes, say which items of `docs/manual-checks.md` you went through and in which browser.
- Do not commit boards, `.dev-home/`, or fonts.
