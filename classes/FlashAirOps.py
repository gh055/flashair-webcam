"""
FlashAirOperations.py

High-level operations for listing, downloading, and deleting files on a FlashAir card.
"""

from __future__ import annotations

import fnmatch
from pathlib import Path
import sys
from typing import Iterable

from classes.FlashAirClient import FlashAirClient
from classes.FlashAirEntry import FlashAirEntry


class FlashAirOps:

    def __init__(
        self, 
        client: FlashAirClient,
        quiet: bool = False,
    ) -> None:

        self.client = client
        self.quiet = quiet


    def _print(self, *args: object, **kwargs: object) -> None:

        if not self.quiet:
            print(*args, **kwargs)


    def list_files(
        self,
        directory: str,
        recursive: bool = True,
        paths_only: bool = False,
    ) -> int:

        entries = self.client.walk_files(directory, recursive=recursive)
        for entry in entries:
            if paths_only:
                print(entry.remote_path)
            else:
                stamp = self._format_fat_datetime(entry)
                print(f"{entry.remote_path}\t{entry.size}\t{stamp}")

        return 0


    def get_files(
        self,
        filenames: list[str],
        directory: str = "/DCIM",
        out_dir: str = "./pulled",
        recursive: bool = True,
        keep: bool = False,
    ) -> int:

        out_path = Path(out_dir)
        all_files = self.client.walk_files(directory, recursive=recursive)
        targets = self._match_targets(all_files, filenames)

        if not targets:
            self._print("No matching files found.", file=sys.stderr)
            return 1

        failures = 0
        for entry in targets:
            rel_path = entry.remote_path.lstrip("/")
            if directory != "/":
                prefix = directory.strip("/") + "/"
                if rel_path.startswith(prefix):
                    rel_path = rel_path[len(prefix):]
            local_path = out_path / rel_path

            try:
                self.client.download_file(entry.remote_path, local_path, mtime=entry.timestamp_epoch())
                if keep:
                    self._print(f"Pulled {entry.remote_path} -> {local_path} (kept on card)")
                else:
                    del_resp = self.client.delete_file(entry.remote_path)
                    self._print(f"Pulled {entry.remote_path} -> {local_path} | DEL: {del_resp}")

            except Exception as exc:
                failures += 1
                print(f"Error processing {entry.remote_path}: {exc}", file=sys.stderr)

        return 1 if failures else 0


    @staticmethod
    def _match_targets(files: Iterable[FlashAirEntry], targets: list[str]) -> list[FlashAirEntry]:

        matched: list[FlashAirEntry] = []
        seen_paths: set[str] = set()

        for target in targets:
            norm_target = target if target.startswith("/") else target.lstrip("/")
            for entry in files:
                if entry.remote_path in seen_paths:
                    continue
                if target.startswith("/"):
                    is_match = fnmatch.fnmatchcase(entry.remote_path, norm_target)
                else:
                    is_match = (
                        fnmatch.fnmatchcase(entry.filename, norm_target)
                        or fnmatch.fnmatchcase(entry.remote_path.lstrip("/"), norm_target)
                    )
                if is_match:
                    seen_paths.add(entry.remote_path)
                    matched.append(entry)
        return matched


    @staticmethod
    def _format_fat_datetime(entry: FlashAirEntry, fmt: str = "%Y.%m.%d %H:%M") -> str:

        dt = entry.fat_datetime()
        return dt.strftime(fmt) if dt else "0000.00.00 00:00"