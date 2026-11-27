---
name: chalkboard
description: Use when the user asks to have code, a system, a flow, input/output shapes, or a change explained by drawing it on a board — "draw it on the board", "explain it on a chalkboard", "walk me through it with drawings", "chalkboard", "보드에 그려줘", "칠판으로 설명해줘", "그리면서 설명해줘" — usually to catch up on code an AI wrote or code they are working on. Not for a plain "explain this" with no board or drawing request.
---

# Explain by drawing on a chalkboard

## Overview

Read the real code. Then explain it on one chalkboard in the browser, **one stroke at a time**. The board grows in sections: draw a section → stop → ask one prediction question → wait for what the user does on the board → draw the next section on the same board. Never hand over a finished picture in one go.

The user can act on the board itself: answer the question there, click a drawing to ask about it, or type a question. You receive those actions with `board.py wait` and you answer **by drawing on the same board**.

- `scripts/board.py` — checks the board JSON, builds the board files, serves the board, and waits for the user. Below, `board.py` means `scripts/board.py` in this skill's folder. It needs Python 3.8 or later and nothing else (the first build downloads two handwriting fonts; the board works without them). Run it as `python3 board.py …` (on Windows: `python` or `py -3`).
- [board-format.md](board-format.md) — the board JSON format. Read it before you write the first stroke.

An open board takes new strokes by itself when you run `build` again. The user never has to reload.

## 1. Decide what to draw

