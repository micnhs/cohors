"""FICTIONAL construction data (Aufbau) per product: bill of materials / component tree, assembly and joining steps,
interfaces, schematic drawings (vector shapes for pdfkit_min.Doc.drawing) and a clinical data summary.

Everything is FICTIONAL demo/test data – suppliers, drawings, studies and numbers are invented. Material grades and
standards are real public standard designations (e.g. ASTM F2063 nitinol, ASTM F136 Ti-6Al-4V ELI).

BOM item keys: item (hierarchical number), parent (item or None), name, material, standard, dims, supplier, process,
lot_key (prefix of the component-lot entry in the lot record, resolves the supplier lot per production lot),
hazards (HAZ ids of TD-xx-03), tests (DV ids of TD-xx-02 and lot test keys of the LR records).
"""
from __future__ import annotations


def _b(item, parent, name, material, standard, dims, supplier, process, lot_key=None, hazards=(), tests=()):
    return {"item": item, "parent": parent, "name": name, "material": material, "standard": standard, "dims": dims,
            "supplier": supplier, "process": process, "lot_key": lot_key, "hazards": list(hazards), "tests": list(tests)}


def _zigzag(x0, x1, y0, y1, n):
    pts, step = [], (x1 - x0) / n
    for i in range(n + 1):
        pts.append((x0 + i * step, y0 if i % 2 == 0 else y1))
    return ("poly", pts)


HOUSE = "Example Cardio-Ortho Ltd, Werk Galway (fiktiv)"

