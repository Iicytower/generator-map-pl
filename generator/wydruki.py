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
    QgsLayerTreeModelLegendNode, QgsCoordinateReferenceSystem,
)
from qgis.PyQt.QtCore import QSize
from qgis.PyQt.QtCore import Qt, QPointF
from qgis.PyQt.QtGui import QColor, QFont, QPolygonF

from geo import TILE_OVERLAP, fmt_scale, scalebar_segment
from projekt import BASEMAPS, TOPO_NAME, TOPO10K_NAME

# duże formaty w niższej rozdzielczości, inaczej rastrowanie mapy zajmuje kilka GB pamięci
DPI_CAP = {300: {"A0": 200, "A1": 250}, 600: {"A0": 300, "A1": 400}}
TOPO10K_M_PER_PX = 2.6458


def sheet_dpi(sheet, basemap, dpi):
    d = min(dpi, DPI_CAP[dpi].get(sheet.paper, dpi))
    if basemap == TOPO10K_NAME:
        # ponad rozdzielczość kopii 1:10 000 podkład i tak nie zyska szczegółów, a plik puchnie
        native = sheet.scale * 0.0254 / TOPO10K_M_PER_PX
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
    """Warstwy widoczne w projekcie, z podkładem GUGiK podmienionym na wskazany."""
    base = proj.mapLayersByName(basemap)[0]
    layers = []
    for node in proj.layerTreeRoot().findLayers():
        lyr = node.layer()
        if lyr.name() in BASEMAPS:
            if lyr.name() == TOPO_NAME:
                layers.append(base)
        elif node.isVisible():
            layers.append(lyr)
    return layers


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
    grid.setAnnotationTextFormat(text_format(6, color="#303030"))
    for side in (QgsLayoutItemMapGrid.Left, QgsLayoutItemMapGrid.Right, QgsLayoutItemMapGrid.Top,
                 QgsLayoutItemMapGrid.Bottom):
        grid.setAnnotationPosition(QgsLayoutItemMapGrid.InsideMapFrame, side)
        grid.setAnnotationDirection(QgsLayoutItemMapGrid.Horizontal, side)
    mp.grids().addGrid(grid)


def add_graticule(mp, scale):
    """Siatka kartograficzna: południki i równoleżniki co pełne minuty, opisy w stopniach i minutach."""
    minutes = next((m for m in (1, 2, 5, 10, 15, 30) if m * 1852 * 1000 / scale >= 35), 60)
    grid = QgsLayoutItemMapGrid("Siatka kartograficzna", mp)
    grid.setCrs(QgsCoordinateReferenceSystem("EPSG:4326"))
    grid.setIntervalX(minutes / 60)
    grid.setIntervalY(minutes / 60)
    grid.setStyle(QgsLayoutItemMapGrid.Solid)
    grid.setLineSymbol(QgsLineSymbol.createSimple({"line_color": "30,60,150,150", "line_width": "0.15"}))
    grid.setAnnotationEnabled(True)
    grid.setAnnotationFormat(QgsLayoutItemMapGrid.DegreeMinute)
    grid.setAnnotationPrecision(0)
    grid.setAnnotationTextFormat(text_format(6, color="#1e3c96"))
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


def legend_item(layout, proj, layers, extent, scale):
    """Legenda warstw wektorowych ograniczona do symboli, które faktycznie występują w zasięgu i skali arkusza."""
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
            st.setTextFormat(text_format(size, bold))
        else:
            st.setFont(font(size, bold))
    leg.rstyle(QgsLegendStyle.Title).setMargin(QgsLegendStyle.Bottom, 2)
    leg.rstyle(QgsLegendStyle.Subgroup).setMargin(QgsLegendStyle.Top, 2)
    leg.setSymbolWidth(6)
    leg.setSymbolHeight(3.5)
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
    leg = legend_item(layout, proj, layers, sheet.extent, sheet.scale)
    lw, lh = legend_fit(leg, 1)
    if lh > 0.6 * map_h:
        lw, lh = legend_fit(leg, 2)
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


def build_layout(proj, sheet, name, area_name, basemap, attribution, grid, grid_geo, legenda):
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
        add_graticule(mp, sheet.scale)

    small = sheet.paper == "A4" or (sheet.paper == "A3" and sheet.orientation == "portrait")
    if sheet.kind == "single":
        if legenda:
            corner = (m if legenda[0] == "l" else W - m, m if legenda[1] == "g" else H - m,
                      "left" if legenda[0] == "l" else "right", "top" if legenda[1] == "g" else "bottom")
            # w dolnych rogach nad paskiem z opisem źródeł
            add_legend(layout, proj, mp, layers, sheet, mw, mh, corner, bottom_gap=7)
        else:
            add_scale(layout, mp, sheet.scale, mw, (W - m, H - m, "right", "bottom"))
        att_w = min(mw - 8, 230)
        add_box(layout, m + 2, H - m - 6, att_w, 4)
        add_label(layout, attribution, m + 3, H - m - 5.8, att_w - 2, 3.6, text_format(5.5, color="#404040"))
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
    add_label(layout, attribution, m, H - m + 2, mw, m - 2.5, text_format(4.5 if small else 6, color="#505050"))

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


