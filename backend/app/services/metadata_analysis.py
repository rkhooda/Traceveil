import hashlib
import struct
import xml.etree.ElementTree as ElementTree
import warnings
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from PIL import ExifTags, Image, UnidentifiedImageError

from app.schemas.investigation import (
    AnalysisResponse,
    ExifMetadata,
    ExtractedMetadata,
    FileSignature,
    ForensicObservation,
    GPSMetadata,
    ImageProperties,
    OtherMetadata,
)

ANALYSIS_TYPE = "basic-forensics-v1"
FORMAT_MIME_TYPES = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}
FORMAT_EXTENSIONS = {"JPEG": {".jpg", ".jpeg"}, "PNG": {".png"}, "WEBP": {".webp"}}
SIGNATURES = {
    "JPEG": lambda header: header.startswith(b"\xff\xd8\xff"),
    "PNG": lambda header: header.startswith(b"\x89PNG\r\n\x1a\n"),
    "WEBP": lambda header: header.startswith(b"RIFF") and header[8:12] == b"WEBP",
}
SIGNATURE_NAMES = {"JPEG": "JPEG image", "PNG": "PNG image", "WEBP": "WebP image"}
EXIF_FIELDS = {
    "camera_make": 271,
    "camera_model": 272,
    "lens_model": 42036,
    "captured_at": 36867,
    "exposure_time": 33434,
    "aperture": 33437,
    "iso": 34855,
    "focal_length": 37386,
    "orientation": 274,
    "software": 305,
    "description": 270,
    "date_time": 306,
    "digitized_at": 36868,
    "user_comment": 37510,
}
EXIF_ORIENTATION = {
    1: "Normal",
    2: "Mirrored horizontally",
    3: "Rotated 180°",
    4: "Mirrored vertically",
    5: "Mirrored horizontally and rotated 270° clockwise",
    6: "Rotated 90° clockwise",
    7: "Mirrored horizontally and rotated 90° clockwise",
    8: "Rotated 270° clockwise",
}
XMP_FIELDS = {
    "CreateDate", "ModifyDate", "MetadataDate", "CreatorTool", "Description",
    "Label", "Rating", "Rights", "Make", "Model", "Lens", "Software",
}


class ImageAnalysisError(ValueError):
    """The stored image is unsupported, malformed, or no longer decodable."""


def _text(value: Any, limit: int = 1024) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, bytes):
        if value.startswith(b"ASCII\x00\x00\x00"):
            value = value[8:]
        elif value.startswith(b"UNICODE\x00"):
            value = value[8:]
            try:
                return value.decode("utf-16-be", errors="replace").strip("\x00 ")[:limit] or None
            except (LookupError, UnicodeError):
                pass
        value = value.decode("utf-8", errors="replace")
    if hasattr(value, "numerator") and hasattr(value, "denominator"):
        numerator, denominator = value.numerator, value.denominator
        if denominator == 0:
            return None
        return str(numerator) if denominator == 1 else f"{numerator}/{denominator} ({numerator / denominator:.5g})"
    if isinstance(value, (tuple, list)):
        parts = [_text(item, 128) for item in value[:20]]
        return ", ".join(part for part in parts if part)[:limit] or None
    if isinstance(value, float):
        return f"{value:.5g}"
    if isinstance(value, (str, int)):
        cleaned = "".join(character for character in str(value) if character in "\t\n\r" or ord(character) >= 32)
        return cleaned.strip()[:limit] or None
    return None


def _human_exif_value(tag_id: int, value: Any) -> Optional[str]:
    if tag_id == 274:
        try:
            return EXIF_ORIENTATION.get(int(value), _text(value))
        except (TypeError, ValueError):
            return _text(value)
    if tag_id == 33434:
        value_text = _text(value)
        if hasattr(value, "numerator") and hasattr(value, "denominator"):
            return f"{value_text} s"
        return f"{value_text} s" if value_text else None
    if tag_id == 33437:
        value_text = _text(value)
        return f"f/{value_text}" if value_text else None
    if tag_id == 37386:
        value_text = _text(value)
        return f"{value_text} mm" if value_text else None
    if tag_id == 34855:
        value_text = _text(value)
        return f"ISO {value_text}" if value_text else None
    return _text(value)


