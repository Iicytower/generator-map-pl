"""Układy wydruku i eksport PDF dla zaplanowanych arkuszy."""
import math
import os
import sys

from qgis.core import (
    QgsPrintLayout, QgsLayoutItemPage, QgsLayoutItemMap, QgsLayoutItemLabel, QgsLayoutItemScaleBar,
    QgsLayoutItemShape, QgsLayoutItemPolyline, QgsLayoutItemMapGrid, QgsLayoutPoint, QgsLayoutSize,
    QgsLayoutExporter, QgsLayoutMeasurement, QgsBasicNumericFormat, QgsScaleBarSettings, QgsUnitTypes,
    QgsRectangle, QgsTextFormat, QgsFillSymbol, QgsLineSymbol, QgsLayoutItemLegend, QgsLegendStyle,
    QgsLegendRenderer, QgsMapSettings, QgsMapHitTest, QgsMapLayerType, QgsMapLayerLegendUtils,
    QgsLayerTreeModelLegendNode, QgsCoordinateReferenceSystem, QgsAbstractLayoutIterator,
)
from qgis.PyQt.QtCore import QSize
from qgis.PyQt.QtCore import Qt, QPointF
from qgis.PyQt.QtGui import QColor, QFont, QFontMetricsF, QPolygonF
from osgeo import gdal, osr

from geo import (LEGENDA_KARTKA, LEGENDA_KARTKA_MARGIN, LEGENDA_KARTKA_PAPER, PAPER, TILE_OVERLAP, fmt_scale,
                 scalebar_segment)
from podklady import WARSTWY as BASEMAPS, pasuje

# duże formaty w niższej rozdzielczości, inaczej rastrowanie mapy zajmuje kilka GB pamięci
DPI_CAP = {300: {"A0": 200, "A1": 250}, 600: {"A0": 300, "A1": 400}}


def sheet_dpi(sheet, basemap, dpi):
    d = min(dpi, DPI_CAP[dpi].get(sheet.paper, dpi))
    if basemap.m_px:
        # ponad rozdzielczość kopii w magazynie podkład i tak nie zyska szczegółów, a plik puchnie
        native = sheet.scale * 0.0254 / basemap.m_px
        d = min(d, max(300, 50 * math.ceil(native / 50)))
    return d


def font(size, bold=False):
    f = QFont("Noto Sans")
    f.setPointSizeF(size)
    f.setBold(bold)
    return f


def text_format(size, bold=False, color="#202020"):
    fmt = QgsTextFormat()
    fmt.setFont(font(size, bold))
    fmt.setSize(size)
    fmt.setColor(QColor(color))
    return fmt


def map_layers(proj, basemap):
    """Warstwy widoczne w projekcie, z podkładem o nazwie basemap (None: bez podkładu) w miejscu podkładów."""
    layers = []
    for node in proj.layerTreeRoot().findLayers():
        lyr = node.layer()
        if lyr.name() in BASEMAPS:
            if lyr.name() == basemap:
                layers.append(lyr)
        elif node.isVisible():
            layers.append(lyr)
    return layers


def fit_size(text, width, size, smallest=3.5):
    """Wielkość pisma [pt] nie większa niż size, przy której jednowierszowy tekst mieści się w width [mm]."""
    f = font(size)
    f.setPixelSize(100)
    # szerokość przy piśmie o wysokości 100 px przeliczona na mm dla wielkości 1 pt (1 pt = 0,3528 mm)
    per_pt = QFontMetricsF(f).horizontalAdvance(text) / 100 * 0.3528
    return max(smallest, min(size, width / per_pt * 0.97)) if per_pt else size


def text_width(text, size):
    """Szerokość jednowierszowego tekstu [mm] przy piśmie size [pt]."""
    f = font(size)
    f.setPixelSize(100)
    return QFontMetricsF(f).horizontalAdvance(text) / 100 * 0.3528 * size


def add_label(layout, text, x, y, w, h, fmt, valign=Qt.AlignTop):
    item = QgsLayoutItemLabel(layout)
    item.setText(text)
    item.setTextFormat(fmt)
    item.setVAlign(valign)
    item.attemptMove(QgsLayoutPoint(x, y))
    item.attemptResize(QgsLayoutSize(w, h))
    layout.addLayoutItem(item)
    return item


