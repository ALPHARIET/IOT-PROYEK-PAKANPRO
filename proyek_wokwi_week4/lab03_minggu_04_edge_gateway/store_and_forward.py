"""Jawaban C6: simpan data saat broker mati, kirim lagi saat broker hidup."""
import sqlite3
import time
from typing import Callable


class OfflineStore:
    """Antrean FIFO di SQLite, jadi data tetap ada walau gateway mati listrik."""

    def __init__(self, path: str) -> None:
        self.db = sqlite3.connect(path)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute(
            """CREATE TABLE IF NOT EXISTS pending_telemetry (
                   id            INTEGER PRIMARY KEY AUTOINCREMENT,
                   payload_proto BLOB    NOT NULL,
                   created_at    REAL    NOT NULL
               )"""
        )
        self.db.commit()

    def simpan(self, payload: bytes) -> None:
        with self.db:
            self.db.execute(
                "INSERT INTO pending_telemetry (payload_proto, created_at) VALUES (?, ?)",
                (payload, time.time()),
            )

    def jumlah(self) -> int:
        return self.db.execute("SELECT COUNT(*) FROM pending_telemetry").fetchone()[0]

    def kirim_semua(self, kirim: Callable[[bytes], bool]) -> int:
        """Kirim dari yang paling lama. Baris dihapus hanya setelah kirim() berhasil."""
        terkirim = 0
        while True:
            baris = self.db.execute(
                "SELECT id, payload_proto FROM pending_telemetry ORDER BY id LIMIT 1"
            ).fetchone()
            if baris is None or not kirim(baris[1]):
                return terkirim
            with self.db:
                self.db.execute("DELETE FROM pending_telemetry WHERE id = ?", (baris[0],))
            terkirim += 1

    def tutup(self) -> None:
        self.db.close()
