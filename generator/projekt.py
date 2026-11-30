"""Budowa projektu QGIS ze stylami z warstw zapisanych w GeoPackage."""
import os
import urllib.parse

from osgeo import ogr
from qgis.core import (
    Qgis, QgsProject, QgsVectorLayer, QgsRasterLayer, QgsCoordinateReferenceSystem,
    QgsRuleBasedRenderer, QgsCategorizedSymbolRenderer, QgsRendererCategory,
    QgsSingleSymbolRenderer, QgsLineSymbol, QgsFillSymbol, QgsMarkerSymbol,
    QgsSimpleLineSymbolLayer, QgsSimpleFillSymbolLayer, QgsLinePatternFillSymbolLayer, QgsPointPatternFillSymbolLayer,
    QgsSimpleMarkerSymbolLayer, QgsHashedLineSymbolLayer, QgsProperty, QgsSymbolLayer,
    QgsPalLayerSettings, QgsTextFormat, QgsTextBufferSettings, QgsVectorLayerSimpleLabeling,
    QgsReferencedRectangle, QgsRectangle, QgsUnitTypes, QgsDataSourceUri, QgsMergedFeatureRenderer,
    QgsNullSymbolRenderer, QgsHueSaturationFilter, QgsRenderContext,
)
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor, QFont, QPainter, qGray

import pobieranie

SHADE_NAME = "Cieniowanie terenu (GUGiK NMT)"

# Do tej skali widać rowy, drogi leśne oraz nazwy szlaków i punktów
DETAIL_SCALE = 55000

TOPO_PARAMS = {
    "contextualWMSLegend": "0", "crs": "EPSG:2180", "dpiMode": "7", "featureCount": "10",
    "format": "image/jpeg", "layers": "MAPA TOPOGRAFICZNA", "styles": "default", "tileMatrixSet": "EPSG:2180",
    # QGIS rozpoznaje WMTS po SERVICE=WMTS w adresie; bez tego pyta o WMS i serwer zwraca 500
    "url": "https://mapy.geoportal.gov.pl/wss/service/WMTS/guest/wmts/TOPO?SERVICE=WMTS&REQUEST=GetCapabilities",
}
SHADE_PARAMS = {
    "contextualWMSLegend": "0", "crs": "EPSG:2180", "dpiMode": "7", "featureCount": "10",
    "format": "image/png", "layers": "Raster", "styles": "",
    "url": "https://mapy.geoportal.gov.pl/wss/service/PZGIK/NMT/GRID1/WMS/ShadedRelief",
}
# tilePixelRatio: QGIS dobiera poziom kafli jak dla ekranu, więc napisy na wydruku mają czytelną wielkość
# (kosztem ostrości); bez tego przy 300 dpi napisy mają ok. 1 mm
OTM_PARAMS = {"type": "xyz", "zmin": "0", "zmax": "17", "tilePixelRatio": "1",
              "url": "https://tile.opentopomap.org/{z}/{x}/{y}.png"}
CYCLOSM_PARAMS = {"type": "xyz", "zmin": "0", "zmax": "20", "tilePixelRatio": "1",
                  "url": "https://a.tile-cyclosm.openstreetmap.fr/cyclosm/{z}/{x}/{y}.png"}


def wms_uri(params):
    uri = QgsDataSourceUri()
    for k, v in params.items():
        uri.setParam(k, v)
    return bytes(uri.encodedUri()).decode()


def bdot_uri():
    names = pobieranie.warstwy_bdot()
    # wiele warstw to powtórzone parametry layers i styles; setParam z listą jest dopiero w nowszych QGIS 3.x
    return (wms_uri({"contextualWMSLegend": "0", "crs": "EPSG:2180", "dpiMode": "7", "featureCount": "10",
                     "format": "image/png", "url": pobieranie.BDOT_WMS})
            + "".join(f"&layers={urllib.parse.quote(n)}&styles=" for n in names))


def podklad_online(p):
    """Warstwa podkładu pobieranego przy eksporcie; None, gdy usługa nie odpowiada."""
    if p.key == "skala":
        return QgsRasterLayer(wms_uri(TOPO_PARAMS), p.warstwa, "wms")
    if p.key == "otm":
        return QgsRasterLayer(wms_uri(OTM_PARAMS), p.warstwa, "wms")
    if p.key == "cyclosm":
        return QgsRasterLayer(wms_uri(CYCLOSM_PARAMS), p.warstwa, "wms")
    if p.key == "bdot":
        try:
            return QgsRasterLayer(bdot_uri(), p.warstwa, "wms")
        except Exception as e:  # niedostępna usługa nie powinna przerywać pozostałych wariantów
            print(f"    ! BDOT10k niedostępny: {e}")
    return None


def line(color, width, pen=Qt.SolidLine, offset=0.0, alpha=255):
    c = QColor(color)
    c.setAlpha(alpha)
    sl = QgsSimpleLineSymbolLayer(c, width)
    sl.setPenStyle(pen)
    sl.setPenCapStyle(Qt.RoundCap)
    sl.setPenJoinStyle(Qt.RoundJoin)
    sl.setOffset(offset)
    return sl


def outline(color, width, pen=Qt.SolidLine):
    return QgsSimpleFillSymbolLayer(QColor(0, 0, 0, 0), Qt.NoBrush, QColor(color), pen, width)


def symbol(cls, *layers):
    # Konstruktor z listą warstw w tym buildzie PyQGIS powoduje segfault
    sym = cls()
    sym.deleteSymbolLayer(0)
    for sl in layers:
        sym.appendSymbolLayer(sl)
    return sym


def marker(**props):
    return symbol(QgsMarkerSymbol, QgsSimpleMarkerSymbolLayer.create({k: str(v) for k, v in props.items()}))


# mnożnik wielkości wszystkich napisów na mapie (pełne wielkości były za duże na wydruku)
LABEL_SCALE = 0.7


def text_format(size, color="#202020", bold=False, italic=False, buffer=1.0):
    size *= LABEL_SCALE
    buffer *= LABEL_SCALE
    fmt = QgsTextFormat()
    font = QFont("Noto Sans")
    font.setBold(bold)
    font.setItalic(italic)
    fmt.setFont(font)
    fmt.setSize(size)
    fmt.setColor(QColor(color))
    buf = QgsTextBufferSettings()
    buf.setEnabled(True)
    buf.setSize(buffer)
    buf.setColor(QColor(255, 255, 255, 220))
    fmt.setBuffer(buf)
    return fmt


# w QGIS 3.44 QgsPalLayerSettings.OverPoint wskazuje na Qgis.LabelPredefinedPointPosition, nie na rodzaj rozmieszczenia
OVER_POINT = Qgis.LabelPlacement.OverPoint


def labels(lyr, expr, fmt, placement=QgsPalLayerSettings.Line, max_scale=None):
    s = QgsPalLayerSettings()
    s.fieldName = expr
    s.isExpression = True
    s.setFormat(fmt)
    s.placement = placement
    if placement == QgsPalLayerSettings.Line:
        s.placementFlags = QgsPalLayerSettings.OnLine
        s.repeatDistance = 60
        s.repeatDistanceUnit = QgsUnitTypes.RenderMillimeters
    if max_scale:
        s.scaleVisibility = True
        s.minimumScale = max_scale
        s.maximumScale = 0
    lyr.setLabeling(QgsVectorLayerSimpleLabeling(s))
    lyr.setLabelsEnabled(True)
    return s


