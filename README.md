# Music Studio

Generates instrumental clips of up to 30 seconds on this Mac with open music models.
Use it from a browser or from Claude. Both share one track library.

## Web UI

    .venv/bin/python main.py

Open http://127.0.0.1:8000. The JSON API is documented at /docs.

## Claude

There are two ways to connect. You only need one.

**Claude starts it.** `.mcp.json` registers the `musicgen` server for Claude Code in this folder.
Restart Claude Code, approve the server, then ask for a clip.

**The web app hosts it.** Press Start on the dashboard, then run the command shown there.
Claude and the web UI then share one loaded model, which uses less memory.
Set `start_mcp = true` in `config.toml` to start it with the app.

Tools: `generate_music`, `check_music`, `list_music`, `list_models`, `prompt_guide`.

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

Magenta RealTime 2 needs an Apple Silicon Mac and extra libraries:

    uv sync --extra magenta

The licence covers clips made with that model, so check which model made a track.

## Install from scratch

Needs [uv](https://docs.astral.sh/uv/).

    uv sync                    # add --extra magenta for Magenta RealTime 2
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
      memory.py            memory use of a process
      library.py           saved tracks (SQLite and WAV files)
      jobs.py              generation queue
      mcp_server.py        MCP tools
      prompts.py           fills in the prompt guide
      model/
        engine.py          loads a model with the code that runs it
        musicgen.py        runs MusicGen
        magenta.py         runs Magenta RealTime 2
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