# ================================================================================================ AVTX (TAVI)
_avtx_frame_l = [(81, 20), (81, 50), (87, 80), (80, 120), (75, 155)]
_avtx_frame_r = [(159, 20), (159, 50), (153, 80), (160, 120), (165, 155)]
AVTX_DRAW = [
    ("rect", 81, 20, 78, 30, 0.88),
    ("poly", _avtx_frame_l), ("poly", _avtx_frame_r),
    _zigzag(81, 159, 20, 35, 12), _zigzag(81, 159, 35, 50, 12), _zigzag(84, 156, 50, 80, 8),
    _zigzag(84, 157, 80, 120, 6), _zigzag(78, 162, 120, 155, 6),
    ("poly", [(87, 80), (103, 64), (120, 72)]), ("poly", [(120, 72), (137, 64), (153, 80)]),
    ("line", 120, 72, 120, 100), ("line", 87, 80, 87, 104), ("line", 153, 80, 153, 104),
    ("dim", 30, 20, 30, 155, "H 45,0"), ("dim", 81, 8, 159, 8, "Ø 26,0 (±0,3)"),
    ("leader", 215, 150, 163, 145, "1.1 Rahmen Outflow-Krone (NiTi, ASTM F2063)"),
    ("leader", 215, 120, 154, 98, "1.2 Kommissurpfosten (Naht 1.5)"),
    ("leader", 215, 92, 138, 68, "1.3 Segel 3x Rinderperikard 0,30 mm"),
    ("leader", 215, 62, 159, 57, "1.4 innere Dichtschürze PET"),
    ("leader", 215, 34, 160, 30, "1.4 äußere Dichtschürze PET (PVL-Abdichtung)"),
    ("leader", 215, 8, 158, 22, "Einstrom / Verankerungszone: Radialkraft RRF >= 40 N"),
    # crimped capsule (delivery system interface)
    ("rect", 410, 100, 80, 20), ("label", 395, 126, "2.3 Kapsel gecrimpt Ø 5,9"),
    ("line", 375, 110, 410, 110), ("label", 362, 100, "2.1 Schaft"), ("dim", 410, 92, 490, 92, "45 mm"),
]
AVTX = {
    "bom": [
        _b("1", None, "Klappenprothese AVTX-26 (Implantat)", "Baugruppe", "ISO 5840-1/-3", "Ø 26,0 ± 0,3 mm; H 45,0 ± 0,5 mm",
           HOUSE, "Endmontage Reinraum ISO 7, Lagerung in Glutaraldehyd 0,2 %", None, ["HAZ-AVTX-01", "HAZ-AVTX-03", "HAZ-AVTX-05"],
           ["DV-AVTX-01", "DV-AVTX-02", "eoa", "rf"]),
        _b("1.1", "1", "Stentrahmen (selbstexpandierend)", "Nitinol Ni 55,8 %, superelastisch", "ASTM F2063-18; Af ASTM F2082",
           "Rohr Ø 7,0 x 0,45 mm; Strebenbreite 0,25 ± 0,01 mm; Af 15-25 °C", "Example Nitinol Alloys GmbH, DE (fiktiv)",
           "Laserschneiden (Faserlaser), Formsetzen 3-stufig 500 °C, Sandstrahlen, Elektropolieren, Passivieren", "Nitinol-Rohr",
           ["HAZ-AVTX-01", "HAZ-AVTX-07"], ["DV-AVTX-03", "DV-AVTX-04", "DV-AVTX-05", "af", "od", "rrf"]),
        _b("1.2", "1.1", "Kommissurpfosten (3x, integriert)", "Nitinol (Teil von 1.1)", "ASTM F2063", "Höhe 14 mm, Nahtfenster 2 x 0,6 mm",
           "Example Nitinol Alloys GmbH, DE (fiktiv)", "integral lasergeschnitten", "Nitinol-Rohr", ["HAZ-AVTX-03"], ["DV-AVTX-02"]),
        _b("1.3", "1", "Segel (3x)", "Rinderperikard, 0,2 % Glutaraldehyd fixiert, Anti-Kalzifizierung (fiktives Verfahren AC-3)",
           "ISO 22442-1/-2/-3; ISO 5840-1 Anh.", "Dicke 0,30 mm (0,25-0,35), Segelhöhe 13,5 mm", "Example Pericardial Tissue Ltd, IE (fiktiv)",
           "Gewebeauswahl (Dickenmessung 100 %), Fixierung, Laserzuschnitt, Kalzifizierungsbehandlung", "Perikard-Charge",
           ["HAZ-AVTX-03"], ["DV-AVTX-01", "DV-AVTX-02", "leaf", "glut"]),
        _b("1.4", "1", "Dichtschürze innen/außen", "PET-Gewebe 40 den, Leinwandbindung", "ISO 7198", "Höhe innen 12 mm, außen 8 mm",
           "Example Polyester Fabrics BV, NL (fiktiv)", "Ultraschallschneiden, Heißsiegeln der Kanten", "PET-Gewebe", ["HAZ-AVTX-05"],
           ["DV-AVTX-01", "seal"]),
        _b("1.5", "1", "Nahtmaterial", "PTFE monofil USP 5-0 / 4-0", "USP <881>", "ca. 220 Einzelstiche je Klappe",
           "Example Suture Products, US (fiktiv)", "Handnaht unter Mikroskop, Knoten 4-fach, 100 % Sichtprüfung", None, ["HAZ-AVTX-03"], ["DV-AVTX-02"]),
        _b("1.6", "1", "Röntgenmarker (3x)", "Pt-Ir 90/10", "ASTM B684", "Ø 0,8 x 1,0 mm", "PlatiMark SA, CH (fiktiv)",
           "Einpressen in Rahmenösen", None, [], ["DV-AVTX-04"]),
        _b("2", None, "Einführsystem AVTX-DS (nicht implantierbar)", "Baugruppe", "ISO 10555-1; ISO 5840-3", "Nutzlänge 110 cm",
           HOUSE, "Montage, EO-Sterilisation (getrennt von der Klappe)", None, ["HAZ-AVTX-01"], ["DV-AVTX-06", "crimp", "endo"]),
        _b("2.1", "2", "Außenschaft", "Pebax 72D/55D, PTFE-Liner, Edelstahl-Geflecht 1.4401", "ISO 10555-1", "18 Fr äquivalent",
           "Example Catheter Extrusion Ltd, IE (fiktiv)", "Coextrusion, Reflow-Lamination", None, [], ["DV-AVTX-06"]),
        _b("2.2", "2", "Innenschaft / Führungsdrahtlumen", "PEEK/PTFE", "ISO 10555-1", "Lumen 0,038\"", "Example Catheter Extrusion Ltd, IE (fiktiv)",
           "Extrusion", None, [], ["DV-AVTX-06"]),
        _b("2.3", "2", "Kapsel", "Nitinol-Geflecht, PET-Liner", "ASTM F2063", "Ø 5,9 mm (max. 6,10), Länge 45 mm",
           "Example Nitinol Alloys GmbH, DE (fiktiv)", "Flechten, Laminieren", None, ["HAZ-AVTX-01"], ["crimp"]),
        _b("2.4", "2", "Griff mit Freisetzungsrad", "PC/ABS, Edelstahl-Spindel", "IEC 62366-1", "-", "Example Moulding Plastics, IE (fiktiv)",
           "Spritzguss, Montage", None, ["HAZ-AVTX-01"], ["DV-AVTX-06"]),
    ],
    "assembly": [
        ("M10", "Rahmen formsetzen und elektropolieren", "3 Formsetzschritte 500 °C/10 min, Wasserabschreckung; EP 1,2 V", "Af (DSC) je Los, Maßprüfung 100 %"),
        ("M20", "Segel zuschneiden und paaren", "Dickenklasse 0,28-0,32 mm je Klappe gepaart (Δ <= 0,02 mm)", "Dickenmessung 100 %"),
        ("M30", "Schürzen an Rahmen nähen", "innen 3 Lagen, außen 1 Lage; Stichabstand 1,0 mm", "Sichtprüfung 100 %"),
        ("M40", "Segel an Kommissurpfosten und Scallop nähen", "Doppelstich, PTFE 5-0", "Koaptation im Stehtest 100 %"),
        ("M50", "Funktionsprüfung", "Pulsatile Kurzprüfung (Stichprobe), Leckage statisch 100 %", "EOA, RF je Los"),
        ("M60", "Lagerung / Sterilisation Klappe", "Glutaraldehyd 0,2 %, terminale Flüssigsterilisation", "Restglutaraldehyd, Endotoxin"),
        ("M70", "Crimpen (im OP, durch Anwender)", "Eiswasser 0-8 °C, Crimp-Tool AVTX-CT, Kapsel <= 6,10 mm", "IFU 6.3; Simulated Use DV-AVTX-06"),
    ],
    "interfaces": [
        ("Rahmen / Annulus (Patient)", "1.1 Einstromzone - nativer Annulus", "Oversizing 10-20 % (Perimeter); RRF >= 40 N bei 23 mm", "HAZ-AVTX-01 Migration, HAZ-AVTX-07 Reizleitung"),
        ("Rahmen / Segel", "1.2 Kommissurpfosten - 1.3 Segel (Naht 1.5)", "Nahtkraft >= 8 N je Kommissur", "HAZ-AVTX-03 Thrombose (Segelbeweglichkeit)"),
        ("Rahmen / Schürze", "1.1 - 1.4", "lückenlose Abdichtung Einstrom 12 mm", "HAZ-AVTX-05 PVL"),
        ("Klappe / Einführsystem", "1.1 - 2.3 Kapsel", "Haltekraft im Kapselsitz >= 15 N; Rücknahme bis 80 % möglich", "HAZ-AVTX-01 Fehlplatzierung"),
    ],
    "drawing": {"shapes": AVTX_DRAW, "height": 165, "caption": "Abb. 1 AVTX-26 – Seitenansicht Klappe (schematisch, Maße in mm) und Kapsel des Einführsystems"},
    "clinical": [
        ("EXCO-AVTX-FIM (fiktiv)", "First-in-Man, prospektiv, einarmig", "62", "12 Monate", "Gesamtmortalität 30 d", "1,6 % (1/62)"),
        ("EXCO-AVTX-PIVOT (fiktiv)", "prospektiv multizentrisch, EU/UK", "412", "24 Monate", "VARC-3 Device Success 30 d", "94,2 %; mittl. Gradient 8,9 mmHg; PVL >= mäßig 1,7 %; Migration 0,5 %"),
        ("EXCO-AVTX-PMCF-01 (fiktiv)", "PMCF-Register", "1.180 (laufend)", "5 Jahre", "Klappenthrombose (HALT) 1 J", "2,9 %; neue Schrittmacher 9,6 %"),
    ],
}

# ================================================================================================ JLD (DES)
_jld = [("rect", 20, 100, 216, 36)]
for i in range(9):
    _jld.append(_zigzag(20 + i * 24, 20 + i * 24 + 18, 100, 136, 1))
    _jld.append(_zigzag(20 + i * 24, 20 + i * 24 + 18, 136, 100, 1))