def categorized(lyr, field, defs):
    lyr.setRenderer(QgsCategorizedSymbolRenderer(field, [QgsRendererCategory(v, sym, t) for v, t, sym in defs]))


# --- style ---------------------------------------------------------------------------------------

def _area_with_band(color, width, band_alpha=90, band=2.4):
    # półprzezroczysty pas po wewnętrznej stronie granicy zamiast wypełnienia, żeby nie zasłaniać podkładu
    return symbol(QgsFillSymbol, line(color, band, offset=-band / 2, alpha=band_alpha), outline(color, width))


def style_ochrona(lyr, key):
    root = QgsRuleBasedRenderer.Rule(None)

    def rule(sym, expr, title):
        root.appendChild(QgsRuleBasedRenderer.Rule(sym, filterExp=expr, label=title))

    if key == "parki_narodowe":
        rule(_area_with_band("#0b5d1e", 1.0), "\"typ\" = 'obszar'", "Park narodowy")
        rule(symbol(QgsFillSymbol, outline("#0b5d1e", 0.5, Qt.DashLine)), "\"typ\" = 'otulina'", "Otulina parku narodowego")
    elif key == "parki_krajobrazowe":
        rule(_area_with_band("#1b6e2a", 0.9), "\"typ\" = 'obszar'", "Park krajobrazowy")
        rule(symbol(QgsFillSymbol, outline("#4f8a3c", 0.5, Qt.DashLine)), "\"typ\" = 'otulina'", "Otulina parku krajobrazowego")
    elif key == "rezerwaty":
        rule(_area_with_band("#c62828", 0.6, 70, 1.6), "\"typ\" = 'obszar'", "Rezerwat przyrody")
        rule(symbol(QgsFillSymbol, outline("#c62828", 0.35, Qt.DotLine)), "\"typ\" = 'otulina'", "Otulina rezerwatu")
    elif key == "natura2000":
        rule(symbol(QgsFillSymbol, outline("#6a1b9a", 0.45, Qt.DashLine)), "\"rodzaj\" = 'siedliskowy'",
             "Natura 2000 – obszar siedliskowy")
        rule(symbol(QgsFillSymbol, outline("#00838f", 0.45, Qt.DashLine)), "\"rodzaj\" = 'ptasi'",
             "Natura 2000 – obszar ptasi")
    elif key == "ochk":
        rule(symbol(QgsFillSymbol, outline("#9e9d24", 0.45, Qt.DashDotLine)), "TRUE", "Obszar chronionego krajobrazu")
    lyr.setRenderer(QgsRuleBasedRenderer(root))

    if key in ("parki_narodowe", "parki_krajobrazowe"):
        labels(lyr, "CASE WHEN \"typ\" = 'obszar' THEN regexp_replace(\"nazwa\", ' im(\\\\.|ienia) .*$', '') END",
               text_format(9, "#1b5e20", italic=True, bold=True), OVER_POINT)
    elif key == "rezerwaty":
        labels(lyr, "CASE WHEN \"typ\" = 'obszar' THEN 'rez. ' || \"nazwa\" END",
               text_format(6.5, "#8e1b1b", italic=True), OVER_POINT, DETAIL_SCALE)


def style_zanocuj(lyr):
    sym = symbol(QgsFillSymbol, QgsSimpleFillSymbolLayer(QColor(255, 140, 0, 70), Qt.SolidPattern,
                                                         QColor(0, 0, 0, 0), Qt.NoPen, 0))
    hatch = QgsLinePatternFillSymbolLayer.create({"lineangle": "45", "distance": "2.5", "distance_unit": "MM"})
    hatch.setSubSymbol(QgsLineSymbol.createSimple({"line_color": "224,106,0,255", "line_width": "0.25"}))
    sym.appendSymbolLayer(hatch)
    sym.appendSymbolLayer(outline("#d35400", 0.7))
    lyr.setRenderer(QgsSingleSymbolRenderer(sym))
    expr = ("'Zanocuj w lesie' || '\\n' || 'Nadl. ' || "
            "title(regexp_substr(\"link\", 'https://([a-z]+)\\\\.')) || ' · ' || "
            "format_number(\"pow_ha\", 0) || ' ha'")
    labels(lyr, expr, text_format(8.5, "#a04000", bold=True), OVER_POINT)


def style_szlaki_osm(lyr):
    root = QgsRuleBasedRenderer.Rule(None)
    # wszystkie szlaki przerywane; rodzaj rozróżnia wzór [mm]: kreska, odstęp…; kreska ~0 z okrągłym końcem to kropka
    dot = 0.01
    for rodzaj, title, dashes, width in [
        ("pieszy", "Szlaki piesze", [2.5, 1.2], 0.5),
        ("rowerowy", "Szlaki rowerowe", [dot, 1.0], 0.5),
        ("konny", "Szlaki konne", [dot, 2.2], 0.55),
        ("narciarski", "Szlaki narciarskie", [3.0, 1.0, 0.6, 1.0], 0.4),
    ]:
        halo = line("#ffffff", width + 0.4, alpha=170)
        main = line("#666666", width)
        main.setPenCapStyle(Qt.RoundCap if dot in dashes else Qt.FlatCap)
        main.setUseCustomDashPattern(True)
        main.setCustomDashVector(dashes)
        main.setDataDefinedProperty(QgsSymbolLayer.PropertyStrokeColor, QgsProperty.fromField("kolor"))
        root.appendChild(QgsRuleBasedRenderer.Rule(symbol(QgsLineSymbol, halo, main),
                                                   filterExp=f"\"rodzaj\" = '{rodzaj}'", label=title))
    lyr.setRenderer(QgsRuleBasedRenderer(root))
    s = labels(lyr, "\"nazwa\"", text_format(7, "#303030", italic=True), max_scale=DETAIL_SCALE)
    # szlak jest zapisany odcinkami dróg; bez scalania nazwa powtarzałaby się na każdym odcinku
    s.lineSettings().setMergeLines(True)
    lyr.setLabeling(QgsVectorLayerSimpleLabeling(s))


def style_szlaki_lp(lyr):
    lyr.setRenderer(QgsSingleSymbolRenderer(symbol(QgsLineSymbol, line("#ffffff", 0.85, alpha=170),
                                                   line("#8b4513", 0.45, Qt.DotLine))))
    labels(lyr, "\"nazwa\"", text_format(7, "#6b3410", italic=True), max_scale=DETAIL_SCALE)


def style_sciezki_dydaktyczne(lyr):
    lyr.setRenderer(QgsSingleSymbolRenderer(symbol(QgsLineSymbol, line("#ffffff", 1.3, alpha=170),
                                                   line("#8e24aa", 0.7, Qt.DashDotLine))))
    labels(lyr, "\"nazwa\"", text_format(7, "#6a1b7a", italic=True), max_scale=DETAIL_SCALE)


