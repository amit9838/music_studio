<img src="server/web/static/logo.svg" alt="" width="72" height="72">

# Music Studio

Make instrumental music on your own computer, from a web page or any MCP client. The music is
always made locally. After the downloads, the web page needs no account, API key or internet
connection. An AI assistant that you connect may need its own.

![The Overview page of Music Studio](docs/overview.png)

- **Describe it:** open music models turn a text prompt into a clip of up to 30 seconds.
- **Write it:** your AI assistant writes the notes and FluidSynth plays them with sampled instruments,
  for exact tunes and pieces of up to 10 minutes.
- **Keep it:** the web page and MCP clients share one library, with playback, search and downloads.
  Press Select on the Library page to delete several tracks together.

## Samples

| Track | Made with | Length | Listen |
|---|---|---|---|
| Minimal tech house | Stable Audio 3 Small Music, from a text prompt | 30 s | [MP3](docs/samples/minimal-tech-house.mp3) |
| Jingle Bells | FluidSynth, written note by note by an AI assistant | 34 s | [MP3](docs/samples/jingle-bells.mp3), [MIDI](docs/samples/jingle-bells.mid) |
| Happy Birthday, for orchestra | FluidSynth, written note by note by Claude | 92 s | [MP3](docs/samples/happy-birthday-orchestra.mp3) |

The tech house prompt was "Modern minimal tech house with a tight kick drum, crisp claps, warm
analog bass and bright synth plucks, confident, clean recording, 120 BPM".

## Minimum requirements

| | macOS | Linux | Windows |
|---|---|---|---|
| System | macOS 14 or later | 64-bit, glibc 2.28 or later (such as Ubuntu 20.04) | Windows 10 or later, 64-bit |
| Processor | Apple Silicon (M1 or later) | Intel, AMD or ARM | Intel or AMD |
| Memory | 8 GB | 8 GB | 8 GB |
| Models | All | MusicGen | MusicGen |
| Tested | Yes, on an M1 with 8 GB | Not yet | Not yet |

