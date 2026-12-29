"""Read still image dimensions, EXIF and previews using the locked input handle."""
from io import BytesIO

EXTENSIONS = {".arw", ".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff"}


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
            tags = {name: str(exif[key]).replace("\x00", "").strip() for key, name in
                    [(271, "make"), (272, "model"), (306, "creation_time")] if key in exif}
            if 34853 in exif:
                from .geo import exif_gps
                coords=exif_gps(exif.get_ifd(34853))
                if coords:
                    tags["location"]=coords
            if 34665 in exif:
                original = exif.get_ifd(34665).get(36867)
                if original:
                    tags["creation_time"] = str(original)
            if exif.get(274) in (5, 6, 7, 8) and image.format != "TIFF":
                tags["rotate"] = 90
            stream = dict(index=0, codec_type="photo", codec_name=image.format.lower(),
                          width=image.width, height=image.height, tags=tags,
                          alpha="A" in image.getbands() or "transparency" in image.info)
            return f"Pillow {__version__}", dict(format=dict(format_name=image.format, tags=tags),
                                                streams=[stream])
    except (Image.DecompressionBombError, SyntaxError, TypeError, EOFError) as exc:
        raise ValueError("Invalid or oversized photo") from exc


def arw(handle, preview=False):
    """Read Sony TIFF directories and the embedded JPEG only. Never develop RAW."""
    from PIL import Image, ImageOps, TiffImagePlugin, __version__
    handle.seek(0)
    header = handle.read(8)
    try:
        directory = TiffImagePlugin.ImageFileDirectory_v2(header)
        handle.seek(int.from_bytes(header[4:8], "little" if header[:2] == b"II" else "big"))
        directory.load(handle)
        orientation = int(directory.get(274, 1))
        if preview:
            length = int(directory[514])
            if not 0 < length <= 32_000_000:
                raise ValueError("Invalid embedded preview length")
            handle.seek(int(directory[513]))
            with Image.open(BytesIO(handle.read(length)), formats=["JPEG"]) as image:
                image.thumbnail((480, 480))
                image.getexif()[274] = orientation
                output = BytesIO()
                ImageOps.exif_transpose(image).convert("RGB").save(output, "JPEG", quality=86)
                return output.getvalue()
        tags = {key: str(directory[tag]).strip() for tag, key in
                [(271, "make"), (272, "model"), (306, "creation_time")] if tag in directory}
        if orientation in (5, 6, 7, 8):
            tags["rotate"] = 90
        raw = TiffImagePlugin.ImageFileDirectory_v2(header)
        offset = directory[330]
        handle.seek(int(offset[0] if isinstance(offset, tuple) else offset))
        raw.load(handle)
        stream = dict(index=0, codec_type="photo", codec_name="arw",
                      width=int(raw[256]), height=int(raw[257]), tags=tags)
        return f"Pillow {__version__}", dict(format=dict(format_name="ARW", tags=tags),
                                            streams=[stream])
    except (Image.DecompressionBombError, SyntaxError, TypeError, EOFError, IndexError,
            OverflowError, KeyError) as exc:
        raise ValueError("Unsupported Sony RAW layout") from exc