def style_drogi(lyr):
    defs = [
        ("track", "Drogi leśne i polne", "#8d6e4a", 0.35, Qt.DashLine),
        ("path", "Ścieżki", "#5d4037", 0.3, Qt.DotLine),
        ("footway", "Chodniki i ścieżki piesze", "#5d4037", 0.3, Qt.DotLine),
        ("cycleway", "Drogi rowerowe", "#1565c0", 0.35, Qt.SolidLine),
        ("bridleway", "Drogi do jazdy konnej", "#8b4513", 0.3, Qt.DotLine),
        ("steps", "Schody", "#5d4037", 0.5, Qt.DotLine),
    ]
    categorized(lyr, "highway", [(v, t, symbol(QgsLineSymbol, line(c, w, pen))) for v, t, c, w, pen in defs])
    lyr.setScaleBasedVisibility(True)
    lyr.setMinimumScale(DETAIL_SCALE)
    lyr.setMaximumScale(0)


def style_drogi_publiczne(lyr):
    root = QgsRuleBasedRenderer.Rule(None)
    # (klasy OSM, tytuł, kolor wypełnienia, szerokość [mm], widoczne do skali)
    for classes, title, color, width, max_denom in [
        (("motorway", "motorway_link"), "Autostrady i drogi ekspresowe", "#e8636a", 1.1, 0),
        (("trunk", "trunk_link", "primary", "primary_link"), "Drogi krajowe i główne", "#f0a04b", 0.95, 0),
        (("secondary", "secondary_link"), "Drogi wojewódzkie", "#f7d25e", 0.8, 0),
        (("tertiary", "tertiary_link"), "Drogi powiatowe", "#ffffff", 0.7, 0),
        (("unclassified", "road"), "Drogi lokalne", "#ffffff", 0.55, 0),
        # ulice osiedlowe są bardzo gęste, w małych skalach zlewają się w plamy
        (("residential", "living_street"), "Ulice", "#ffffff", 0.45, DETAIL_SCALE),
    ]:
        sym = symbol(QgsLineSymbol, line("#7a7a7a", width + 0.3), line(color, width))
        rule = QgsRuleBasedRenderer.Rule(sym, filterExp="\"highway\" IN (" + ",".join(f"'{c}'" for c in classes) + ")",
                                         label=title)
        if max_denom:
            rule.setMinimumScale(max_denom)
        root.appendChild(rule)
    lyr.setRenderer(QgsRuleBasedRenderer(root))
    # numery dróg krajowych i wojewódzkich; nazwy ulic daje osobna warstwa
    s = labels(lyr, "CASE WHEN \"highway\" IN ('motorway','trunk','primary','secondary') THEN \"ref\" END",
               text_format(6, "#303030", bold=True))
    s.lineSettings().setMergeLines(True)
    s.repeatDistance = 80
    lyr.setLabeling(QgsVectorLayerSimpleLabeling(s))


def style_budynki(lyr):
    lyr.setRenderer(QgsSingleSymbolRenderer(symbol(QgsFillSymbol, QgsSimpleFillSymbolLayer(
        QColor(90, 90, 90, 230), Qt.SolidPattern, QColor(0, 0, 0, 0), Qt.NoPen, 0))))
    # w mniejszych skalach budynki są mniejsze niż kropka druku
    lyr.setScaleBasedVisibility(True)
    lyr.setMinimumScale(DETAIL_SCALE)
    lyr.setMaximumScale(0)


def style_pokrycie(lyr, czarno_biale=False):
    def area(color, fill=None):
        return symbol(QgsFillSymbol, *([fill] if fill else []), outline(color, 0.3))

    def tint(rgba):
        # półprzezroczyste, żeby podkład i warstwy pod spodem były widoczne
        return QgsSimpleFillSymbolLayer(QColor(*rgba), Qt.SolidPattern, QColor(0, 0, 0, 0), Qt.NoPen, 0)
    marsh = QgsLinePatternFillSymbolLayer.create({"lineangle": "0", "distance": "1.6", "distance_unit": "MM"})
    dash = line("#4a7fa8", 0.25)
    dash.setUseCustomDashPattern(True)
    dash.setCustomDashVector([1.2, 2.2])
    marsh.setSubSymbol(symbol(QgsLineSymbol, dash))
    sand = QgsPointPatternFillSymbolLayer.create({"distance_x": "1.4", "distance_y": "1.4", "distance_x_unit": "MM",
                                                  "distance_y_unit": "MM", "displacement_x": "0.7",
                                                  "displacement_x_unit": "MM"})
    sand.setSubSymbol(marker(name="circle", size=0.35, color="181,140,60,255", outline_style="no"))
    orchard = QgsPointPatternFillSymbolLayer.create({"distance_x": "2.2", "distance_y": "2.2", "distance_x_unit": "MM",
                                                     "distance_y_unit": "MM", "displacement_x": "1.1",
                                                     "displacement_x_unit": "MM"})
    orchard.setSubSymbol(marker(name="circle", size=0.7, color="0,0,0,0", outline_color="56,142,60,255",
                                outline_width=0.18))
    categorized(lyr, "rodzaj", [
        # w skali szarości jasna zieleń i beż dają prawie ten sam odcień: las ciemniejszy, pola bez wypełnienia
        ("las", "Las", area("#2e7d32", tint((0, 0, 0, 28) if czarno_biale else (120, 190, 110, 80)))),
        # symbol bez żadnej warstwy QGIS rysuje na czarno – stąd przezroczyste wypełnienie
        ("pole", "Pola uprawne", symbol(QgsFillSymbol, tint((0, 0, 0, 0) if czarno_biale else (235, 215, 140, 70)))),
        ("bagno", "Bagna i mokradła", area("#4a7fa8", marsh)),
        ("piach", "Piaski, wydmy i wyrobiska", area("#b58c3c", sand)),
        # w skali szarości łąka bez wypełnienia, jak pola: odróżnia ją od lasu
        ("łąka", "Łąki i pastwiska", symbol(QgsFillSymbol, tint((0, 0, 0, 0) if czarno_biale else (170, 215, 120, 60)))),
        ("sad", "Sady i winnice", symbol(QgsFillSymbol, tint((0, 0, 0, 0) if czarno_biale else (170, 215, 120, 60)),
                                         orchard)),
        ("wrzosowisko", "Wrzosowiska", symbol(QgsFillSymbol, tint((0, 0, 0, 18) if czarno_biale else (190, 140, 190, 60)))),
    ])
    # sąsiednie i nakładające się wielokąty lasu łączone, żeby wewnątrz kompleksu nie było linii podziału
    lyr.setRenderer(QgsMergedFeatureRenderer(lyr.renderer().clone()))


# (do skali, cięcie, co która pogrubiona z opisem) – rzadsze cięcie w mniejszych skalach
POZIOMICE = [(25001, 5, 5), (50001, 10, 5), (0, 20, 5)]


