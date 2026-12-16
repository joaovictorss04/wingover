"""On-device OCR with Windows.Media.Ocr (PyWinRT). Free, local, no network.

Language packs: pt-BR and en-US OCR come with the corresponding Windows
language features. Small screenshots are upscaled before recognition, which
noticeably improves accuracy on 100%-scale UI text.
"""

from __future__ import annotations

import asyncio
import logging
import threading
from typing import Any

from PIL import Image

from wingover.platform.base import Capture, OcrLine

log = logging.getLogger(__name__)
_engines: dict[str, Any] = {}
_lock = threading.Lock()


def available_languages() -> list[str]:
    from winrt.windows.media.ocr import OcrEngine

    return [lang.language_tag for lang in OcrEngine.available_recognizer_languages]


def _engine(language: str) -> Any:
    from winrt.windows.globalization import Language
    from winrt.windows.media.ocr import OcrEngine

    with _lock:
        if language in _engines:
            return _engines[language]
        eng = None
        for tag in (language, "pt-BR", "en-US"):
            try:
                eng = OcrEngine.try_create_from_language(Language(tag))
            except Exception:  # invalid tag
                eng = None
            if eng is not None:
                break
        if eng is None:
            eng = OcrEngine.try_create_from_user_profile_languages()
        if eng is None:
            raise RuntimeError("no Windows OCR language is installed")
        _engines[language] = eng
        return eng


def _to_bitmap(img: Image.Image) -> Any:
    from winrt.windows.graphics.imaging import BitmapAlphaMode, BitmapPixelFormat, SoftwareBitmap
    from winrt.windows.storage.streams import Buffer

    rgb = img.convert("RGB")
    r, g, b = rgb.split()
    alpha = Image.new("L", rgb.size, 255)
    data = Image.merge("RGBA", (b, g, r, alpha)).tobytes()  # BGRA8
    buf = Buffer(len(data))
    buf.length = len(data)
    memoryview(buf)[:] = data
    return SoftwareBitmap.create_copy_from_buffer(
        buf, BitmapPixelFormat.BGRA8, rgb.width, rgb.height, BitmapAlphaMode.PREMULTIPLIED
    )


def recognize(image: Image.Image, language: str = "pt-BR", upscale: float | None = None) -> list[OcrLine]:
    """OCR a PIL image; rects are in the image's own pixel coordinates."""
    from winrt.windows.media.ocr import OcrEngine

    eng = _engine(language)
    max_dim = OcrEngine.max_image_dimension
    scale = upscale if upscale is not None else (2.0 if max(image.size) < 1600 else 1.0)
    scale = min(scale, max_dim / max(image.size))
    work = image
    if abs(scale - 1.0) > 0.01:
        work = image.resize(
            (max(1, round(image.width * scale)), max(1, round(image.height * scale))), Image.LANCZOS
        )
    bitmap = _to_bitmap(work)

    async def _run() -> Any:
        return await eng.recognize_async(bitmap)

    result = asyncio.run(_run())
    lines: list[OcrLine] = []
    for line in result.lines:
        words = list(line.words)
        if not words:
            continue
        xs = [wd.bounding_rect.x for wd in words]
        ys = [wd.bounding_rect.y for wd in words]
        xe = [wd.bounding_rect.x + wd.bounding_rect.width for wd in words]
        ye = [wd.bounding_rect.y + wd.bounding_rect.height for wd in words]
        rect = (
            round(min(xs) / scale),
            round(min(ys) / scale),
            round(max(xe) / scale),
            round(max(ye) / scale),
        )
        lines.append(OcrLine(text=line.text, rect=rect))
    return lines


def ocr_capture(capture: Capture, language: str = "pt-BR") -> list[OcrLine]:
    """OCR a :class:`Capture`; rects are mapped to screen coordinates."""
    ox, oy = capture.origin
    return [
        OcrLine(text=ln.text, rect=(ln.rect[0] + ox, ln.rect[1] + oy, ln.rect[2] + ox, ln.rect[3] + oy))
        for ln in recognize(capture.image, language)
    ]