def _gps_decimal(parts: Any, reference: Any) -> Optional[float]:
    try:
        degrees, minutes, seconds = (float(part) for part in parts)
        maximum_degrees = 90 if _text(reference) in {"N", "S"} else 180
        if degrees < 0 or degrees > maximum_degrees or not 0 <= minutes < 60 or not 0 <= seconds < 60:
            return None
        coordinate = degrees + minutes / 60 + seconds / 3600
        reference_text = _text(reference)
        if reference_text in {"S", "W"}:
            coordinate *= -1
        return round(coordinate, 8)
    except (TypeError, ValueError, ZeroDivisionError):
        return None


def _exif_metadata(image: Image.Image) -> tuple[ExifMetadata, Optional[str], Optional[str], Optional[str]]:
    exif = image.getexif()
    values: dict[int, Any] = dict(exif.items())
    try:
        values.update(exif.get_ifd(ExifTags.IFD.Exif))
    except (AttributeError, KeyError, TypeError, ValueError, IndexError, struct.error):
        pass
    try:
        gps = exif.get_ifd(ExifTags.IFD.GPSInfo)
        gps_present = bool(gps)
    except (AttributeError, KeyError, TypeError, ValueError, IndexError, struct.error):
        gps = {}
        gps_present = 34853 in values
    gps_tags = {ExifTags.GPSTAGS.get(tag_id, str(tag_id)): value for tag_id, value in gps.items()}
    latitude = _gps_decimal(gps_tags.get("GPSLatitude"), gps_tags.get("GPSLatitudeRef"))
    longitude = _gps_decimal(gps_tags.get("GPSLongitude"), gps_tags.get("GPSLongitudeRef"))
    try:
        altitude = round(float(gps_tags["GPSAltitude"]), 2) if "GPSAltitude" in gps_tags else None
    except (TypeError, ValueError, ZeroDivisionError):
        altitude = None
    gps_details = GPSMetadata(latitude=latitude, longitude=longitude, altitude_meters=altitude) if gps_present else None

    field_values = {name: _human_exif_value(tag_id, values.get(tag_id)) for name, tag_id in EXIF_FIELDS.items()}
    selected = {tag_id for tag_id in EXIF_FIELDS.values()} | {34665, 34853}
    additional_fields: dict[str, str] = {}
    for tag_id, value in values.items():
        if tag_id in selected or len(additional_fields) >= 40:
            continue
        name = ExifTags.TAGS.get(tag_id)
        readable = _text(value)
        if name and readable:
            additional_fields[name] = readable

    orientation = field_values.pop("orientation")
    metadata = ExifMetadata(
        present=bool(values),
        camera_make=field_values.pop("camera_make"),
        camera_model=field_values.pop("camera_model"),
        lens_model=field_values.pop("lens_model"),
        captured_at=field_values.pop("captured_at") or field_values.pop("date_time"),
        exposure_time=field_values.pop("exposure_time"),
        aperture=field_values.pop("aperture"),
        iso=field_values.pop("iso"),
        focal_length=field_values.pop("focal_length"),
        orientation=orientation,
        gps_present=gps_present,
        gps_details=gps_details,
        additional_fields=additional_fields,
    )
    software = field_values.get("software")
    description = field_values.get("description")
    comment = field_values.get("user_comment")
    return metadata, software, description, comment