def style_poziomice(lyr):
    root = QgsRuleBasedRenderer.Rule(None)
    lower = 0
    for upper, step, index in POZIOMICE:
        for filt, width, title in [
            (f"\"ele\" % {step * index} = 0", 0.3, f"Poziomice co {step * index} m"),
            (f"\"ele\" % {step} = 0 AND \"ele\" % {step * index} <> 0", 0.13, f"Poziomice co {step} m"),
        ]:
            rule = QgsRuleBasedRenderer.Rule(symbol(QgsLineSymbol, line("#a0602d", width, alpha=200)),
                                             filterExp=filt, label=title)
            rule.setMaximumScale(lower)
            rule.setMinimumScale(upper)
            root.appendChild(rule)
        lower = upper
    lyr.setRenderer(QgsRuleBasedRenderer(root))
    # opisy tylko na pogrubionych; zwykła etykieta (nie regułowa), bo tylko taką obsługuje wydruk czarno-biały
    cases = " ".join(f"WHEN @map_scale <= {upper} THEN {step * index}" for upper, step, index in POZIOMICE if upper)
    every = f"CASE {cases} ELSE {POZIOMICE[-1][1] * POZIOMICE[-1][2]} END"
    s = labels(lyr, f"CASE WHEN \"ele\" % ({every}) = 0 THEN \"ele\" END", text_format(5.5, "#8a4f1e", buffer=0.6))
    # poziomice są przycięte do kwadratów magazynu; bez scalania opis powtarzałby się przy każdej krawędzi
    s.lineSettings().setMergeLines(True)
    s.repeatDistance = 70
    s.priority = 1
    lyr.setLabeling(QgsVectorLayerSimpleLabeling(s))


def style_ulice(lyr):
    # same nazwy bez linii – ulice rysuje już podkład GUGiK
    lyr.setRenderer(QgsNullSymbolRenderer())
    s = labels(lyr, "\"name\"", text_format(4.5, "#555555", buffer=0.5))
    # w OSM ulica składa się z wielu odcinków; bez scalania nazwa powtarzałaby się na każdym
    s.lineSettings().setMergeLines(True)
    # niższy priorytet niż domyślny: przy kolizji ustępują nazwom szlaków, wód i punktów
    s.priority = 2
    lyr.setLabeling(QgsVectorLayerSimpleLabeling(s))


def style_wody(lyr):
    lyr.setRenderer(QgsSingleSymbolRenderer(symbol(QgsFillSymbol, QgsSimpleFillSymbolLayer(
        QColor(120, 190, 240, 170), Qt.SolidPattern, QColor("#3a86c8"), Qt.SolidLine, 0.15))))


def style_cieki(lyr):
    root = QgsRuleBasedRenderer.Rule(None)
    for filt, title, width, max_denom in [
        ("\"waterway\" = 'river'", "Rzeki", 0.7, 0),
        ("\"waterway\" = 'canal'", "Kanały", 0.5, 0),
        ("\"waterway\" = 'stream'", "Strumienie i potoki", 0.3, 0),
        # rowy są bardzo liczne, w małych skalach zaciemniałyby mapę
        ("\"waterway\" IN ('ditch', 'drain')", "Rowy melioracyjne", 0.18, DETAIL_SCALE),
    ]:
        rule = QgsRuleBasedRenderer.Rule(symbol(QgsLineSymbol, line("#29a8e0", width)), filterExp=filt, label=title)
        if max_denom:
            rule.setMinimumScale(max_denom)
        root.appendChild(rule)
    lyr.setRenderer(QgsRuleBasedRenderer(root))
    s = labels(lyr, "CASE WHEN \"waterway\" IN ('river', 'canal', 'stream') THEN \"name\" END",
               text_format(7, "#0b6fa4", italic=True))
    s.repeatDistance = 90
    s.placementFlags = QgsPalLayerSettings.AboveLine | QgsPalLayerSettings.MapOrientation
    # w OSM rzeki są pocięte na wiele odcinków; bez scalania nazwa powtarza się na każdym
    s.lineSettings().setMergeLines(True)
    lyr.setLabeling(QgsVectorLayerSimpleLabeling(s))


def style_baza(lyr):
    lyr.setRenderer(QgsSingleSymbolRenderer(marker(name="square", size=1.6, color="21,101,192,255",
                                                   outline_color="255,255,255,255", outline_width=0.24)))
    labels(lyr, "\"nazwa\"", text_format(7.5, "#0d47a1"), QgsPalLayerSettings.AroundPoint, DETAIL_SCALE)


def style_zrodla(lyr):
    categorized(lyr, "rodzaj", [
        ("woda pitna", "Woda pitna", marker(name="circle", size=1.5, color="0,119,204,255",
                                            outline_color="255,255,255,255", outline_width=0.3)),
        ("źródło", "Źródło", marker(name="circle", size=0.9, color="255,255,255,255",
                                    outline_color="0,119,204,255", outline_width=0.27)),
        ("studnia", "Studnia", marker(name="square", size=1.2, color="0,119,204,255",
                                      outline_color="255,255,255,255", outline_width=0.24)),
    ])
    labels(lyr, "\"nazwa\"", text_format(7, "#005a9c", italic=True), QgsPalLayerSettings.AroundPoint, DETAIL_SCALE)


def style_biwaki(lyr):
    white = "255,255,255,255"
    categorized(lyr, "rodzaj", [
        ("pole biwakowe", "Pole biwakowe", marker(name="triangle", size=1.7, color="46,125,50,255",
                                                  outline_color=white, outline_width=0.24)),
        ("schron", "Schron", marker(name="triangle", size=1.7, color=white, outline_color="46,125,50,255",
                                    outline_width=0.36)),
        ("wiata", "Wiata", marker(name="square", size=1.3, color="109,76,65,255", outline_color=white,
                                  outline_width=0.24)),
        ("miejsce na ognisko", "Miejsce na ognisko", marker(name="circle", size=1.1, color="230,81,0,255",
                                                            outline_color=white, outline_width=0.24)),
        ("miejsce odpoczynku", "Miejsce odpoczynku", marker(name="diamond", size=1.3, color="141,110,99,255",
                                                            outline_color=white, outline_width=0.24)),
    ])
    labels(lyr, "\"nazwa\"", text_format(6.5, "#2e5d32", italic=True), QgsPalLayerSettings.AroundPoint, DETAIL_SCALE)


def style_widokowe(lyr):
    categorized(lyr, "rodzaj", [
        ("punkt widokowy", "Punkt widokowy", marker(name="star", size=1.8, color="106,27,154,255",
                                                    outline_color="255,255,255,255", outline_width=0.18)),
        ("wieża widokowa", "Wieża widokowa", marker(name="triangle", size=1.7, color="106,27,154,255",
                                                    outline_color="255,255,255,255", outline_width=0.24)),
    ])
    labels(lyr, "\"nazwa\"", text_format(6.5, "#4a148c", italic=True), QgsPalLayerSettings.AroundPoint, DETAIL_SCALE)


def style_stacje(lyr):
    lyr.setRenderer(QgsSingleSymbolRenderer(marker(name="square", size=1.4, color="255,255,255,255",
                                                   outline_color="0,0,0,255", outline_width=0.36)))
    labels(lyr, "\"nazwa\"", text_format(7, "#000000", bold=True), QgsPalLayerSettings.AroundPoint, DETAIL_SCALE)