for i in range(8):
    _jld.append(("line", 38 + i * 24, 118, 44 + i * 24, 118))
JLD_DRAW = _jld + [
    ("dim", 20, 88, 236, 88, "L 18,0 mm"), ("dim", 8, 100, 8, 136, "Ø 3,0"),
    ("leader", 90, 160, 60, 136, "1.1 Stentplattform CoCr L-605, Strebe 81 µm"),
    ("leader", 120, 72, 140, 118, "1.1.1 Verbinder (Link) 2 je Ring"),
    # strut cross section
    ("rect", 330, 60, 60, 54, 0.75), ("rect", 330, 114, 60, 12, 0.92), ("rect", 330, 126, 60, 0.1),
    ("dim", 320, 60, 320, 114, "81 µm"), ("dim", 400, 114, 400, 126, "7 µm"),
    ("leader", 420, 150, 390, 122, "1.2 PLGA + 1.3 Sirolimus 1,4 µg/mm²"),
    ("leader", 420, 70, 390, 88, "1.1 Strebe L-605, EP"),
    ("label", 330, 44, "Querschnitt Strebe (abluminal oben, schematisch)"),
    ("rect", 20, 20, 216, 14), ("label", 20, 8, "2.1 Ballon Nylon 12 (NP 9 atm, RBP 16 atm) mit 2.3 Pt-Ir-Markern"),
    ("rect", 60, 20, 4, 14, 0.4), ("rect", 192, 20, 4, 14, 0.4),
]
JLD = {
    "bom": [
        _b("1", None, "Stent JL-DES 3,0 x 18 mm (Implantat)", "Baugruppe", "ISO 25539-2", "Ø 3,0 mm x 18 mm, 9 Ringe",
           HOUSE, "Endmontage, Crimpen auf Ballon, EO-Sterilisation", None, ["HAZ-JLD-01", "HAZ-JLD-03"], ["DV-JLD-01", "DV-JLD-02"]),
        _b("1.1", "1", "Stentplattform", "Co-Cr-Legierung L-605 (Co-20Cr-15W-10Ni)", "ASTM F90; ISO 5832-5",
           "Rohr Ø 1,80 x 0,090 mm; Strebe 81 µm (76-86)", "Example Stent Tubing Inc., US (fiktiv)",
           "Femtosekunden-Laserschneiden, Entgraten, Glühen 1.150 °C, Elektropolieren, Passivieren", "Stentrohr L-605",
           ["HAZ-JLD-01", "HAZ-JLD-04"], ["DV-JLD-01", "DV-JLD-02", "DV-JLD-06", "strut"]),
        _b("1.1.1", "1.1", "Verbinder (Links)", "L-605 (Teil von 1.1)", "ASTM F90", "2 je Ring, Breite 70 µm", "Example Stent Tubing Inc., US (fiktiv)",
           "integral lasergeschnitten", "Stentrohr L-605", ["HAZ-JLD-01"], ["DV-JLD-02"]),
        _b("1.2", "1", "Polymerbeschichtung abluminal", "PLGA 85:15 (Mw ca. 120 kDa), bioresorbierbar ca. 3 Monate", "SP-JLD-COAT",
           "Schichtdicke 7 µm (5,0-9,0)", "Example Resorbable Polymers AG, CH (fiktiv)", "Ultraschall-Sprühbeschichtung (Spray Coater SB-1/SB-2), Trocknung 40 °C Vakuum",
           "PLGA", ["HAZ-JLD-01", "HAZ-JLD-02"], ["DV-JLD-03", "ct", "def", "part"]),
        _b("1.3", "1.2", "Wirkstoff Sirolimus", "Sirolimus (Rapamycin), Ph. Eur.", "Wirkstoff-Masterfile (fiktiv)",
           "1,4 µg/mm² (ca. 118 µg), 90-110 % LC", "Example Pharma Ingredients, IT (fiktiv)", "in PLGA gelöst (Sprühlösung 1:1), Inline-Gravimetrie",
           "Sirolimus API", ["HAZ-JLD-01", "HAZ-JLD-03"], ["DV-JLD-04", "lc", "av", "rel7"]),
        _b("2", None, "Ballonkatheter (Rapid Exchange)", "Baugruppe", "ISO 10555-1/-4", "Nutzlänge 142 cm, Crossing-Profil 1,02 mm",
           HOUSE, "Montage, Falten/Wickeln, Crimpen", None, ["HAZ-JLD-04"], ["DV-JLD-05", "burst", "np", "sec"]),
        _b("2.1", "2", "Ballon", "Polyamid 12, semi-compliant", "ISO 10555-4", "NP 9 atm, RBP 16 atm", "Example Catheter Extrusion Ltd, IE (fiktiv)",
           "Blasformen, Falten 3-fach", "Ballon", ["HAZ-JLD-04"], ["DV-JLD-05", "burst", "np"]),
        _b("2.2", "2", "Katheterschaft", "Hypotube 1.4401 proximal, Pebax distal, hydrophile Beschichtung", "ISO 10555-1",
           "142 ± 2 cm", "Example Catheter Extrusion Ltd, IE (fiktiv)", "Laserschweißen Übergang, Tauchbeschichtung", None, ["HAZ-JLD-04"], ["DV-JLD-05"]),
        _b("2.3", "2.1", "Röntgenmarker (2x)", "Pt-Ir 90/10", "ASTM B684", "Länge 1,0 mm", "PlatiMark SA, CH (fiktiv)", "Crimpen auf Innenschaft", None, [], []),
    ],
    "assembly": [
        ("M10", "Laserschneiden und Elektropolieren", "Femtosekundenlaser; EP Massenabtrag 12-15 µm", "Strebendicke Stichprobe, REM Oberfläche"),
        ("M20", "Beschichten", "Spray Coater SB-1 oder SB-2, 3 Durchgänge, Düse US-120 kHz", "Schichtgewicht 100 % (Gravimetrie), Defekte REM Stichprobe"),
        ("M30", "Trocknung / Lösungsmittelentfernung", "40 °C, < 10 mbar, 48 h", "Restlösungsmittel GC"),
        ("M40", "Crimpen auf Ballon", "Iris-Crimper 45 °C", "Stent-Haltekraft (sec), Profil 100 %"),
        ("M50", "Verpackung, EO-Sterilisation", "ISO 11135, Parametrische Freigabe", "EO-Rückstände (eo), Endotoxin (endo)"),
    ],
    "interfaces": [
        ("Strebe / Beschichtung", "1.1 - 1.2", "Haftung ohne Delamination nach Expansion auf RBP", "HAZ-JLD-02 Partikel, HAZ-JLD-01 Thrombose (Beschichtungsdefekt)"),
        ("Beschichtung / Wirkstoff", "1.2 - 1.3", "Gehalt 90-110 % LC, Gleichförmigkeit AV <= 15", "HAZ-JLD-01 / HAZ-JLD-03 (Unter-/Überdosierung)"),
        ("Stent / Ballon", "1 - 2.1", "Haltekraft >= 1,5 N", "HAZ-JLD-04 Stentdislokation"),
        ("Stent / Gefäßwand (Patient)", "1.1", "Recoil <= 5 %, Malapposition vermeiden (Nachdilatation <= RBP)", "HAZ-JLD-01"),
    ],
    "drawing": {"shapes": JLD_DRAW, "height": 165, "caption": "Abb. 1 JL-DES 3,0 x 18 – Stent (abgerollt/seitlich), Strebenquerschnitt mit Beschichtung, Ballon (schematisch)"},
    "clinical": [
        ("EXCO-JLD-RCT (fiktiv)", "randomisiert vs. Referenz-DES, Nichtunterlegenheit", "1.040", "12 Monate", "Target Lesion Failure 12 M", "5,8 % vs. 6,1 % (NI erfüllt)"),
        ("EXCO-JLD-RCT (fiktiv)", "dto.", "1.040", "12 Monate", "Definitive/wahrscheinliche Stentthrombose (ARC-2)", "0,7 %"),
        ("EXCO-JLD-PMCF (fiktiv)", "All-comers-Register", "3.200 (laufend)", "5 Jahre", "Stentthrombose 1 J", "0,9 %"),
    ],
}