def _xmp_properties(info: dict[str, Any]) -> tuple[bool, dict[str, str]]:
    xmp_value = info.get("xmp") or info.get("XML:com.adobe.xmp")
    if not xmp_value:
        return False, {}
    if isinstance(xmp_value, bytes):
        xmp_value = xmp_value.decode("utf-8", errors="replace")
    if not isinstance(xmp_value, str):
        return True, {}
    try:
        root = ElementTree.fromstring(xmp_value[:256_000])
    except (ElementTree.ParseError, ValueError, RecursionError):
        return True, {}
    extracted: dict[str, str] = {}
    for element in root.iter():
        for key, value in element.attrib.items():
            name = key.rsplit("}", 1)[-1]
            rendered = _text(value, 512)
            if name in XMP_FIELDS and rendered and len(extracted) < 32:
                extracted[name] = rendered
        name = element.tag.rsplit("}", 1)[-1]
        rendered = _text(element.text, 512)
        if name in XMP_FIELDS and rendered and len(extracted) < 32:
            extracted[name] = rendered
    return True, extracted


def _other_metadata(image: Image.Image, exif_software: Optional[str], exif_description: Optional[str], exif_comment: Optional[str]) -> OtherMetadata:
    info = image.info
    png_text: dict[str, str] = {}
    text_chunks = getattr(image, "text", {})
    if isinstance(text_chunks, dict):
        for key, value in list(text_chunks.items())[:20]:
            rendered = _text(value)
            if rendered:
                png_text[_text(key, 128) or "Text"] = rendered
    comment_value = info.get("comment") or info.get("Comment")
    description_value = info.get("description") or info.get("Description")
    xmp_present, xmp_fields = _xmp_properties(info)
    return OtherMetadata(
        software=exif_software or _text(info.get("Software")) or png_text.get("Software"),
        description=exif_description or _text(description_value) or png_text.get("Description"),
        comment=exif_comment or _text(comment_value) or png_text.get("Comment"),
        png_text=png_text,
        xmp_present=xmp_present,
        xmp_fields=xmp_fields,
    )


def _file_signature(file_extension: str, declared_mime_type: str, decoded_format: str, header: bytes) -> FileSignature:
    detected = next((name for name, matcher in SIGNATURES.items() if matcher(header)), None)
    return FileSignature(
        file_extension=file_extension or "(none)",
        declared_mime_type=declared_mime_type,
        signature_hex=" ".join(f"{byte:02X}" for byte in header[:16]),
        detected_signature=SIGNATURE_NAMES.get(detected) if detected else None,
        decoded_format=decoded_format,
        extension_matches_format=file_extension in FORMAT_EXTENSIONS.get(decoded_format, set()),
        mime_matches_format=declared_mime_type == FORMAT_MIME_TYPES.get(decoded_format),
        signature_matches_format=detected == decoded_format,
    )


