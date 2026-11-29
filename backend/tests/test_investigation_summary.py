import hashlib
import json
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.core.config import Settings, get_settings
from app.main import app
from app.services.ai_detection import ModelUnavailableError


def png_bytes():
    image=Image.new("RGB",(48,40),(70,130,180)); output=BytesIO(); image.save(output,"PNG"); return output.getvalue()


@pytest.fixture
def client(tmp_path):
    settings=Settings(storage_dir=tmp_path/"storage",database_path=tmp_path/"db"/"investigations.sqlite3")
    app.dependency_overrides[get_settings]=lambda:settings
    with TestClient(app) as c: yield c,settings
    app.dependency_overrides.clear()


def test_full_lifecycle_partial_ai_unavailable_export_integrity_and_original_preserved(client,monkeypatch):
    c,settings=client
    assert c.post("/api/investigations/missing/analyze-all").status_code==404
    assert c.get("/api/investigations/missing/summary").status_code==404
    assert c.get("/api/investigations/missing/report/export").status_code==404
    uploaded=c.post("/api/investigations",files={"file":("sample.png",png_bytes(),"image/png")}).json()
    ident=uploaded["id"]; source=settings.storage_dir/f"{ident}.png"
    original_hash=hashlib.sha256(source.read_bytes()).hexdigest()

    class MissingModel:
        def detect(self,**kwargs):
            raise ModelUnavailableError("AI detection model is unavailable. Install optional dependencies and download the pinned weights.")
    monkeypatch.setattr("app.api.routes.ai_detector",lambda settings:MissingModel())
    result=c.post(f"/api/investigations/{ident}/analyze-all")
    assert result.status_code==200
    body=result.json()
    assert body["module_execution_statuses"]["ai_detection"]["status"]=="unavailable"
    assert set(body["summary"]["completed_modules"])=={"basic_forensics","manipulation_detection","forgery_localization","steganalysis"}
    assert body["summary"]["unavailable_modules"]==["ai_detection"]
    assert body["summary"]["overall_risk_profile"]!="verified_authentic"

    summary=c.get(f"/api/investigations/{ident}/summary")
    assert summary.status_code==200 and summary.json()["module_statuses"]["ai_detection"]=="unavailable"
    export=c.get(f"/api/investigations/{ident}/report/export")
    assert export.status_code==200
    assert "attachment" in export.headers["content-disposition"]
    report=export.json()
    assert report["integrity"]["algorithm"]=="SHA-256"
    payload={key:value for key,value in report.items() if key!="integrity"}
    canonical=json.dumps(payload,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode("utf-8")
    assert report["integrity"]["sha256"]==hashlib.sha256(canonical).hexdigest()
    serialized=export.text
    assert str(settings.storage_dir) not in serialized
    assert str(settings.database_path) not in serialized
    assert report["analyses"]["ai_detection"]["status"]=="unavailable"
    assert hashlib.sha256(source.read_bytes()).hexdigest()==original_hash


def test_full_run_continues_after_a_module_failure_and_summary_reflects_failure(client,monkeypatch):
    c,_=client
    uploaded=c.post("/api/investigations",files={"file":("sample.png",png_bytes(),"image/png")}).json()
    class MissingModel:
        def detect(self,**kwargs): raise ModelUnavailableError("missing")
    monkeypatch.setattr("app.api.routes.ai_detector",lambda settings:MissingModel())
    monkeypatch.setattr("app.services.investigation_summary.analyze_manipulation",lambda **kwargs: (_ for _ in ()).throw(RuntimeError("internal")))
    result=c.post(f"/api/investigations/{uploaded['id']}/analyze-all")
    assert result.status_code==200
    assert result.json()["module_execution_statuses"]["manipulation_detection"]["status"]=="failed"
    assert result.json()["module_execution_statuses"]["steganalysis"]["status"]=="completed"
    assert "manipulation_detection" in result.json()["summary"]["failed_modules"]
