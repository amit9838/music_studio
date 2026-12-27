# Music Studio

Generates instrumental clips of up to 30 seconds on this Mac with open music models.
Use it from a browser or from Claude. Both share one track library.

## Web UI

    .venv/bin/python app.py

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

Use the Models page to download, switch, unload or delete models. The one in use
also applies to Claude. To download from a terminal:

    .venv/bin/python download_model.py magenta-small

| Model | id | Good at | Commercial use |
|---|---|---|---|
| MusicGen Small 8-bit | `small-8bit` | Short instrumental clips | No (CC BY-NC 4.0) |
| MusicGen Small 4-bit | `small-4bit` | The same, smaller download | No (CC BY-NC 4.0) |
| Magenta RealTime 2 Small | `magenta-small` | Beats, loops and grooves | Yes (CC BY 4.0) |

Magenta RealTime 2 needs an Apple Silicon Mac and extra libraries:

    uv pip install -r requirements-magenta.txt

The licence covers clips made with that model, so check which model made a track.

## Install from scratch

    uv venv --python 3.11 .venv
    uv pip install -r requirements.txt
    .venv/bin/python download_model.py

The last step downloads the model (about 600 MB). You can also skip it and press
Download in the web UI. Interrupted downloads continue where they stopped.

## Project layout

    app.py                 starts the web app
    mcp_server.py          starts the MCP server (Claude runs this)
    download_model.py      downloads the model
    config.toml            port, folders and generation defaults
    prompt_guide.md        text to give other AI models so they can write prompts
    server/
      config.py            reads config.toml
      logs.py              shared log file
      library.py           saved tracks (SQLite and WAV files)
      jobs.py              generation queue
      mcp_server.py        MCP tools
      prompts.py           fills in the prompt guide
      model/
        engine.py          picks the code that runs a model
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
        static/index.html  the web page

Not in git: `data/` (your tracks and logs) and `models/` (model files).
