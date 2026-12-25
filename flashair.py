#!/usr/bin/env python3
"""
flashair.py

CLI utility for listing, downloading, and deleting files on a Toshiba FlashAir card.
"""

import argparse
import sys

from classes.FlashAirClient import FlashAirClient
from classes.FlashAirOps import FlashAirOps


def build_parser() -> argparse.ArgumentParser:

    parser = argparse.ArgumentParser(prog="flashair.py", description="Manage files on a Toshiba FlashAir SD card.")
    parser.add_argument("--url", required=True, help="FlashAir base URL (required; e.g. 'http://192.168.0.90')")
    parser.add_argument("--dir", default="/DCIM", help="Starting directory on card (default: /DCIM)")
    parser.add_argument("--flat", action="store_true", help="Do not recurse into subdirectories")
    parser.add_argument("--timeout", type=float, default=15.0, help="HTTP timeout in seconds (default: 15)")
    parser.add_argument("--quiet", "-q", action="store_true", help="Suppress non-error stdout output")

    subparsers = parser.add_subparsers(dest="command", required=True)

    list_parser = subparsers.add_parser("list", help="List files on the FlashAir card")
    list_parser.add_argument("--paths-only", action="store_true", help="Print only remote file paths")

    get_parser = subparsers.add_parser("get", help="Pull specified files and delete them from the card")
    get_parser.add_argument("filenames", nargs="+", help="Filename, relative path, full card path, or glob pattern")
    get_parser.add_argument("--out-dir", default="./pulled", help="Local output directory (default: ./pulled)")
    get_parser.add_argument("--keep", action="store_true", help="Do not delete files from the card after downloading")

    delete_parser = subparsers.add_parser("delete", help="Delete specified files from the card")
    delete_parser.add_argument("filenames", nargs="+", help="Filename, relative path, full card path, or glob pattern")

    return parser


def main(argv: list[str] | None = None) -> int:

    parser = build_parser()
    args = parser.parse_args(argv)

    # Set up the connection to the FlashAir card
    client = FlashAirClient(base_url=args.url, timeout=args.timeout)
    ops = FlashAirOps(client, quiet=args.quiet)

    if args.command == "list":
        return ops.list_files(
            directory=args.dir,
            recursive=not args.flat,
            paths_only=args.paths_only,
        )

    elif args.command == "get":
        return ops.get_files(
            filenames=args.filenames,
            directory=args.dir,
            out_dir=args.out_dir,
            recursive=not args.flat,
            keep=args.keep,
        )

    elif args.command == "delete":
        return ops.delete_files(
            filenames=args.filenames,
            directory=args.dir,
            recursive=not args.flat,
        )
    
    else:
        return 1


if __name__ == "__main__":

    try:
        sys.exit(main())

    except KeyboardInterrupt:
        sys.exit(130)

    except Exception as exc:
        print(f"flashair: {exc}", file=sys.stderr)
        sys.exit(1)