def add_box(layout, x, y, w, h, alpha=215):
    shape = QgsLayoutItemShape(layout)
    shape.setShapeType(QgsLayoutItemShape.Rectangle)
    shape.setSymbol(QgsFillSymbol.createSimple({"color": f"255,255,255,{alpha}", "outline_style": "no"}))
    shape.setCornerRadius(QgsLayoutMeasurement(1.5))
    shape.attemptMove(QgsLayoutPoint(x, y))
    shape.attemptResize(QgsLayoutSize(w, h))
    layout.addLayoutItem(shape)
    return shape


def add_tick(layout, x1, y1, x2, y2):
    line = QgsLayoutItemPolyline(QPolygonF([QPointF(x1, y1), QPointF(x2, y2)]), layout)
    line.setSymbol(QgsLineSymbol.createSimple({"line_color": "0,0,0,255", "line_width": "0.3"}))
    layout.addLayoutItem(line)


def add_grid(mp, scale):
    km = next(k for k in (0.5, 1, 2, 5, 10, 20, 50) if k * 1e6 / scale >= 18)
    grid = QgsLayoutItemMapGrid("Siatka km", mp)
    grid.setIntervalX(km * 1000)
    grid.setIntervalY(km * 1000)
    grid.setStyle(QgsLayoutItemMapGrid.Solid)
    grid.setLineSymbol(QgsLineSymbol.createSimple({"line_color": "60,60,60,140", "line_width": "0.15"}))
    grid.setAnnotationEnabled(True)
    grid.setAnnotationFormat(QgsLayoutItemMapGrid.CustomFormat)
    grid.setAnnotationExpression("format_number(@grid_number / 1000, 0)")
    grid.setAnnotationTextFormat(text_format(6, bold=True, color="#303030"))
    for side in (QgsLayoutItemMapGrid.Left, QgsLayoutItemMapGrid.Right, QgsLayoutItemMapGrid.Top,
                 QgsLayoutItemMapGrid.Bottom):
        grid.setAnnotationPosition(QgsLayoutItemMapGrid.InsideMapFrame, side)
        grid.setAnnotationDirection(QgsLayoutItemMapGrid.Horizontal, side)
    mp.grids().addGrid(grid)


def add_graticule(mp, scale, czarno_biale=False):
    """Siatka kartograficzna: południki i równoleżniki co pełne minuty, opisy w stopniach i minutach."""
    minutes = next((m for m in (1, 2, 5, 10, 15, 30) if m * 1852 * 1000 / scale >= 35), 60)
    grid = QgsLayoutItemMapGrid("Siatka kartograficzna", mp)
    grid.setCrs(QgsCoordinateReferenceSystem("EPSG:4326"))
    grid.setIntervalX(minutes / 60)
    grid.setIntervalY(minutes / 60)
    grid.setStyle(QgsLayoutItemMapGrid.Solid)
    if czarno_biale:
        # bez koloru siatkę kartograficzną odróżnia od kilometrowej tylko przerywana linia
        grid.setLineSymbol(QgsLineSymbol.createSimple({"line_color": "60,60,60,150", "line_width": "0.15",
                                                       "line_style": "dash"}))
    else:
        grid.setLineSymbol(QgsLineSymbol.createSimple({"line_color": "30,60,150,150", "line_width": "0.15"}))
    grid.setAnnotationEnabled(True)
    grid.setAnnotationFormat(QgsLayoutItemMapGrid.DegreeMinute)
    grid.setAnnotationPrecision(0)
    grid.setAnnotationTextFormat(text_format(6, bold=True, color="#303030" if czarno_biale else "#1e3c96"))
    for side in (QgsLayoutItemMapGrid.Left, QgsLayoutItemMapGrid.Right, QgsLayoutItemMapGrid.Top,
                 QgsLayoutItemMapGrid.Bottom):
        grid.setAnnotationPosition(QgsLayoutItemMapGrid.InsideMapFrame, side)
        grid.setAnnotationDirection(QgsLayoutItemMapGrid.Horizontal, side)
        # opisy siatki kilometrowej są przy wszystkich liniach; południki opisane tylko u góry i u dołu,
        # równoleżniki po bokach, żeby oba rodzaje opisów się nie mieszały
        grid.setAnnotationDisplay(QgsLayoutItemMapGrid.LongitudeOnly
                                  if side in (QgsLayoutItemMapGrid.Top, QgsLayoutItemMapGrid.Bottom)
                                  else QgsLayoutItemMapGrid.LatitudeOnly, side)
    mp.grids().addGrid(grid)


def scale_size(scale, map_w):
    km_seg = scalebar_segment(scale, min(90, 0.35 * map_w))
    return km_seg, 5 * km_seg * 1e6 / scale + 20, 20