def _observations(metadata: ExtractedMetadata, signature: FileSignature) -> list[ForensicObservation]:
    findings: list[ForensicObservation] = []
    exif = metadata.exif
    image = metadata.image
    if exif.present:
        findings.append(ForensicObservation(
            title="EXIF metadata is present",
            explanation="The image includes EXIF metadata. Its presence is descriptive and does not establish whether the image has been altered.",
            category="informational",
        ))
    else:
        findings.append(ForensicObservation(
            title="No EXIF metadata found",
            explanation="No readable EXIF metadata was found. Many cameras, editors, and sharing platforms remove metadata during normal processing.",
            category="informational",
        ))
    if exif.camera_make or exif.camera_model:
        camera = " ".join(value for value in (exif.camera_make, exif.camera_model) if value)
        findings.append(ForensicObservation(
            title="Camera information is available",
            explanation=f"Camera fields identify {camera}. Metadata values can be edited and should be treated as clues, not proof.",
            category="informational",
        ))
    if metadata.other.software:
        findings.append(ForensicObservation(
            title="Software information is present",
            explanation=f"The file includes a software field: {metadata.other.software}.",
            category="informational",
        ))
    if exif.gps_present:
        findings.append(ForensicObservation(
            title="Location metadata is present",
            explanation="The image contains GPS metadata that may reveal a sensitive location. Coordinates are not included in this report.",
            category="requires_review",
        ))
    if image.has_alpha_channel:
        findings.append(ForensicObservation(
            title="Transparency channel is present",
            explanation="The decoded image includes alpha or transparency information, which can be normal for graphics and some image workflows.",
            category="informational",
        ))
    if image.has_multiple_frames:
        findings.append(ForensicObservation(
            title="Multiple image frames are present",
            explanation=f"The file contains {image.frame_count} frames. This is supported by some image formats and is not by itself evidence of manipulation.",
            category="informational",
        ))
    if image.icc_profile_present:
        findings.append(ForensicObservation(
            title="Embedded color profile is present",
            explanation="An ICC color profile is embedded and may affect how colors are rendered across devices.",
            category="informational",
        ))
    if not signature.extension_matches_format:
        findings.append(ForensicObservation(
            title="File extension and decoded format differ",
            explanation=f"The filename extension {signature.file_extension} does not match the decoded {signature.decoded_format} format. This can happen when a file is renamed; it is not by itself evidence of malicious activity.",
            category="format_inconsistency",
        ))
    if not signature.mime_matches_format:
        findings.append(ForensicObservation(
            title="Declared MIME type and decoded format differ",
            explanation=f"The stored MIME type {signature.declared_mime_type} does not match the decoded {signature.decoded_format} format.",
            category="format_inconsistency",
        ))
    if not signature.signature_matches_format:
        findings.append(ForensicObservation(
            title="File signature and decoded format differ",
            explanation="The opening bytes do not match the format reported by the image decoder. This inconsistency merits review and is not a conclusion about intent.",
            category="format_inconsistency",
        ))
    return findings


def analyze_image(
    *,
    investigation_id: str,
    path: Path,
    original_filename: str,
    declared_mime_type: str,
) -> AnalysisResponse:
    """Analyze a stored original locally without modifying or re-encoding it."""
    try:
        digest = hashlib.sha256()
        with path.open("rb") as original:
            while chunk := original.read(1024 * 1024):
                digest.update(chunk)
            original.seek(0)
            header = original.read(32)
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(path) as image:
                decoded_format = image.format or "UNKNOWN"
                image.verify()
            with Image.open(path) as image:
                image.load()
                width, height = image.size
                mode = image.mode
                bands = image.getbands()
                alpha = "A" in bands or "transparency" in image.info
                frame_count = int(getattr(image, "n_frames", 1))
                icc_profile_present = bool(image.info.get("icc_profile"))
                exif, software, description, comment = _exif_metadata(image)
                other = _other_metadata(image, software, description, comment)
    except (FileNotFoundError, PermissionError) as error:
        raise ImageAnalysisError("The stored original image is unavailable.") from error
    except (
        UnidentifiedImageError,
        OSError,
        ValueError,
        TypeError,
        IndexError,
        OverflowError,
        SyntaxError,
        struct.error,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ) as error:
        raise ImageAnalysisError("The stored original is not a valid supported image.") from error
    if decoded_format not in FORMAT_MIME_TYPES:
        raise ImageAnalysisError("The stored original uses an unsupported image format.")

    extension = Path(original_filename).suffix.lower()
    properties = ImageProperties(
        image_format=decoded_format,
        width=width,
        height=height,
        aspect_ratio=round(width / height, 6) if height else 0,
        color_mode=mode,
        channels=len(bands),
        has_alpha_channel=alpha,
        frame_count=frame_count,
        has_multiple_frames=frame_count > 1,
        file_size=path.stat().st_size,
        file_extension=extension or "(none)",
        decoded_format=decoded_format,
        icc_profile_present=icc_profile_present,
    )
    metadata = ExtractedMetadata(image=properties, exif=exif, other=other)
    signature = _file_signature(extension, declared_mime_type, decoded_format, header)
    return AnalysisResponse(
        investigation_id=investigation_id,
        analysis_type=ANALYSIS_TYPE,
        analyzed_at=datetime.now(timezone.utc),
        status="completed",
        sha256=digest.hexdigest(),
        signature=signature,
        metadata=metadata,
        observations=_observations(metadata, signature),
    )
