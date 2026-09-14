"""对象存储与 OCR 降级测试。"""

import asyncio
from io import BytesIO
from types import SimpleNamespace

import pytest
from starlette.datastructures import Headers, UploadFile

from app.services import ocr_service, resume_service, storage_service


class _Body:
    def __init__(self, data: bytes) -> None:
        self.data = data

    def read(self) -> bytes:
        return self.data

    def close(self) -> None:
        return None


class _MinioClient:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    def put_object(self, **kwargs) -> None:
        self.objects[kwargs["Key"]] = kwargs["Body"]

    def get_object(self, **kwargs) -> dict:
        return {"Body": _Body(self.objects[kwargs["Key"]])}

    def delete_object(self, **kwargs) -> None:
        self.objects.pop(kwargs["Key"], None)

    def generate_presigned_url(self, *_args, **kwargs) -> str:
        return f"https://minio.example/{kwargs['Params']['Key']}?signed=1"


class _OssObject:
    def __init__(self, data: bytes) -> None:
        self.data = data

    def read(self) -> bytes:
        return self.data


class _OssBucket:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    def put_object(self, key: str, content: bytes, **_kwargs) -> None:
        self.objects[key] = content

    def get_object(self, key: str) -> _OssObject:
        return _OssObject(self.objects[key])

    def delete_object(self, key: str) -> None:
        self.objects.pop(key, None)

    def sign_url(self, _method: str, key: str, _expires: int, **_kwargs) -> str:
        return f"https://oss.example/{key}?signed=1"


def _settings(backend: str) -> SimpleNamespace:
    return SimpleNamespace(
        object_storage_backend=backend,
        object_storage_bucket="private-resumes",
        object_storage_auto_create_bucket=False,
        object_storage_presign_seconds=180,
        max_upload_size_mb=10,
    )


def _upload() -> UploadFile:
    return UploadFile(
        BytesIO(b"private resume"),
        filename="resume.txt",
        headers=Headers({"content-type": "text/plain"}),
    )


def test_minio_storage_round_trip_and_presigned_url(monkeypatch) -> None:
    client = _MinioClient()
    monkeypatch.setattr(storage_service, "get_settings", lambda: _settings("minio"))
    monkeypatch.setattr(storage_service, "_minio_client", lambda: client)

    stored = asyncio.run(storage_service.save_private_resume(8, _upload()))
    assert stored.storage_backend == "minio"
    assert storage_service.read_private_file(stored.storage_key, "minio") == b"private resume"
    url, expires = storage_service.create_private_download_url(stored.storage_key, "minio")
    assert url and url.startswith("https://minio.example/")
    assert expires == 180
    storage_service.delete_private_file(stored.storage_key, "minio")
    assert stored.storage_key not in client.objects


def test_aliyun_oss_storage_round_trip(monkeypatch) -> None:
    bucket = _OssBucket()
    monkeypatch.setattr(storage_service, "get_settings", lambda: _settings("aliyun_oss"))
    monkeypatch.setattr(storage_service, "_oss_bucket", lambda: bucket)

    stored = asyncio.run(storage_service.save_private_resume(9, _upload()))
    assert stored.storage_backend == "aliyun_oss"
    assert storage_service.read_private_file(stored.storage_key, "aliyun_oss") == b"private resume"
    url, _ = storage_service.create_private_download_url(stored.storage_key, "aliyun_oss")
    assert url and url.startswith("https://oss.example/")
    storage_service.delete_private_file(stored.storage_key, "aliyun_oss")
    assert stored.storage_key not in bucket.objects


def test_storage_key_rejects_path_traversal() -> None:
    with pytest.raises(ValueError, match="Invalid storage key"):
        storage_service.read_private_file("../secret.txt")


def test_image_resume_uses_ocr_fallback(monkeypatch) -> None:
    monkeypatch.setattr(resume_service, "get_settings", lambda: SimpleNamespace(
        ocr_trigger_min_chars=40
    ))
    monkeypatch.setattr(
        resume_service,
        "extract_resume_text_with_ocr",
        lambda _content, _suffix: "OCR 提取的 Python FastAPI 简历文本",
    )
    text, method = resume_service._extract_with_ocr_fallback(b"image", ".png")
    assert "FastAPI" in text
    assert method == "ocr"


def test_pdf_pages_are_rendered_for_local_ocr(monkeypatch) -> None:
    import pymupdf

    monkeypatch.setattr(ocr_service, "get_settings", lambda: SimpleNamespace(
        ocr_max_pages=2, ocr_render_dpi=96
    ))
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((72, 72), "Resume")
    payload = document.tobytes()
    document.close()

    images = ocr_service.build_ocr_images(payload, ".pdf")
    assert len(images) == 1
    assert images[0].data.startswith(b"\x89PNG")