def liczba(n, jeden, kilka, wiele):
    if n == 1:
        return f"1 {jeden}"
    return f"{n} {kilka if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14) else wiele}"


def build_legend_sheet(proj, ts, name, area_name, attribution):
    """Osobna kartka z legendą zestawu: symbole występujące na wszystkich kartkach, skala i źródła danych."""
    first = ts.sheets[0]
    W, H = first.size
    m = first.margin
    layout = QgsPrintLayout(proj)
    layout.initializeDefaults()
    layout.setName(name)
    layout.pageCollection().page(0).setPageSize(
        ts.paper, QgsLayoutItemPage.Landscape if ts.orientation == "landscape" else QgsLayoutItemPage.Portrait)
    n = ts.rows * ts.cols
    add_label(layout, f"{area_name} · {fmt_scale(ts.scale)} · zestaw {first.set_nr}: "
                      f"{liczba(n, 'kartka', 'kartki', 'kartek')} ({liczba(ts.cols, 'kolumna', 'kolumny', 'kolumn')} × "
                      f"{liczba(ts.rows, 'rząd', 'rzędy', 'rzędów')})", m, m, W - 2 * m, 8, text_format(12, bold=True))
    mw = W - 2 * m
    _, sw, sh = scale_size(ts.scale, mw)
    avail_h = H - 2 * m - 12 - sh - 10
    leg = legend_item(layout, proj, map_layers(proj, TOPO_NAME), ts.coverage, ts.scale)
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
    mp.setExtent(QgsRectangle(*first.extent))
    mp.setScale(ts.scale)
    layout.addLayoutItem(mp)
    add_scale_items(layout, mp, ts.scale, mw, m, H - m - sh - 6)
    add_label(layout, attribution, m, H - m - 5, mw, 4, text_format(6, color="#505050"))
    return layout


def export(layout, pdf, png, dpi):
    os.makedirs(os.path.dirname(pdf), exist_ok=True)
    exporter = QgsLayoutExporter(layout)
    s = QgsLayoutExporter.PdfExportSettings()
    s.dpi = dpi
    s.rasterizeWholeImage = False
    res = exporter.exportToPdf(pdf, s)
    if res != QgsLayoutExporter.Success:
        print(f"    ! eksport {pdf} nieudany: {res} {exporter.errorMessage()}", file=sys.stderr)
        return False
    p = QgsLayoutExporter.ImageExportSettings()
    p.dpi = 60
    p.generateWorldFile = False
    exporter.exportToImage(png, p)
    return True


VARIANTS = [
    # (podkatalog, dopisek do pliku i nazwy układu, podkład)
    ("podklad_wg_skali", "", TOPO_NAME),
    ("podklad_10k", "_podklad10k", TOPO10K_NAME),
]


def generuj(proj, plan, legend_sets, out_dir, slug, area_name, attribution, grid, grid_geo, with_10k, dpi, legenda):
    """plan: lista (nazwa pliku bez rozszerzenia, Sheet); legend_sets: zestawy, które dostają kartkę z legendą.
    Zwraca listę zapisanych PDF."""
    lm = proj.layoutManager()
    for old in list(lm.printLayouts()):
        lm.removeLayout(old)
    jobs = []
    for folder, sfx, basemap in VARIANTS:
        if basemap == TOPO10K_NAME and not with_10k:
            continue
        for fname, sheet in plan:
            name = fname.replace("_", " ") + (" – podkład 1:10 000" if sfx else "")
            layout = build_layout(proj, sheet, name, area_name, basemap, attribution, grid, grid_geo, legenda)
            lm.addLayout(layout)
            jobs.append((layout, os.path.join(out_dir, "wydruki", folder, f"{fname}{sfx}.pdf"),
                         os.path.join(out_dir, "podglad", f"{fname}{sfx}.png"), sheet_dpi(sheet, basemap, dpi)))
        for ts in legend_sets:
            fname = (f"{slug}_zestaw{ts.sheets[0].set_nr}_{ts.rows * ts.cols}x{ts.paper}_1-{ts.scale}_legenda")
            layout = build_legend_sheet(proj, ts, fname.replace("_", " ") + (" – podkład 1:10 000" if sfx else ""),
                                        area_name, attribution)
            lm.addLayout(layout)
            jobs.append((layout, os.path.join(out_dir, "wydruki", folder, f"{fname}{sfx}.pdf"),
                         os.path.join(out_dir, "podglad", f"{fname}{sfx}.png"), dpi))
    proj.write()
    done = []
    for i, (layout, pdf, png, d) in enumerate(jobs, 1):
        print(f"    [{i}/{len(jobs)}] {os.path.relpath(pdf, out_dir)} ({d} dpi)")
        if export(layout, pdf, png, d):
            done.append(pdf)
    return done
