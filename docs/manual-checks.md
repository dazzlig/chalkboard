# Manual checks for the board page

The page has no automated tests. Go through this list before a release in Chrome, Edge, Firefox and Safari, and after any change to `assets/board/` in at least one of them.

Setup: `python tests/dev_board.py --reset` prints an `open:` address and a `wait:` command. Open the address. Keep a second terminal for the `wait` command.

## Stepping

- [ ] Space draws strokes one at a time. Space during a stroke finishes it at once.
- [ ] ← goes back, Home goes to the start, End to the last stroke.
- [ ] The counter and the timeline follow. Clicking a timeline segment jumps to that stroke.
- [ ] Reloading the page returns to the same stroke. `#stroke=3` in the address opens at stroke 3.
- [ ] With "reduce motion" on in the OS, strokes appear without being traced.

## The board does not resize

- [ ] Note the board's height. Step onto the stroke with the prediction question: the card floats above the caption and the board's height does not change.
- [ ] Open the ask field (speech-bubble button): same.
- [ ] Only a caption that wraps to another line may move it, by one line.

## Live link (with `wait` running in the second terminal)

- [ ] The dot at the top right says "Listening" within two seconds of starting `wait`.
- [ ] Click a box → the menu opens at the pointer, inside the window. The text field has focus. ↑/↓ move through the items. Esc closes it.
- [ ] "Why this way?" → `wait` prints `pointed at [1-… ] and asked: "why is it built this way?"`. The dot says "Drawing the answer…".
- [ ] A value slip's menu has "Where does this value come from?". A drawing with no source line has no "Copy source line".
- [ ] On the prediction question: type an answer, Enter → `wait` prints it. The form is replaced by "Your answer: …". Space typed in the field does not advance the board.
- [ ] "Not sure" → `wait` prints `does not know`.
- [ ] Ask field: type, Enter → `wait` prints `asked: "…"`. The field closes.
- [ ] With no `wait` running, sending shows the hint to write in the chat, and the next `wait` prints what was sent.
- [ ] Add an answer with `re` set to a printed id and `build`: the notice says the answer arrived, the waiting indicator goes away, and the answer's strokes come right after the stroke you were on.
- [ ] An answer on a pane with `of`: the pane strip shows "Questions 1" beside the parent pane and opens it when you reach the answer.

## Notes drawer

- [ ] "Notes" opens it and focus moves to its close button. Esc or × closes it and focus returns to "Notes".
- [ ] The lecture log lists the strokes so far, with your own actions in place. Clicking a row jumps there.
- [ ] "On this pane" lists the drawings; choosing one opens the same menu as clicking the drawing.
- [ ] At 1100px wide or more the drawer pushes the board aside; narrower, it lies over it.

## Keyboard only

- [ ] Tab reaches: pane strip, Notes, toolbar (one stop; ←/→ move inside it), previous, next.
- [ ] Every action above can be done without a pointer (drawings through Notes → On this pane).
- [ ] The focus ring is always visible.

## Auto-advance

- [ ] The play button draws strokes by itself with a rest after each one.
- [ ] It stops at the prediction question and at the last stroke.
- [ ] Any key or click on the board stops it.

## Read-only board

- [ ] `board.py serve --stop` while the board is open: the board says it is read-only; stepping still works.
- [ ] Open the built `.html` as a file: stepping works, clicking a drawing copies its reference, there is no ask button and no answer field, and the question card says to answer in the chat.

## Languages and sizes

- [ ] `python tests/dev_board.py --lang en`: buttons, note headings and messages are English.
- [ ] 800×700: no horizontal scrolling; the timeline is hidden; the question card stacks.
