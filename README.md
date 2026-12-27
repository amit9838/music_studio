# Music Studio

Generates instrumental clips of up to 30 seconds on this Mac with MusicGen Small (8-bit).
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

Tools: `generate_music`, `check_music`, `list_music`, `prompt_guide`.

## Install from scratch

    uv venv --python 3.11 .venv
    uv pip install -r requirements.txt
    .venv/bin/python download_model.py

The last step downloads the model (about 600 MB). You can also skip it and press
Download in the web UI. Interrupted downloads continue where they stopped.

## Files

| Path | Purpose |
|---|---|
| `config.toml` | Port, folders and generation defaults |
| `data/music.db`, `data/audio/` | Track details and WAV files |
| `data/music.log` | Log shared by the web app and MCP server |
| `prompt_guide.md` | Text to give other AI models so they can write prompts |
| `models/musicgen-small/` | Model files from huggingface.co/Xenova/musicgen-small |
| `download_model.py` | Downloads and checks the model files |
| `musicgen.py` | Generates audio |
| `studio.py` | Settings, library and queue |
| `app.py`, `static/index.html` | Web UI |
| `server.py` | MCP server |

The model's licence is CC BY-NC 4.0: non-commercial use only.
