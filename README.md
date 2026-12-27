# Music Studio

Generates instrumental clips of up to 30 seconds on this Mac with open music models.
Use it from a browser or from Claude. Both share one track library.

## Web UI

    .venv/bin/python main.py

Open http://127.0.0.1:8000. The JSON API is documented at /docs.

## Claude

There are two ways to connect. You only need one.

**Claude starts it.** `.mcp.json` registers the `musicgen` server for Claude Code in this folder.
Restart Claude Code, approve the server, then ask for a clip. The web app does not need to run.
To use it in every folder, not only this one, run this from here:

    claude mcp add --scope user musicgen -- "$PWD/.venv/bin/python" "$PWD/main.py" mcp

**The web app hosts it.** Press Start on the MCP page, then run the command shown there.
Claude and the web UI then share one loaded model, which uses less memory.
Set `start_mcp = true` in `config.toml` to start it with the app.

Tools: `generate_music`, `check_music`, `list_music`, `list_models`, `prompt_guide`.

Claude uses the model you chose, unless you ask for another, such as "make a trap beat with
Magenta". That applies to one clip (the `model` setting of `generate_music`) and does not
change your choice. The model must already be downloaded.

### Run the MCP server from a terminal

    .venv/bin/python main.py mcp

It prints nothing and waits, because it talks to an MCP client over stdin and stdout.
Press Ctrl+C to stop it. To call the tools by hand, use the MCP Inspector (needs Node):

    npx @modelcontextprotocol/inspector .venv/bin/python main.py mcp

Each server started this way loads its own copy of the model when it makes a clip.
Clips are still made one at a time across all servers and the web app. MCP over HTTP
(`/mcp`) is only available from the web app.

### Progress and logs

The Overview page shows the live progress of clips made by any server on this Mac that
uses this folder. Those marked "From Claude" run in another process, so they cannot be
cancelled from the page. The memory and CPU figures include servers that Claude started.

The Logs page shows the latest 1,000 lines of `data/music.log`, which all servers share.
Clear logs empties it and deletes the older `data/music.old.log`. `[web]` marks work from
the web UI and `[mcp]` marks work from an MCP client. Each tool call is logged with its
settings, including the prompt, and with its duration or error. After about 1 MB, the
next server to start moves the log to `data/music.old.log` and begins a new one.

## Models

Use the Models page to download, mount, unmount or delete models. Only one model is
mounted (in memory) at a time. The sidebar shows it and lets you switch. Your choice
also applies to Claude. Making a clip mounts the model if needed, and it is unmounted
after 5 minutes without use (`idle_unload_seconds` in `config.toml`). To download from a terminal:

    .venv/bin/python main.py download magenta-small

| Model | id | Good at | Commercial use |
|---|---|---|---|
| MusicGen Small 8-bit | `small-8bit` | Short instrumental clips | No (CC BY-NC 4.0) |
| MusicGen Small 4-bit | `small-4bit` | The same, smaller download | No (CC BY-NC 4.0) |
| Magenta RealTime 2 Small | `magenta-small` | Beats, loops and grooves | Yes (CC BY 4.0) |
| Stable Audio 3 Small Music | `stable-audio-small` | Instrumental music in many genres | Yes, with conditions (Stability AI Community License) |

Magenta RealTime 2 and Stable Audio 3 need an Apple Silicon Mac and extra libraries:

    uv sync --extra magenta

To use Stable Audio 3 commercially, register with Stability AI (https://stability.ai/license).
It is free while your yearly revenue is under US $1 million. Powered by Stability AI.
This model has no prompt strength or variety setting.

The licence covers clips made with that model, so check which model made a track.

## Install from scratch

Needs [uv](https://docs.astral.sh/uv/).

    uv sync                    # add --extra magenta for Magenta RealTime 2 and Stable Audio 3
    .venv/bin/python main.py download

The last step downloads the default model (about 600 MB). You can also skip it and
use the Models page. Interrupted downloads continue where they stopped.

## Development

    uv run --all-extras pytest
    uv run --all-extras ruff check
    uv run --all-extras ruff format

Tests use a temporary folder and a fake model, so they need no downloads. Plain
`uv sync` and `uv run` remove the Magenta libraries, so keep `--all-extras`.

## Project layout

    main.py                starts the web app, MCP server or a model download
    pyproject.toml         packages and tool settings (exact versions in uv.lock)
    config.toml            port, folders and generation defaults
    prompt_guides/         text to give other AI models so they can write prompts, per kind of model
    server/
      config.py            reads config.toml
      logs.py              shared log file
      progress.py          shows clips made by Claude's own server on the dashboard
      memory.py            memory use of a process
      library.py           saved tracks (SQLite and WAV files)
      jobs.py              generation queue
      mcp_server.py        MCP tools
      prompts.py           fills in the prompt guide
      model/
        engine.py          loads a model with the code that runs it
        musicgen.py        runs MusicGen
        magenta.py         runs Magenta RealTime 2
        stable_audio.py    runs Stable Audio 3 Small Music
        catalog.py         the models on offer, and which is in use
        download.py        fetches and checks the model files
      web/
        app.py             builds the FastAPI app
        models.py          model management API
        routes.py          jobs and tracks API
        system.py          dashboard API
        mcp_endpoint.py    MCP over HTTP, with its on/off switch
        static/            the web page (HTML, CSS and JavaScript)
    tests/                 automated tests

Not in git: `data/` (your tracks and logs) and `models/` (model files).
