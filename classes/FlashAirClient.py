"""
FlashAirClient.py

Class to perform read/delete/list operations on a Toshiba FlashAir card.
"""

import os
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from classes.FlashAirEntry import FlashAirEntry


class FlashAirClient:

    def __init__(
            self,
            base_url: str,
            timeout: float = 15.0,
            bypass_proxy: bool = True,
        ) -> None:
        
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

        if bypass_proxy:
            self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        else:
            self._opener = urllib.request.build_opener()


    def _open(self, url: str):

        req = urllib.request.Request(
            url,
            headers={
                "Cache-Control": "no-cache, no-store, max-age=0",
                "Pragma": "no-cache",
            },
        )
        return self._opener.open(req, timeout=self.timeout)


    def _get_text(self, path_and_query: str) -> str:

        url = f"{self.base_url}{path_and_query}"

        try:
            with self._open(url) as resp:
                return resp.read().decode("utf-8", errors="replace")

        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace").strip()
            raise RuntimeError(f"HTTP {exc.code}: {body or exc.reason}") from exc

        except urllib.error.URLError as exc:
            raise RuntimeError(f"Network error: {exc.reason}") from exc


    def list_dir(self, directory: str = "/") -> list[FlashAirEntry]:

        # FlashAir command.cgi?op=100 expects no trailing slash except for root "/"
        dir_param = "/" if directory in ("", "/") else directory.rstrip("/")
        query = f"/command.cgi?op=100&DIR={urllib.parse.quote(dir_param)}"
        raw = self._get_text(query)

        entries: list[FlashAirEntry] = []
        for line in raw.splitlines():
            line = line.strip()
            if not line or line.startswith("WLANSD_"):
                continue
            # Expected CSV format: dir,filename,size,attribute,date,time
            parts = line.rsplit(",", 5)
            if len(parts) != 6:
                continue
            entry_dir, filename, size_s, attr_s, date_s, time_s = parts
            try:
                entries.append(
                    FlashAirEntry(
                        directory=entry_dir,
                        filename=filename,
                        size=int(size_s),
                        attribute=int(attr_s),
                        date=int(date_s),
                        time=int(time_s),
                    )
                )
            except ValueError:
                continue
        return entries


    def walk_files(self, start_dir: str = "/", recursive: bool = True) -> list[FlashAirEntry]:

        files: list[FlashAirEntry] = []
        queue = [start_dir]
        seen: set[str] = set()

        while queue:
            current = queue.pop(0)
            norm = "/" if current in ("", "/") else current.rstrip("/")
            if norm in seen:
                continue
            seen.add(norm)

            for entry in self.list_dir(norm):
                if entry.filename in (".", ".."):
                    continue
                if entry.is_dir:
                    if recursive:
                        queue.append(entry.remote_path)
                else:
                    files.append(entry)
        return files


    def download_file(
        self,
        remote_path: str,
        dest_file: Path,
        mtime: float | None = None,
    ) -> None:

        encoded_path = urllib.parse.quote(remote_path, safe="/")
        url = f"{self.base_url}{encoded_path}"
        dest_file.parent.mkdir(parents=True, exist_ok=True)

        try:
            with self._open(url) as resp, dest_file.open("wb") as out:
                while True:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    out.write(chunk)

            # Set file creation date to original file date on SD card
            if mtime is not None:
                os.utime(dest_file, (mtime, mtime))

        except Exception:
            if dest_file.exists():
                dest_file.unlink(missing_ok=True)
            raise


    def delete_file(self, remote_path: str) -> str:

        query = f"/upload.cgi?DEL={urllib.parse.quote(remote_path, safe='/')}"
        return self._get_text(query).strip()