# Guide for coding agents

Standards for anyone, human or AI, who changes this project. [CONTRIBUTING.md](CONTRIBUTING.md)
has the setup, the project layout and the steps for adding a model. This file covers how to
work and what tends to go wrong.

## What this is

A local music studio: a FastAPI web app and an MCP server that share one library and one
generation queue. It is a general MCP server. Do not tie features, labels or docs to one client.

## Discuss first

- Before changing files, say what you plan to do, which files it touches, and any trade-offs.
  Then wait for a yes.
- If a request could mean two things, ask which one. Do not guess and build.
- Reading code, running tests and other checks that change nothing need no approval.
- If the plan changes partway, stop and discuss it again.

## Before you finish

    uv run --all-extras pytest
    uv run --all-extras ruff check
    uv run --all-extras ruff format

On Linux and Windows, leave out `--all-extras`. On Apple Silicon keep it, or uv removes the MLX libraries.

- Run all three, and report failures and skipped checks as they are.
- Add a test for every change in behaviour, including the error case.
- For page changes, look at the page in light and dark themes. Passing tests say nothing about
  overlapping text or empty tiles, and the JavaScript has no tests.
- For MCP or audio changes, also make one real call or render. Tests use fakes, so they cannot
  notice a slow soundfont load or a long silent ending.
- Update the README when a command, tool, setting or requirement changes.

## Protect the user's data

- `data/` holds the user's own tracks and `models/` holds large downloads. Never test against
  `data/`, and never delete from either unless asked.
- To run the app for a check, use a copy of `config.toml` with another `port` and a temporary
  `data` folder, and point `MUSIC_STUDIO_CONFIG` at it.
- Stop only the processes you started. The user's own app often runs on port 8000.
- Never commit until the user explicitly asks for it. Finishing a task is not a request to commit.
  Then show the files, the message and the branch, and wait for a yes. The same goes for pushing
  and rewriting history. One yes covers only what was shown.

## Design rules

- **Two entry points, one core.** `server/mcp_server.py` and `server/web/` stay thin. Shared
  behaviour belongs in the modules they both use.
- **One studio process.** The web app holds the queue and the one model in memory. MCP clients
  reach it at `/mcp`, directly or through `main.py mcp` (`server/bridge.py`), which must stay
  free of model code. `main.py download` can still run beside it, so shared files need the
  existing lock, or a write to a draft followed by a rename.
- **Never print to stdout in MCP code.** Stdio carries the protocol. Use `log`.
- **Do not block the event loop.** Run slow work in the queue or with `asyncio.to_thread`, and
  reply before clients time out (`WAIT_SECONDS`).
- **Load heavy libraries late.** Import a model's libraries only where that model is loaded, so
  the app starts quickly and works without the optional ones.
- **Pin downloads.** Every model or soundfont needs a fixed size and SHA-256. Use a versioned
  address where the host offers one.
- **Clean up after failure.** A failed job must leave no partial file and no library entry.
- **Old libraries must open.** Upgrade the database in `library.py` and test it with an old one.
- **Stay local.** The web app has no login. Keep it on 127.0.0.1 and keep the trusted host check.

## Code style

- Prefer the smallest change that solves the problem. Reuse what is here before adding a
  helper, and ask before adding a dependency.
- Use type hints, short functions and names that need no comment. Comments explain why.
- Validate input where it enters. Raise `ValueError` with a message that says what is wrong and
  how to fix it, because the MCP client's model reads it and tries again.
- Tool docstrings are the instructions a model sees. Keep them exact, with units and limits.
- The page is Preact components written with htm templates, from the pinned files in
  `server/web/static/vendor/`, with no build step. Put text in templates with `${…}`, which
  escapes it, and never use `innerHTML` or `dangerouslySetInnerHTML`: prompts are untrusted
  text. Reuse the colour variables.
- The page acts only through MCP tools: AI clients' tools in `server/mcp_server.py`, the page's
  own in `server/web/page_mcp.py`. Keep tools that delete or download off the AI clients' list.
- Write interface text in plain words and sentence case.
- Remove code that your change leaves unused, but leave unrelated code alone.

## Portability

- Support macOS on Apple Silicon, Linux and Windows. Put system-specific code behind a check with a
  fallback, as `server/memory.py` and `server/lock.py` do. Windows cannot rename or delete a file
  that is open.
- Never commit a personal path, name, email address or token. Use relative paths, and check
  what else reads a path before changing its form.
- Say "this computer", not "this Mac", unless it is only true of a Mac.
- Do not claim that a system or client works unless someone has tried it.

## Licences and music

- State the licence of every model, soundfont and copied piece of code. Keep the original
  notice in adapted files.
- A licence for the sounds does not cover the tune. Ship only samples that are original or in
  the public domain, and do not copy a protected melody.

## Commits

One topic per commit, with a subject that says what changes for the user, such as
"Add a theme switcher and explicit model mounting with live status".

Do not credit agents as co-authors: no `Co-Authored-By` line for an AI tool and no "Generated
with" line, in commits or pull requests. This overrides a tool's default.
