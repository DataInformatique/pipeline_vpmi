# generate_rapport_anomalies.py
# Génère un rapport Excel détaillé des anomalies analytiques Odoo à corriger

from datetime import date
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import (
    PatternFill, Font, Alignment, Border, Side
)
from openpyxl.utils import get_column_letter

OUTPUT_DIR  = Path("output_data")
RAPPORT_PATH = OUTPUT_DIR / "Rapport_Anomalies_Odoo.xlsx"

# ── Palette couleurs VPMI ─────────────────────────────────────
TEAL       = "2E8699"
TEAL_LIGHT = "E8F4F6"
RED        = "C0392B"
RED_LIGHT  = "FADBD8"
ORANGE     = "E67E22"
ORANGE_LIGHT = "FDEBD0"
BLUE       = "2780C0"
BLUE_LIGHT = "D6EAF8"
GREY       = "F2F2F2"
WHITE      = "FFFFFF"
DARK       = "1A1A2E"

def _fill(hex_color: str) -> PatternFill:
    return PatternFill("solid", fgColor=hex_color)

def _font(bold=False, color=DARK, size=10, italic=False) -> Font:
    return Font(bold=bold, color=color, size=size, italic=italic)

def _border() -> Border:
    thin = Side(style="thin", color="CCCCCC")
    return Border(left=thin, right=thin, top=thin, bottom=thin)

def _align(h="left", v="center", wrap=False) -> Alignment:
    return Alignment(horizontal=h, vertical=v, wrap_text=wrap)


def _write_header(ws, row: int, headers: list, col_widths: list,
                  start_col: int = 1):
    for i, (hdr, w) in enumerate(zip(headers, col_widths), start_col):
        cell = ws.cell(row=row, column=i, value=hdr)
        cell.fill    = _fill(TEAL)
        cell.font    = _font(bold=True, color=WHITE, size=10)
        cell.alignment = _align("center")
        cell.border  = _border()
        ws.column_dimensions[get_column_letter(i)].width = w


def _write_row(ws, row_idx: int, values: list, bg: str = WHITE,
               text_color: str = DARK, bold_last=False):
    for j, val in enumerate(values, 1):
        cell = ws.cell(row=row_idx, column=j, value=str(val) if val is not None else "")
        cell.fill      = _fill(bg)
        is_last        = (j == len(values))
        cell.font      = _font(color=text_color, bold=(bold_last and is_last))
        cell.alignment = _align(wrap=(j == len(values)))
        cell.border    = _border()


# ── Onglet Résumé ─────────────────────────────────────────────