You also need [uv](https://docs.astral.sh/uv/), which installs Python 3.11 if you do not have it.
Optional: [FluidSynth](https://www.fluidsynth.org) for written music, and any MCP client.

**Windows** also needs the
[Microsoft Visual C++ Redistributable](https://learn.microsoft.com/cpp/windows/latest-supported-vc-redist).
In the commands below, type `.venv\Scripts\python` instead of `.venv/bin/python`.

**Intel Macs and Windows on ARM** are not supported, because some packages have no build for them.

What each model needs, measured once on an Apple M1 with 8 GB while making a 30 second clip:

| Model | Disk space | Peak memory | Time | Runs on |
|---|---|---|---|---|
| MusicGen Small 8-bit | 601 MB | 4.0 GB | 80 s | Processor |
| MusicGen Small 4-bit | 475 MB | Not measured | Not measured | Processor |
| Magenta RealTime 2 Small | 1.0 GB | 0.9 GB | 36 s | Graphics chip |
| Stable Audio 3 Small Music | 1.7 GB | 3.0 GB | 9 s | Graphics chip |

Shorter clips need less: MusicGen 8-bit used 2.2 GB for 10 seconds. The Models page says whether
your computer can run each model.

## Quick start

Clone or download this repository, open a terminal in its folder, then run:

    uv sync
    .venv/bin/python main.py

Setup downloads no music model. Open http://127.0.0.1:8000/#models, download the one you want
(475 MB to 1.7 GB) and press Use. Then describe some music and press Generate.

On an Apple Silicon Mac, run `uv sync --extra magenta` instead if you want Magenta RealTime 2 or
Stable Audio 3. Keep the option each time, because plain `uv sync` removes their libraries.

Written music needs no music model, but it does need FluidSynth and a 40 MB soundfont. See
[Written music with FluidSynth](#written-music-with-fluidsynth).

To download the default model from a terminal instead, run `.venv/bin/python main.py download`
(about 600 MB). Interrupted downloads continue where they stopped.

The page has no login, so keep it on this computer: do not change `host` in `config.toml` to
an address that others can reach. The page itself is an MCP client: it calls its own tools at
`/mcp/studio`, which only this page may use.

## Connect an MCP client

Music Studio is a standard [MCP](https://modelcontextprotocol.io) server, so it works with any
client that supports MCP tools, such as AI assistants and code editors. The web app serves the
tools, and every client shares its library, its queue and the one model in memory. There are two
ways to connect. You only need one.

**Your client starts it.** Add this to the client's MCP settings, with the full path to this
folder. If the web app is not running, it starts in the background and keeps running after the
client closes. The MCP page shows these settings with your paths filled in:

    {
      "mcpServers": {
        "musicgen": {
          "command": "/path/to/this/folder/.venv/bin/python",
          "args": ["/path/to/this/folder/main.py", "mcp"]
        }
      }
    }

Some clients use another name for `mcpServers`, so check your client's documentation. Clients
that read a project's `.mcp.json`, such as Claude Code, find the server when opened in this folder.
That file is for macOS and Linux. On Windows, copy the settings from the MCP page instead.

**Your client connects to the web app.** Start the web app, then add `http://127.0.0.1:8000/mcp`
to your client as a streamable HTTP server.

To refuse all MCP clients, press Stop next to Server on the MCP page. They stay out until you
press Start again. `start_mcp = false` in `config.toml` starts the app that way.

Tools: `generate_music`, `check_music`, `list_music`, `list_models`, `prompt_guide`,
`compose_music`, `list_instruments`. Only `generate_music` and `compose_music` change anything;
the others are marked read-only. `generate_music` reports its progress to clients that ask for
it. A clip that takes longer than 45 seconds returns an id to pass to `check_music`.

Clients use the model you chose, unless you ask for another, such as "make a trap beat with
Magenta". That applies to one clip (the `model` setting of `generate_music`) and does not
change your choice. The model must already be downloaded.

### Written music with FluidSynth

`compose_music` plays music that is written note by note, with sampled instruments. Use it
for exact melodies and rhythms, or for pieces longer than 30 seconds (up to 10 minutes).
Each piece is saved in the library as a WAV file, with a MIDI file next to it. It needs
FluidSynth and a 40 MB soundfont, but no music model. The Overview and Models pages show
whether it is ready:

    brew install fluid-synth          # macOS
    sudo apt install fluidsynth       # Debian or Ubuntu
    choco install fluidsynth          # Windows, with Chocolatey
    .venv/bin/python main.py download soundfont

The sounds are MuseScore General (MIT licence). That covers the sounds, not the tune:
a piece based on someone else's song still needs their permission.

### Run the MCP server from a terminal

    .venv/bin/python main.py mcp

It starts the web app if needed, then prints nothing and waits, because it passes messages
between an MCP client on stdin and stdout and the web app at `/mcp`. Press Ctrl+C to stop it; the
web app keeps running. To call the tools by hand, use the MCP Inspector (needs Node):

    npx @modelcontextprotocol/inspector .venv/bin/python main.py mcp

If the web app is from another version of this folder, it refuses and asks you to restart the
web app. If another program uses the port, choose another `port` in `config.toml`.

### Progress and logs

The Overview page shows the live progress of every clip, from the page or from a client. Clips
from a client are marked "From" and its name, and you can cancel any of them.

The MCP page lists the clients that are connected and used the app in the last 5 minutes, and
marks the one making a clip as Working. Press Stop next to a client to end its connection:

- A clip that it asked for is still finished and saved.
- If it connects through `main.py mcp`, its next request is told that you stopped it, and
  `main.py mcp` exits. Reconnect the server in the client to use it again.
- If it connects by address, it may reconnect by itself. To keep every client out, stop the server.

After a restart of the app or a long idle time, `main.py mcp` connects again by itself.

The Logs tab of the MCP page shows the latest 1,000 lines of `data/music.log`.
Clear logs empties it and deletes the older `data/music.old.log`. `[web]` marks work from
the web UI, `[mcp]` marks work from an MCP client and `[bridge]` marks `main.py mcp`. Each tool
call is logged with its settings, including the prompt, and with its duration or error. After
about 1 MB, the next process to start moves the log to `data/music.old.log` and begins a new one.

## Models

Use the Models page to download, use, stop or delete models. Open a row to see the model's
licence, its requirements and a prompt guide that you can copy. Only one model is in memory
at a time. The sidebar shows it and lets you switch. Your choice also applies to MCP clients.
Making a clip starts the model if needed, and it is stopped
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

## Settings and your data

`config.toml` sets the port, folders and generation defaults. Restart the app after a change.
Your tracks, their details and the logs are in `data/`, and model files are in `models/`.
Git ignores both. The logs include your prompts, so check them before you share them.

## Contributing

Bug reports and pull requests are welcome. [CONTRIBUTING.md](CONTRIBUTING.md) explains the
setup, the tests and how the code is organised.
[AGENTS.md](AGENTS.md) has the engineering standards, for people and coding agents.

## Credits

| Part | By | Licence |
|---|---|---|
| MusicGen Small | Meta, converted to ONNX by Xenova | CC BY-NC 4.0 |
| Magenta RealTime 2 | Google | Weights CC BY 4.0, code Apache 2.0 |
| Stable Audio 3 Small Music | Stability AI | Weights Stability AI Community License, code MIT |
| FluidSynth | Peter Hanappe and others | LGPL 2.1 or later |
| MuseScore General soundfont | S. Christian Collins, from FluidR3 by Frank Wen and FluidR3Mono by Michael Cowgill | MIT |
| Preact | Jason Miller and others | MIT |
| htm | Jason Miller and others | Apache 2.0 |

`server/model/stable_audio.py` is adapted from Stability AI's code and includes its licence.
Preact and htm are in `server/web/static/vendor/`, with their licences. Models, FluidSynth and the
soundfont are downloaded separately and are not in this repository.

The tech house sample is powered by Stability AI. "Jingle Bells" is by James Lord Pierpont
(1857) and is in the public domain. The tune of "Happy Birthday to You" is credited to Patty and
Mildred J. Hill (1893) and is in the public domain in the US and the EU.

## Licence

The code is under the [MIT licence](LICENSE). The music models and the soundfont keep their own
licences, listed above, and some do not allow commercial use.
