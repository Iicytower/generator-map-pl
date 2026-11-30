"""Obliczenia bez QGIS: odczyt współrzędnych i skali, dobór skali i układu arkuszy."""
import math
import re
import unicodedata
from dataclasses import dataclass, field

from osgeo import osr

# Zasięg danych GUGiK, GDOŚ i BDL (Polska) w stopniach
PL_LAT = (49.0, 54.9)
PL_LON = (14.1, 24.2)

# Wymiary arkuszy w poziomie [mm]
PAPER = {"A4": (297, 210), "A3": (420, 297), "A2": (594, 420), "A1": (841, 594), "A0": (1189, 841)}

NICE_SCALES = [5000, 7500, 10000, 12500, 15000, 20000, 25000, 30000, 35000, 40000, 50000, 60000, 75000,
               80000, 100000, 125000, 150000, 200000, 250000, 300000, 400000, 500000, 750000, 1000000]

SINGLE_MARGIN = 5   # mm, pojedyncze arkusze
TILE_MARGIN = 10    # mm, arkusze do sklejania
TILE_OVERLAP = 10   # mm, zakładka między arkuszami

# legenda na osobnej kartce A4 w PDF mapy (zamiast w rogu arkusza)
LEGENDA_KARTKA = "kartka"
LEGENDA_KARTKA_PAPER, LEGENDA_KARTKA_MARGIN = "A4", 10


# --- wejście -----------------------------------------------------------------------------------

_DMS = re.compile(
    r"([NSEW])?\s*(\d+(?:[.,]\d+)?)\s*[°º]\s*"
    r"(?:(\d+(?:[.,]\d+)?)\s*['′’`]\s*)?"
    r"(?:(\d+(?:[.,]\d+)?)\s*(?:\"|″|”|''|“)\s*)?"
    r"([NSEW])?", re.I)
_NUM = re.compile(r"-?\d+(?:[.,]\d+)?")


def _f(s):
    return float(s.replace(",", ".")) if s else 0.0


def parse_point(text):
    """Zwraca (szer., dł.) w stopniach z zapisu dziesiętnego lub stopnie/minuty/sekundy."""
    t = text.strip()
    if "°" in t or "º" in t:
        found = []
        for m in _DMS.finditer(t):
            if not m.group(2):
                continue
            val = _f(m.group(2)) + _f(m.group(3)) / 60 + _f(m.group(4)) / 3600
            hemi = (m.group(1) or m.group(5) or "").upper()
            if hemi in ("S", "W"):
                val = -val
            found.append((val, hemi))
        if len(found) != 2:
            raise ValueError("nie rozpoznano dwóch współrzędnych w stopniach/minutach/sekundach")
        (a, ha), (b, hb) = found
        if ha in ("E", "W") or hb in ("N", "S"):
            a, b = b, a
        lat, lon = a, b
    else:
        nums = _NUM.findall(t)
        if len(nums) != 2:
            raise ValueError("podaj dwie liczby: szerokość i długość geograficzną")
        lat, lon = _f(nums[0]), _f(nums[1])
    # zakresy szerokości i długości dla Polski się nie pokrywają, więc odwrotną kolejność da się wykryć
    if PL_LAT[0] <= lon <= PL_LAT[1] and PL_LON[0] <= lat <= PL_LON[1]:
        lat, lon = lon, lat
    if not (PL_LAT[0] <= lat <= PL_LAT[1] and PL_LON[0] <= lon <= PL_LON[1]):
        raise ValueError(f"punkt {lat:.4f}, {lon:.4f} leży poza Polską (dane GUGiK, GDOŚ i LP obejmują tylko Polskę)")
    return lat, lon


def parse_scale(text):
    """'25000', '1:25 000', '25k', '1:25k' -> 25000."""
    t = text.strip().lower().replace(" ", "").replace(" ", "")
    if ":" in t:
        t = t.split(":", 1)[1]
    mult = 1000 if t.endswith("k") else 1
    t = t.rstrip("k").replace(",", ".")
    value = float(t) * mult
    if not 1000 <= value <= 2000000:
        raise ValueError("skala poza zakresem 1:1 000 – 1:2 000 000")
    return int(round(value))