# ================================================================================================ GLVR (hip stem)
GLVR_DRAW = [
    ("poly", [(70, 10), (58, 70), (48, 120), (40, 150), (60, 165), (95, 172), (105, 160), (92, 120), (86, 70), (76, 10), (70, 10)]),
    ("rect", 44, 110, 52, 50, 0.9),
    ("poly", [(60, 165), (95, 172), (128, 200)]), ("poly", [(105, 160), (140, 190)]),
    ("rect", 126, 188, 14, 18), ("circle", 148, 210, 22),
    ("dim", 20, 10, 20, 172, "L 165 (Gr. 12)"), ("dim", 72, 220, 148, 220, "Offset 44"),
    ("leader", 230, 210, 160, 214, "3 Kugelkopf 32 mm (nicht im Lieferumfang)"),
    ("leader", 230, 188, 138, 196, "1.4 Konus 12/14 (5°43')"),
    ("leader", 230, 166, 101, 166, "1.1.1 Hals-Schaft-Übergang R 2,00 (1,80-2,20)"),
    ("leader", 230, 138, 96, 135, "1.2 VPS-Ti + 1.3 HA (proximal 60 mm)"),
    ("leader", 230, 90, 88, 85, "1.1 Schaft Ti-6Al-4V ELI, geschmiedet"),
    ("leader", 230, 40, 76, 30, "distale Einspannung ISO 7206-4 (D = 80 mm)"),
    ("label", 112, 150, "CCD 135°"),
]
GLVR = {
    "bom": [
        _b("1", None, "Hüftschaft GLVR-STEM-12 (zementfrei)", "Baugruppe", "ISO 21534; ISO 7206-1", "L 165 mm, CCD 135°, Offset 44 mm",
           HOUSE, "Endbearbeitung, Beschichtung (extern), Reinigung, Gamma-Sterilisation 25-40 kGy", None,
           ["HAZ-GLVR-02", "HAZ-GLVR-07"], ["DV-GLVR-01", "DV-GLVR-02", "ccd", "dose"]),
        _b("1.1", "1", "Schaftkörper", "Ti-6Al-4V ELI", "ASTM F136; ISO 5832-3", "Gesenkschmiederohling 172 mm", "Example Titanium Forgings Ltd, UK (fiktiv)",
           "Gesenkschmieden 950 °C, Glühen, 5-Achs-Fräsen, Kugelstrahlen Halsbereich", "Schmiedelos", ["HAZ-GLVR-02"],
           ["DV-GLVR-01", "DV-GLVR-02", "rm", "rp", "a", "alpha"]),
        _b("1.1.1", "1.1", "Hals-Schaft-Übergangsradius", "Ti-6Al-4V ELI (Teil von 1.1)", "Zeichnung GLVR-Z-0012",
           "R 2,00 mm (1,80-2,20); Alpha-Case <= 5 µm", HOUSE, "Fräsen, Polieren, Kugelstrahlen (Druckeigenspannung)", "Schmiedelos",
           ["HAZ-GLVR-02"], ["DV-GLVR-02", "rad", "alpha"]),
        _b("1.2", "1", "Proximale Beschichtung VPS-Titan", "Reintitanpulver Grade 2, vakuumplasmagespritzt", "ASTM F1580; ASTM F1147/F1044",
           "300-500 µm, Porosität 30-50 %", "Example Surface Coatings GmbH, DE (fiktiv)", "Vakuumplasmaspritzen (VPS)", "Ti-Pulver VPS",
           ["HAZ-GLVR-07"], ["DV-GLVR-03", "vps", "adh", "shear"]),
        _b("1.3", "1.2", "Hydroxylapatit-Deckschicht", "HA, plasmagespritzt", "ISO 13779-2/-3", "50-90 µm, Kristallinität >= 45 %",
           "Example Surface Coatings GmbH, DE (fiktiv)", "atmosphärisches Plasmaspritzen", "HA-Pulver", ["HAZ-GLVR-07"], ["DV-GLVR-03", "ha", "cryst"]),
        _b("1.4", "1", "Konus 12/14", "Ti-6Al-4V ELI (Teil von 1.1)", "Zeichnung GLVR-Z-0012; ISO 7206-10", "Kegelwinkel 5°43' ± 2'", HOUSE,
           "Drehen, Rauheit Ra 0,8-1,6 µm", "Schmiedelos", ["HAZ-GLVR-11"], ["DV-GLVR-04"]),
    ],
    "assembly": [
        ("M10", "Schmieden und Wärmebehandlung", "950 °C, Glühen 700 °C/1 h Vakuum", "Gefüge, Rm/Rp0,2/A (Zugprobe je Schmiedelos)"),
        ("M20", "Fräsen und Konusdrehen", "5-Achs-CNC, Konus 12/14", "Maße 100 %, Radius Hals-Schaft (rad) Stichprobe"),
        ("M30", "Kugelstrahlen Halsbereich", "Almen-Intensität 0,15-0,25 mmA", "Abdeckung >= 100 %"),
        ("M40", "Beschichtung VPS + HA (Lieferant)", "Maskierung distal/Konus", "Schichtdicke, Haftung (adh), Scher (shear) je Charge"),
        ("M50", "Reinigung, Verpackung, Gamma-Sterilisation", "25-40 kGy", "Dosimetrie (dose)"),
    ],
    "interfaces": [
        ("Schaft / Kugelkopf", "1.4 Konus 12/14 - Kopf (separates Produkt)", "Abzugskraft >= 2.000 N nach Fügen 4 kN", "HAZ-GLVR-11 Luxation (Kopfgröße), Korrosion/Fretting"),
        ("Hals / Schaft (intern)", "1.1.1 Radius", "Ermüdung ISO 7206-6: 5.340 N, 10 Mio. Zyklen ohne Bruch", "HAZ-GLVR-02 Ermüdungsbruch"),
        ("Beschichtung / Knochen (Patient)", "1.2/1.3", "Primärstabilität press-fit, Osseointegration", "HAZ-GLVR-07 aseptische Lockerung"),
        ("Beschichtung / Substrat", "1.2 - 1.1", "Haftzugfestigkeit >= 22 MPa, Scher >= 20 MPa", "HAZ-GLVR-07 (Delamination)"),
    ],
    "drawing": {"shapes": GLVR_DRAW, "height": 235, "scale": 0.8, "caption": "Abb. 1 Gelvaro GLVR-STEM-12 – Ansicht a.p. (schematisch, Maße in mm)"},
    "clinical": [
        ("EXCO-GLVR-COHORT (fiktiv)", "prospektive Kohorte, 4 Zentren", "318", "5 Jahre", "Revision jeglicher Ursache", "2,2 % (KM-Überleben 97,8 %)"),
        ("NJR/EPRD-Abgleich (fiktiv)", "Registerauswertung", "6.900", "bis 7 Jahre", "Revision wegen Schaftbruch", "0,06 %"),
        ("EXCO-GLVR-PMCF (fiktiv)", "PMCF-Registerbeteiligung", "laufend", "10 Jahre", "Aseptische Lockerung", "jährliche Auswertung PSUR"),
    ],
}