def add_scale(layout, mp, scale, map_w, corner, pad_x=3, pad_y=3):
    """Skala liczbowa i liniowa na białym półprzezroczystym tle w rogu mapy."""
    _, box_w, box_h = scale_size(scale, map_w)
    cx, cy, hside, vside = corner
    bx = cx + pad_x if hside == "left" else cx - pad_x - box_w
    by = cy + pad_y if vside == "top" else cy - pad_y - box_h
    add_box(layout, bx, by, box_w, box_h)
    add_scale_items(layout, mp, scale, map_w, bx, by)


def add_scale_items(layout, mp, scale, map_w, bx, by):
    km_seg, _, _ = scale_size(scale, map_w)

    num_fmt = QgsBasicNumericFormat()
    num_fmt.setShowThousandsSeparator(True)
    num_fmt.setThousandsSeparator(" ")
    num_fmt.setNumberDecimalPlaces(0)
    numeric = QgsLayoutItemScaleBar(layout)
    numeric.setStyle("Numeric")
    numeric.setLinkedMap(mp)
    numeric.setNumericFormat(num_fmt)
    numeric.setTextFormat(text_format(11, bold=True))
    numeric.attemptMove(QgsLayoutPoint(bx + 3, by + 1.5))
    layout.addLayoutItem(numeric)

    # bez własnego formatu liczb i bez setMapUnitsPerScaleBarUnit – inaczej etykiety wychodzą zerowe lub /1000
    bar = QgsLayoutItemScaleBar(layout)
    bar.setStyle("Single Box")
    bar.setLinkedMap(mp)
    bar.setUnits(QgsUnitTypes.DistanceKilometers)
    bar.setUnitLabel("km")
    bar.setSegmentSizeMode(QgsScaleBarSettings.SegmentSizeFixed)
    bar.setUnitsPerSegment(km_seg)
    bar.setNumberOfSegments(4)
    bar.setNumberOfSegmentsLeft(1)
    bar.setHeight(2)
    bar.setTextFormat(text_format(7.5))
    bar.attemptMove(QgsLayoutPoint(bx + 1, by + 9.5))
    layout.addLayoutItem(bar)
    for item in (numeric, bar):
        item.update()


LEGEND_STYLES = [(QgsLegendStyle.Title, 9, True), (QgsLegendStyle.Subgroup, 6.5, True),
                 (QgsLegendStyle.SymbolLabel, 6.5, False)]


def legend_item(layout, proj, layers, extent, scale, k=1.0):
    """Legenda warstw wektorowych ograniczona do symboli, które faktycznie występują w zasięgu i skali arkusza.
    k: mnożnik wielkości pisma i symboli."""
    ms = QgsMapSettings()
    ms.setDestinationCrs(proj.crs())
    ms.setLayers(layers)
    ms.setExtent(QgsRectangle(*extent))
    # 1 px = 1 mm papieru: zasięg w tej rozdzielczości daje skalę arkusza (ważne dla warstw zależnych od skali)
    ms.setOutputDpi(25.4)
    ms.setOutputSize(QSize(round((extent[2] - extent[0]) * 1000 / scale), round((extent[3] - extent[1]) * 1000 / scale)))
    hit = QgsMapHitTest(ms)
    hit.run()

    leg = QgsLayoutItemLegend(layout)
    leg.setTitle("Legenda")
    leg.setAutoUpdateModel(False)
    model = leg.model()
    root = model.rootGroup()
    root.clear()
    for lyr in layers:
        if lyr.type() != QgsMapLayerType.VectorLayer:
            continue
        node = root.addLayer(lyr)
        visible = [i for i, n in enumerate(model.layerOriginalLegendNodes(node))
                   if hit.legendKeyVisible(n.data(QgsLayerTreeModelLegendNode.RuleKeyRole), lyr)]
        if not visible:
            root.removeChildNode(node)
            continue
        QgsMapLayerLegendUtils.setLegendNodeOrder(node, visible)
        model.refreshLayerLegend(node)
    for style, size, bold in LEGEND_STYLES:
        st = leg.rstyle(style)
        if hasattr(st, "setTextFormat"):
            st.setTextFormat(text_format(size * k, bold))
        else:
            st.setFont(font(size * k, bold))
    leg.rstyle(QgsLegendStyle.Title).setMargin(QgsLegendStyle.Bottom, 2 * k)
    leg.rstyle(QgsLegendStyle.Subgroup).setMargin(QgsLegendStyle.Top, 2 * k)
    # wzór szlaku (kreska + przerwa do ok. 5,6 mm) musi się zmieścić w próbce co najmniej raz
    leg.setSymbolWidth(10 * k)
    leg.setSymbolHeight(3.5 * k)
    leg.setBoxSpace(0)
    leg.setBackgroundEnabled(False)
    leg.setFrameEnabled(False)
    layout.addLayoutItem(leg)
    return leg