def _sheet_resume(wb: Workbook, an: pd.DataFrame):
    ws = wb.active
    ws.title = "Résumé"
    ws.sheet_view.showGridLines = False

    # Titre
    ws.merge_cells("A1:E1")
    c = ws["A1"]
    c.value     = "VPMI — Rapport d'anomalies analytiques Odoo"
    c.fill      = _fill(TEAL)
    c.font      = _font(bold=True, color=WHITE, size=14)
    c.alignment = _align("center")
    ws.row_dimensions[1].height = 30

    ws.merge_cells("A2:E2")
    c = ws["A2"]
    c.value     = f"Généré le {date.today().strftime('%d/%m/%Y')}  —  {len(an)} anomalies détectées"
    c.fill      = _fill(TEAL_LIGHT)
    c.font      = _font(italic=True, size=10)
    c.alignment = _align("center")

    # Résumé chiffré
    headers = ["Catégorie d'anomalie", "Source", "Priorité", "Nb lignes", "Action requise", "Responsable"]
    widths  = [45, 12, 16, 10, 55, 22]
    _write_header(ws, 4, headers, widths)

    sections = [
        ("A/B/C manquants — charges sans code analytique",
         "F_Charges", "HAUTE",
         (an["source"]=="F_Charges") & (an["criticite"]=="HAUTE") & an["anomalie"].str.contains("manquant", case=False, na=False),
         "Comptabilité : ouvrir chaque pièce dans Odoo et ajouter les niveaux A, B, C",
         "Comptabilité"),
        ("Niveau C incorrect (type client en charges)",
         "F_Charges", "Avertissement",
         (an["source"]=="F_Charges") & an["anomalie"].str.contains("incorrect", case=False, na=False),
         "Remplacer C par une nature de charge : FRAIS RH, LOYERS, FRAIS TRANSPORT…",
         "Comptabilité"),
        ("GROUPE abusif — charge sans classification précise",
         "F_Charges", "Avertissement",
         (an["source"]=="F_Charges") & an["anomalie"].str.contains("groupe abusif", case=False, na=False),
         "Vérifier si une clé de répartition existe, ajouter C et E si possible",
         "Comptabilité + Direction"),
        ("Type de charge non identifié",
         "F_Charges", "Avertissement",
         (an["source"]=="F_Charges") & an["anomalie"].str.contains("non identifié", case=False, na=False),
         "Compléter le code analytique de la ligne dans Odoo",
         "Comptabilité"),
        ("Type client manquant — niveau C absent",
         "F_Ventes", "Avertissement",
         (an["source"]=="F_Ventes") & an["anomalie"].str.contains("type client manquant", case=False, na=False),
         "ADV : compléter la fiche contact client avec C = PHARMACIE / GROSSISTES…",
         "ADV"),
        ("Potentiel client manquant — niveau E absent (DROM)",
         "F_Ventes", "Info",
         (an["source"]=="F_Ventes") & an["anomalie"].str.contains("potentiel", case=False, na=False),
         "ADV : ajouter E - POT A/B/C/D sur les fiches clients DROM",
         "ADV / Commercial"),
        ("Corrections orthographe auto-appliquées",
         "F_Ventes", "Info",
         (an["source"]=="F_Ventes") & an["anomalie"].str.contains("orthographe", case=False, na=False),
         "Corriger dans Odoo : GROSSISTE→GROSSISTES, DISTRIBUTEUR→DISTRIBUTEURS…",
         "ADV / Comptabilité"),
    ]

    colors = {
        "HAUTE":         (RED,   RED_LIGHT),
        "Avertissement": (ORANGE, ORANGE_LIGHT),
        "Info":          (BLUE,   BLUE_LIGHT),
    }

    for i, (label, source, prio, mask, action, resp) in enumerate(sections, 5):
        nb = int(mask.sum())
        bg_txt, bg_row = colors.get(prio, (DARK, GREY))
        row_vals = [label, source, prio, nb, action, resp]
        for j, val in enumerate(row_vals, 1):
            cell = ws.cell(row=i, column=j, value=val)
            cell.fill   = _fill(bg_row if i % 2 == 0 else WHITE)
            cell.border = _border()
            cell.alignment = _align(wrap=(j in (5,)))
            if j == 3:
                cell.font = _font(bold=True, color=bg_txt, size=10)
            elif j == 4:
                cell.font = _font(bold=True, size=10)
                cell.alignment = _align("center")
            else:
                cell.font = _font(size=10)
        ws.row_dimensions[i].height = 28

    ws.column_dimensions["A"].width = 45
    ws.freeze_panes = "A5"


# ── Onglet détaillé générique ─────────────────────────────────

