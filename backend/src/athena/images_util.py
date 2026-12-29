"""Reading the stored post pictures."""
import base64
import binascii

_SIGNATURES = ((b"\x89PNG", "image/png"), (b"\xff\xd8", "image/jpeg"), (b"GIF8", "image/gif"))


def decode_image(image_b64: str) -> tuple[bytes, str] | None:
    """(bytes, content type) for a stored picture, or None when it is not a known image
    type, so that nothing else is ever served from the image route."""
    try:
        data = base64.b64decode(image_b64, validate=True)
    except (binascii.Error, ValueError):
        return None
    for signature, media_type in _SIGNATURES:
        if data.startswith(signature):
            return data, media_type
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return data, "image/webp"
    return None
