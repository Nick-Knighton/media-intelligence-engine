"""Read still image dimensions, EXIF and previews using the locked input handle."""
from io import BytesIO

EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff"}


def inspect(handle, preview=False):
    from PIL import Image, ImageOps, __version__
    handle.seek(0)
    try:
        with Image.open(handle, formats=["JPEG", "PNG", "WEBP", "TIFF"]) as image:
            if image.width * image.height > 100_000_000:
                raise ValueError("Photo exceeds pixel limit")
            if preview:
                image.thumbnail((480, 480))
                output = BytesIO()
                ImageOps.exif_transpose(image).convert("RGB").save(output, "JPEG", quality=86)
                return output.getvalue()
            exif = image.getexif()
            tags = {name: str(exif[key]).strip() for key, name in
                    [(271, "make"), (272, "model"), (306, "creation_time")] if key in exif}
            if 34665 in exif:
                original = exif.get_ifd(34665).get(36867)
                if original:
                    tags["creation_time"] = str(original)
            if exif.get(274) in (5, 6, 7, 8) and image.format != "TIFF":
                tags["rotate"] = 90
            stream = dict(index=0, codec_type="photo", codec_name=image.format.lower(),
                          width=image.width, height=image.height, tags=tags)
            return f"Pillow {__version__}", dict(format=dict(format_name=image.format, tags=tags),
                                                streams=[stream])
    except (Image.DecompressionBombError, SyntaxError, TypeError, EOFError) as exc:
        raise ValueError("Invalid or oversized photo") from exc