def style_sklepy(lyr):
    lyr.setRenderer(QgsSingleSymbolRenderer(marker(name="diamond", size=1.2, color="239,108,0,255",
                                                   outline_color="255,255,255,255", outline_width=0.18)))


def style_schroniska(lyr):
    red = "183,28,28,255"
    # domek: ściana i dach
    wall = QgsSimpleMarkerSymbolLayer.create({"name": "square", "size": "1.8", "color": red, "outline_style": "no",
                                              "offset": "0,0.4"})
    roof = QgsSimpleMarkerSymbolLayer.create({"name": "triangle", "size": "2.4", "color": red, "outline_style": "no",
                                              "offset": "0,-0.95"})
    lyr.setRenderer(QgsSingleSymbolRenderer(symbol(QgsMarkerSymbol, wall, roof)))
    labels(lyr, "\"nazwa\"", text_format(7, "#8e1b1b", bold=True), QgsPalLayerSettings.AroundPoint)


def style_szczyty(lyr):
    dark = "62,39,35,255"

    def arc(angle, dx):
        return QgsSimpleMarkerSymbolLayer.create({"name": "half_arc", "size": "1.5", "angle": str(angle),
                                                  "offset": f"{dx},0", "outline_color": dark, "outline_width": "0.3"})
    categorized(lyr, "rodzaj", [
        ("szczyt", "Szczyt", marker(name="equilateral_triangle", size=1.5, color=dark,
                                    outline_color="255,255,255,255", outline_width=0.15)),
        # przełęcz jako „)(”
        ("przełęcz", "Przełęcz", symbol(QgsMarkerSymbol, arc(90, -0.55), arc(270, 0.55))),
    ])
    s = labels(lyr, "concat(\"nazwa\", if(\"nazwa\" IS NOT NULL AND \"wysokosc\" IS NOT NULL, '\\n', ''), "
                    "\"wysokosc\")", text_format(6.5, "#3e2723"), QgsPalLayerSettings.AroundPoint)
    # przy kolizji napisów wygrywają wyższe szczyty
    s.dataDefinedProperties().setProperty(QgsPalLayerSettings.Priority, QgsProperty.fromExpression(
        "scale_linear(coalesce(to_int(\"wysokosc\"), 0), 0, 2500, 4, 9)"))
    lyr.setLabeling(QgsVectorLayerSimpleLabeling(s))


def style_skaly_punkty(lyr):
    categorized(lyr, "rodzaj", [
        ("skała", "Skała", marker(name="pentagon", size=1.1, color="97,97,97,255", outline_color="255,255,255,255",
                                  outline_width=0.15)),
        ("jaskinia", "Jaskinia", marker(name="semi_circle", size=1.7, color="33,33,33,255",
                                        outline_color="255,255,255,255", outline_width=0.15)),
    ])
    # w Tatrach jaskiń są setki – nazwy dopiero w dużych skalach
    labels(lyr, "\"nazwa\"", text_format(6, "#424242", italic=True), QgsPalLayerSettings.AroundPoint, 25001)


def style_urwiska(lyr):
    # w OSM urwisko opada na prawo od kierunku linii – tam rysujemy kreski
    ticks = QgsHashedLineSymbolLayer()
    ticks.setInterval(0.7)
    ticks.setHashLength(0.8)
    ticks.setOffset(0.4)
    ticks.setSubSymbol(symbol(QgsLineSymbol, line("#5d4037", 0.18)))
    lyr.setRenderer(QgsSingleSymbolRenderer(symbol(QgsLineSymbol, line("#5d4037", 0.3), ticks)))


def style_skaly(lyr):
    scree = QgsPointPatternFillSymbolLayer.create({"distance_x": "1.2", "distance_y": "1.2", "distance_x_unit": "MM",
                                                   "distance_y_unit": "MM", "displacement_x": "0.6",
                                                   "displacement_x_unit": "MM"})
    scree.setSubSymbol(marker(name="triangle", size=0.45, color="97,97,97,255", outline_style="no"))
    categorized(lyr, "rodzaj", [
        ("skały", "Skały", symbol(QgsFillSymbol, QgsSimpleFillSymbolLayer(
            QColor(110, 110, 110, 70), Qt.SolidPattern, QColor(0, 0, 0, 0), Qt.NoPen, 0))),
        # bez obrysów: w górach to tysiące drobnych wielokątów, obrysy dają szary szum
        ("piarg", "Piargi i rumowiska", symbol(QgsFillSymbol, scree)),
    ])
    lyr.setRenderer(QgsMergedFeatureRenderer(lyr.renderer().clone()))


def style_kolej(lyr):
    def tory(width, dash):
        black = line("#202020", width)
        black.setPenCapStyle(Qt.FlatCap)
        white = line("#ffffff", width - 0.3)
        white.setPenCapStyle(Qt.FlatCap)
        white.setUseCustomDashPattern(True)
        white.setCustomDashVector(dash)
        return symbol(QgsLineSymbol, black, white)

    root = QgsRuleBasedRenderer.Rule(None)
    tunel = "(\"tunnel\" IS NOT NULL AND \"tunnel\" <> 'no')"
    otwarta = f"NOT {tunel} AND "
    for filt, title, sym, max_denom in [
        (otwarta + "\"service\" IS NULL AND \"railway\" = 'rail'", "Linie kolejowe", tory(0.8, [3, 3]), 0),
        (otwarta + "\"service\" IS NULL AND \"railway\" <> 'rail'", "Koleje wąskotorowe i zabytkowe",
         tory(0.6, [2, 2]), 0),
        # bocznice i tory stacyjne w małych skalach zlewają się w plamy
        (otwarta + "\"service\" IS NOT NULL", "Bocznice i tory stacyjne", symbol(QgsLineSymbol, line("#202020", 0.25)),
         DETAIL_SCALE),
        (tunel, "Tunele kolejowe", symbol(QgsLineSymbol, line("#202020", 0.35, Qt.DashLine)), 0),
    ]:
        rule = QgsRuleBasedRenderer.Rule(sym, filterExp=filt, label=title)
        if max_denom:
            rule.setMinimumScale(max_denom)
        root.appendChild(rule)
    lyr.setRenderer(QgsRuleBasedRenderer(root))


def style_zabudowa(lyr):
    def fill(rgba):
        return symbol(QgsFillSymbol, QgsSimpleFillSymbolLayer(QColor(*rgba), Qt.SolidPattern, QColor(0, 0, 0, 0),
                                                              Qt.NoPen, 0))
    categorized(lyr, "rodzaj", [
        ("mieszkaniowa", "Zabudowa mieszkaniowa i zagrodowa", fill((205, 150, 140, 90))),
        ("przemysłowa", "Zabudowa przemysłowa i usługowa", fill((160, 150, 180, 90))),
    ])
    lyr.setRenderer(QgsMergedFeatureRenderer(lyr.renderer().clone()))


# (rodzaj, wielkość pisma, pogrubienie, kursywa, priorytet przy kolizji, widoczne do skali)
MIEJSCOWOSCI = [("miasto", 11, True, False, 10, 0), ("miasteczko", 9, True, False, 9, 0),
                ("wieś", 7.5, False, False, 7, 0), ("przysiółek", 6, False, True, 5, DETAIL_SCALE),
                ("osada", 5.5, False, True, 4, DETAIL_SCALE)]


