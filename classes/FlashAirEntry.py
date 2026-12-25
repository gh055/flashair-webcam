"""
FlashAirEntry.py

Data structure for directory/file entries on a Toshiba FlashAir card.
"""

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class FlashAirEntry:
    
    directory: str
    filename: str
    size: int
    attribute: int
    date: int
    time: int

    @property
    def remote_path(self) -> str:

        clean_dir = "" if self.directory in ("", "/") else self.directory.rstrip("/")
        return f"{clean_dir}/{self.filename}"


    @property
    def is_dir(self) -> bool:

        # FAT directory attribute bit is 0x10 (16)
        return bool(self.attribute & 0x10)


    def fat_datetime(self) -> datetime | None:

        if self.date == 0:
            return None

        year = (self.date >> 9) + 1980
        month = (self.date >> 5) & 0x0F
        day = self.date & 0x1F

        hour = (self.time >> 11) & 0x1F
        minute = (self.time >> 5) & 0x3F
        second = min((self.time & 0x1F) * 2, 59)

        try:
            return datetime(year, month, day, hour, minute, second)

        except ValueError:
            return None


    def timestamp_epoch(self) -> float | None:

        dt = self.fat_datetime()
        return dt.timestamp() if dt else None