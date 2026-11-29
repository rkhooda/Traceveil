import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator, Optional

from app.schemas.investigation import AIDetectionResponse, AnalysisResponse, ForgeryLocalizationResponse, ImageMetadata, InvestigationResponse, ManipulationDetectionResponse, SteganalysisResponse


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
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS investigation_ai_detections (
                    investigation_id TEXT PRIMARY KEY,
                    analysis_type TEXT NOT NULL,
                    analyzed_at TEXT NOT NULL,
                    status TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    FOREIGN KEY (investigation_id) REFERENCES investigations(id) ON DELETE CASCADE
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS investigation_analyses (
                    investigation_id TEXT PRIMARY KEY,
                    analysis_type TEXT NOT NULL,
                    analyzed_at TEXT NOT NULL,
                    sha256 TEXT,
                    status TEXT NOT NULL,
                    report_json TEXT NOT NULL,
                    FOREIGN KEY (investigation_id) REFERENCES investigations(id) ON DELETE CASCADE
                )
                """
            )
            connection.execute("""CREATE TABLE IF NOT EXISTS investigation_manipulation_detections (
                investigation_id TEXT PRIMARY KEY, analysis_type TEXT NOT NULL, analyzed_at TEXT NOT NULL,
                status TEXT NOT NULL, result_json TEXT NOT NULL,
                FOREIGN KEY (investigation_id) REFERENCES investigations(id) ON DELETE CASCADE)""")
            connection.execute("""CREATE TABLE IF NOT EXISTS investigation_forgery_localizations (
                investigation_id TEXT PRIMARY KEY, analysis_type TEXT NOT NULL, analyzed_at TEXT NOT NULL,
                status TEXT NOT NULL, artifact_filename TEXT NOT NULL, report_json TEXT NOT NULL,
                FOREIGN KEY (investigation_id) REFERENCES investigations(id) ON DELETE CASCADE)""")
            connection.execute("""CREATE TABLE IF NOT EXISTS investigation_steganalyses (
                investigation_id TEXT PRIMARY KEY, analysis_type TEXT NOT NULL, analyzed_at TEXT NOT NULL,
                status TEXT NOT NULL, report_json TEXT NOT NULL,
                FOREIGN KEY (investigation_id) REFERENCES investigations(id) ON DELETE CASCADE)""")
            connection.execute("""CREATE TABLE IF NOT EXISTS investigation_module_execution_statuses (
                investigation_id TEXT NOT NULL, module_name TEXT NOT NULL, status TEXT NOT NULL,
                message TEXT, updated_at TEXT NOT NULL, PRIMARY KEY (investigation_id,module_name),
                FOREIGN KEY (investigation_id) REFERENCES investigations(id) ON DELETE CASCADE)""")

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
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

    def save_analysis(self, report: AnalysisResponse) -> None:
        report_json = json.dumps(report.model_dump(mode="json"), ensure_ascii=False)
        with self._connect() as connection:
            connection.execute(
                """INSERT INTO investigation_analyses
                (investigation_id, analysis_type, analyzed_at, sha256, status, report_json)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(investigation_id) DO UPDATE SET
                    analysis_type = excluded.analysis_type,
                    analyzed_at = excluded.analyzed_at,
                    sha256 = excluded.sha256,
                    status = excluded.status,
                    report_json = excluded.report_json""",
                (
                    report.investigation_id,
                    report.analysis_type,
                    report.analyzed_at.isoformat(),
                    report.sha256,
                    report.status,
                    report_json,
                ),
            )

    def get_analysis(self, investigation_id: str) -> Optional[AnalysisResponse]:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT report_json FROM investigation_analyses WHERE investigation_id = ?",
                (investigation_id,),
            ).fetchone()
        if row is None:
            return None
        return AnalysisResponse.model_validate_json(row["report_json"])

    def report_for_export(self, investigation_id: str) -> dict:
        return {
            "basic_forensics": self.get_analysis(investigation_id),
            "ai_detection": self.get_ai_detection(investigation_id),
            "manipulation_detection": self.get_manipulation_detection(investigation_id),
            "forgery_localization": self.get_forgery_localization(investigation_id),
            "steganalysis": self.get_steganalysis(investigation_id),
        }

    def save_ai_detection(self, report: AIDetectionResponse) -> None:
        result_json = json.dumps(report.model_dump(mode="json"), ensure_ascii=False)
        with self._connect() as connection:
            connection.execute(
                """INSERT INTO investigation_ai_detections
                (investigation_id, analysis_type, analyzed_at, status, result_json)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(investigation_id) DO UPDATE SET
                    analysis_type = excluded.analysis_type,
                    analyzed_at = excluded.analyzed_at,
                    status = excluded.status,
                    result_json = excluded.result_json""",
                (report.investigation_id, report.analysis_type, report.analyzed_at.isoformat(), report.status, result_json),
            )

    def get_ai_detection(self, investigation_id: str) -> Optional[AIDetectionResponse]:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT result_json FROM investigation_ai_detections WHERE investigation_id = ?",
                (investigation_id,),
            ).fetchone()
        return AIDetectionResponse.model_validate_json(row["result_json"]) if row else None

    def save_manipulation_detection(self, report: ManipulationDetectionResponse) -> None:
        result_json = json.dumps(report.model_dump(mode="json"), ensure_ascii=False)
        with self._connect() as connection:
            connection.execute("""INSERT INTO investigation_manipulation_detections
                (investigation_id, analysis_type, analyzed_at, status, result_json) VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(investigation_id) DO UPDATE SET analysis_type=excluded.analysis_type,
                analyzed_at=excluded.analyzed_at, status=excluded.status, result_json=excluded.result_json""",
                (report.investigation_id, report.analysis_type, report.analyzed_at.isoformat(), report.status, result_json))

    def get_manipulation_detection(self, investigation_id: str) -> Optional[ManipulationDetectionResponse]:
        with self._connect() as connection:
            row = connection.execute("SELECT result_json FROM investigation_manipulation_detections WHERE investigation_id = ?", (investigation_id,)).fetchone()
        return ManipulationDetectionResponse.model_validate_json(row["result_json"]) if row else None

    def save_forgery_localization(self, report: ForgeryLocalizationResponse) -> None:
        payload = json.dumps(report.model_dump(mode="json"), ensure_ascii=False)
        with self._connect() as connection:
            connection.execute("""INSERT INTO investigation_forgery_localizations
                (investigation_id,analysis_type,analyzed_at,status,artifact_filename,report_json) VALUES (?,?,?,?,?,?)
                ON CONFLICT(investigation_id) DO UPDATE SET analysis_type=excluded.analysis_type,
                analyzed_at=excluded.analyzed_at,status=excluded.status,artifact_filename=excluded.artifact_filename,
                report_json=excluded.report_json""", (report.investigation_id,report.analysis_type,report.analysis_timestamp.isoformat(),report.status,report.heatmap_filename,payload))

    def get_forgery_localization(self, investigation_id: str) -> Optional[ForgeryLocalizationResponse]:
        with self._connect() as connection:
            row=connection.execute("SELECT report_json FROM investigation_forgery_localizations WHERE investigation_id=?",(investigation_id,)).fetchone()
        return ForgeryLocalizationResponse.model_validate_json(row["report_json"]) if row else None

    def save_steganalysis(self, report: SteganalysisResponse) -> None:
        payload=json.dumps(report.model_dump(mode="json"),ensure_ascii=False)
        with self._connect() as connection:
            connection.execute("""INSERT INTO investigation_steganalyses (investigation_id,analysis_type,analyzed_at,status,report_json)
                VALUES (?,?,?,?,?) ON CONFLICT(investigation_id) DO UPDATE SET analysis_type=excluded.analysis_type,
                analyzed_at=excluded.analyzed_at,status=excluded.status,report_json=excluded.report_json""",
                (report.investigation_id,report.analysis_type,report.analysis_timestamp.isoformat(),report.status,payload))

    def get_steganalysis(self, investigation_id: str) -> Optional[SteganalysisResponse]:
        with self._connect() as connection:
            row=connection.execute("SELECT report_json FROM investigation_steganalyses WHERE investigation_id=?",(investigation_id,)).fetchone()
        return SteganalysisResponse.model_validate_json(row["report_json"]) if row else None

    def save_module_execution_statuses(self, investigation_id: str, statuses: dict) -> None:
        updated=datetime.now(timezone.utc).isoformat()
        with self._connect() as connection:
            for name, value in statuses.items():
                status=value.status if hasattr(value,"status") else value["status"]
                message=value.message if hasattr(value,"message") else value.get("message")
                connection.execute("""INSERT INTO investigation_module_execution_statuses
                    (investigation_id,module_name,status,message,updated_at) VALUES (?,?,?,?,?)
                    ON CONFLICT(investigation_id,module_name) DO UPDATE SET status=excluded.status,
                    message=excluded.message,updated_at=excluded.updated_at""",(investigation_id,name,status,message,updated))

    def get_module_execution_statuses(self, investigation_id: str) -> dict:
        with self._connect() as connection:
            rows=connection.execute("SELECT module_name,status,message FROM investigation_module_execution_statuses WHERE investigation_id=?",(investigation_id,)).fetchall()
        return {row["module_name"]:{"status":row["status"],"message":row["message"]} for row in rows}