def legend_fit(leg, columns):
    leg.setColumnCount(columns)
    leg.setSplitLayer(columns > 1)
    # adjustBoxSize() nic nie robi, dopóki legenda nie zostanie raz narysowana – rozmiar liczony wprost
    size = QgsLegendRenderer(leg.model(), leg.legendSettings()).minimumSize()
    leg.attemptResize(QgsLayoutSize(size.width(), size.height()))
    return size.width(), size.height()


def add_legend(layout, proj, mp, layers, sheet, map_w, map_h, corner, bottom_gap):
    """Legenda ze skalą pod spodem na wspólnym półprzezroczystym tle, w wybranym rogu mapy."""
    box = add_box(layout, 0, 0, 1, 1, alpha=180)  # tło dodane przed legendą i skalą leży pod nimi
    # na A4 legenda w pełnej wielkości zasłaniała dużą część mapy
    k = 0.75 if sheet.paper == "A4" else 1.0
    leg = legend_item(layout, proj, layers, sheet.extent, sheet.scale, k)
    lw, lh = legend_fit(leg, 1)
    # próg też razy k: inaczej mniejsza legenda przechodzi na jedną wysoką kolumnę i zasłania tyle samo
    if lh > 0.6 * k * map_h:
        lw, lh = legend_fit(leg, 2)
    map_w *= k  # krótsza podziałka liniowa
    _, sw, sh = scale_size(sheet.scale, map_w)
    pad = 2.5
    box_w, box_h = max(lw + 2 * pad, sw), lh + sh + 2 * pad
    cx, cy, hside, vside = corner
    bx = cx + 3 if hside == "left" else cx - 3 - box_w
    by = cy + 3 if vside == "top" else cy - bottom_gap - box_h
    box.attemptMove(QgsLayoutPoint(bx, by))
    box.attemptResize(QgsLayoutSize(box_w, box_h))
    leg.attemptMove(QgsLayoutPoint(bx + pad, by + pad))
    add_scale_items(layout, mp, sheet.scale, map_w, bx, by + pad + lh)