def style_miejscowosci(lyr):
    lyr.setRenderer(QgsNullSymbolRenderer())

    def case(i):
        return "CASE " + " ".join(f"WHEN \"rodzaj\" = '{m[0]}' THEN {m[i]}" for m in MIEJSCOWOSCI) + " END"
    hidden = " OR ".join(f"(\"rodzaj\" = '{m[0]}' AND @map_scale > {m[5]})" for m in MIEJSCOWOSCI if m[5])
    s = labels(lyr, f"CASE WHEN {hidden} THEN NULL ELSE \"nazwa\" END", text_format(7.5, "#000000"), OVER_POINT)
    dd = s.dataDefinedProperties()
    dd.setProperty(QgsPalLayerSettings.Size, QgsProperty.fromExpression(f"{LABEL_SCALE} * ({case(1)})"))
    dd.setProperty(QgsPalLayerSettings.Bold, QgsProperty.fromExpression(case(2)))
    dd.setProperty(QgsPalLayerSettings.Italic, QgsProperty.fromExpression(case(3)))
    dd.setProperty(QgsPalLayerSettings.Priority, QgsProperty.fromExpression(case(4)))
    lyr.setLabeling(QgsVectorLayerSimpleLabeling(s))


def style_pomniki(lyr, osm=False):
    # OSM: puste w środku, żeby odróżnić od rejestru GDOŚ, gdy obie warstwy są włączone
    def m(name, size, color):
        fill, edge = ("255,255,255,255", color) if osm else (color, "255,255,255,255")
        return marker(name=name, size=size, color=fill, outline_color=edge, outline_width=0.3 if osm else 0.15)
    green, grey, blue = "27,94,32,255", "97,97,97,255", "0,119,204,255"
    categorized(lyr, "rodzaj", [
        ("drzewo", "Pomnik przyrody – drzewo", m("circle", 1.4, green)),
        ("skała lub głaz", "Pomnik przyrody – skała lub głaz", m("hexagon", 1.4, grey)),
        ("źródło lub wodospad", "Pomnik przyrody – źródło lub wodospad", m("circle", 1.2, blue)),
        ("inny", "Pomnik przyrody – inny", m("square", 1.2, green)),
    ])
    labels(lyr, "\"nazwa\"", text_format(6, "#1b5e20", italic=True), QgsPalLayerSettings.AroundPoint, 25001)


def style_sakralne(lyr):
    black = "33,33,33,255"
    categorized(lyr, "rodzaj", [
        ("kościół", "Kościół", marker(name="cross_fill", size=2.0, color=black, outline_color="255,255,255,255",
                                      outline_width=0.15)),
        ("kaplica", "Kaplica", marker(name="cross_fill", size=1.4, color=black, outline_color="255,255,255,255",
                                      outline_width=0.15)),
        ("kapliczka", "Kapliczka", marker(name="square", size=0.9, color=black, outline_color="255,255,255,255",
                                          outline_width=0.15)),
        ("krzyż", "Krzyż przydrożny", marker(name="cross", size=1.3, color=black, outline_color=black,
                                              outline_width=0.25)),
    ])
    labels(lyr, "CASE WHEN \"rodzaj\" IN ('kościół', 'kaplica') THEN \"nazwa\" END",
           text_format(6, "#303030", italic=True), QgsPalLayerSettings.AroundPoint, 25001)


def style_cmentarze(lyr):
    def area(edge, cross):
        crosses = QgsPointPatternFillSymbolLayer.create({"distance_x": "1.8", "distance_y": "1.8",
                                                         "distance_x_unit": "MM", "distance_y_unit": "MM",
                                                         "displacement_x": "0.9", "displacement_x_unit": "MM"})
        crosses.setSubSymbol(marker(name=cross, size=0.8, color=edge, outline_color=edge, outline_width=0.15))
        return symbol(QgsFillSymbol, QgsSimpleFillSymbolLayer(QColor(160, 180, 160, 60), Qt.SolidPattern,
                                                              QColor(0, 0, 0, 0), Qt.NoPen, 0),
                      crosses, outline(edge, 0.25))
    categorized(lyr, "rodzaj", [
        ("cmentarz", "Cmentarz", area("#424242", "cross")),
        ("wojenny", "Cmentarz wojenny", area("#6d4c41", "cross2")),
    ])
    labels(lyr, "\"name\"", text_format(6, "#424242", italic=True), OVER_POINT, 25001)


def style_zabytki(lyr):
    brown = "93,64,55,255"
    categorized(lyr, "rodzaj", [
        ("zamek", "Zamek", marker(name="square_with_corners", size=1.9, color=brown, outline_color="255,255,255,255",
                                  outline_width=0.15)),
        ("ruiny lub fort", "Ruiny, fort", marker(name="square_with_corners", size=1.6, color="255,255,255,255",
                                                 outline_color=brown, outline_width=0.3)),
        ("grodzisko", "Grodzisko", marker(name="circle", size=1.6, color="255,255,255,255", outline_color=brown,
                                          outline_width=0.4)),
        ("stanowisko archeologiczne", "Stanowisko archeologiczne", marker(name="diamond", size=1.1, color=brown,
                                                                          outline_style="no")),
    ])
    labels(lyr, "\"nazwa\"", text_format(6.5, "#4e342e", italic=True), QgsPalLayerSettings.AroundPoint,
           DETAIL_SCALE)


def style_energetyka_punkty(lyr):
    grey = "66,66,66,255"
    categorized(lyr, "rodzaj", [
        ("maszt lub wieża", "Maszt, wieża", marker(name="triangle", size=1.4, color="255,255,255,255",
                                                    outline_color=grey, outline_width=0.3)),
        ("komin", "Komin", marker(name="circle", size=1.0, color="255,255,255,255", outline_color=grey,
                                  outline_width=0.3)),
        ("elektrownia wiatrowa", "Elektrownia wiatrowa", marker(name="cross2", size=1.6, color=grey,
                                                                outline_color=grey, outline_width=0.3)),
    ])


def style_energetyka(lyr):
    ticks = QgsHashedLineSymbolLayer()
    ticks.setInterval(6)
    ticks.setHashLength(1.0)
    ticks.setSubSymbol(symbol(QgsLineSymbol, line("#616161", 0.2)))
    root = QgsRuleBasedRenderer.Rule(None)
    root.appendChild(QgsRuleBasedRenderer.Rule(symbol(QgsLineSymbol, line("#616161", 0.22), ticks),
                                               filterExp="\"power\" = 'line'", label="Linie wysokiego napięcia"))
    minor = QgsRuleBasedRenderer.Rule(symbol(QgsLineSymbol, line("#9e9e9e", 0.15)),
                                      filterExp="\"power\" = 'minor_line'", label="Linie średniego napięcia")
    # sieć lokalna jest gęsta, w małych skalach zaciemniałaby mapę
    minor.setMinimumScale(DETAIL_SCALE)
    root.appendChild(minor)
    lyr.setRenderer(QgsRuleBasedRenderer(root))