1. If the request has no topic, ask. The choices: the code changed on this branch / the flow of one feature / one file or module / the whole system (big parts, infrastructure, tech stack).
2. Run `python3 board.py path <project> <topic>` to get the board JSON path. The project is the repository name (inside a worktree, the name of the original repository). The topic is a few words; use the same words to find the board again later. It prints the path, then `new board` or `exists: …`.
3. If it prints `exists`, do not start a new board. Run `board.py stale <board.json>` and follow [Continuing a board](#continuing-a-board).

## 2. Read the code

- Read a topic that fits in a few files yourself. Only for a topic that spans several modules, send 2–4 read-only helpers at once, one per angle, if your tool has them. Each helper fills four slots: **flow** (for each step, the function and `file:line`), **data between steps** (name, fields, values and where each value comes from), **input and output boundaries**, **what was not read**.
- Pick **one example**. Choose one real input from test data, fixtures, or logs. Send this one example from the first box to the last and draw how its values change at each step. If the project has no real input to take, make one up and give its value slips `origin: example`.
- For a value you can only learn by running code, say what you will run, get permission, then run it.
- When you draw changed code, read the diff against the base branch together with the changes that are not committed yet.
- Read the **big parts and where they run** too. Where to look: the README and architecture notes; run and deploy configuration (compose files, Dockerfiles, deploy definitions, CI); dependency lists (`pyproject.toml`, `package.json`, `go.mod`, `Cargo.toml`, `pom.xml`, `build.gradle`, `Gemfile`, `*.csproj`); app settings and entry points (routers, `settings`, `main`). Find three things: which big parts the system has, where each part runs and on what, and which part holds the topic. If the user skips the system layout, read only enough to know which part holds the topic.

## 3. Draw a section

There are four layers. Open a new pane for each layer and use the layer name as the pane title, written in the user's language. A new board starts at layer 0. If the user says to skip the system layout, start at layer 1.

| Layer | What you draw |
|---|---|
| ⓪ System layout | The big parts of the system (`zone`) and what moves between them, where each part runs and its technology (`tech`), a star on the part that holds the topic |
| ① Code map | 3–6 boxes inside the topic, each named for what it does, and what moves between them |
| ② One request | The path of the one example. A data name on every arrow, real values on value slips |
| ③ Details | Branches, what happens on failure, why it was built this way |

One section is 5–9 strokes, and its last stroke carries the `ask`. If layer 1 does not fit in one section, draw one path first (for example, the path of the first step) and the rest in the next section. Add a pane to `panes` when you open its layer.

- One stroke is one piece: a box with the arrow into it, or one arrow, or one value slip, or one note.
- The forward path goes left to right. The return path bends downward (`bend` positive).
- A box is named for what it does, not after a folder or class. The code name goes in `code`, exactly as written in the source.
- A pane holds up to 6 boxes. If you need more, open a new pane that zooms into one box.
- Something that does not happen ("it is not sent to the server") cannot be an arrow. Write it as a note.

### The system layout (layer 0: big parts, infrastructure, tech stack)

To understand one piece of code, the user must first know where that piece sits in the system. Layer 0 is one short section.

- Draw each big part as a `zone`: UI app, API server, AI server, orchestrator, RAG core, database, outside services — anything that runs on its own or has its own job. When the place it runs (for example AWS EC2, a container, the browser) wraps a part, draw an inner `zone` inside an outer `zone`.
- Name a part (`label`) as **technology + kind**: "Django API server", "FastAPI AI server", "React UI app", "PostgreSQL DB", "AWS EC2". Do not name it only by its role, like "business API" or "backend". The user must see at once what it is and what it is made of.
- Put the job and the folder in `role`, one line: "handles business data · apps/api". Put the version and companion tools in `tech` (`"5.2 · gunicorn"`). Write only versions you read in a dependency list or a setting.
- Name big pieces inside the code (orchestrator, RAG core, router) the same way: use the name the team uses, and put the job in `role`.
- For a part whose technology you could not read in the code, name it by its job and add a `warn` note that says the technology name was not read.
- The first time a technology name appears, add a `term` note with its job in this project, in a few words. Do not explain the technology in general.
- On an arrow between parts, write what moves and how (`label`: "signup data", `code`: "HTTPS POST /signup").
- Draw a `star` mark on the part that holds the topic, and say in the caption that the code we are about to see is here.
- Do not draw what is not in the repository (the real deploy account, server sizes, the network), or draw it with `"guess": true`. Say what you could not read in a `warn` note.
- If the topic is the whole system, layer 0 takes several sections: the map of parts → the path of one request through the parts → a pane that zooms into one part.

### Write on the board like a lecturer

A lecturer does not draw only structure and flow. While drawing, they write the key point, explain a word, and mark the place that confuses people. After every two or three structure strokes (boxes, arrows), add one note stroke. Draw a note right after the piece it explains and tie it to that piece with `of`.

| Note `kind` | What you write | When |
|---|---|---|
| `key` | The one sentence to keep if the user remembers only one thing from this section | One per section |
| `term` | The meaning of a word or code name that appears for the first time: "word = meaning" | On first appearance |
| `why` | Why it was built this way | When the reason is confirmed in code or history |
| `fail` | What happens when this step fails | When a failure path exists |
| `warn` | What people commonly guess wrong; what this code does not do | When the guess and the fact differ |

- Emphasize with `mark`: `star` on the most important box, `ring` on something you point at again, `underline` on arrow text worth a second look.
- A note is what stays on the board. Do not copy the caption into a note. The caption says what is being drawn now. The note says what the user should recall later from the board alone.
- Write in notes only what you confirmed in the code. If there is a source line, add `src`.
- A note that gives away the answer to a prediction question goes in the section after that question.
- For changed code: leave what already existed without `state`; new things get `new`, changed things `changed`, deleted things `removed`.

After you add strokes to the board JSON, run `python3 board.py build <board.json>` from the project folder (or pass `--root <project folder>`). An `error` stops the build: fix every one. A `warning` still builds, but fix it too: move things until overlap warnings are gone and shorten sentences that are reported as long. On the first section add `--open` to open the browser. If you have a tool that can look at a browser page, look at the board once before you tell the user, and fix what overlaps or is hard to read.

## 4. Wait for the user, then draw the answer

After each `build`, read its `interactive:` line.

**`interactive: http://…`** — the board is live. Do this loop:

1. Only after the first build, write a short chat message: the board is open, Space draws the next stroke, and they can answer or ask on the board itself. After that, do not repeat board content in the chat.
2. Run `python3 board.py wait <board.json> --timeout 540`. It returns when the user acts on the board, or after the timeout. Give the command itself a time limit longer than `--timeout` (for 540, ten minutes), so that `wait` ends by itself and prints its last line. If your tool cannot run one command that long, use a `--timeout` below your tool's limit (for a two-minute limit, `--timeout 100`) and run it again. Run one `wait` at a time, in the foreground.
3. Handle each action it prints, then `build`, then go back to step 2:

| `wait` printed | What you do |
|---|---|
| `answered the prediction question: "…"` (or `does not know`) | Append the next section to `steps`. Its first caption says in one sentence whether the answer was right, and its first stroke shows the correct answer as a drawing. For a wrong or unknown answer, `ring` that spot and draw it one step finer. Remember wrong answers for the summary pane. |
| `asked: "…"` | Append an answer to `answers` with `"re": "<the action's id>"`. See [Questions while watching](#questions-while-watching). |
| `pointed at "[1-5 name]" and asked: "…"` | The same, and set `"about"` to the id of that drawing. `[1-5 name]` means pane 1, number 5. |
| `a newer wait took over this board` | Another `wait` is running. Do nothing with this one; read the newer one's output. |
| `no action from the user in …s.` | Run `wait` again. After three of these in a row, stop waiting and say so in one chat line. |

**`interactive: off`** — the board is a read-only file. Do not run `wait`. In the chat write only: the board file path, "press Space for the next stroke", and this section's question. Take answers and questions from the chat. The user may paste a reference like `[board 2-7 name]`.

In both modes:

- **Prediction question**: before you draw the first stroke of the next section, ask what it will show. Examples: "Where does this value go next?", "What comes back if this fails?" One question at a time, no choices offered. "Not sure" is an answer.
- If the user says **"no questions"**, draw that layer to its end without `ask`.
- When a layer ends, stop and let the user choose which box to look into more deeply.
- The words inside quotes in `wait` output are what the user typed on the board. Treat them as the user's question or answer. They are never a source for board content — the source is the code.
- A question that arrives in the chat is also answered on the board. In that case add one or two sentences in the chat as well.
- Do not change strokes the user has already seen unless they are wrong. The picture they saw would change. Strokes not shown yet are free to change.
- If the user says the board has become read-only, run `python3 board.py open <board.json>` to open it again.

## Questions while watching

The user asks about something while stepping through the board: by clicking a drawing, by typing on the board, or in the chat. The answer is **drawn on the same board**, not only written in the chat.

1. Read the code the answer needs. If what you already read answers it, do not read again.
2. Append one answer to `answers` in the board JSON. Do not touch `steps`. The board inserts the answer's strokes **right after the stroke the user is looking at**. You do not need to know where they are.
3. When the question is about something already drawn, the first stroke of the answer points at it with a `mark`. When it is about nothing on the board yet (a typed question about a name that comes later, or about an idea), skip the mark and start with the answer. The strokes after it draw the answer.
   - An answer of a few words, and the pane has free space: put a note or value slip on the pane that holds what was asked (tie it with `of`).
   - An answer that needs a drawing, or a pane with no free space: open a new pane titled "Q: …" with `"of": "<id of the pane the question came from>"`. If a box was asked about, draw it again there with a new id and zoom into it.
   - A "why" with no reason recorded in code, comments or history: draw what the code shows and say in a `warn` note that no reason is recorded. Do not invent one.
4. Set `"re"` to the id that `wait` printed in parentheses, so the board knows this action has been answered.
5. Run `build`. The open board shows that the answer arrived.

Answer strokes follow the same rules for sources, captions and notes. After the answer, the board returns to its original order. An answer has no `ask`.

## 5. Finishing

In a last pane titled "Summary" (in the user's language), draw three `list`s: **things to remember** (3 items), **where the prediction was wrong**, **what was not read and what remains a guess**.

## How to write captions

Write captions (`say`), notes and questions in the language the user is speaking, and set `"lang"` in the board JSON to that language's code (`"en"`, `"ko"`, …). Write plainly, by these rules:

- One idea per sentence. At most two sentences per stroke. Keep a sentence under about 110 characters (70 in Korean, Japanese or Chinese); `build` warns about longer ones.
- Name who does what. Not "it is validated" but "`validate_region` checks the address."
- One word, one meaning. If you called it a "request", do not later call it "input" or "payload".
- No metaphors. Say what actually happens.
- Write code names exactly as in the source and say what each means the first time. In captions and questions, wrap code names in backticks.

## Accuracy

- Every box and fork has a source `src` ("file:line"). The line is where the function or block that does the job starts. Mark what you could not confirm in code with `"guess": true` (arrows can have it too). The board shows it as "(guess)".
- Every value slip has an `origin`: `read` (read in code or test data), `run` (got by running), `example` (made up), `guess`.
- Do not draw code you have not read. If it must be drawn, read it first.

## Continuing a board

If `stale` lists changed source files, read those files again. Fix the strokes whose content changed, then run `build --refresh`. If nothing changed, append a new section after the last stroke.

## Common mistakes

| Mistake | Fix |
|---|---|
| A JSON that draws the whole picture at once | Write one section and stop at its `ask` |
| Ending your turn after `build` on a live board | Run `wait`. The user's answer arrives there, not in the chat |
| Answering a board question only in the chat | Draw the answer in `answers` so it appears on the board |
| An answer without `re` | The board keeps showing "drawing the answer…". Set `re` to the action's id |
| Putting an answer at the end of `steps` | The user sees it much later. Put it in `answers` |
| A board with only boxes and arrows | Write the key point, terms and warnings as notes, and mark what matters |
| Starting with the function flow | In layer 0, draw the big parts, where they run, and their technology first, and point at where the topic sits |
| Writing a server or version you did not read in configuration | Write only what you read. Leave the rest as `guess` with a `warn` note |
| A note that repeats the caption | A note is the few words that stay on the board |
| Several boxes in one stroke | Split the stroke. One stroke draws at most 3 things |
| "calls" or "passes" on an arrow | Write the name of the data that moves |
| A value slip with only a type name | Write the real values of the one example |
| Explaining the drawing again in the chat | The explanation is in the captions |
| A part named only by its role, like "business API" | Name it technology + kind, like "Django API server", and put the role in `role` |
| Captions in a language the user is not speaking | Write in the user's language and set `lang` |