def build_layout(proj, sheet, name, area_name, basemap, attribution, grid, grid_geo, legenda, czarno_biale=False):
    W, H = sheet.size
    m = sheet.margin
    layout = QgsPrintLayout(proj)
    layout.initializeDefaults()
    layout.setName(name)
    layout.pageCollection().page(0).setPageSize(
        sheet.paper, QgsLayoutItemPage.Landscape if sheet.orientation == "landscape" else QgsLayoutItemPage.Portrait)

    mw, mh = W - 2 * m, H - 2 * m
    mp = QgsLayoutItemMap(layout)
    layers = map_layers(proj, basemap)
    mp.setLayers(layers)
    mp.setKeepLayerSet(True)
    mp.attemptMove(QgsLayoutPoint(m, m))
    mp.attemptResize(QgsLayoutSize(mw, mh))
    mp.setCrs(proj.crs())
    mp.setExtent(QgsRectangle(*sheet.extent))
    mp.setScale(sheet.scale)
    mp.setFrameEnabled(True)
    mp.setFrameStrokeWidth(QgsLayoutMeasurement(0.25))
    layout.addLayoutItem(mp)
    if grid:
        add_grid(mp, sheet.scale)
    if grid_geo:
        add_graticule(mp, sheet.scale, czarno_biale)

    small = sheet.paper == "A4" or (sheet.paper == "A3" and sheet.orientation == "portrait")
    if sheet.kind == "single":
        if legenda and legenda != LEGENDA_KARTKA:
            corner = (m if legenda[0] == "l" else W - m, m if legenda[1] == "g" else H - m,
                      "left" if legenda[0] == "l" else "right", "top" if legenda[1] == "g" else "bottom")
            # w dolnych rogach nad paskiem z opisem źródeł
            add_legend(layout, proj, mp, layers, sheet, mw, mh, corner, bottom_gap=3)
        else:
            add_scale(layout, mp, sheet.scale, mw, (W - m, H - m, "right", "bottom"))
        add_label(layout, attribution, m, H - m + 0.8, mw, m - 1.2,
                  text_format(fit_size(attribution, mw, 5.5), color="#404040"))
        return layout

    # arkusz z kompletu: podziałka w rogu od zewnętrznej krawędzi, a od strony zakładki odsunięta poza nią
    left, top = sheet.col < sheet.cols / 2, sheet.row < sheet.rows / 2
    outer_x = sheet.col == 0 if left else sheet.col == sheet.cols - 1
    outer_y = sheet.row == 0 if top else sheet.row == sheet.rows - 1
    corner = (m if left else W - m, m if top else H - m, "left" if left else "right", "top" if top else "bottom")
    add_scale(layout, mp, sheet.scale, mw, corner,
              pad_x=3 if outer_x else 3 + TILE_OVERLAP, pad_y=3 if outer_y else 3 + TILE_OVERLAP)

    where = f"rząd {sheet.row + 1}, kolumna {sheet.col + 1}"
    header = (f"{area_name} · {fmt_scale(sheet.scale)} · arkusz {sheet.nr} z {sheet.count} ({where}) · "
              + ("zakładka 1 cm, granica oznaczona kreskami" if small else
                 "zakładka 1 cm z sąsiednimi arkuszami, granica zakładki oznaczona kreskami na marginesie"))
    add_label(layout, header, m, 2.5, mw, 6, text_format(6.5 if small else 8, color="#303030"))
    add_label(layout, attribution, m, H - m + 2, mw, m - 2.5,
              text_format(fit_size(attribution, mw, 4.5 if small else 6), color="#505050"))

    ov = TILE_OVERLAP
    xs = ([m + ov] if sheet.col > 0 else []) + ([W - m - ov] if sheet.col < sheet.cols - 1 else [])
    ys = ([m + ov] if sheet.row > 0 else []) + ([H - m - ov] if sheet.row < sheet.rows - 1 else [])
    for ox in xs:
        for y1, y2 in ((m - 6, m - 0.5), (H - m + 0.5, H - m + 6)):
            add_tick(layout, ox, y1, ox, y2)
    for oy in ys:
        for x1, x2 in ((m - 6, m - 0.5), (W - m + 0.5, W - m + 6)):
            add_tick(layout, x1, oy, x2, oy)
    return layout


def build_image_layout(proj, img, whole, name, basemap, attribution, grid, grid_geo, legenda, czarno_biale=False):
    """Obraz (albo jego część) bez marginesów: mapa na całej stronie, legenda albo skala w rogu i opis źródeł
    na półprzezroczystym tle u dołu. Przy podziale każdy z tych elementów jest tylko na części w swoim rogu."""
    W, H = img.size
    layout = QgsPrintLayout(proj)
    layout.initializeDefaults()
    layout.setName(name)
    layout.pageCollection().page(0).setPageSize(QgsLayoutSize(W, H))

    mp = QgsLayoutItemMap(layout)
    layers = map_layers(proj, basemap)
    mp.setLayers(layers)
    mp.setKeepLayerSet(True)
    mp.attemptMove(QgsLayoutPoint(0, 0))
    mp.attemptResize(QgsLayoutSize(W, H))
    mp.setCrs(proj.crs())
    mp.setExtent(QgsRectangle(*img.extent))
    mp.setFrameEnabled(False)
    layout.addLayoutItem(mp)
    if grid:
        add_grid(mp, img.scale)
    if grid_geo:
        add_graticule(mp, img.scale, czarno_biale)

    # przy podziale opis źródeł tylko na lewej dolnej części, a skala na prawej dolnej (albo w legendzie),
    # żeby po złożeniu części nie było ich na łączeniach
    bottom = img.row == img.rows - 1
    strip = 3.4
    if bottom and img.col == 0:
        size = fit_size(attribution, W - 4, 5.5)
        add_box(layout, 0, H - strip, min(W, text_width(attribution, size) + 3), strip, alpha=200)
        add_label(layout, attribution, 1.5, H - strip, W - 3, strip, text_format(size, color="#404040"),
                  valign=Qt.AlignVCenter)

    corner_legend = legenda and legenda != LEGENDA_KARTKA
    if corner_legend and img.col == (0 if legenda[0] == "l" else img.cols - 1) and \
            img.row == (0 if legenda[1] == "g" else img.rows - 1):
        corner = (0 if legenda[0] == "l" else W, 0 if legenda[1] == "g" else H,
                  "left" if legenda[0] == "l" else "right", "top" if legenda[1] == "g" else "bottom")
        # legenda pokazuje symbole z całego obrazu, także przy podziale na części
        add_legend(layout, proj, mp, layers, whole, W, H, corner, bottom_gap=strip + 2)
    elif not corner_legend and bottom and img.col == img.cols - 1:
        add_scale(layout, mp, img.scale, W, (W, H, "right", "bottom"), pad_y=strip + 2)
    return layout


