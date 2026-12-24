#!/usr/bin/env python3
"""Serve the local HLS player page without proxying the remote stream."""

import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000, help="local HTTP port (default: 8000)")
    args = parser.parse_args()

    player_dir = Path(__file__).resolve().parent / "player"
    handler = partial(SimpleHTTPRequestHandler, directory=str(player_dir))
    server = ThreadingHTTPServer(("127.0.0.1", args.port), handler)
    print(f"Player available at http://127.0.0.1:{args.port}/ (Ctrl-C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
