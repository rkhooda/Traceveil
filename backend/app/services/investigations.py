import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator, Optional

from app.schemas.investigation import ImageMetadata, InvestigationResponse


class InvestigationRepository:
    """Small SQLite development store, isolated behind a replaceable data layer."""

    def __init__(self, database_path: Path) -> None:
        self.database_path = database_path
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS investigations (
                    id TEXT PRIMARY KEY,
                    original_filename TEXT NOT NULL,
                    storage_filename TEXT NOT NULL,
                    mime_type TEXT NOT NULL,
                    image_format TEXT NOT NULL,
                    width INTEGER NOT NULL,
                    height INTEGER NOT NULL,
                    file_size INTEGER NOT NULL,
                    created_at TEXT NOT NULL,
                    status TEXT NOT NULL
                )
                """
            )

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    @staticmethod
    def _response(row: sqlite3.Row) -> InvestigationResponse:
        return InvestigationResponse(
            id=row["id"],
            status=row["status"],
            created_at=datetime.fromisoformat(row["created_at"]),
            image=ImageMetadata(
                original_filename=row["original_filename"],
                mime_type=row["mime_type"],
                image_format=row["image_format"],
                width=row["width"],
                height=row["height"],
                file_size=row["file_size"],
            ),
        )

    def create(
        self,
        *,
        investigation_id: str,
        original_filename: str,
        storage_filename: str,
        mime_type: str,
        image_format: str,
        width: int,
        height: int,
        file_size: int,
    ) -> InvestigationResponse:
        created_at = datetime.now(timezone.utc).isoformat()
        with self._connect() as connection:
            connection.execute(
                """INSERT INTO investigations
                (id, original_filename, storage_filename, mime_type, image_format,
                 width, height, file_size, created_at, status)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    investigation_id,
                    original_filename,
                    storage_filename,
                    mime_type,
                    image_format,
                    width,
                    height,
                    file_size,
                    created_at,
                    "uploaded",
                ),
            )
            row = connection.execute(
                "SELECT * FROM investigations WHERE id = ?", (investigation_id,)
            ).fetchone()
        return self._response(row)

    def get(self, investigation_id: str) -> Optional[sqlite3.Row]:
        with self._connect() as connection:
            return connection.execute(
                "SELECT * FROM investigations WHERE id = ?", (investigation_id,)
            ).fetchone()

    def get_response(self, investigation_id: str) -> Optional[InvestigationResponse]:
        row = self.get(investigation_id)
        return self._response(row) if row is not None else None

    def list(self) -> list[InvestigationResponse]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM investigations ORDER BY created_at DESC, id DESC"
            ).fetchall()
        return [self._response(row) for row in rows]