def export_image(layout, img, base, formaty, dpi=None):
    """Eksport układu do base.png i/lub base.tif (bezstratnie). Z img (geo.Obraz) – z georeferencją w PL-1992
    (GeoTIFF: w pliku; PNG: plik .pgw i .png.aux.xml); bez img – zwykły PNG w rozdzielczości dpi.
    Zwraca listę zapisanych plików."""
    os.makedirs(os.path.dirname(base), exist_ok=True)
    png = base + ".png"
    s = QgsLayoutExporter.ImageExportSettings()
    s.dpi = img.dpi if img else dpi
    if img:
        s.imageSize = QSize(img.width, img.height)
    exporter = QgsLayoutExporter(layout)
    res = exporter.exportToImage(png, s)
    if res != QgsLayoutExporter.Success:
        error = exporter.errorMessage() if hasattr(exporter, "errorMessage") else ""
        # MemoryError: Qt nie przydzielił pamięci na obraz
        print(f"    ! eksport {png} nieudany: {res} {error}", file=sys.stderr)
        return []
    if not img:
        return [png]
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(2180)
    x0, y0, x1, y1 = img.extent
    px = img.px_m
    done = []
    if "tif" in formaty:
        tif = base + ".tif"
        try:
            ok = gdal.Translate(tif, png, format="GTiff", outputSRS=srs.ExportToWkt(), outputBounds=[x0, y1, x1, y0],
                                bandList=[1, 2, 3],  # bez kanału alfa – mapa jest nieprzezroczysta
                                creationOptions=["COMPRESS=DEFLATE", "PREDICTOR=2", "TILED=YES", "BIGTIFF=IF_SAFER"])
        except RuntimeError as e:
            ok = None
            print(f"    ! zapis {tif} nieudany: {e}", file=sys.stderr)
        if ok:
            ok = None  # zamknięcie pliku
            done.append(tif)
    if "png" in formaty:
        with open(base + ".pgw", "w") as f:
            f.write("\n".join(repr(v) for v in (px, 0.0, 0.0, -px, x0 + px / 2, y1 - px / 2)) + "\n")
        # układ współrzędnych w pliku pomocniczym GDAL (.png.aux.xml) – QGIS i inne programy GIS czytają go z .pgw
        ds = gdal.Open(png)
        ds.SetProjection(srs.ExportToWkt())
        ds = None
        done.append(png)
    else:
        os.remove(png)
    return done


def image_fname(slug, img, part=None):
    name = f"{slug}_obraz_1-{img.scale}"
    if part is not None and len(img.parts) > 1:
        name += f"_r{part.row + 1}k{part.col + 1}"
    return name


def liczba(n, jeden, kilka, wiele):
    if n == 1:
        return f"1 {jeden}"
    return f"{n} {kilka if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14) else wiele}"


def set_title(area_name, ts):
    n = ts.rows * ts.cols
    return (f"{area_name} · {fmt_scale(ts.scale)} · zestaw {ts.sheets[0].set_nr}: "
            f"{liczba(n, 'kartka', 'kartki', 'kartek')} ({liczba(ts.cols, 'kolumna', 'kolumny', 'kolumn')} × "
            f"{liczba(ts.rows, 'rząd', 'rzędy', 'rzędów')})")


def build_legend_sheet(proj, ts, name, area_name, attribution):
    """Osobna kartka z legendą zestawu w formacie jego kartek: symbole z wszystkich kartek, skala i źródła danych."""
    return build_legend_page(proj, name, set_title(area_name, ts), ts.coverage, ts.scale, attribution,
                             ts.paper, ts.orientation, ts.sheets[0].margin)