# ================================================================================================ LRV (knee)
LRV_DRAW = [
    ("poly", [(60, 150), (60, 180), (110, 200), (170, 195), (205, 170), (210, 140), (190, 125), (175, 140), (170, 165), (120, 175), (85, 165), (80, 150), (60, 150)]),
    ("rect", 70, 100, 140, 26, 0.85),
    ("rect", 62, 84, 156, 16, 0.6),
    ("rect", 64, 78, 152, 6, 0.93),
    ("poly", [(125, 84), (128, 40), (152, 40), (155, 84)]),
    ("dim", 62, 66, 218, 66, "ML 71"), ("dim", 236, 100, 236, 126, "Inlay 9-15"),
    ("leader", 300, 190, 205, 172, "1.1 Femurkomponente CoCrMo (ASTM F75)"),
    ("leader", 300, 120, 212, 113, "1.3 Inlay UHMWPE-XL + Vit. E"),
    ("leader", 300, 96, 218, 92, "1.2 Tibiaplateau CoCrMo"),
    ("leader", 300, 72, 216, 80, "1.2.1 Unterseite korundgestrahlt Ra 3,0-6,0 µm + Zementmantel"),
    ("leader", 300, 40, 152, 52, "1.2.2 Kiel / Stem"),
    ("label", 70, 128, "1.3.1 Verriegelung (Snap-fit)"),
]
LRV = {
    "bom": [
        _b("1", None, "Knieendoprothese Lorvinta CR Gr. 4 (zementiert)", "Baugruppe (3 sterile Einzelkomponenten)", "ISO 21536; ISO 7207-1",
           "Femur 4 / Tibia 4 / Inlay 9-15 mm", HOUSE, "Getrennte Verpackung, Femur/Tibia Gamma, Inlay EO", None,
           ["HAZ-LRV-04", "HAZ-LRV-06"], ["DV-LRV-01"]),
        _b("1.1", "1", "Femurkomponente CR", "CoCrMo-Gusslegierung", "ASTM F75; ISO 5832-4", "AP 60 mm; Gleitfläche Ra <= 0,05 µm",
           "Example Cobalt Castings Ltd, UK (fiktiv)", "Feinguss, HIP, Schleifen, Hochglanzpolieren", "Gusslos Femur", ["HAZ-LRV-04", "HAZ-LRV-11"],
           ["DV-LRV-01", "rm", "raf"]),
        _b("1.2", "1", "Tibiaplateau", "CoCrMo-Gusslegierung", "ASTM F75; ISO 5832-4", "ML 71 x AP 48 mm; Planarität <= 0,10 mm",
           "Example Cobalt Castings Ltd, UK (fiktiv)", "Feinguss, HIP, Fräsen Verriegelung", "Gusslos Tibia", ["HAZ-LRV-06"], ["DV-LRV-02", "plan"]),
        _b("1.2.1", "1.2", "Zementseite (Unterseite) korundgestrahlt", "CoCrMo, Strahlmittel Korund (Al2O3)", "Ra 3,0-6,0 µm (ISO 4287)",
           "Ra 4,3 µm nominal", "Example Grit Blasting, IE (fiktiv)", "Druckstrahlen Korund F60 (Spez.), 4 bar, 100 mm", "Strahlmittel Korund",
           ["HAZ-LRV-06"], ["DV-LRV-04", "rat", "push"]),
        _b("1.2.2", "1.2", "Kiel / Stem", "CoCrMo (Teil von 1.2)", "ASTM F75", "Länge 40 mm", "Example Cobalt Castings Ltd, UK (fiktiv)",
           "integral gegossen", "Gusslos Tibia", ["HAZ-LRV-06"], ["DV-LRV-02"]),
        _b("1.3", "1", "Tibia-Inlay CR", "UHMWPE GUR 1020, hochvernetzt 75 kGy, Vitamin E 0,1-0,3 %", "ISO 5834-2; ASTM F2695; ASTM F2565",
           "Höhen 9/11/13/15 mm", "Example Polyethylene Materials GmbH, DE (fiktiv)", "Formpressen, Bestrahlung, Fräsen", "Inlay", ["HAZ-LRV-04"],
           ["DV-LRV-01", "DV-LRV-03", "vite", "ox"]),
        _b("1.3.1", "1.3", "Verriegelungsmechanismus (Snap-fit)", "UHMWPE / CoCrMo-Rand", "ASTM F1814", "Auszugskraft >= 1.500 N", HOUSE,
           "Fräsen", "Inlay", ["HAZ-LRV-04"], ["DV-LRV-03"]),
    ],
    "assembly": [
        ("M10", "Guss, HIP, Wärmebehandlung", "Feinguss; HIP 1.200 °C/100 MPa", "Rm je Gusslos, Röntgen 100 %"),
        ("M20", "Fräsen/Polieren Gleitflächen", "Femur Ra <= 0,05 µm", "Ra Femur (raf)"),
        ("M30", "Korundstrahlen Tibia-Unterseite", "Spez.: Korund F60, 4 bar, Abstand 100 mm, 30 s", "Ra Tibia (rat) Stichprobe 5/Los"),
        ("M40", "Inlay fertigen", "Formpressen, 75 kGy Vernetzung, Vit.-E-Dotierung", "Vit. E (vite), Oxidationsindex (ox)"),
        ("M50", "Implantation (Anwender)", "Zementiertechnik: gepulste Lavage, Zement in Teigphase auf Implantat und Knochen", "IFU 6.2"),
    ],
    "interfaces": [
        ("Tibiaplateau / Knochenzement / Knochen", "1.2.1 - PMMA", "Zement-Implantat-Haftung Push-out >= 5,0 MPa; Ra 3,0-6,0 µm", "HAZ-LRV-06 Debonding / Lockerung"),
        ("Femur / Inlay (Artikulation)", "1.1 - 1.3", "Verschleiß <= 10 mg/Mio. Zyklen (ISO 14243-1)", "HAZ-LRV-04, Osteolyse"),
        ("Inlay / Tibiaplateau", "1.3.1 - 1.2", "Auszug >= 1.500 N; Micromotion <= 50 µm", "HAZ-LRV-04 Instabilität"),
    ],
    "drawing": {"shapes": LRV_DRAW, "height": 215, "scale": 0.8, "caption": "Abb. 1 Lorvinta CR Gr. 4 – Sagittalansicht (schematisch, Maße in mm)"},
    "clinical": [
        ("EXCO-LRV-COHORT (fiktiv)", "prospektive Kohorte", "402", "5 Jahre", "Revision jeglicher Ursache", "2,7 %"),
        ("EXCO-LRV-COHORT (fiktiv)", "dto.", "402", "2 Jahre", "Radiolucent lines Tibia > 2 mm", "1,5 %"),
        ("EXCO-LRV-PMCF (fiktiv)", "Register (NJR/EPRD-Beteiligung)", "laufend", "10 Jahre", "Aseptische Lockerung Tibia", "jährliche Auswertung PSUR"),
    ],
}

