# Security

## What runs on your computer

chalkboard starts a small web server so that the board in your browser can send your answers and questions back to the AI tool. This is what it does and does not do.

- It listens on `127.0.0.1` only. Other computers cannot reach it.
- `board.py build` starts it, and it stops by itself two hours after the last board is closed. `board.py serve --stop` stops it now.
- It serves three kinds of files from your boards folder (`~/boards`): a board's page (`.html`), its content (`.data.js`), and the handwriting fonts. It never serves the board JSON, the inbox, or its own info file.
- It writes two files next to a board: `<topic>.inbox.jsonl` and `<topic>.user.json`, both holding what you did on that board.
- It makes no outgoing connections. (`build` itself downloads two fonts from the Google Fonts repository the first time.)

## How requests are checked

What you type on the board becomes input to your AI tool, and a board's content comes from your source code. So neither another website nor another program's page may write to or read from the server.

1. `Host` must be the server's own address (`127.0.0.1:<port>` or `localhost:<port>`). This stops DNS rebinding.
2. `Origin`, when present, must be the server's own origin. `Sec-Fetch-Site`, when present, must be `same-origin` or `none`.
3. Everything except a liveness check needs a session cookie. The cookie is `HttpOnly` and `SameSite=Strict`, so a page on another site cannot use it. Your browser gets it from the one address that `board.py build --open` / `board.py open` opens, which carries a random token created when the server starts.
4. Paths resolve only to real boards directly under the boards folder.
5. An action is limited to 64 KB and to a fixed set of fields. Text is cut at 2000 characters.

`board.py wait` prints your text to the AI as a single quoted line, marked as the user's own words. The instructions tell the AI to treat it as your question, not as a source of facts for the board.

## Known limits

- Check 2 relies on the browser sending `Sec-Fetch-Site` (all current browsers do; Safari before 16.4 does not). In a browser without it, a page served from another port on `localhost` counts as the same site, so it would be sent the cookie and could load a board's content file. Use a current browser.
- The token is in the address that opens the board, so it is in your browser history until the server stops. A program that can read your browser history can usually read your boards folder as well.
- The server info file (`~/boards/_server.json`) holds the token. On macOS and Linux it is readable only by you. On Windows it has your profile folder's permissions.
- Anyone who can run programs as you can read your boards. chalkboard does not protect against that.

## Reporting a problem

Please use GitHub's private vulnerability reporting on this repository (Security → Report a vulnerability). Do not open a public issue for a security problem. Include the version (`.claude-plugin/plugin.json`), your OS and browser, and the steps.
