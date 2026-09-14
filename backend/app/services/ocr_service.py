"""离线简历 OCR。

扫描 PDF、图片简历和 DOCX 内嵌图片均在 Celery Worker 本地完成识别，
简历图片不会发送给外部模型服务。
"""

import io
import zipfile
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from app.core.config import get_settings

SUPPORTED_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}


@dataclass(frozen=True)
class OcrImage:
    data: bytes
    label: str


def _pdf_images(content: bytes) -> list[OcrImage]:
    import pymupdf

    settings = get_settings()
    document = pymupdf.open(stream=content, filetype="pdf")
    images: list[OcrImage] = []
    try:
        page_count = min(document.page_count, settings.ocr_max_pages)
        zoom = settings.ocr_render_dpi / 72
        matrix = pymupdf.Matrix(zoom, zoom)
        for page_number in range(page_count):
            pixmap = document.load_page(page_number).get_pixmap(matrix=matrix, alpha=False)
            images.append(
                OcrImage(
                    data=pixmap.tobytes("png"),
                    label=f"第 {page_number + 1} 页",
                )
            )
    finally:
        document.close()
    return images


def _docx_images(content: bytes) -> list[OcrImage]:
    settings = get_settings()
    images: list[OcrImage] = []
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        media = sorted(
            name
            for name in archive.namelist()
            if name.startswith("word/media/")
            and Path(name).suffix.lower() in SUPPORTED_IMAGE_SUFFIXES
        )
        for index, name in enumerate(media[: settings.ocr_max_pages], start=1):
            images.append(OcrImage(data=archive.read(name), label=f"内嵌图片 {index}"))
    return images


def build_ocr_images(content: bytes, suffix: str) -> list[OcrImage]:
    """将支持的简历格式转换为数量受限的 OCR 图片。"""

    normalized = suffix.lower()
    if normalized == ".pdf":
        return _pdf_images(content)
    if normalized == ".docx":
        return _docx_images(content)
    if normalized in SUPPORTED_IMAGE_SUFFIXES:
        return [OcrImage(data=content, label="图片简历")]
    return []


@lru_cache(maxsize=1)
def _ocr_engine():
    from rapidocr_onnxruntime import RapidOCR

    return RapidOCR()


def _recognize(image: OcrImage) -> str:
    import cv2
    import numpy as np

    encoded = np.frombuffer(image.data, dtype=np.uint8)
    decoded = cv2.imdecode(encoded, cv2.IMREAD_COLOR)
    if decoded is None:
        raise ValueError(f"{image.label}无法解码")
    result, _ = _ocr_engine()(decoded)
    if not result:
        return ""
    return "\n".join(str(row[1]).strip() for row in result if len(row) > 1 and str(row[1]).strip())


def extract_resume_text_with_ocr(content: bytes, suffix: str) -> str:
    """离线提取图片文字；没有可识别内容时返回空字符串。"""

    if not get_settings().ocr_enabled:
        return ""
    images = build_ocr_images(content, suffix)
    pages = [_recognize(image) for image in images]
    return "\n\n".join(page for page in pages if page).strip()