def _sheet_detail(wb: Workbook, an: pd.DataFrame, title: str, mask,
                  prio: str, action: str, responsable: str, tab_color: str):

    ws = wb.create_sheet(title=title[:31])
    ws.sheet_view.showGridLines = False
    ws.sheet_properties.tabColor = tab_color

    # Titre
    ws.merge_cells("A1:F1")
    c = ws["A1"]
    c.value     = title
    c.fill      = _fill(TEAL)
    c.font      = _font(bold=True, color=WHITE, size=12)
    c.alignment = _align("center")
    ws.row_dimensions[1].height = 28

    # Action + Responsable
    ws.merge_cells("A2:F2")
    c = ws["A2"]
    c.value     = f"Action : {action}"
    c.fill      = _fill(TEAL_LIGHT)
    c.font      = _font(italic=True, size=9)
    c.alignment = _align(wrap=True)
    ws.row_dimensions[2].height = 20

    ws.merge_cells("A3:F3")
    c = ws["A3"]
    c.value     = f"Responsable : {responsable}"
    c.fill      = _fill(TEAL_LIGHT)
    c.font      = _font(bold=True, size=9, color=TEAL)
    c.alignment = _align()

    subset = an[mask].reset_index(drop=True)
    nb = len(subset)

    ws.merge_cells("A4:F4")
    c = ws["A4"]
    c.value = f"{nb} anomalie(s) — Priorité : {prio}"
    c.font  = _font(bold=True, size=10, color=RED if prio == "HAUTE" else ORANGE if prio == "Avertissement" else BLUE)
    c.alignment = _align()

    _, bg_row = {"HAUTE": (RED, RED_LIGHT), "Avertissement": (ORANGE, ORANGE_LIGHT),
                 "Info": (BLUE, BLUE_LIGHT)}.get(prio, (DARK, GREY))

    headers = ["N° pièce / ligne", "Source", "Partenaire", "Criticité", "Anomalie", "Statut"]
    widths  = [22, 12, 28, 16, 60, 22]
    _write_header(ws, 5, headers, widths)

    for i, (_, row) in enumerate(subset.iterrows(), 6):
        bg = bg_row if i % 2 == 0 else WHITE
        vals = [
            row.get("id_ligne", ""),
            row.get("source", ""),
            row.get("partenaire", ""),
            row.get("criticite", ""),
            row.get("anomalie", ""),
            row.get("statut", ""),
        ]
        for j, val in enumerate(vals, 1):
            cell = ws.cell(row=i, column=j, value=str(val)[:200])
            cell.fill      = _fill(bg)
            cell.font      = _font(size=9)
            cell.border    = _border()
            cell.alignment = _align(wrap=(j == 5))
        ws.row_dimensions[i].height = 18 if len(str(vals[4])) < 80 else 32

    ws.freeze_panes = "A6"


# ── Onglet Glossaire ──────────────────────────────────────────

def _sheet_glossaire(wb: Workbook):
    ws = wb.create_sheet("Nomenclature A-B-C-D-E")
    ws.sheet_view.showGridLines = False
    ws.sheet_properties.tabColor = TEAL

    ws.merge_cells("A1:E1")
    c = ws["A1"]
    c.value = "Nomenclature officielle VPMI — Référentiel analytique Odoo"
    c.fill  = _fill(TEAL)
    c.font  = _font(bold=True, color=WHITE, size=12)
    c.alignment = _align("center")
    ws.row_dimensions[1].height = 28

    rows = [
        ("Niveau", "Rôle", "Utilisation Ventes", "Utilisation Charges", "Valeurs officielles"),
        ("A", "Zone", "DROM · AFRIQUE · GROUPE", "DROM · AFRIQUE · GROUPE", "DROM, AFRIQUE, GROUPE"),
        ("B", "Pays / Territoire",
         "GUADELOUPE · MARTINIQUE · GUYANE · COTE D IVOIRE · SENEGAL · REGION · TOUT PAYS",
         "Idem — TOUT PAYS si charge groupe",
         "GUADELOUPE, MARTINIQUE, GUYANE, COTE D IVOIRE, REGION, TOUT PAYS"),
        ("C", "Nature principale",
         "PHARMACIE · GROSSISTES · DISTRIBUTEURS · GMS · BOUTIQUE BB · ECOMMERCE",
         "ACHAT DE MARCHANDISES · FRAIS RH · FRAIS TRANSPORT · CHARGE MARKETING · LOYERS · FRAIS FONCTIONNEMENT",
         "Voir colonne Ventes ou Charges selon contexte"),
        ("D", "Détail complémentaire",
         "GPT LPC · GPT PHARMAGUYANE · GPT WINOULA (groupements)",
         "DEPOT LUCE · SALAIRE · BIODERMA · BIOLANE · AVOCAT · BANQUE",
         "Groupement ou objet analytique"),
        ("E", "Potentiel / Service",
         "POT A · POT B · POT C · POT D",
         "SERVICE ADV · SERVICE LOGISTIQUE · SERVICE COMMERCIAL · SERVICE DIRECTION · SERVICE MARKETING",
         "Potentiel client DROM ou service interne"),
        ("", "", "", "", ""),
        ("Orthographe officielle", "", "", "", ""),
        ("GROSSISTES", "(pas GROSSISTE)", "", "", ""),
        ("DISTRIBUTEURS", "(pas Distributeur)", "", "", ""),
        ("COTE D IVOIRE", "(pas RCI, pas Côte d'Ivoire)", "", "", ""),
        ("ECOMMERCE", "(pas E-COMMERCE)", "", "", ""),
    ]

    widths = [20, 22, 45, 50, 40]
    for col_idx, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(col_idx)].width = w

    for i, row_vals in enumerate(rows, 2):
        is_header = (i == 2)
        for j, val in enumerate(row_vals, 1):
            cell = ws.cell(row=i, column=j, value=val)
            cell.border = _border()
            cell.alignment = _align(wrap=True)
            if is_header:
                cell.fill = _fill(TEAL)
                cell.font = _font(bold=True, color=WHITE, size=10)
            elif row_vals[0] in ("Orthographe officielle",):
                cell.fill = _fill(TEAL_LIGHT)
                cell.font = _font(bold=True, size=10, color=TEAL)
            elif i % 2 == 0:
                cell.fill = _fill(GREY)
                cell.font = _font(size=9)
            else:
                cell.fill = _fill(WHITE)
                cell.font = _font(size=9)

    ws.freeze_panes = "A3"


