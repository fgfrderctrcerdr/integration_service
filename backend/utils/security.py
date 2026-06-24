"""
Security helpers shared across the app.

All path/filename inputs from the user pass through here, so the rest of the
codebase can stay focused on business logic without reinventing checks.
"""
from __future__ import annotations

import io
import logging
import re
import uuid
from html import escape as html_escape
from pathlib import Path
from typing import Iterable, Optional

from PIL import Image, ImageOps

# pillow-heif registers HEIC/HEIF support with Pillow on import. Wrapped in a
# try/except because the package may not be installed in minimal envs (CI
# linting, etc.) and we want the module to import either way.
try:
    import pillow_heif  # type: ignore

    pillow_heif.register_heif_opener()
    HEIC_SUPPORTED = True
except ImportError:  # pragma: no cover
    HEIC_SUPPORTED = False

logger = logging.getLogger(__name__)

# --- Identifiers ---------------------------------------------------------

USERNAME_RE = re.compile(r"^[A-Za-z0-9_-]{3,32}$")
SESSION_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def is_valid_username(name: str) -> bool:
    return bool(name) and bool(USERNAME_RE.fullmatch(name))


def is_valid_session_id(session_id: str) -> bool:
    return bool(session_id) and bool(SESSION_ID_RE.fullmatch(session_id))


# --- Filenames -----------------------------------------------------------

# Match anything that is not a unicode word char, dot, dash or underscore.
_UNSAFE_FILENAME = re.compile(r"[^\w.\-]+", re.UNICODE)


def safe_filename(filename: str, default_ext: str = ".bin") -> str:
    """
    Produce a safe filename that cannot escape its directory.

    - Strips path separators and any character outside [\\w.\\-].
    - Removes leading dots so dotfiles cannot be created.
    - Falls back to a UUID if the cleaned name is empty.
    """
    if not filename:
        return f"{uuid.uuid4().hex}{default_ext}"

    # Use only the last path component, never any parent dir.
    base = Path(filename).name
    cleaned = _UNSAFE_FILENAME.sub("_", base).strip("._")
    if not cleaned or cleaned in {".", ".."}:
        ext = Path(base).suffix.lower()
        if not re.fullmatch(r"\.[A-Za-z0-9]{1,8}", ext):
            ext = default_ext
        return f"{uuid.uuid4().hex}{ext}"
    return cleaned


def random_filename(extension: str) -> str:
    """`uuid4().hex` plus an extension."""
    if not extension.startswith("."):
        extension = "." + extension
    return f"{uuid.uuid4().hex}{extension.lower()}"


# --- Path containment ---------------------------------------------------

def safe_join(base: Path, *parts: str) -> Path:
    """
    Join paths and ensure the result stays inside `base`.

    Raises ValueError if traversal is detected. Always returns a resolved
    absolute Path.
    """
    base_resolved = base.resolve()
    # Reject any segment that contains separators or is a parent ref.
    for part in parts:
        if part is None:
            raise ValueError("path segment is None")
        if "\x00" in part:
            raise ValueError("NUL byte in path")
    candidate = base_resolved.joinpath(*parts).resolve()
    if base_resolved != candidate and base_resolved not in candidate.parents:
        raise ValueError("path escapes base directory")
    return candidate


# --- Image validation ---------------------------------------------------

# Defaults aimed at face photos. Override per-call if you need bigger images.
MAX_IMAGE_PIXELS = 25_000_000  # ~25 MP
ALLOWED_IMAGE_EXTS: frozenset[str] = frozenset(
    {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".heic", ".heif"}
)
ALLOWED_IMAGE_FORMATS: frozenset[str] = frozenset(
    {"JPEG", "PNG", "WEBP", "GIF", "BMP", "HEIF", "HEIC"}
)

# Pillow-internal pixel-bomb guard. Set once at import time.
Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS


