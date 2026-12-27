# Music Studio

Generates instrumental clips of up to 30 seconds on this Mac with MusicGen Small (8-bit).
Use it from a browser or from Claude. Both share one track library.

## Web UI

    .venv/bin/python app.py

Open http://127.0.0.1:8000. The JSON API is documented at /docs.

## Claude

`.mcp.json` registers the `musicgen` server for Claude Code in this folder.
Restart Claude Code, approve the server, then ask for a clip.
Tools: `generate_music`, `check_music`, `list_music`.

## Files

| Path | Purpose |
|---|---|
| `config.toml` | Port, folders and generation defaults |
| `data/music.db`, `data/audio/` | Track details and WAV files |
| `models/musicgen-small/` | Model files from huggingface.co/Xenova/musicgen-small |
| `musicgen.py` | Generates audio |
| `studio.py` | Settings, library and queue |
| `app.py`, `static/index.html` | Web UI |
| `server.py` | MCP server |

The model's licence is CC BY-NC 4.0: non-commercial use only.
