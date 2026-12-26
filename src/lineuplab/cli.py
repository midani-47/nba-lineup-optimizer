"""Command line: `lineuplab serve`, `update`, `train`, `trials` and `bundle`."""

from __future__ import annotations

import argparse
import webbrowser
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

from .config import WEB


class Handler(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, *_):
        pass


class Server(ThreadingHTTPServer):
    #: A browser asks for all files at once. The usual queue of five drops some of them.
    request_queue_size = 128

    def __init__(self, port: int):
        super().__init__(("127.0.0.1", port), partial(Handler, directory=str(WEB)))


def serve(port: int, quiet: bool) -> None:
    server = Server(port)
    address = f"http://127.0.0.1:{port}"
    print(f"{address}  (stop with Ctrl+C)", flush=True)
    if not quiet:
        webbrowser.open(address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


def bundle() -> None:
    from .bundle import build

    target = build()
    print(f"{target}, {target.stat().st_size / 1e6:.1f} MB")


def main() -> None:
    parser = argparse.ArgumentParser(prog="lineuplab", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    show = commands.add_parser("serve", help="show the app at a local address")
    show.add_argument("--port", type=int, default=8630)
    show.add_argument("--quiet", action="store_true", help="do not open a browser")
    for name, what in (
        ("update", "fetch the newest games and injuries and refresh the ratings"),
        ("train", "relearn everything from all seasons and repeat every test"),
    ):
        fresh = commands.add_parser(name, help=what)
        fresh.add_argument("--offline", action="store_true", help="use the files already downloaded")
    commands.add_parser("trials", help="check whether other model settings would have been better")
    commands.add_parser("bundle", help="put the whole app into one file that opens with a double click")
    args = parser.parse_args()

    if args.command == "serve":
        return serve(args.port, args.quiet)
    if args.command == "bundle":
        return bundle()
    from . import pipeline  # loads pandas and SciPy, which the two commands above do without

    if args.command == "trials":
        return pipeline.compare()
    return getattr(pipeline, args.command)(args.offline)


if __name__ == "__main__":
    main()
