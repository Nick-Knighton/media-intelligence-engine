"""Offline world overview. No tile requests or location lookups."""
import json
import re
from PIL import Image,ImageDraw
from . import safety


def gps(tags):
    for key,value in tags.items():
        if key.lower() not in ("com.apple.quicktime.location.iso6709","location","location-eng"):
            continue
        match=re.fullmatch(r"([+-]\d{1,2}(?:\.\d+)?)([+-]\d{1,3}(?:\.\d+)?)(?:[+-]\d+(?:\.\d+)?)?/?",str(value).strip())
        if match:
            lat,lon=map(float,match.groups())
            if abs(lat)<=90 and abs(lon)<=180:
                return lat,lon


def exif_gps(data):
    try:
        def degrees(k):
            d,m,s=map(float,data[k])
            return d+m/60+s/3600
        if data[1] in ("N","S") and data[3] in ("E","W"):
            lat=degrees(2)*(-1 if data[1]=="S" else 1)
            lon=degrees(4)*(-1 if data[3]=="W" else 1)
            return f"{lat:+.6f}{lon:+.6f}/"
    except (IndexError,ValueError,ZeroDivisionError,TypeError,KeyError):
        return None


def world(items):
    from . import speech
    path=safety.local(speech.models()/"ne_110m_land.geojson")
    image=Image.new("RGB",(1080,540),"#121e2e")
    draw=ImageDraw.Draw(image)
    def point(lon,lat):
        return ((lon+180)*3,(90-lat)*3)
    for f in json.loads(path.read_text(encoding="utf8"))["features"]:
        geom=f["geometry"]
        polygons=[geom["coordinates"]] if geom["type"]=="Polygon" else geom["coordinates"]
        for poly in polygons:
            draw.polygon([point(*p[:2]) for p in poly[0]],fill="#425769")
    for item in items:
        y,x=item["gps"]
        u,v=point(x,y)
        draw.ellipse((u-4,v-4,u+4,v+4),fill="#73dfbd",outline="white")
    return image