def validate_image_bytes(
    data: bytes,
    *,
    allowed_formats: Iterable[str] = ALLOWED_IMAGE_FORMATS,
    max_pixels: int = MAX_IMAGE_PIXELS,
) -> str:
    """
    Verify magic bytes and dimensions of an image.

    Returns the Pillow format (e.g. "JPEG"). Raises ValueError on anything
    that isn't a normal raster image of an allowed format.
    """
    try:
        from io import BytesIO

        with Image.open(BytesIO(data)) as img:
            img.verify()
        # `verify()` consumes the file, so reopen for size/format checks.
        with Image.open(BytesIO(data)) as img:
            fmt = (img.format or "").upper()
            width, height = img.size
    except Exception as exc:  # PIL raises a variety of types
        raise ValueError(f"not a valid image: {exc}") from exc

    if fmt not in {f.upper() for f in allowed_formats}:
        raise ValueError(f"image format {fmt!r} not allowed")

    if width * height > max_pixels:
        raise ValueError(f"image too large: {width}x{height} pixels")

    return fmt


def strip_exif(image_path: Path) -> None:
    """
    Re-save an image without metadata. Best-effort: silently leaves the file
    alone if Pillow can't process it.
    """
    try:
        with Image.open(image_path) as img:
            data = list(img.getdata())
            new_img = Image.new(img.mode, img.size)
            new_img.putdata(data)
            fmt = img.format or "JPEG"
            new_img.save(image_path, format=fmt)
    except Exception:
        pass


def normalize_image_to_jpeg(
    raw: bytes,
    *,
    max_dimension: int = 1600,
    quality: int = 88,
) -> tuple[bytes, str]:
    """
    Decode any supported image format (HEIC/HEIF, PNG, WEBP, BMP, GIF, JPEG)
    and re-encode as a flat JPEG.

    - Strips EXIF (and respects EXIF orientation before stripping).
    - Resizes if either side exceeds `max_dimension`.
    - Flattens transparency on a white background — JPEG has no alpha.
    - Always returns a JPEG, regardless of source format.

    Returns `(jpeg_bytes, normalized_filename_extension)`. The extension is
    always `.jpg` so callers can swap it in cleanly.

    Raises ValueError when the bytes aren't decodable as an image.
    """
    if not raw:
        raise ValueError("empty image bytes")

    try:
        with Image.open(io.BytesIO(raw)) as img:
            # Honour EXIF orientation so portraits don't end up sideways.
            try:
                img = ImageOps.exif_transpose(img)
            except Exception:
                pass

            width, height = img.size
            if width * height > MAX_IMAGE_PIXELS:
                raise ValueError(f"image too large: {width}x{height} pixels")

            # Resize if too big. Lanczos preserves face details better than NEAREST.
            longest = max(width, height)
            if longest > max_dimension:
                scale = max_dimension / longest
                new_size = (max(1, int(width * scale)), max(1, int(height * scale)))
                img = img.resize(new_size, Image.Resampling.LANCZOS)

            # Flatten transparency onto white. RGBA/LA/P → RGB.
            if img.mode in ("RGBA", "LA"):
                bg = Image.new("RGB", img.size, (255, 255, 255))
                bg.paste(img, mask=img.split()[-1])
                img = bg
            elif img.mode == "P":
                img = img.convert("RGBA")
                bg = Image.new("RGB", img.size, (255, 255, 255))
                bg.paste(img, mask=img.split()[-1])
                img = bg
            elif img.mode != "RGB":
                img = img.convert("RGB")

            out = io.BytesIO()
            img.save(out, format="JPEG", quality=quality, optimize=True, progressive=True)
            return out.getvalue(), ".jpg"
    except (OSError, ValueError) as exc:
        raise ValueError(f"image decode/normalise failed: {exc}") from exc
    except Exception as exc:  # noqa: BLE001
        raise ValueError(f"image decode/normalise failed: {exc!r}") from exc


# --- HTML escape (used in server-rendered messages) ---------------------

def escape_html(value: Optional[str]) -> str:
    if value is None:
        return ""
    return html_escape(str(value), quote=True)