def slugify(text):
    t = text.strip().replace("ł", "l").replace("Ł", "L")
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode()
    t = re.sub(r"[^A-Za-z0-9]+", "-", t).strip("-").lower()
    return t or "obszar"


def fmt_scale(scale):
    return "1:" + f"{scale:,}".replace(",", " ")


# --- układy współrzędnych ----------------------------------------------------------------------

def _transform(src, dst):
    a, b = osr.SpatialReference(), osr.SpatialReference()
    a.ImportFromEPSG(src)
    b.ImportFromEPSG(dst)
    for s in (a, b):
        s.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    return osr.CoordinateTransformation(a, b)


def ll_box_to_2180(p1, p2):
    """Prostokąt z dwóch narożników (szer., dł.) -> obejmujący go prostokąt w PL-1992."""
    tr = _transform(4326, 2180)
    lats, lons = (p1[0], p2[0]), (p1[1], p2[1])
    pts = [tr.TransformPoint(lon, lat)[:2] for lat in lats for lon in lons]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return (min(xs), min(ys), max(xs), max(ys))


def box_2180_to_ll(box):
    """Prostokąt w PL-1992 -> obejmujący go prostokąt (płd., zach., płn., wsch.) w stopniach."""
    tr = _transform(2180, 4326)
    pts = [tr.TransformPoint(x, y)[:2] for x in (box[0], box[2]) for y in (box[1], box[3])]
    lons, lats = [p[0] for p in pts], [p[1] for p in pts]
    return (min(lats), min(lons), max(lats), max(lons))


def grow(box, d):
    return (box[0] - d, box[1] - d, box[2] + d, box[3] + d)


def union(boxes):
    return (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))


def size_km(box):
    return (box[2] - box[0]) / 1000, (box[3] - box[1]) / 1000


# --- arkusze -----------------------------------------------------------------------------------

@dataclass
class Sheet:
    paper: str
    orientation: str          # landscape | portrait
    scale: int
    extent: tuple             # zasięg ramki mapy w PL-1992
    margin: float
    kind: str                 # single | tile
    set_nr: int = 0
    row: int = 0
    col: int = 0
    rows: int = 1
    cols: int = 1

    @property
    def size(self):
        w, h = PAPER[self.paper]
        return (w, h) if self.orientation == "landscape" else (h, w)

    @property
    def nr(self):
        return self.row * self.cols + self.col + 1

    @property
    def count(self):
        return self.rows * self.cols


@dataclass
class TileSet:
    paper: str
    orientation: str
    scale: int
    rows: int
    cols: int
    sheets: list = field(default_factory=list)

    @property
    def coverage(self):
        return union([s.extent for s in self.sheets])


def _nice_scale_for(needed):
    for s in NICE_SCALES:
        if s >= needed:
            return s
    return NICE_SCALES[-1]


def _centered(center, w_mm, h_mm, scale):
    k = scale / 1000
    return (center[0] - w_mm * k / 2, center[1] - h_mm * k / 2, center[0] + w_mm * k / 2, center[1] + h_mm * k / 2)


def plan_single(paper, box):
    """Jeden arkusz z całym obszarem: orientacja i najmniejsza typowa skala, w której obszar się mieści."""
    center = ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
    bw, bh = box[2] - box[0], box[3] - box[1]
    best = None
    for orientation in ("landscape", "portrait"):
        w, h = PAPER[paper] if orientation == "landscape" else PAPER[paper][::-1]
        mw, mh = w - 2 * SINGLE_MARGIN, h - 2 * SINGLE_MARGIN
        scale = _nice_scale_for(max(bw / mw, bh / mh) * 1000)
        if best is None or scale < best[0]:
            best = (scale, orientation, mw, mh)
    scale, orientation, mw, mh = best
    return Sheet(paper, orientation, scale, _centered(center, mw, mh, scale), SINGLE_MARGIN, "single")