def build_legend_page(proj, name, title, extent, scale, attribution, paper=LEGENDA_KARTKA_PAPER,
                      orientation="portrait", m=LEGENDA_KARTKA_MARGIN):
    """Kartka z legendą symboli występujących w zasięgu extent, skalą i źródłami danych."""
    W, H = PAPER[paper] if orientation == "landscape" else PAPER[paper][::-1]
    layout = QgsPrintLayout(proj)
    layout.initializeDefaults()
    layout.setName(name)
    layout.pageCollection().page(0).setPageSize(
        paper, QgsLayoutItemPage.Landscape if orientation == "landscape" else QgsLayoutItemPage.Portrait)
    add_label(layout, title, m, m, W - 2 * m, 8, text_format(12, bold=True))
    mw = W - 2 * m
    _, sw, sh = scale_size(scale, mw)
    avail_h = H - 2 * m - 12 - sh - 10
    leg = legend_item(layout, proj, map_layers(proj, None), extent, scale)
    for cols in range(1, 7):
        lw, lh = legend_fit(leg, cols)
        if lh <= avail_h and lw <= mw:
            break
    leg.attemptMove(QgsLayoutPoint(m, m + 12))
    # skala liniowa potrzebuje mapy o skali zestawu; ramka mapy poza kartką nie trafia do PDF
    mp = QgsLayoutItemMap(layout)
    mp.setLayers([])
    mp.attemptMove(QgsLayoutPoint(W + 10, 0))
    mp.attemptResize(QgsLayoutSize(100, 100))
    mp.setCrs(proj.crs())
    mp.setExtent(QgsRectangle(*extent))
    mp.setScale(scale)
    layout.addLayoutItem(mp)
    add_scale_items(layout, mp, scale, mw, m, H - m - sh - 6)
    add_label(layout, attribution, m, H - m - 5, mw, 4, text_format(fit_size(attribution, mw, 6), color="#505050"))
    return layout


class Kolejka(QgsAbstractLayoutIterator):
    """Kilka układów (kartki zestawu, kartka z legendą) do jednego wielostronicowego PDF."""

    def __init__(self, layouts):
        super().__init__()
        self.layouts = layouts
        self.i = -1

    def count(self):
        return len(self.layouts)

    def beginRender(self):
        self.i = -1
        return True

    def endRender(self):
        return True

    def next(self):
        self.i += 1
        return self.i < len(self.layouts)

    def filePath(self, base, extension):
        return base

    def layout(self):
        return self.layouts[self.i]


def export(layouts, pdf, dpi):
    os.makedirs(os.path.dirname(pdf), exist_ok=True)
    s = QgsLayoutExporter.PdfExportSettings()
    s.dpi = dpi
    s.rasterizeWholeImage = False
    if len(layouts) == 1:
        exporter = QgsLayoutExporter(layouts[0])
        res = exporter.exportToPdf(pdf, s)
        # errorMessage() jest dopiero w nowszych QGIS 3.x
        error = exporter.errorMessage() if hasattr(exporter, "errorMessage") else ""
    else:
        res, error = QgsLayoutExporter.exportToPdf(Kolejka(layouts), pdf, s)
    # GDAL zostawia plik PAM po dopisaniu georeferencji; PDF go nie potrzebuje
    aux = pdf + ".aux.xml"
    if os.path.exists(aux):
        os.remove(aux)
    if res != QgsLayoutExporter.Success:
        print(f"    ! eksport {pdf} nieudany: {res} {error}", file=sys.stderr)
        return False
    return True


def set_fname(slug, ts):
    return f"{slug}_zestaw{ts.sheets[0].set_nr}_{ts.rows * ts.cols}x{ts.paper}_1-{ts.scale}"


