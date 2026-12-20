"""Línea de órdenes `atalaya` (contracts/cli.md)."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from atalaya.config import Settings
from atalaya.launcher import LauncherError, resolve_bind, serve


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="atalaya")
    commands = parser.add_subparsers(dest="command", required=True)
    serve_cmd = commands.add_parser("serve", help="arranca la aplicación web")
    serve_cmd.add_argument("--host", default=None)
    serve_cmd.add_argument("--port", type=int, default=None)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    if args.command == "serve":
        settings = Settings()  # DATABASE_URL llega del entorno
        try:
            host, port = resolve_bind(
                host=args.host,
                port=args.port,
                in_container=settings.atalaya_in_container,
                default_port=settings.atalaya_port,
            )
        except LauncherError as exc:
            print(f"atalaya serve: {exc}", file=sys.stderr)
            return 2
        serve(host, port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