def style_mosty(lyr):
    def bars(offset):
        sides = [line("#202020", 0.2, offset=o) for o in (-offset, offset)]
        for sl in sides:
            sl.setPenCapStyle(Qt.FlatCap)
        return symbol(QgsLineSymbol, *sides)
    dyke = QgsHashedLineSymbolLayer()
    dyke.setInterval(0.8)
    dyke.setHashLength(1.0)
    dyke.setSubSymbol(symbol(QgsLineSymbol, line("#795548", 0.15)))
    categorized(lyr, "rodzaj", [
        ("most", "Most", bars(0.8)),
        ("mostek lub kładka", "Mostek, kładka", bars(0.45)),
        ("wał", "Wał przeciwpowodziowy, grobla", symbol(QgsLineSymbol, line("#795548", 0.3), dyke)),
        ("zapora", "Zapora", symbol(QgsLineSymbol, line("#424242", 0.9))),
        ("jaz", "Jaz", symbol(QgsLineSymbol, line("#424242", 0.45))),
    ])


def style_granice(lyr):
    def border(width, dashes, color="#6a1b9a"):
        halo = line("#ffffff", width + 0.5, alpha=150)
        main = line(color, width)
        main.setPenCapStyle(Qt.FlatCap)
        main.setUseCustomDashPattern(True)
        main.setCustomDashVector(dashes)
        return symbol(QgsLineSymbol, halo, main)
    categorized(lyr, "rodzaj", [
        ("państwo", "Granica państwa", border(1.0, [4, 1, 0.6, 1, 0.6, 1])),
        ("województwo", "Granica województwa", border(0.6, [4, 1, 0.6, 1])),
        ("gmina", "Granica gminy", border(0.35, [2.5, 1])),
    ])


def style_nazwy_terenowe(lyr, linie=False):
    lyr.setRenderer(QgsNullSymbolRenderer())
    if linie:
        s = labels(lyr, "\"name\"", text_format(7, "#5d4037", italic=True))
        s.lineSettings().setMergeLines(True)
        s.placementFlags = QgsPalLayerSettings.OnLine | QgsPalLayerSettings.MapOrientation
    else:
        s = labels(lyr, "\"nazwa\"", text_format(6.5, "#5d4037", italic=True), OVER_POINT)
    # ustępują nazwom miejscowości, szczytów i punktów
    s.priority = 3
    lyr.setLabeling(QgsVectorLayerSimpleLabeling(s))


GATUNKI = [
    ("SO", "Sosna", "#e6b800"), ("ŚW", "Świerk", "#1b5e20"), ("JD", "Jodła", "#00897b"),
    ("MD", "Modrzew", "#9e9d24"), ("DB", "Dąb", "#8d5524"), ("BK", "Buk", "#ef6c00"),
    ("BRZ", "Brzoza", "#ec407a"), ("OL", "Olsza", "#1565c0"), ("GB", "Grab", "#7b1fa2"),
    ("JS", "Jesion", "#00acc1"), ("KL", "Klon i jawor", "#c62828"), ("inne", "Inne gatunki", "#757575"),
]


def style_drzewostany(lyr):
    def fill(color):
        c = QColor(color)
        c.setAlpha(95)
        return symbol(QgsFillSymbol, QgsSimpleFillSymbolLayer(c, Qt.SolidPattern, QColor(0, 0, 0, 0), Qt.NoPen, 0))

    categorized(lyr, "gatunek", [(kod, nazwa, fill(kolor)) for kod, nazwa, kolor in GATUNKI])
    # sąsiednie wydzielenia tego samego gatunku łączone w jedną plamę – bez jaśniejszych szwów na granicach
    lyr.setRenderer(QgsMergedFeatureRenderer(lyr.renderer().clone()))


# kolejność od góry; (warstwa GPKG, tytuł w projekcie, styl, grupa)
LAYERS = [
    ("poi_miejscowosci", "Nazwy miejscowości (OSM)", style_miejscowosci, "Miejscowości"),
    ("poi_szczyty", "Szczyty i przełęcze (OSM)", style_szczyty, "Teren"),
    ("poi_nazwy_terenowe", "Nazwy terenowe (OSM)", style_nazwy_terenowe, "Teren"),
    ("nazwy_terenowe_osm", "Nazwy dolin i grzbietów (OSM)", lambda l: style_nazwy_terenowe(l, True), "Teren"),
    ("poi_schroniska", "Schroniska górskie (OSM)", style_schroniska, "Turystyka"),
    ("poi_sakralne", "Kościoły, kapliczki i krzyże (OSM)", style_sakralne, "Obiekty orientacyjne"),
    ("poi_zabytki", "Zamki, ruiny i grodziska (OSM)", style_zabytki, "Obiekty orientacyjne"),
    ("pomniki_gdos", "Pomniki przyrody (GDOŚ)", style_pomniki, "Ochrona przyrody"),
    ("poi_pomniki_osm", "Pomniki przyrody (OSM)", lambda l: style_pomniki(l, True), "Obiekty orientacyjne"),
    ("poi_energetyka", "Maszty, kominy i wiatraki (OSM)", style_energetyka_punkty, "Obiekty orientacyjne"),
    ("poi_stacje", "Stacje i przystanki kolejowe (OSM)", style_stacje, "Turystyka"),
    ("poi_sklepy", "Sklepy spożywcze (OSM)", style_sklepy, "Turystyka"),
    ("poi_widokowe", "Punkty i wieże widokowe (OSM)", style_widokowe, "Turystyka"),
    ("poi_biwaki", "Biwaki, wiaty i schrony (OSM)", style_biwaki, "Turystyka"),
    ("baza_noclegowa_lp", "Baza noclegowa (LP)", style_baza, "Turystyka"),
    ("poi_zrodla", "Źródła i woda pitna (OSM)", style_zrodla, "Turystyka"),
    ("poi_skaly", "Skały i jaskinie (OSM)", style_skaly_punkty, "Teren"),
    ("szlaki_osm", "Szlaki turystyczne (OSM)", style_szlaki_osm, "Turystyka"),
    ("szlaki_lp", "Szlaki Lasów Państwowych", style_szlaki_lp, "Turystyka"),
    ("sciezki_dydaktyczne", "Ścieżki dydaktyczne (LP)", style_sciezki_dydaktyczne, "Turystyka"),
    ("zanocuj_w_lesie", "Zanocuj w lesie (LP)", style_zanocuj, "Turystyka"),
    ("cieki_osm", "Cieki (OSM)", style_cieki, "Wody"),
    ("wody_osm", "Wody powierzchniowe (OSM)", style_wody, "Wody"),
    ("granice_osm", "Granice administracyjne (OSM)", style_granice, "Granice"),
    ("ochrona_rezerwaty", "Rezerwaty przyrody (GDOŚ)", lambda l: style_ochrona(l, "rezerwaty"), "Ochrona przyrody"),
    ("ochrona_parki_narodowe", "Parki narodowe (GDOŚ)", lambda l: style_ochrona(l, "parki_narodowe"), "Ochrona przyrody"),
    ("ochrona_parki_krajobrazowe", "Parki krajobrazowe (GDOŚ)", lambda l: style_ochrona(l, "parki_krajobrazowe"),
     "Ochrona przyrody"),
    ("ochrona_natura2000", "Natura 2000 (GDOŚ)", lambda l: style_ochrona(l, "natura2000"), "Ochrona przyrody"),
    ("ochrona_ochk", "Obszary chronionego krajobrazu (GDOŚ)", lambda l: style_ochrona(l, "ochk"), "Ochrona przyrody"),
    ("ulice_osm", "Nazwy ulic (OSM)", style_ulice, "Drogi i ścieżki"),
    ("mosty_osm", "Mosty, wały i zapory (OSM)", style_mosty, "Drogi i ścieżki"),
    ("energetyka_osm", "Linie energetyczne (OSM)", style_energetyka, "Obiekty orientacyjne"),
    ("kolej_osm", "Linie kolejowe (OSM)", style_kolej, "Drogi i ścieżki"),
    ("drogi_osm", "Drogi publiczne (OSM)", style_drogi_publiczne, "Drogi i ścieżki"),
    ("drogi_lesne_osm", "Drogi leśne i ścieżki (OSM)", style_drogi, "Drogi i ścieżki"),
    ("urwiska_osm", "Urwiska (OSM)", style_urwiska, "Teren"),
    ("budynki_osm", "Budynki (OSM)", style_budynki, "Teren"),
    ("cmentarze_osm", "Cmentarze (OSM)", style_cmentarze, "Obiekty orientacyjne"),
    ("zabudowa_osm", "Tereny zabudowane (OSM)", style_zabudowa, "Miejscowości"),
    ("skaly_osm", "Skały i piargi (OSM)", style_skaly, "Teren"),
    ("poziomice", "Poziomice (EU-DEM / Copernicus DEM)", style_poziomice, "Teren"),
    ("pokrycie_osm", "Pokrycie terenu (OSM)", style_pokrycie, "Teren"),
    ("drzewostany", "Gatunek panujący w lasach państwowych (BDL)", style_drzewostany, "Lasy"),
]


