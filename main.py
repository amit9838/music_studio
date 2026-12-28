"""Starts Music Studio: the web app, the MCP server or a model download."""

import argparse


def main() -> None:
    parser = argparse.ArgumentParser(description="Make music on this computer with open models.")
    commands = parser.add_subparsers(dest="command", metavar="command")
    commands.add_parser("web", help="start the web app (default)")
    commands.add_parser("mcp", help="start the MCP server; your MCP client runs this")
    download = commands.add_parser("download", help="download a music model or the soundfont")
    download.add_argument(
        "model", nargs="?", help='model id, or "soundfont"; default: the model in use'
    )
    args = parser.parse_args()

    # Imported here so that each command loads only what it needs.
    if args.command == "mcp":
        from server.mcp_server import run

        run()
    elif args.command == "download" and args.model == "soundfont":
        from server.synth import download as download_soundfont

        download_soundfont()
    elif args.command == "download":
        from server.model.download import run

        run(args.model)
    else:
        from server.web.app import run

        run()


if __name__ == "__main__":
    main()
