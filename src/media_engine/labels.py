"""Derive display labels from cached evidence without opening source files."""
import re
from fractions import Fraction
from pathlib import PureWindowsPath

BRAND = re.compile(r"^(go[\s_-]?pro|hero\d+|a[679][a-z0-9]*|air\s*\d+|drone|dji|insta360|sony|canon|nikon|iphone|pixel|samsung|panasonic|fujifilm|olympus|osmo|lumix|blackmagic|camera)(?=\b|[_\d])", re.I)
MEDIA = {"video", "videos", "photo", "photos", "images", "pictures", "clips"}
SKIP = MEDIA | {"test footage", "footage", "dcim", "raw", "media", "originals", "archive", "backup"}


def folders(hint):
    parts = list(PureWindowsPath(hint).parts)
    parts = [p for p in parts if not re.fullmatch(r"\d{3}(?:GOPRO|MEDIA|APPLE|DJI)|\d{4}(?:[-_]\d{2}){0,2}", p, re.I)]
    camera = ""
    for i in reversed(range(len(parts))):
        if BRAND.match(parts[i]):
            camera = parts[i]
            parts = parts[:i]
            break
    else:
        # A custom camera nickname in <place>/<camera>/<media type>.
        if len(parts) >= 3 and parts[-1].casefold() in MEDIA and all(
                p.casefold() not in SKIP for p in parts[-3:-1]):
            camera = parts[-2]
            parts = parts[:-2]
    place = next((p for p in reversed(parts) if p.casefold() not in SKIP), "")
    place = re.sub(r"\s*[-_–]\s*(?:test\s+)?footage$", "", place, flags=re.I).strip()
    place = re.sub(r"\s+[-–]\s+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+\d{4}$",
                   "", place, flags=re.I)
    return re.sub(r"^go[\s_-]?pro", "GoPro", camera, flags=re.I), place or "Unknown"


TRIP = re.compile(
    r"^(.+?)\s+[-–]\s+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+\d{4}$", re.I)


def country(hint):
    parts = PureWindowsPath(hint).parts
    for part in parts:
        trip = TRIP.fullmatch(part)
        if trip:
            return trip[1].strip()
    # A root folder may be a region or event. Do not invent a country.
    return "Unknown"


def camera_group(value):
    if re.match(r"^(?:go[\s_-]?pro(?:\b|hero)|hero\s*\d+)", value, re.I):
        return "GoPro"
    return value


def camera(tags, stream):
    tags = {k.lower(): str(v).replace("\x00", "").strip() for k, v in {**tags, **stream.get("tags", {})}.items()}
    make = tags.get("com.apple.quicktime.make") or tags.get("make", "")
    model = tags.get("com.apple.quicktime.model") or tags.get("model", "")
    if model:
        return model if model.lower().startswith(make.lower()) else f"{make} {model}"
    if "gopro" in tags.get("handler_name", "").lower():
        return "GoPro"
    return make


def orientation(stream):
    width, height = stream.get("width"), stream.get("height")
    if not width or not height:
        return "Unknown"
    try:
        ratio = Fraction(str(stream.get("sample_aspect_ratio", "1:1")).replace(":", "/"))
        if ratio > 0:
            width *= ratio
    except (ValueError, ZeroDivisionError):
        pass
    angle = next((side["rotation"] for side in stream.get("side_data_list", []) if "rotation" in side),
                 stream.get("tags", {}).get("rotate", 0))
    try:
        if round(float(angle) / 90) % 2:
            width, height = height, width
    except (TypeError, ValueError, OverflowError):
        return "Unknown"
    return "Square" if width == height else "Horizontal" if width > height else "Vertical"


def enrich(item, stream, tags):
    item["kind"] = "Photo" if stream.get("codec_type") == "photo" else "Video"
    item["orientation"] = orientation(stream)
    embedded = camera(tags, stream)
    for loc in item["locations"]:
        loc["embedded_camera"] = embedded
        inferred, place = folders(loc["folder_hint"])
        name = PureWindowsPath(loc["absolute_path"]).stem
        fallback = "GoPro" if re.fullmatch(r"(?:G[HXPL]|GP|GS)\d{6}|GOPR\d{4}", name, re.I) else ""
        loc["camera"] = embedded or inferred or fallback or "Unknown"
        loc["camera_source"] = ("Metadata" if embedded else "Folder" if inferred
                                else "Filename" if fallback else "Unknown")
        loc["country"] = country(loc["folder_hint"])
        loc["place"] = place
        loc["place_source"] = "Folder" if place != "Unknown" else "Unknown"
        if inferred and embedded and inferred.lower().startswith(embedded.lower() + " "):
            loc["camera"], loc["camera_source"] = inferred, "Folder"
        correction = item.get("correction", {})
        if correction.get("camera"):
            loc["camera"], loc["camera_source"] = correction["camera"], "Manual"
        if correction.get("place"):
            loc["place"], loc["place_source"] = correction["place"], "Manual"
        loc["camera"] = camera_group(loc["camera"])
        loc["subplace"] = (loc["place"] if loc["place"] != "Unknown" and
                           loc["place"].casefold() != loc["country"].casefold() else "")