# ================================================================================================ SDC (cervical disc)
SDC_DRAW = [
    ("rect", 40, 120, 160, 14, 0.8), ("rect", 40, 56, 160, 14, 0.8),
    ("poly", [(105, 134), (112, 166), (128, 166), (135, 134)]), ("poly", [(105, 56), (112, 24), (128, 24), (135, 56)]),
    ("poly", [(60, 70), (80, 92), (120, 104), (160, 92), (180, 70)]),
    ("poly", [(60, 120), (80, 102), (120, 104), (160, 102), (180, 120)]),
    ("dim", 20, 56, 20, 134, "H 6,00 (5,90-6,10)"), ("dim", 145, 134, 145, 166, "Kiel 3,00"),
    ("dim", 40, 8, 200, 8, "Footprint AP 14 / ML 16"),
    ("leader", 290, 160, 130, 150, "1.1.1 Kiel kranial (Primärstabilität)"),
    ("leader", 290, 130, 200, 127, "1.1 Endplatte kranial Ti-6Al-4V ELI"),
    ("leader", 290, 100, 175, 96, "1.3 Gleitkern UHMWPE + Vit. E (Ta-Marker)"),
    ("leader", 290, 70, 200, 63, "1.2 Endplatte kaudal + 1.4 VPS-Ti Rz 60-120 µm"),
]
SDC = {
    "bom": [
        _b("1", None, "Bandscheibenprothese SpinaDisc-C SDC-6", "Baugruppe (vormontiert)", "ISO 18192-1; ASTM F2346", "H 6,0 mm, M 16 x 14 mm",
           HOUSE, "Montage, Gamma-Sterilisation", None, ["HAZ-SDC-02", "HAZ-SDC-04"], ["DV-SDC-02", "h", "dose"]),
        _b("1.1", "1", "Endplatte kranial", "Ti-6Al-4V ELI", "ASTM F136; ISO 5832-3", "Dicke 1,6 mm", "Example Titanium Forgings Ltd, UK (fiktiv)",
           "Drehen/Fräsen aus Stangenmaterial", "Ti-Stangenmaterial", ["HAZ-SDC-02"], ["DV-SDC-02", "rm"]),
        _b("1.1.1", "1.1", "Kiel kranial", "Ti-6Al-4V ELI (Teil von 1.1)", "Zeichnung SDC-Z-0006", "3,00 mm (2,90-3,10)", HOUSE, "Fräsen",
           "Ti-Stangenmaterial", ["HAZ-SDC-02", "HAZ-SDC-08"], ["DV-SDC-03", "keel", "push"]),
        _b("1.2", "1", "Endplatte kaudal mit Kiel", "Ti-6Al-4V ELI", "ASTM F136", "Dicke 1,6 mm; Kiel 3,00 mm", "Example Titanium Forgings Ltd, UK (fiktiv)",
           "Drehen/Fräsen", "Ti-Stangenmaterial", ["HAZ-SDC-02", "HAZ-SDC-04"], ["DV-SDC-03", "keel", "push"]),
        _b("1.4", "1", "Knochenkontaktbeschichtung VPS-Ti", "Reintitan, vakuumplasmagespritzt", "ASTM F1580", "Rz 60-120 µm, 150-250 µm",
           "Example Surface Coatings GmbH, DE (fiktiv)", "VPS", "Ti-Pulver VPS", ["HAZ-SDC-02", "HAZ-SDC-06"], ["DV-SDC-04", "rz", "adh"]),
        _b("1.3", "1", "Gleitkern", "UHMWPE, Vitamin E stabilisiert", "ISO 5834-2; ASTM F2695", "sphärisch R 12 mm", "Example Polyethylene Materials GmbH, DE (fiktiv)",
           "Formpressen, Fräsen", "PE-Kern", ["HAZ-SDC-04"], ["DV-SDC-01", "ox"]),
        _b("1.3.1", "1.3", "Röntgenmarker", "Tantal", "ASTM F560", "Ø 1,0 mm", "PlatiMark SA, CH (fiktiv)", "Einpressen", None, [], []),
    ],
    "assembly": [
        ("M10", "Fräsen Endplatten und Kiele", "5-Achs-CNC", "Kielhöhe (keel) 100 %"),
        ("M20", "VPS-Beschichtung (Lieferant)", "Maskierung Gelenkfläche", "Rz, Haftung (adh)"),
        ("M30", "Kern einsetzen, Vormontage", "Klemmung im Inserter", "Gesamthöhe (h) 100 %"),
        ("M40", "Push-out-Prüfung (zerstörend, Stichprobe)", "Kunstknochen 20 pcf, ASTM F2346-Adaption", "Push-out (push) >= 150 N"),
        ("M50", "Implantation (Anwender)", "Endplattenpräparation ohne Kortikalisresektion, Distraktion begrenzen", "IFU 6.1"),
    ],
    "interfaces": [
        ("Endplatte / Wirbelkörper (Patient)", "1.1.1/1.2 Kiel + 1.4", "Push-out >= 150 N; Subsidence-Kennwert Kp >= 1.000 N/mm", "HAZ-SDC-02/-08 Migration, HAZ-SDC-04"),
        ("Endplatte / Gleitkern", "1.1 - 1.3", "Verschleiß <= 3 mg/Mio. Zyklen; ROM ± 10°", "HAZ-SDC-06 HO (indirekt)"),
    ],
    "drawing": {"shapes": SDC_DRAW, "height": 175, "caption": "Abb. 1 SpinaDisc-C SDC-6 – Lateralansicht (schematisch, Maße in mm)"},
    "clinical": [
        ("EXCO-SDC-IDE-like (fiktiv)", "prospektiv vs. ACDF (historische Kontrolle)", "164", "24 Monate", "Composite Success 24 M", "83,5 %"),
        ("EXCO-SDC-IDE-like (fiktiv)", "dto.", "164", "24 Monate", "Migration > 3 mm / Explantation", "0,6 % / 0,6 %"),
        ("EXCO-SDC-PMCF (fiktiv)", "PMCF-Kohorte", "laufend", "7 Jahre", "Heterotope Ossifikation McAfee III-IV", "jährliche Auswertung PSUR"),
    ],
}