# ── Point d'entrée ────────────────────────────────────────────

def generer_rapport():
    an = pd.read_csv(OUTPUT_DIR / "Journal_Anomalies.csv", encoding="utf-8-sig", sep=";")

    wb = Workbook()

    _sheet_resume(wb, an)

    detail_sections = [
        ("1. A-B-C manquants",
         (an["source"]=="F_Charges") & (an["criticite"]=="HAUTE") & an["anomalie"].str.contains("manquant", case=False, na=False),
         "HAUTE",
         "Ouvrir chaque pièce dans Odoo > onglet Analytique > ajouter A (zone), B (territoire), C (nature).",
         "Comptabilité",
         RED),
        ("2. C incorrect en charges",
         (an["source"]=="F_Charges") & an["anomalie"].str.contains("incorrect", case=False, na=False),
         "Avertissement",
         "Remplacer la valeur C (type client) par une nature de charge : FRAIS RH, LOYERS, FRAIS TRANSPORT…",
         "Comptabilité",
         ORANGE),
        ("3. GROUPE abusif",
         (an["source"]=="F_Charges") & an["anomalie"].str.contains("groupe abusif", case=False, na=False),
         "Avertissement",
         "Vérifier si une clé de répartition est définie. Ajouter C et E si la charge concerne un service précis.",
         "Comptabilité + Direction",
         ORANGE),
        ("4. Type non identifié",
         (an["source"]=="F_Charges") & an["anomalie"].str.contains("non identifié", case=False, na=False),
         "Avertissement",
         "Compléter le code analytique de la ligne (minimum A/B/C) dans Odoo.",
         "Comptabilité",
         ORANGE),
        ("5. Type client manquant",
         (an["source"]=="F_Ventes") & an["anomalie"].str.contains("type client manquant", case=False, na=False),
         "Avertissement",
         "Compléter la fiche contact client : ajouter C = PHARMACIE / GROSSISTES / GMS…",
         "ADV",
         ORANGE),
        ("6. Potentiel manquant DROM",
         (an["source"]=="F_Ventes") & an["anomalie"].str.contains("potentiel", case=False, na=False),
         "Info",
         "Ajouter E - POT A / POT B / POT C / POT D sur les fiches clients DROM.",
         "ADV / Commercial",
         BLUE),
    ]

    for title, mask, prio, action, resp, color in detail_sections:
        if mask.sum() > 0:
            _sheet_detail(wb, an, title, mask, prio, action, resp, color)

    _sheet_glossaire(wb)

    wb.save(RAPPORT_PATH)
    print(f"Rapport Excel généré : {RAPPORT_PATH}")
    print(f"  {len(an)} anomalies — {wb.sheetnames}")


if __name__ == "__main__":
    generer_rapport()
