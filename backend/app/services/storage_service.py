"""私有简历存储适配层。

支持本地文件、MinIO（S3 协议）和阿里云 OSS。数据库同时保存每个文件的
存储后端，切换配置后仍能读取和删除历史文件。
"""

from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from uuid import uuid4

from fastapi import HTTPException, UploadFile, status
from starlette.concurrency import run_in_threadpool

from app.core.config import get_settings

ALLOWED_SUFFIXES = {".pdf", ".docx", ".txt", ".png", ".jpg", ".jpeg", ".webp"}
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}


@dataclass(frozen=True)
class StoredFile:
    storage_key: str
    storage_backend: str
    file_size: int
    content_type: str


def _safe_filename(filename: str | None) -> str:
    return Path(filename or "resume.txt").name


def _validate_storage_key(storage_key: str) -> str:
    path = PurePosixPath(storage_key)
    if not storage_key or path.is_absolute() or ".." in path.parts or "\\" in storage_key:
        raise ValueError("Invalid storage key")
    return storage_key


def _local_path(storage_key: str) -> Path:
    root = get_settings().upload_dir.resolve()
    candidate = (root / _validate_storage_key(storage_key)).resolve()
    if root not in candidate.parents:
        raise ValueError("Invalid storage key")
    return candidate


def _require_object_storage_credentials() -> None:
    settings = get_settings()
    if not settings.object_storage_access_key or not settings.object_storage_secret_key:
        raise RuntimeError("对象存储 AccessKey/SecretKey 未配置")
    if not settings.object_storage_endpoint or not settings.object_storage_bucket:
        raise RuntimeError("对象存储 endpoint/bucket 未配置")


def _minio_client():
    """延迟创建 S3 客户端，使 local 模式不依赖对象存储服务。"""

    _require_object_storage_credentials()
    import boto3
    from botocore.config import Config

    settings = get_settings()
    return boto3.client(
        "s3",
        endpoint_url=settings.object_storage_endpoint,
        aws_access_key_id=settings.object_storage_access_key,
        aws_secret_access_key=settings.object_storage_secret_key,
        region_name=settings.object_storage_region,
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
    )


def _ensure_minio_bucket(client) -> None:
    settings = get_settings()
    if not settings.object_storage_auto_create_bucket:
        return
    from botocore.exceptions import ClientError

    try:
        client.head_bucket(Bucket=settings.object_storage_bucket)
        return
    except ClientError as exc:
        code = str(exc.response.get("Error", {}).get("Code", ""))
        if code not in {"404", "NoSuchBucket", "NotFound"}:
            raise
    options = {"Bucket": settings.object_storage_bucket}
    if settings.object_storage_region != "us-east-1":
        options["CreateBucketConfiguration"] = {
            "LocationConstraint": settings.object_storage_region
        }
    client.create_bucket(**options)


def _oss_bucket():
    _require_object_storage_credentials()
    import oss2

    settings = get_settings()
    bucket = oss2.Bucket(
        oss2.Auth(settings.object_storage_access_key, settings.object_storage_secret_key),
        settings.object_storage_endpoint,
        settings.object_storage_bucket,
    )
    if settings.object_storage_auto_create_bucket:
        try:
            bucket.get_bucket_info()
        except oss2.exceptions.NoSuchBucket:
            bucket.create_bucket(oss2.models.BUCKET_ACL_PRIVATE)
    return bucket


def _save_bytes(storage_key: str, content: bytes, content_type: str, backend: str) -> None:
    settings = get_settings()
    if backend == "local":
        destination = _local_path(storage_key)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(content)
        return
    if backend == "minio":
        client = _minio_client()
        _ensure_minio_bucket(client)
        client.put_object(
            Bucket=settings.object_storage_bucket,
            Key=storage_key,
            Body=content,
            ContentType=content_type,
        )
        return
    if backend == "aliyun_oss":
        _oss_bucket().put_object(storage_key, content, headers={"Content-Type": content_type})
        return
    raise ValueError(f"Unsupported storage backend: {backend}")


async def save_private_resume(user_id: int, upload: UploadFile) -> StoredFile:
    """校验上传并保存到所选私有存储，不生成永久公开 URL。"""

    filename = _safe_filename(upload.filename)
    suffix = Path(filename).suffix.lower()
    if suffix not in ALLOWED_SUFFIXES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="仅支持 PDF、DOCX、TXT、PNG、JPG 或 WEBP 格式的简历",
        )
    content = await upload.read()
    settings = get_settings()
    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    if not content:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="上传文件不能为空")
    if len(content) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"简历不能超过 {settings.max_upload_size_mb} MB",
        )
    content_type = upload.content_type or "application/octet-stream"
    storage_key = f"users/{user_id}/resumes/{uuid4().hex}{suffix}"
    await run_in_threadpool(
        _save_bytes, storage_key, content, content_type, settings.object_storage_backend
    )
    return StoredFile(
        storage_key=storage_key,
        storage_backend=settings.object_storage_backend,
        file_size=len(content),
        content_type=content_type,
    )


def read_private_file(storage_key: str, storage_backend: str = "local") -> bytes:
    """从记录指定的后端读取私有文件。"""

    storage_key = _validate_storage_key(storage_key)
    settings = get_settings()
    if storage_backend == "local":
        return _local_path(storage_key).read_bytes()
    if storage_backend == "minio":
        response = _minio_client().get_object(
            Bucket=settings.object_storage_bucket, Key=storage_key
        )
        try:
            return response["Body"].read()
        finally:
            response["Body"].close()
    if storage_backend == "aliyun_oss":
        return _oss_bucket().get_object(storage_key).read()
    raise ValueError(f"Unsupported storage backend: {storage_backend}")


def create_private_download_url(
    storage_key: str, storage_backend: str = "local"
) -> tuple[str | None, int]:
    """为对象存储生成短期下载 URL；本地模式由 API 代理文件内容。"""

    storage_key = _validate_storage_key(storage_key)
    settings = get_settings()
    expires = settings.object_storage_presign_seconds
    if storage_backend == "local":
        return None, expires
    if storage_backend == "minio":
        url = _minio_client().generate_presigned_url(
            "get_object",
            Params={"Bucket": settings.object_storage_bucket, "Key": storage_key},
            ExpiresIn=expires,
        )
        return url, expires
    if storage_backend == "aliyun_oss":
        return _oss_bucket().sign_url("GET", storage_key, expires, slash_safe=True), expires
    raise ValueError(f"Unsupported storage backend: {storage_backend}")


def get_private_path(storage_key: str) -> Path:
    """兼容本地工具和历史测试；对象存储文件请使用 read_private_file。"""

    return _local_path(storage_key)


def delete_private_file(storage_key: str, storage_backend: str = "local") -> None:
    """幂等删除指定后端的私有文件。"""

    storage_key = _validate_storage_key(storage_key)
    settings = get_settings()
    if storage_backend == "local":
        _local_path(storage_key).unlink(missing_ok=True)
        return
    if storage_backend == "minio":
        _minio_client().delete_object(Bucket=settings.object_storage_bucket, Key=storage_key)
        return
    if storage_backend == "aliyun_oss":
        _oss_bucket().delete_object(storage_key)
        return
    raise ValueError(f"Unsupported storage backend: {storage_backend}")