def generuj(proj, plan, sets, out_dir, slug, area_name, grid, grid_geo, basemaps, dpi, legenda, czarno_biale=False,
            obrazy=(), obraz_formaty=("png",)):
    """plan: lista (nazwa pliku bez rozszerzenia, Sheet); sets: zestawy kartek; basemaps: lista (Podklad, opis
    źródeł na marginesie) – każdy to wariant wydruków; legenda: None, róg arkusza albo LEGENDA_KARTKA;
    czarno_biale: tylko do siatki kartograficznej i nazw plików – warstwy projektu są już w skali szarości.
    Każdy zestaw to jeden wielostronicowy PDF z kartką legendy na końcu (jeśli wybrano legendę); przy legendzie
    na osobnej kartce pojedynczy arkusz to PDF z kartką legendy jako drugą stroną.
    obrazy: geo.Obraz – każdy (albo każda jego część) to plik PNG/GeoTIFF; przy legendzie na osobnej kartce legenda
    obrazu to osobny plik PNG.
    Zwraca listę zapisanych plików."""
    lm = proj.layoutManager()
    for old in list(lm.printLayouts()):
        lm.removeLayout(old)
    kartka = legenda == LEGENDA_KARTKA
    jobs = []
    img_jobs = []   # (układ, geo.Obraz albo None dla legendy, ścieżka bez rozszerzenia, dpi)
    for basemap, attribution in basemaps:
        if basemap.warstwa and not proj.mapLayersByName(basemap.warstwa):
            print(f"    ! brak podkładu {basemap.warstwa} w projekcie – pomijam jego wydruki")
            continue
        skipped = [f for f, s in plan if s.kind == "single" and not pasuje(basemap, s.scale)]
        skipped += [set_fname(slug, ts) for ts in sets if not pasuje(basemap, ts.scale)]
        skipped += [image_fname(slug, o) for o in obrazy if not pasuje(basemap, o.scale)]
        if skipped:
            print(f"    {basemap.warstwa}: pomijam wydruki w skali mniejszej niż {fmt_scale(basemap.max_skala)} "
                  f"(podkład jest w nich prawie pusty): {', '.join(skipped)}")
        # osobna nazwa, żeby nie nadpisać kolorowych wydruków tego samego obszaru
        sfx = basemap.dopisek + ("_cz-b" if czarno_biale else "")

        def add(layout):
            lm.addLayout(layout)
            return layout

        def title(fname):
            return fname.replace("_", " ") + basemap.tytul + (" – czarno-biały" if czarno_biale else "")

        def path(fname):
            return os.path.join(out_dir, "wydruki", basemap.folder, f"{fname}{sfx}.pdf")

        def page(fname, sheet):
            return add(build_layout(proj, sheet, title(fname), area_name, basemap.warstwa, attribution, grid,
                                    grid_geo, legenda, czarno_biale))

        for fname, sheet in plan:
            if not pasuje(basemap, sheet.scale):
                continue
            if sheet.kind == "tile":
                continue  # cały zestaw trafia niżej do jednego PDF
            layouts = [page(fname, sheet)]
            if kartka:
                layouts.append(add(build_legend_page(
                    proj, title(fname) + " – legenda",
                    f"{area_name} · {fmt_scale(sheet.scale)} · arkusz {sheet.paper} – legenda",
                    sheet.extent, sheet.scale, attribution)))
            jobs.append((layouts, path(fname), sheet_dpi(sheet, basemap, dpi)))
        for ts in sets:
            fname = set_fname(slug, ts)
            if not pasuje(basemap, ts.scale):
                continue
            # wszystkie kartki zestawu w jednym wielostronicowym PDF, legenda (jeśli jest) na ostatniej stronie
            layouts = [page(f, s) for f, s in plan if s.kind == "tile" and s.set_nr == ts.sheets[0].set_nr]
            if kartka:
                layouts.append(add(build_legend_page(proj, title(fname) + " – legenda", set_title(area_name, ts),
                                                     ts.coverage, ts.scale, attribution)))
            elif legenda:
                layouts.append(add(build_legend_sheet(proj, ts, title(fname) + " – legenda", area_name, attribution)))
            jobs.append((layouts, path(fname), sheet_dpi(ts.sheets[0], basemap, dpi)))
        for o in obrazy:
            if not pasuje(basemap, o.scale):
                continue
            for part in o.parts:
                fname = image_fname(slug, o, part)
                img_jobs.append((add(build_image_layout(proj, part, o, title(fname), basemap.warstwa, attribution,
                                                        grid, grid_geo, legenda, czarno_biale)),
                                 part, path(fname)[:-4], o.dpi))
            if kartka:
                fname = image_fname(slug, o) + "_legenda"
                img_jobs.append((add(build_legend_page(
                    proj, title(fname), f"{area_name} · {fmt_scale(o.scale)} · obraz – legenda", o.extent, o.scale,
                    attribution)), None, path(fname)[:-4], o.dpi))
    proj.write()
    done = []
    n = len(jobs) + len(img_jobs)
    for i, (layouts, pdf, d) in enumerate(jobs, 1):
        pages = f", {liczba(len(layouts), 'strona', 'strony', 'stron')}" if len(layouts) > 1 else ""
        print(f"    [{i}/{n}] {os.path.relpath(pdf, out_dir)} ({d} dpi{pages})")
        if export(layouts, pdf, d):
            done.append(pdf)
    for i, (layout, img, base, d) in enumerate(img_jobs, len(jobs) + 1):
        what = f"{img.width} × {img.height} px" if img else f"{d} dpi"
        formats = obraz_formaty if img else ["png"]
        print(f"    [{i}/{n}] {os.path.relpath(base, out_dir)}.{'/'.join(formats)} ({what})")
        done += export_image(layout, img, base, formats, d)
    return done
