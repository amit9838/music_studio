# Contributing

Thank you for helping. For a large change, please open an issue first so we can agree on it.
The engineering standards are in [AGENTS.md](AGENTS.md).

## Set up

Check the [minimum requirements](README.md#minimum-requirements). On an Apple Silicon Mac:

    uv sync --all-extras

On Linux and Windows, use `uv sync`. The tests that need the Apple Silicon libraries are skipped.

## Check your change

    uv run --all-extras pytest
    uv run --all-extras ruff check
    uv run --all-extras ruff format

Leave out `--all-extras` on Linux and Windows. On Apple Silicon keep it, because plain `uv sync`
and `uv run` remove the Magenta and Stable Audio libraries.

Tests use a temporary folder and fake models, so they need no downloads and never touch your
tracks. Add a test when you change how the server behaves. There are no tests for the page's
JavaScript, so open the pages you changed in a browser, in both light and dark themes.

To try a change without using your own library, copy `config.toml`, change its `port` and
`data` values, and start the app with it:

    MUSIC_STUDIO_CONFIG=/path/to/copy.toml .venv/bin/python main.py

In PowerShell, run `$env:MUSIC_STUDIO_CONFIG = "C:\path\to\copy.toml"` first, then
`.venv\Scripts\python main.py`.

GitHub runs the checks on macOS, Linux and Windows for every push and pull request.

## Report a bug

Say what you did, what you expected and what happened. Include your system and its version,
your processor and the model. Useful lines from the Logs tab of the MCP page help too, but they
contain your prompts, so remove anything private.

## Add a model

1. Describe it in `server/model/catalog.py`: files with sizes and SHA-256 checksums, a pinned
   download address, skills and licence.
2. Write the code that runs it, next to `musicgen.py`, and load it in `engine.py`.
3. Add its prompt guide to `prompt_guides/`, named after its `engine`.

Only add models whose licence allows this use, and state the limits in `note`.

## Do not commit

Model files, soundfonts, your own `data/`, or music that you do not have the right to share.

## Project layout

    main.py                starts the web app, the stdio bridge or a download
    pyproject.toml         packages and tool settings (exact versions in uv.lock)
    config.toml            port, folders and generation defaults
    prompt_guides/         text to give other AI models so they can write prompts, per kind of model
    server/
      config.py            reads config.toml
      logs.py              shared log file
      lock.py              a file lock, so only one download runs at a time
      clients.py           names of the connected MCP clients
      bridge.py            "main.py mcp": connects a stdio client to the web app
      memory.py            memory use of a process
      library.py           saved tracks (SQLite and WAV files)
      jobs.py              generation queue
      studio.py            model actions shared by the page and MCP
      synth.py             plays written music with FluidSynth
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
        mcp_endpoint.py    the AI clients' MCP endpoint (/mcp), with its on/off switch
        page_mcp.py        the page's own MCP tools (/mcp/studio)
        files.py           the audio and MIDI files of tracks
        static/
          app.js           starts the page and chooses the page to show
          lib/             the page's store, MCP client, player, charts and controls
          pages/           one Preact component per page, and the sidebar
          vendor/          Preact and htm, pinned (see its README.md)
    tests/                 automated tests
    docs/                  screenshot and sample tracks

Not in git: `data/` (your tracks and logs) and `models/` (model files).