# --- skala szarości ------------------------------------------------------------------------------

def szary(c):
    g = qGray(c.rgb())
    return QColor(g, g, g, c.alpha())


def _symbol_na_szarosc(sym):
    for sl in sym.symbolLayers():
        for get, set_ in ((sl.color, sl.setColor), (sl.strokeColor, sl.setStrokeColor), (sl.fillColor, sl.setFillColor)):
            if get().isValid():
                set_(szary(get()))
        for key in (QgsSymbolLayer.PropertyFillColor, QgsSymbolLayer.PropertyStrokeColor):
            prop = sl.dataDefinedProperties().property(key)
            if prop.isActive():
                sl.setDataDefinedProperty(key, QgsProperty.fromExpression(
                    f"color_grayscale_average({prop.asExpression()})"))
        if sl.subSymbol():
            _symbol_na_szarosc(sl.subSymbol())


def na_szarosc(proj):
    """Wszystkie warstwy projektu w skali szarości: podkłady, symbole (także w legendzie) i etykiety."""
    for lyr in proj.mapLayers().values():
        if isinstance(lyr, QgsRasterLayer):
            lyr.hueSaturationFilter().setGrayscaleMode(QgsHueSaturationFilter.GrayscaleLuminosity)
            continue
        # symbole zwracane przez renderer to te same obiekty, które rysuje – zmiana działa w miejscu
        for sym in lyr.renderer().symbols(QgsRenderContext()):
            _symbol_na_szarosc(sym)
        if isinstance(lyr.labeling(), QgsVectorLayerSimpleLabeling):
            s = lyr.labeling().settings()
            fmt = s.format()
            fmt.setColor(szary(fmt.color()))
            s.setFormat(fmt)
            lyr.setLabeling(QgsVectorLayerSimpleLabeling(s))


def gpkg_layers(gpkg):
    ds = ogr.Open(gpkg)
    return {ds.GetLayer(i).GetName() for i in range(ds.GetLayerCount())} if ds else set()


def zbuduj_projekt(qgz, gpkg, names, podklady, cieniowanie, view_box, title, czarno_biale=False, filtry=None):
    """names: warstwy GeoPackage magazynu wybrane do projektu; magazyn zawiera też warstwy innych obszarów.
    filtry: warstwa GeoPackage -> filtr obiektów wybranych części warstwy (warstwy.filtry).
    podklady: lista (Podklad, plik VRT z magazynu albo None dla podkładów online); widoczny jest pierwszy."""
    proj = QgsProject.instance()
    proj.clear()
    proj.setTitle(title)
    proj.setCrs(QgsCoordinateReferenceSystem("EPSG:2180"))
    # dane leżą w magazynie poza folderem obszaru – ścieżki względne psułyby się po przeniesieniu folderu
    proj.writeEntryBool("Paths", "/Absolute", True)
    present = gpkg_layers(gpkg) & names
    tree = proj.layerTreeRoot()
    groups = {}

    def add(lyr, group, visible=True):
        if not lyr.isValid():
            print(f"    ! warstwa {lyr.name()} niepoprawna – pomijam")
            return None
        if group not in groups:
            groups[group] = tree.addGroup(group)
        proj.addMapLayer(lyr, False)
        node = groups[group].addLayer(lyr)
        node.setItemVisibilityChecked(visible)
        node.setExpanded(False)
        return lyr

    for name, title_l, style, group in LAYERS:
        if name not in present or (filtry or {}).get(name) == "FALSE":
            continue
        # filtr w adresie źródła, nie przez setSubsetString(): przy wielu warstwach z jednego GeoPackage
        # dostawca OGR traci po nim połączenie i warstwa rysuje się pusta (QGIS 3.28)
        subset = f"|subset={filtry[name]}" if (filtry or {}).get(name) else ""
        lyr = QgsVectorLayer(f"{gpkg}|layername={name}{subset}", title_l, "ogr")
        if lyr.isValid():
            style(lyr)
            if name == "pokrycie_osm" and czarno_biale:
                style_pokrycie(lyr, czarno_biale)
        add(lyr, group)

    if cieniowanie:
        shade = QgsRasterLayer(wms_uri(SHADE_PARAMS), SHADE_NAME, "wms")
        if shade.isValid():
            shade.setBlendMode(QPainter.CompositionMode_Multiply)
            shade.renderer().setOpacity(0.35)
        add(shade, "Podkład")
    first = True
    for p, vrt in podklady:
        if not p.warstwa:
            continue
        if vrt:
            lyr = QgsRasterLayer(vrt, p.warstwa, "gdal")
            # odczyt z piramid zamiast pełnej rozdzielczości – inaczej eksport dużych arkuszy trwa wiele minut
            lyr.resampleFilter().setMaxOversampling(1.0)
        else:
            lyr = podklad_online(p)
        if lyr is not None and add(lyr, "Podkład", visible=first):
            first = False
    if czarno_biale:
        na_szarosc(proj)

    proj.viewSettings().setDefaultViewExtent(QgsReferencedRectangle(QgsRectangle(*view_box), proj.crs()))
    if not proj.write(qgz):
        raise RuntimeError(f"Nie udało się zapisać {qgz}")
    return proj