# ================================================================================================ DVL (ICD)
DVL_DRAW = [
    ("poly", [(40, 20), (40, 120), (60, 140), (190, 140), (210, 120), (210, 20), (190, 4), (60, 4), (40, 20)]),
    ("rect", 70, 140, 110, 34, 0.92), ("circle", 150, 157, 7), ("rect", 156, 154, 24, 6),
    ("rect", 52, 18, 82, 60, 0.82), ("rect", 140, 18, 30, 60, 0.7), ("rect", 174, 18, 28, 60, 0.7),
    ("rect", 52, 86, 150, 40, 0.94), ("rect", 96, 128, 8, 12, 0.5), ("rect", 140, 128, 8, 12, 0.5),
    ("label", 60, 46, "1.3 Zelle"), ("label", 141, 46, "1.4a"), ("label", 175, 46, "1.4b"),
    ("label", 60, 104, "1.5 Hybridschaltung / ASIC"),
    ("dim", 40, -6, 210, -6, "64 mm"), ("dim", 222, 4, 222, 140, "51 mm"),
    ("leader", 300, 168, 180, 157, "1.2 Header Epoxid, DF-4-Port, Silikondichtungen"),
    ("leader", 300, 140, 148, 134, "1.6 Durchführungen (Pt/Al2O3, hermetisch)"),
    ("leader", 300, 110, 202, 106, "1.5 Hybrid: HV-Schalter, Ladeschaltung, Telemetrie"),
    ("leader", 300, 76, 202, 60, "1.4 HV-Kondensatoren 2 x 180 µF"),
    ("leader", 300, 40, 134, 40, "1.3 Zelle 1,86 Ah (Example Battery Industries, fiktiv)"),
    ("leader", 300, 10, 210, 12, "1.1 Gehäuse Ti Grade 1, lasergeschweißt (aktive Elektrode)"),
]
DVL = {
    "bom": [
        _b("1", None, "ICD-Aggregat Dunvoral VR (DVL-ICD-VR)", "Baugruppe", "ISO 14708-1/-6; ISO 27186", "64 x 51 x 10 mm; 31 cm³; 70 g",
           HOUSE, "Montage Reinraum, Laserschweißen, He-Lecktest, EO-Sterilisation", None,
           ["HAZ-DVL-01", "HAZ-DVL-03", "HAZ-DVL-05"], ["DV-DVL-02", "DV-DVL-03", "iq", "tch", "e40", "eo"]),
        _b("1.1", "1", "Gehäuse (2 Halbschalen)", "Titan Grade 1", "ISO 5832-2; ASTM F67", "Wandstärke 0,30 mm", "Example Hermetic Housings, CH (fiktiv)",
           "Tiefziehen, Laserschweißen (Nd:YAG), Helium-Lecktest", None, ["HAZ-DVL-03", "HAZ-DVL-07"], ["DV-DVL-04", "he"]),
        _b("1.2", "1", "Header mit DF-4-Anschluss", "Epoxidharz (Gießharz), Silikondichtungen, Kontakte MP35N", "ISO 27186 (DF-4)",
           "Steckerbohrung DF-4, Setscrew M2", "Example Header Connectors Ltd, IE (fiktiv)", "Gießen, Aushärten, Kontaktschweißen an Durchführungen",
           None, ["HAZ-DVL-05"], ["DV-DVL-04", "iso"]),
        _b("1.3", "1", "Batteriezelle Li/SVO-CFx-Hybrid", "Lithium-Anode, SVO/CFx-Kathode, Separator (mikroporös PP), Elektrolyt LiAsF6/PC-DME",
           "SP-DVL-BAT-03; IEC 60086-4 (Sicherheit, analog)", "1,86 Ah nominal (>= 1,800 Ah); OCV 3,15-3,25 V; Ri <= 0,80 Ohm",
           "Example Battery Industries, US (fiktiv)", "Zellfertigung beim Lieferanten; Eingangsprüfung: OCV, Ri 100 %, Kapazität zerstörend n=3 je Zellenlos",
           "Zellenlos", ["HAZ-DVL-01"], ["DV-DVL-01", "DV-DVL-02", "cap", "ri", "ocv"]),
        _b("1.3.1", "1.3", "Separator", "mikroporöses Polypropylen 25 µm", "Lieferantenspezifikation", "25 µm", "Example Battery Industries, US (fiktiv)",
           "Wickeln (Lieferant) – Prozessänderung CN-VC-2025-04 ab VC-2506-xx", "Zellenlos", ["HAZ-DVL-01"], ["DV-DVL-01"]),
        _b("1.4", "1", "Hochvolt-Kondensatoren (2x)", "Aluminium-Elektrolyt, flach", "SP-DVL-CAP-01", "2 x 180 µF, 370 V", "Example Capacitor Components, JP (fiktiv)",
           "Formierung beim Lieferanten; Reformierung im Aggregat", "Kondensatorlos", ["HAZ-DVL-01"], ["DV-DVL-03", "tch", "e40"]),
        _b("1.5", "1", "Hybridschaltung", "Keramiksubstrat, ASIC, HV-Schalter, Telemetrie 402 MHz", "IEC 60601-1 (analog); ISO 14708-1",
           "Ruhestrom Aggregat <= 10 µA", "Example Electronic Modules GmbH, DE (fiktiv)", "SMT, Drahtbonden, Underfill, Burn-in 72 h", "Hybridlos",
           ["HAZ-DVL-03", "HAZ-DVL-05"], ["DV-DVL-03", "DV-DVL-04", "iq"]),
        _b("1.5.1", "1.5", "Firmware 3.4.x", "Software Klasse C", "IEC 62304", "Version 3.4.2", HOUSE, "SW-Entwicklung IEC 62304", None,
           ["HAZ-DVL-05"], ["DV-DVL-05"]),
        _b("1.6", "1", "Durchführungen (6x)", "Pt-Ir-Pins in Al2O3, Goldlot", "ISO 14708-1", "He-Leckrate <= 1e-9 mbar l/s", "Example Hermetic Housings, CH (fiktiv)",
           "Hartlöten, Laserschweißen in Gehäuse", None, ["HAZ-DVL-03"], ["DV-DVL-04", "he", "iso"]),
    ],
    "assembly": [
        ("M10", "Eingangsprüfung Zelle", "OCV, Ri 100 %; Kapazität zerstörend n=3 je Zellenlos", "cap, ri, ocv"),
        ("M20", "Hybrid-Burn-in", "72 h, 60 °C", "Ruhestrom, Funktion"),
        ("M30", "Integration Zelle/Kondensator/Hybrid", "Isolationsfolien, Punktschweißen Zellableiter", "Durchgang, Isolation"),
        ("M40", "Gehäuse schließen", "Laserschweißen Halbschalen unter Argon", "He-Lecktest (he) 100 %"),
        ("M50", "Header gießen und anbinden", "Epoxid 2K, Aushärtung 80 °C", "Isolationswiderstand (iso)"),
        ("M60", "Endprüfung", "Ladezeit 40 J (tch), abgegebene Energie (e40), Ruhestrom (iq)", "100 % je Aggregat"),
        ("M70", "EO-Sterilisation", "ISO 11135", "EO-Rückstände (eo)"),
    ],
    "interfaces": [
        ("Header / Elektrode (Patient)", "1.2 DF-4-Port - Elektrode DF-4 (Fremd- oder Eigenprodukt)", "ISO 27186 Steckmaße, Setscrew 0,1 Nm", "HAZ-DVL-05 Oversensing (Kontaktproblem)"),
        ("Zelle / Hybrid", "1.3 - 1.5", "Ruhestrom <= 10 µA; ERI-Detektion Spannungs-/Impedanzbasiert", "HAZ-DVL-01 Batterieerschöpfung"),
        ("Zelle / HV-Kondensator", "1.3 - 1.4 via 1.5 Ladeschaltung", "Ladezeit 40 J <= 10 s (BOL)", "HAZ-DVL-01 (verlängerte Ladezeit als Frühindikator)"),
        ("Hybrid / Durchführung / Header", "1.5 - 1.6 - 1.2", "Isolation >= 100 MOhm (MDR-Generation), >= 80 MOhm (Gen. 1)", "HAZ-DVL-03 niederohmiger Strompfad"),
        ("Gehäuse / Tasche (Patient)", "1.1", "aktive Elektrode; glatte Oberfläche", "HAZ-DVL-07 Tascheninfektion"),
    ],
    "drawing": {"shapes": DVL_DRAW, "height": 185, "caption": "Abb. 1 Dunvoral ICD VR – Innenaufbau (schematisch, Gehäusehälfte entfernt, Maße in mm)"},
    "clinical": [
        ("EXCO-DVL-PIVOT (fiktiv)", "prospektiv multizentrisch", "286", "12 Monate", "Komplikationsfreiheit 6 M", "95,1 %"),
        ("EXCO-DVL-PIVOT (fiktiv)", "dto.", "286", "12 Monate", "Effektive Defibrillation (induziertes VF)", "98,6 %"),
        ("Remote-Monitoring-Auswertung (fiktiv)", "Gerätedaten", "8.400", "bis 6 Jahre", "Vorzeitige Batterieerschöpfung", "0,04 % (Stand Q3/2025)"),
    ],
}

CONSTRUCTION = {"AVTX": AVTX, "JLD": JLD, "GLVR": GLVR, "LRV": LRV, "SDC": SDC, "DVL": DVL}