def plan_tiles(paper, scale, box, set_nr):
    """Komplet arkuszy do sklejenia w zadanej skali: orientacja z mniejszą liczbą kartek, siatka na środku obszaru."""
    center = ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
    bw, bh = box[2] - box[0], box[3] - box[1]
    k = scale / 1000
    best = None
    for orientation in ("landscape", "portrait"):
        w, h = PAPER[paper] if orientation == "landscape" else PAPER[paper][::-1]
        mw, mh = w - 2 * TILE_MARGIN, h - 2 * TILE_MARGIN
        step_x, step_y = (mw - TILE_OVERLAP) * k, (mh - TILE_OVERLAP) * k
        cols = 1 + max(0, math.ceil((bw - mw * k) / step_x - 1e-9))
        rows = 1 + max(0, math.ceil((bh - mh * k) / step_y - 1e-9))
        cover = (mw * k + (cols - 1) * step_x) * (mh * k + (rows - 1) * step_y)
        key = (rows * cols, cover)
        if best is None or key < best[0]:
            best = (key, orientation, rows, cols, mw, mh, step_x, step_y)
    _, orientation, rows, cols, mw, mh, step_x, step_y = best
    west = center[0] - (mw * k + (cols - 1) * step_x) / 2
    north = center[1] + (mh * k + (rows - 1) * step_y) / 2
    ts = TileSet(paper, orientation, scale, rows, cols)
    for row in range(rows):
        for col in range(cols):
            x0 = west + col * step_x
            y1 = north - row * step_y
            ts.sheets.append(Sheet(paper, orientation, scale, (x0, y1 - mh * k, x0 + mw * k, y1), TILE_MARGIN,
                                   "tile", set_nr, row, col, rows, cols))
    return ts


@dataclass
class Obraz:
    """Obraz mapy (PNG/GeoTIFF) z całym obszarem w zadanej skali, bez marginesów; parts – części po podziale."""
    scale: int
    dpi: int
    extent: tuple             # zasięg w PL-1992, dokładnie width × height pikseli
    width: int                # px
    height: int
    row: int = 0
    col: int = 0
    rows: int = 1
    cols: int = 1
    parts: list = field(default_factory=list)
    paper = None              # wydruki traktują obraz jak arkusz; legenda w pełnej wielkości jak poza A4

    @property
    def px_m(self):
        return self.scale * 0.0254 / self.dpi

    @property
    def size(self):
        """Wymiary w mm na papierze w skali obrazu."""
        return self.width * 25.4 / self.dpi, self.height * 25.4 / self.dpi

    @property
    def mpx(self):
        return self.width * self.height / 1e6


OBRAZ_CZESC_PX = 10000
# Qt5 nie utworzy obrazu, który zajmuje więcej niż 2^31 bajtów (4 bajty na piksel)
OBRAZ_MAX_PX = (2 ** 31 - 1) // 4


def plan_image(scale, dpi, box, podziel):
    """Obraz z całym obszarem; zasięg zaokrąglony do pełnych pikseli, żeby georeferencja była dokładna.
    Obraz za duży na jeden plik jest dzielony zawsze."""
    px = scale * 0.0254 / dpi
    w, h = math.ceil((box[2] - box[0]) / px), math.ceil((box[3] - box[1]) / px)
    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    split = podziel or w * h > OBRAZ_MAX_PX
    cols = math.ceil(w / OBRAZ_CZESC_PX) if split else 1
    rows = math.ceil(h / OBRAZ_CZESC_PX) if split else 1
    img = Obraz(scale, dpi, (cx - w * px / 2, cy - h * px / 2, cx + w * px / 2, cy + h * px / 2), w, h,
                rows=rows, cols=cols)
    # granice części w pełnych pikselach – części stykają się bez szczeliny
    xs = [round(i * w / cols) for i in range(cols + 1)]
    ys = [round(i * h / rows) for i in range(rows + 1)]
    x0, y1 = img.extent[0], img.extent[3]
    for r in range(rows):
        for c in range(cols):
            img.parts.append(Obraz(scale, dpi, (x0 + xs[c] * px, y1 - ys[r + 1] * px, x0 + xs[c + 1] * px,
                                                y1 - ys[r] * px),
                                   xs[c + 1] - xs[c], ys[r + 1] - ys[r], r, c, rows, cols))
    return img


def scalebar_segment(scale, max_len_mm):
    """Długość segmentu podziałki [km], tak aby 4 segmenty + 1 lewy zmieściły się w max_len_mm."""
    for km in (50, 25, 20, 10, 5, 2.5, 2, 1, 0.5, 0.25, 0.2, 0.1):
        if 5 * km * 1e6 / scale <= max_len_mm:
            return km
    return 0.1
