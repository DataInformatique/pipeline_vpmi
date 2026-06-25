# generate_guide_pdf.py
# Génère le guide technique complet du pipeline VPMI DROM
# Usage : python generate_guide_pdf.py
# Sortie : GUIDE_PIPELINE_VPMI_DROM.pdf

from fpdf import FPDF, XPos, YPos
from pathlib import Path
from datetime import datetime

OUTPUT_PATH = Path(__file__).parent / "GUIDE_PIPELINE_VPMI_DROM.pdf"
FONT_DIR    = "C:/Windows/Fonts/"

C_BLEU   = (31,  73, 125)
C_STEEL  = (70, 130, 180)
C_ORANGE = (204, 102,   0)
C_GRIS_F = (245, 245, 245)
C_GRIS_B = (180, 180, 180)
C_GRIS_T = (80,  80,  80)
C_BLANC  = (255, 255, 255)


class Guide(FPDF):

    def __init__(self):
        super().__init__(orientation="P", unit="mm", format="A4")
        self.set_auto_page_break(auto=True, margin=18)
        self.set_margins(18, 15, 18)
        self._toc: list[tuple[int, str, int]] = []
        self.add_font("Arial",    "",  FONT_DIR + "arial.ttf")
        self.add_font("Arial",    "B", FONT_DIR + "arialbd.ttf")
        self.add_font("Arial",    "I", FONT_DIR + "ariali.ttf")
        self.add_font("Consolas", "",  FONT_DIR + "consola.ttf")

    def header(self):
        if self.page_no() <= 2:
            return
        self.set_font("Arial", "I", 7)
        self.set_text_color(*C_GRIS_T)
        self.cell(0, 5, "Pipeline VPMI DROM  |  Guide technique", align="L")
        self.cell(0, 5, f"Page {self.page_no()}", align="R")
        self.ln(1)
        self.set_draw_color(*C_GRIS_B)
        self.set_line_width(0.3)
        self.line(self.l_margin, self.get_y(), self.w - self.r_margin, self.get_y())
        self.ln(4)

    def footer(self):
        if self.page_no() <= 1:
            return
        self.set_y(-12)
        self.set_font("Arial", "I", 7)
        self.set_text_color(*C_GRIS_T)
        self.cell(0, 5,
                  f"Généré le {datetime.now().strftime('%d/%m/%Y')}  |  Confidentiel VPMI",
                  align="C")

    def cover(self):
        self.add_page()
        self.set_fill_color(*C_BLEU)
        self.rect(0, 0, self.w, 65, "F")
        self.set_y(14)
        self.set_font("Arial", "B", 28)
        self.set_text_color(*C_BLANC)
        self.cell(0, 13, "VPMI DROM", align="C", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.set_font("Arial", "B", 17)
        self.cell(0, 9, "Pipeline de données  -  Guide technique",
                  align="C", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.set_font("Arial", "I", 10)
        self.cell(0, 7,
                  "Documentation complète pour la prise en main et la maintenance",
                  align="C", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.set_y(78)
        self.set_font("Arial", "B", 12)
        self.set_text_color(*C_BLEU)
        self.cell(0, 8,
                  "Périmètre : Guadeloupe  |  Martinique  |  Guyane française",
                  align="C", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        # Boîte description
        self.set_y(96)
        lm, rm = self.l_margin, self.r_margin
        bw = self.w - lm - rm
        self.set_fill_color(*C_GRIS_F)
        self.set_draw_color(*C_GRIS_B)
        self.set_line_width(0.5)
        self.rect(lm, self.get_y(), bw, 46, "FD")
        self.set_xy(lm + 5, self.get_y() + 4)
        self.set_font("Arial", "B", 10)
        self.set_text_color(*C_BLEU)
        self.cell(0, 6, "Objet de ce document", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.set_x(lm + 5)
        self.set_font("Arial", "", 9)
        self.set_text_color(50, 50, 50)
        self.multi_cell(bw - 10, 5,
            "Ce guide décrit en détail l'architecture, le fonctionnement et la "
            "maintenance du pipeline Python ETL VPMI DROM. Il est destiné à tout "
            "collaborateur reprenant le projet : data analyst, développeur, comptable "
            "référente ou responsable SI. Il couvre l'installation, les sources de "
            "données, les règles de transformation, les contrôles qualité et les "
            "procédures d'exploitation.")
        self.set_y(157)
        for label, val in [
            ("Technologie",    "Python 3.11+ / pandas / fpdf2"),
            ("Source données", "Odoo 16 (API XML-RPC) + exports CSV fallback"),
            ("Sortie",         "CSV UTF-8 -> Power BI Desktop"),
            ("Auteur",         "VPMI  -  Pôle Data"),
            ("Version",        f"1.0  -  {datetime.now().strftime('%B %Y')}"),
            ("Confidentialité","Document interne VPMI"),
        ]:
            self.set_x(lm)
            self.set_font("Arial", "B", 9)
            self.set_text_color(*C_BLEU)
            self.cell(50, 7, label + " :", border="B")
            self.set_font("Arial", "", 9)
            self.set_text_color(50, 50, 50)
            self.cell(0, 7, val, border="B", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.set_fill_color(*C_BLEU)
        self.rect(0, self.h - 20, self.w, 20, "F")
        self.set_y(self.h - 14)
        self.set_font("Arial", "I", 8)
        self.set_text_color(*C_BLANC)
        self.cell(0, 6, "CONFIDENTIEL  -  usage interne VPMI uniquement", align="C")

    def h1(self, num: str, titre: str):
        self.add_page()
        self._toc.append((1, f"{num}. {titre}", self.page_no()))
        self.set_fill_color(*C_BLEU)
        self.set_text_color(*C_BLANC)
        self.set_font("Arial", "B", 13)
        self.cell(0, 10, f"   {num}. {titre}", fill=True,
                  new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.ln(4)
        self.set_text_color(0, 0, 0)

    def h2(self, titre: str):
        self._toc.append((2, "      " + titre, self.page_no()))
        self.ln(2)
        self.set_font("Arial", "B", 11)
        self.set_text_color(*C_STEEL)
        self.cell(0, 7, titre, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.set_draw_color(*C_STEEL)
        self.set_line_width(0.4)
        self.line(self.l_margin, self.get_y(), self.l_margin + 85, self.get_y())
        self.ln(3)
        self.set_text_color(0, 0, 0)

    def h3(self, titre: str):
        self.ln(1)
        self.set_font("Arial", "B", 10)
        self.set_text_color(*C_BLEU)
        self.cell(0, 6, titre, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.ln(1)
        self.set_text_color(0, 0, 0)

    def body(self, txt: str, indent: int = 0):
        self.set_font("Arial", "", 9)
        self.set_text_color(40, 40, 40)
        self.set_x(self.l_margin + indent)
        self.multi_cell(self.w - self.l_margin - self.r_margin - indent, 5, txt)
        self.ln(1)

    def li(self, txt: str, indent: int = 5):
        self.set_font("Arial", "", 9)
        self.set_text_color(40, 40, 40)
        self.set_x(self.l_margin + indent)
        self.cell(5, 5, "-")
        self.multi_cell(self.w - self.get_x() - self.r_margin, 5, txt)

    def code(self, bloc: str, label: str = ""):
        self.ln(1)
        if label:
            self.set_font("Arial", "I", 8)
            self.set_text_color(*C_GRIS_T)
            self.set_x(self.l_margin)
            self.cell(0, 4, label, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.set_fill_color(28, 28, 36)
        self.set_text_color(*C_BLANC)
        self.set_font("Consolas", "", 7.5)
        lines = bloc.strip().split("\n")
        h = len(lines) * 4.3 + 4
        self.set_x(self.l_margin)
        self.rect(self.l_margin, self.get_y(),
                  self.w - self.l_margin - self.r_margin, h, "F")
        self.set_y(self.get_y() + 2)
        for line in lines:
            self.set_x(self.l_margin + 3)
            self.cell(0, 4.3, line, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.set_text_color(0, 0, 0)
        self.ln(3)

    def note(self, titre: str, txt: str, bg=(235, 242, 250), color=None):
        if color is None:
            color = C_STEEL
        self.ln(2)
        bw = self.w - self.l_margin - self.r_margin
        self.set_fill_color(*color)
        self.set_text_color(*C_BLANC)
        self.set_font("Arial", "B", 9)
        self.set_x(self.l_margin)
        self.cell(bw, 6, "  " + titre, fill=True, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.set_fill_color(*bg)
        self.set_text_color(40, 40, 40)
        self.set_font("Arial", "", 9)
        self.set_x(self.l_margin)
        self.multi_cell(bw, 5, "  " + txt, fill=True)
        self.ln(2)

    def warn(self, txt: str):
        self.note("  Attention", txt, bg=(255, 243, 205), color=C_ORANGE)

    def tableau(self, headers, rows, widths=None):
        bw = self.w - self.l_margin - self.r_margin
        if widths is None:
            widths = [bw / len(headers)] * len(headers)
        self.set_font("Arial", "B", 8)
        self.set_fill_color(*C_BLEU)
        self.set_text_color(*C_BLANC)
        self.set_x(self.l_margin)
        for h, w in zip(headers, widths):
            self.cell(w, 6, h, border=1, fill=True, align="C")
        self.ln()
        self.set_text_color(40, 40, 40)
        alt = False
        for row in rows:
            self.set_font("Arial", "", 8)
            self.set_fill_color(245, 245, 245) if alt else self.set_fill_color(255, 255, 255)
            self.set_x(self.l_margin)
            for cell, w in zip(row, widths):
                self.cell(w, 5.5, str(cell), border=1, fill=True)
            self.ln()
            alt = not alt
        self.ln(2)

    def toc(self):
        self.add_page()
        self.set_font("Arial", "B", 14)
        self.set_text_color(*C_BLEU)
        self.cell(0, 10, "Table des matières", align="C",
                  new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.ln(3)
        for niveau, titre, page in self._toc:
            bold = "B" if niveau == 1 else ""
            sz = 9 if niveau == 1 else 8
            self.set_font("Arial", bold, sz)
            self.set_text_color(*C_BLEU if niveau == 1 else C_GRIS_T)
            indent = 0 if niveau == 1 else 8
            self.set_x(self.l_margin + indent)
            larg = self.w - self.l_margin - self.r_margin - indent - 16
            self.cell(larg, 6, titre)
            self.cell(16, 6, str(page), align="R",
                      new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            if niveau == 1:
                self.ln(1)


def build(pdf: Guide):

    # ── 1. Vue d'ensemble ────────────────────────────────────
    pdf.h1("1", "Vue d'ensemble du pipeline")

    pdf.h2("1.1  Objectif")
    pdf.body(
        "Le pipeline VPMI DROM est un programme Python qui collecte automatiquement "
        "les données comptables et commerciales depuis Odoo, les nettoie, les structure "
        "et les exporte au format CSV pour Power BI. Il couvre les trois territoires DROM "
        "de VPMI : Guadeloupe, Martinique et Guyane française."
    )
    pdf.body("Tables produites à chaque exécution :")
    for t in [
        "F_Ventes          : lignes de facturation ventes avec CA net, marges et analytiques",
        "F_Charges         : charges comptables ventilées par territoire et clé de répartition",
        "D_Client          : référentiel client enrichi (statut, potentiel, historique)",
        "D_Produit         : référentiel produit avec laboratoire et gamme",
        "F_Objectifs       : objectifs CA par territoire et laboratoire (Excel DG)",
        "D_Ref_Implantation: référentiel enseigne/officine (rempli manuellement)",
        "D_Labo_Territoires: présence des labos par territoire",
        "D_Groupements     : groupements avec territoire et tarifs",
        "Journal_Anomalies : anomalies détectées avec actions correctives Odoo",
    ]:
        pdf.li(t)

    pdf.h2("1.2  Architecture générale - flux ETL")
    pdf.code(
        "  ODOO (API XML-RPC)          CSV manuels (fallback)\n"
        "        |                            |\n"
        "        +----------------------------+\n"
        "                      |\n"
        "              [EXTRACT]  extract/\n"
        "         odoo_extractor.py   csv_loader.py\n"
        "                      |\n"
        "             [TRANSFORM]  transform/\n"
        "         ventes.py  charges.py  dimensions.py  objectifs.py\n"
        "                      |\n"
        "                 [LOAD]  load/\n"
        "                 writer.py\n"
        "                      |\n"
        "        output_data/  (CSV UTF-8 -> Power BI)",
        "Flux de données"
    )

    pdf.h2("1.3  Structure des dossiers")
    pdf.tableau(
        ["Dossier / Fichier", "Rôle"],
        [
            ["config/settings.py",        "Paramètres centraux (chemins, Odoo, périmètre DROM)"],
            ["config/utils.py",            "Fonctions utilitaires partagées (logger, parse analytique...)"],
            ["extract/odoo_extractor.py", "Extraction API XML-RPC Odoo (ventes + charges)"],
            ["extract/csv_loader.py",     "Chargement exports CSV Odoo (mode fallback)"],
            ["transform/ventes.py",        "Nettoyage et structuration F_Ventes"],
            ["transform/charges.py",       "Nettoyage, ventilation et structuration F_Charges"],
            ["transform/dimensions.py",    "Construction D_Client, D_Produit, D_Date"],
            ["transform/objectifs.py",     "Lecture Excel DG -> F_Objectifs, D_Labo, D_Groupements"],
            ["load/writer.py",             "Ecriture CSV UTF-8-sig pour Power BI"],
            ["run_pipeline.py",            "Point d'entrée unique - lance le pipeline complet"],
            ["referentiels/",              "Fichiers de référence manuels (clients, implantation, obj.)"],
            ["data_sources/",              "Exports CSV Odoo bruts (dépôt manuel si API indisponible)"],
            ["output_data/",               "Tables finales CSV lues par Power BI"],
            [".env",                       "Credentials Odoo - NE JAMAIS commiter dans Git"],
        ],
        [60, 112]
    )

    # ── 2. Installation ──────────────────────────────────────
    pdf.h1("2", "Installation et configuration")

    pdf.h2("2.1  Prérequis")
    for p in [
        "Python 3.11 ou supérieur  (vérifier : python --version)",
        "Accès réseau au serveur Odoo VPMI (URL interne ou via VPN)",
        "Dossier du projet : ...\\Documents\\vpmi_pipeline\\",
        "Power BI Desktop connecté au dossier output_data/",
    ]:
        pdf.li(p)

    pdf.h2("2.2  Installation des dépendances")
    pdf.body("Ouvrir un terminal PowerShell dans le dossier du projet :")
    pdf.code("pip install -r requirements.txt")
    pdf.tableau(
        ["Package", "Rôle"],
        [
            ["pandas",        "Manipulation des DataFrames (coeur du pipeline)"],
            ["openpyxl",      "Lecture des fichiers Excel (.xlsx) - objectifs, charges"],
            ["python-dotenv", "Chargement sécurisé du fichier .env (credentials)"],
            ["fpdf2",         "Génération de ce guide PDF"],
        ],
        [40, 132]
    )

    pdf.h2("2.3  Configuration du fichier .env")
    pdf.warn(
        "SÉCURITÉ OBLIGATOIRE : Le fichier .env contient les credentials Odoo. "
        "Il ne doit JAMAIS être commité dans Git. Le .gitignore est déjà configuré "
        "pour l'exclure. Ne jamais écrire de mot de passe dans un fichier .py."
    )
    pdf.body("Créer le fichier .env à la racine du projet :")
    pdf.code(
        "# .env - Credentials Odoo VPMI (NE PAS COMMITER)\n"
        "ODOO_URL=https://vpmi.odoo.com\n"
        "ODOO_DB=vpmi_production\n"
        "ODOO_USER=votre.email@vpmi.fr\n"
        "ODOO_PASSWORD=votre_mot_de_passe_odoo\n"
        "\n"
        "# Optionnel : chemin vers les référentiels SharePoint synchronisés\n"
        "# SHAREPOINT_REF_PATH=C:\\Users\\...\\SharePoint\\referentiels"
    )
    pdf.body(
        "Si .env n'est pas configuré, le pipeline bascule automatiquement "
        "en mode CSV (fallback) et attend les exports dans data_sources/."
    )

    # ── 3. Exécution ─────────────────────────────────────────
    pdf.h1("3", "Exécution du pipeline")

    pdf.h2("3.1  Lancement standard")
    pdf.code(
        "# Mode automatique (recommandé) : API si configurée, sinon CSV\n"
        "python run_pipeline.py\n"
        "\n"
        "# Forcer l'extraction via l'API Odoo\n"
        "python run_pipeline.py --source api\n"
        "\n"
        "# Forcer les fichiers CSV locaux (data_sources/)\n"
        "python run_pipeline.py --source csv\n"
        "\n"
        "# Sans copie horodatée dans archives/ (plus rapide)\n"
        "python run_pipeline.py --no-archive"
    )

    pdf.h2("3.2  Lancement automatique - Planificateur Windows")
    for s in [
        "Ouvrir le Planificateur de tâches Windows  (taskschd.msc)",
        "Importer la tâche : Action > Importer une tâche... > vpmi_task_scheduler.xml",
        "Vérifier le chemin vers python.exe et run_pipeline.py dans les propriétés",
        "Double-clic sur run_pipeline.bat pour un lancement manuel immédiat",
    ]:
        pdf.li(s)

    pdf.h2("3.3  Mode CSV - sans API")
    pdf.body("Déposer les exports dans data_sources/ :")
    pdf.tableau(
        ["Fichier attendu", "Contenu", "Format"],
        [
            ["*VENTES*.csv  ou  ventes*.csv",     "Export lignes de facturation Odoo", "CSV latin-1"],
            ["*CHARGES*.xlsx  ou  *charges*.csv", "Export charges comptables Odoo",    "Excel ou CSV"],
        ],
        [70, 80, 22]
    )
    pdf.note(
        "Astuce",
        "Le pipeline prend automatiquement le fichier le plus récent dans data_sources/ "
        "pour chaque type. Pas besoin de supprimer les anciens fichiers."
    )

    pdf.h2("3.4  Tables produites dans output_data/")
    pdf.tableau(
        ["Fichier CSV", "Description", "Lu par"],
        [
            ["F_Ventes.csv",            "Lignes de ventes DROM nettoyées",      "Power BI - page CA"],
            ["F_Charges.csv",           "Charges ventilées par territoire",      "Power BI - page Charges"],
            ["D_Client.csv",            "Référentiel client enrichi",            "Power BI - slicers"],
            ["D_Produit.csv",           "Référentiel produit + laboratoire",     "Power BI - produits"],
            ["F_Objectifs.csv",         "Objectifs CA mensuels DG",              "Power BI - objectifs"],
            ["D_Ref_Implantation.csv",  "Référentiel enseigne/officine",         "Power BI - implant."],
            ["D_Labo_Territoires.csv",  "Présence labos par territoire",         "Power BI - analytique"],
            ["D_Groupements.csv",       "Groupements avec tarifs",               "Power BI - filtres"],
            ["Journal_Anomalies.csv",   "Anomalies + actions correctives Odoo",  "Comptable + Data analyst"],
            ["_rapport_pipeline.csv",   "Bilan d'exécution (nb lignes/table)",   "Contrôle qualité"],
        ],
        [55, 74, 43]
    )

    # ── 4. Extraction ─────────────────────────────────────────
    pdf.h1("4", "Extraction des données")

    pdf.h2("4.1  API Odoo XML-RPC (mode recommandé)")
    pdf.body(
        "Le module extract/odoo_extractor.py se connecte à Odoo via l'API XML-RPC native, "
        "disponible sur toutes versions Odoo 14/15/16/17 Community et Enterprise. "
        "Aucun module additionnel Odoo n'est nécessaire."
    )

    pdf.h3("Filtres appliqués - Ventes (modèle account.move.line)")
    for f in [
        "Type de compte      : income / income_other  (comptes de produits)",
        "Type de mouvement   : out_invoice / out_refund  (factures client et avoirs)",
        "Type de journal     : sale  (exclut OD, transferts inter-société, stock)",
        "Date de facturation : >= date_from  (par défaut 01/01/2025)",
        "Statut              : posted  (écritures validées uniquement)",
        "Société             : VPMI GUADELOUPE, VPMI MARTINIQUE, VPMI GUYANE",
    ]:
        pdf.li(f, indent=8)

    pdf.h3("Filtres appliqués - Charges (modèle account.move.line)")
    for f in [
        "Compte    : commençant par 6  (charges classe 6 PCG)",
        "Journal   : type purchase  (factures fournisseurs uniquement)",
        "Date      : >= date_from",
        "Statut    : posted",
        "Sociétés  : VANDROMME (id=2) et WCBI (id=3)  - portent les charges DROM",
    ]:
        pdf.li(f, indent=8)

    pdf.h2("4.2  Filtre journal - point critique")
    pdf.warn(
        "Sans filtre journal, des données parasites apparaissent : "
        "transferts inter-société (ex : VPMI Martinique vers VPMI Guadeloupe), "
        "mouvements de stock, OD de régularisation. Ces lignes NE SONT PAS des "
        "ventes ou charges réelles. Le filtre est appliqué en API (journal_id.type) "
        "et en mode CSV (regex sur le nom du journal)."
    )
    pdf.body("Journaux exclus automatiquement (regex, insensible à la casse) :")
    pdf.code(
        "Exclus si le nom du journal contient :\n"
        "  OD  |  operations diverses  |  interco  |  inter-soc  |\n"
        "  transfert  |  transfer  |  stock  |  inventaire  |\n"
        "  valorisation  |  ajustement  |  regularisation  |  extourne"
    )

    pdf.h2("4.3  Colonnes attendues dans l'export CSV ventes Odoo")
    pdf.tableau(
        ["Colonne dans l'export Odoo", "Nom interne pipeline"],
        [
            ["Numéro",                                "numero_facture"],
            ["Date de facturation",                   "date_facturation"],
            ["Partenaire",                            "partenaire"],
            ["Partenaire/Référence",                  "ref_partenaire"],
            ["Société",                               "societe"],
            ["Produit",                               "produit_raw"],
            ["Produit/Code-barres",                   "ean"],
            ["Catégorie de produits",                 "categorie_produit"],
            ["Quantité",                              "quantite_raw"],
            ["Prix unitaire",                         "prix_unitaire_raw"],
            ["Remise (%)",                            "remise_raw"],
            ["Crédit / Débit",                        "credit_raw / debit_raw"],
            ["Partenaire/Liste Comptes analytiques",  "comptes_analytiques  (source prioritaire)"],
            ["Partenaire/Liste Etiquettes",           "etiquettes_analytiques  (fallback)"],
            ["Journal",                               "journal  (filtre OD/transferts)"],
        ],
        [85, 87]
    )

    # ── 5. Transformation ventes ──────────────────────────────
    pdf.h1("5", "Transformation des ventes  (transform/ventes.py)")

    pdf.h2("5.1  Étapes séquentielles de transformation")
    for code, titre, desc in [
        ("Étape 0",  "Normalisation pays",
         "Traduit les noms de pays anglais Odoo en français. "
         "Exemples : French Guiana -> Guyane française, Reunion -> La Réunion."),
        ("Étape 1",  "Filtrage périmètre DROM",
         "Conserve uniquement les lignes des 3 sociétés VPMI DROM "
         "(VPMI GUADELOUPE, VPMI MARTINIQUE, VPMI GUYANE). "
         "Les autres sociétés sont ignorées sans générer d'anomalie."),
        ("Étape 1b", "Filtre journal",
         "Exclut les lignes dont le journal n'est pas de type vente "
         "(OD, transferts inter-société, stock). "
         "Ces lignes sont tracées dans Journal_Anomalies avec le statut Exclu."),
        ("Étape 2",  "Conversion des dates",
         "Parse date_facturation en datetime. "
         "Calcule : annee, mois, trimestre, annee_mois (YYYY-MM), trimestre_label."),
        ("Étape 3",  "Conversion des montants",
         "Convertit credit_raw, debit_raw, prix_unitaire_raw, quantite_raw, "
         "cout_produit_raw en float (gestion des formats français 1 234,56). "
         "Calcule ca_brut, remise_montant, ca_net, marge_brute, taux_marge."),
        ("Étape 4",  "Nettoyage textes",
         "Strip et normalisation (nan/None/False vide) sur toutes les colonnes texte."),
        ("Étape 5",  "Analytiques",
         "Choisit la source la plus fiable (comptes_analytiques si structurée A-E, "
         "sinon etiquettes_analytiques). Corrige l'ordre A->B->C->D->E. "
         "Parse les 5 niveaux : zone, territoire, type_client, groupement, potentiel."),
        ("Étape 6",  "Produit",
         "Parse produit_raw en code_produit + nom_produit. "
         "Parse categorie_produit en type_distrib + laboratoire + gamme."),
        ("Étape 7",  "Contrôles qualité",
         "Génère toutes les anomalies dans Journal_Anomalies.csv : "
         "date invalide, CA négatif, avoirs suspects, doublons, analytique manquant, etc."),
    ]:
        pdf.h3(f"{code} - {titre}")
        pdf.body(desc, indent=3)

    pdf.h2("5.2  Formules de calcul")
    pdf.code(
        "# Calcul du CA net\n"
        "ca_brut        = credit - debit\n"
        "remise_montant = ca_brut * remise_pct / 100\n"
        "ca_net         = ca_brut - remise_montant\n"
        "\n"
        "# Marge brute\n"
        "marge_brute    = ca_net - (cout_produit * quantite)\n"
        "taux_marge     = marge_brute / ca_net   # si ca_net != 0\n"
        "\n"
        "# Note : pour un avoir (out_refund), le credit/debit est inversé dans Odoo\n"
        "# -> ca_net ressort négatif (diminution du CA) - comportement normal"
    )

    pdf.h2("5.3  Priorité de la source analytique")
    pdf.tableau(
        ["Colonne Odoo", "Fiabilité", "Utilisée quand"],
        [
            ["Partenaire/Liste Comptes analytiques", "Haute",
             "Contient des préfixes A-/B-/C- (structure officielle VPMI)"],
            ["Partenaire/Liste Etiquettes", "Fallback",
             "Utilisée si comptes_analytiques est vide ou non structuré"],
        ],
        [68, 22, 82]
    )

    # ── 6. Code analytique ────────────────────────────────────
    pdf.h1("6", "Code analytique Odoo - structure officielle VPMI")

    pdf.h2("6.1  Nomenclature à 5 niveaux obligatoire")
    pdf.body(
        "Chaque écriture comptable doit porter un code analytique structuré "
        "en 5 niveaux (A à E), séparés par des virgules. "
        "L'ordre doit toujours être A -> B -> C -> D -> E. "
        "Les niveaux D et E sont optionnels selon le contexte."
    )
    pdf.code(
        "Format officiel :\n"
        "  A - [ZONE], B - [TERRITOIRE], C - [NATURE], D - [DETAIL], E - [SERVICE]\n"
        "\n"
        "Exemple vente (client pharmacie Guadeloupe) :\n"
        "  A - DROM, B - GUADELOUPE, C - PHARMACIE, D - GPT LPC, E - POT A\n"
        "\n"
        "Exemple charge (loyer bureau Martinique) :\n"
        "  A - DROM, B - MARTINIQUE, C - LOYER\n"
        "\n"
        "Exemple charge logistique (niveau E obligatoire) :\n"
        "  A - DROM, B - GUYANE, C - FRAIS DEPOT EXTERNE, E - SERVICE LOGISTIQUE"
    )
    pdf.tableau(
        ["Niveau", "Signification", "Valeurs principales"],
        [
            ["A", "Zone géographique",             "DROM, AFRIQUE, GROUPE, REGION"],
            ["B", "Territoire",                     "GUADELOUPE, MARTINIQUE, GUYANE, TOUT PAYS"],
            ["C", "Nature de charge / type client", "PHARMACIE, TRANSPORT, LOYER, FRAIS RH, FRAIS FONCTIONNEMENT..."],
            ["D", "Groupement / Laboratoire",       "GPT LPC, BIODERMA, NAOS, HAVEA..."],
            ["E", "Service interne / Potentiel",    "SERVICE LOGISTIQUE, SERVICE ADV, POT A / POT B / POT C"],
        ],
        [14, 42, 116]
    )

    pdf.h2("6.2  Corrections et anomalies analytiques")
    pdf.tableau(
        ["Règle", "Traitement pipeline", "Criticité"],
        [
            ["Ordre des niveaux inversé (ex: C,A,B)",
             "Corrigé automatiquement + anomalie Info tracée",       "Info"],
            ["Orthographe non standard",
             "Corrigé automatiquement (ex: GROSSISTE -> GROSSISTES)", "Info"],
            ["Analytique sans préfixe A-/B-/C-  (ancienne nomenc.)",
             "Anomalie tracée - non corrigé auto.",                   "Avertissement"],
            ["Même niveau répété (ex: deux A- ou deux B-)",
             "Anomalie tracée - arbitrage manuel requis",             "Avertissement"],
            ["C = type client dans une charge (ex: C - PHARMACIE)",
             "Anomalie tracée - utiliser une nature de charge",       "Avertissement"],
            ["A/B/C manquants sur une charge > 100 EUR",
             "Anomalie HAUTE tracée immédiatement",                   "HAUTE"],
            ["Transport/Dépôt sans E - SERVICE LOGISTIQUE",
             "Anomalie tracée - calcul du coût dépôt impossible",     "Avertissement"],
        ],
        [60, 72, 28]
    )

    # ── 7. Transformation charges ─────────────────────────────
    pdf.h1("7", "Transformation des charges  (transform/charges.py)")

    pdf.h2("7.1  Étapes de transformation")
    for code, titre, desc in [
        ("Étape 2",     "Montants",
         "montant_charge = |debit - credit|  (valeur absolue pour uniformiser)."),
        ("Étape 3",     "Nettoyage textes",
         "Strip et normalisation. Fallback libellé -> numéro pièce si vide."),
        ("Étape 3b",    "Correction ordre analytique",
         "Corrige l'ordre A->B->C->D->E dans analytique_raw avant tout parsing."),
        ("Étape 3b-bis","Filtre journal",
         "Exclut OD, transferts, stock depuis le nom du journal."),
        ("Étape 3c",    "Ancienne nomenclature",
         "Signale les analytiques renseignés mais sans préfixe A-/B-/C-."),
        ("Étape 3d",    "Niveaux en doublon",
         "Détecte et signale si une même lettre A, B, C apparaît deux fois."),
        ("Étape 4",     "Extraction niveaux",
         "Extrait partie_c, partie_d, partie_e depuis analytique_raw par regex."),
        ("Étape 5",     "Type de charge",
         "Identifie le type (Achats, RH, Transport...) depuis : "
         "1) niveau C, 2) préfixe compte PCG, 3) mots-clés compte IFRS."),
        ("Étape 6",     "Territoire",
         "Détermine territoire depuis analytique_raw ou pays du partenaire."),
        ("Étape 7",     "Clé de répartition",
         "Attribue la clé A, B ou DIRECT selon type de charge et imputation directe."),
        ("Étape 8",     "Ventilation des montants",
         "Calcule montant_drom, montant_afrik, montant_wcb, montant_vanibel."),
        ("Étape 9",     "Contrôles qualité",
         "Génère les 7 types d'anomalies dans Journal_Anomalies.csv."),
    ]:
        pdf.h3(f"{code} - {titre}")
        pdf.body(desc, indent=3)

    pdf.h2("7.2  Clés de répartition groupe")
    pdf.body(
        "Chaque charge est ventilée entre les entités du groupe selon une clé définie "
        "par le contrôle de gestion. Seule la quote-part DROM (montant_drom) "
        "est utilisée dans le tableau de bord Power BI."
    )
    pdf.tableau(
        ["Clé", "Tx DROM", "Tx AFRIK", "Tx WCB", "Tx VANIBEL", "Types de charges"],
        [
            ["A",      "42,5 %", "42,5 %", "10 %", "5 %",
             "RH, Frais généraux, Logistique/Dépôt, Représentation, Fiscales"],
            ["B",      "50 %",   "50 %",   "0 %",  "0 %",
             "Transport, Marketing, Financières, Frais juridiques, Com"],
            ["DIRECT", "100 %",  "0 %",    "0 %",  "0 %",
             "Achats/Distribution par laboratoire identifié (BIODERMA, NAOS...)"],
        ],
        [18, 15, 15, 13, 18, 93]
    )

    pdf.h2("7.3  Les 7 types d'anomalies charges")
    pdf.tableau(
        ["Code", "Anomalie", "Criticité", "Action dans Odoo"],
        [
            ["9a", "Type de charge non identifié (À qualifier)", "Avertissement",
             "Ajouter C - [NATURE] dans Comptes analytiques de la facture"],
            ["9b", "Montant charge = 0", "Info",
             "Vérifier si régularisation normale ou montant manquant"],
            ["9c", "Niveau C = type client (ex: C - PHARMACIE)", "Avertissement",
             "Remplacer par une nature (ex: C - FRAIS FONCTIONNEMENT)"],
            ["9d", "A/B/C manquants, charge > 100 EUR", "HAUTE",
             "Saisir A - DROM, B - [TERRITOIRE], C - [NATURE]"],
            ["9e", "GROUPE abusif (> 500 EUR sans C ni E)", "Avertissement",
             "Préciser C et/ou E pour affiner la ventilation DROM"],
            ["9f", "Transport/Dépôt sans E - SERVICE LOGISTIQUE", "Avertissement",
             "Ajouter E - SERVICE LOGISTIQUE dans le code analytique"],
        ],
        [12, 58, 26, 76]
    )

    # ── 8. Journal des anomalies ──────────────────────────────
    pdf.h1("8", "Journal des anomalies  (Journal_Anomalies.csv)")

    pdf.h2("8.1  Objectif")
    pdf.body(
        "Le Journal_Anomalies.csv centralise toutes les anomalies détectées lors de "
        "chaque exécution. Il est conçu pour être directement exploitable par la "
        "comptable ou le data analyst : chaque ligne indique précisément "
        "QUOI corriger, OÙ dans Odoo et COMMENT."
    )

    pdf.h2("8.2  Description des 21 colonnes")
    pdf.tableau(
        ["Colonne", "Description"],
        [
            ["source",            "Table concernée : F_Ventes ou F_Charges"],
            ["criticite",         "HAUTE (priorité maximale) / Avertissement / Info"],
            ["statut",            "À corriger dans Odoo / Exclu auto. / Corrigé auto. / Ignoré"],
            ["societe",           "Société Odoo (ex: VPMI GUADELOUPE, VANDROMME)"],
            ["numero_facture",    "Numéro de la pièce Odoo (ex: INV/2025/00123, BILL/2025/00042)"],
            ["ref_externe",       "(Charges) Référence de la facture fournisseur"],
            ["date",              "Date de facturation ou date de la charge"],
            ["partenaire",        "Nom du client ou du fournisseur dans Odoo"],
            ["ref_partenaire",    "Référence interne du partenaire"],
            ["produit",           "Produit (ventes) ou libellé/compte (charges)"],
            ["compte_comptable",  "(Charges) Numéro et libellé du compte comptable"],
            ["analytique",        "(Charges) Code analytique complet de la ligne"],
            ["territoire",        "Guadeloupe / Martinique / Guyane française / DROM commun"],
            ["montant",           "Montant de la ligne (CA net ou montant_charge)"],
            ["montant_drom",      "(Charges) Quote-part DROM après ventilation"],
            ["colonne_odoo",      "Localisation exacte dans Odoo de l'anomalie"],
            ["anomalie",          "Description détaillée du problème détecté"],
            ["valeur_actuelle",   "Ce qui est actuellement enregistré dans Odoo"],
            ["valeur_attendue",   "Ce qu'il faut saisir dans Odoo pour corriger"],
            ["action_odoo",       "Action précise à effectuer dans Odoo"],
            ["id_ligne",          "Identifiant technique de la ligne (traçabilité)"],
        ],
        [38, 134]
    )

    pdf.h2("8.3  Processus de traitement des anomalies")
    pdf.note(
        "Procédure recommandée",
        "1. Ouvrir Journal_Anomalies.csv dans Excel\n"
        "2. Trier par criticite : traiter les HAUTE en priorité\n"
        "3. Pour chaque ligne : ouvrir la facture Odoo indiquée dans numero_facture\n"
        "4. Naviguer vers l'emplacement indiqué dans colonne_odoo\n"
        "5. Remplacer valeur_actuelle par valeur_attendue\n"
        "6. Sauvegarder dans Odoo\n"
        "7. Relancer le pipeline pour vérifier la correction\n"
        "8. Les anomalies Corrigé automatiquement ne nécessitent pas d'action\n"
        "9. Les anomalies Exclu automatiquement sont à vérifier uniquement si suspect"
    )

    # ── 9. Référentiels ───────────────────────────────────────
    pdf.h1("9", "Référentiels manuels")

    pdf.h2("9.1  Fichiers disponibles dans referentiels/")
    pdf.tableau(
        ["Fichier", "Contenu", "Colonnes clés"],
        [
            ["clients.csv",               "Enrichissement client (potentiel, commercial)",
             "ref_partenaire, potentiel, commercial_affecte"],
            ["implantation.csv",          "Référentiel enseigne/officine par territoire",
             "partenaire, territoire, type_implantation"],
            ["labos_groupements_2026.csv","Groupements et tarifs négociés par labo",
             "laboratoire, groupement, territoire, tarif"],
            ["OBJECTIFS*.xlsx",           "Objectifs CA mensuels DG (feuille PREV 26)",
             "territoire, laboratoire, janvier..décembre"],
        ],
        [48, 72, 52]
    )

    pdf.h2("9.2  Mise à jour des objectifs annuels")
    for s in [
        "Demander le fichier Excel à la direction commerciale",
        "Le nommer OBJECTIFS*.xlsx  (ex: OBJECTIFS ANTILLES CA 2026.xlsx)",
        "Le déposer dans referentiels/ (ou dans le dossier SharePoint synchronisé)",
        "Le pipeline détecte et charge automatiquement le fichier le plus récent",
        "La feuille PREV 26 doit avoir : territoire, laboratoire, et les 12 colonnes mois",
    ]:
        pdf.li(s)

    pdf.h2("9.3  SharePoint synchronisé (optionnel)")
    pdf.body(
        "Pour que plusieurs collaborateurs partagent les référentiels, "
        "configurer SHAREPOINT_REF_PATH dans .env :"
    )
    pdf.code(
        "# Dans .env\n"
        "SHAREPOINT_REF_PATH=C:\\Users\\XPS\\OneDrive - VPMI\\referentiels"
    )

    # ── 10. Power BI ──────────────────────────────────────────
    pdf.h1("10", "Connexion Power BI")

    pdf.h2("10.1  Configuration de la source de données")
    for s in [
        "Dans Power BI Desktop : Accueil > Obtenir les données > Texte/CSV",
        "Chemin : ...\\vpmi_pipeline\\output_data\\[nom_fichier.csv]",
        "Encodage : UTF-8  (le BOM UTF-8-sig est géré automatiquement par Power BI)",
        "Séparateur : point-virgule  (;)",
        "Après relance du pipeline : cliquer Accueil > Actualiser pour rafraîchir",
    ]:
        pdf.li(s)

    pdf.h2("10.2  Relations dans le modèle de données")
    pdf.tableau(
        ["Table source", "Clé source", "Table cible", "Clé cible", "Type"],
        [
            ["F_Ventes",   "ref_partenaire",                "D_Client",          "ref_partenaire", "N:1"],
            ["F_Ventes",   "code_produit",                   "D_Produit",         "code_produit",   "N:1"],
            ["F_Ventes",   "laboratoire",                    "D_Labo_Territoires","laboratoire",    "N:1"],
            ["F_Objectifs","territoire + laboratoire",        "F_Ventes",          "idem",           "1:N"],
            ["F_Charges",  "territoire",                     "D_Client",          "territoire",     "indicatif"],
        ],
        [30, 44, 35, 36, 20]
    )
    pdf.warn(
        "Utiliser le champ annee_mois (format YYYY-MM) pour les axes temporels dans Power BI. "
        "Ne pas utiliser date_facturation directement pour les agrégations mensuelles "
        "afin d'éviter les doublons d'axe et les erreurs de cumul."
    )

    # ── 11. Maintenance ───────────────────────────────────────
    pdf.h1("11", "Maintenance et dépannage")

    pdf.h2("11.1  Vérifications mensuelles recommandées")
    for s in [
        "Journal_Anomalies.csv : anomalies HAUTE > 0 -> traitement prioritaire avec la comptable",
        "_rapport_pipeline.csv : tous les statuts doivent être OK",
        "logs/pipeline_YYYYMMDD.log : vérifier les WARNING et ERROR",
        "Comparer le CA total F_Ventes avec le reporting Odoo pour détecter des écarts",
        "Vérifier que les objectifs Excel de l'année en cours sont bien dans referentiels/",
    ]:
        pdf.li(s)

    pdf.h2("11.2  Ajouter un nouveau type de charge")
    pdf.code(
        "# Dans transform/charges.py - section TYPE_ANALYTIQUE_C\n"
        "TYPE_ANALYTIQUE_C: dict[str, str] = {\n"
        "    ...\n"
        "    'CONSEIL':    'Frais généraux',   # <- ajouter ici\n"
        "    'FORMATION':  'Charges RH',\n"
        "}\n"
        "\n"
        "# Et dans _normaliser_partie_c pour le libellé affiché dans Power BI\n"
        "_MAP = {\n"
        "    ...\n"
        "    'CONSEIL':    'Honoraires / Conseil',\n"
        "    'FORMATION':  'Formation',\n"
        "}"
    )

    pdf.h2("11.3  Ajouter une nouvelle société DROM")
    pdf.code(
        "# Dans config/settings.py\n"
        "DROM_SOCIETES = [\n"
        "    'VPMI GUADELOUPE',\n"
        "    'VPMI MARTINIQUE',\n"
        "    'VPMI GUYANE',\n"
        "    'VPMI SAINT-MARTIN',   # <- ajouter la nouvelle société\n"
        "]\n"
        "\n"
        "TERRITOIRES_LABELS = {\n"
        "    ...\n"
        "    'SAINT-MARTIN': 'Saint-Martin',  # <- et son label\n"
        "}"
    )

    pdf.h2("11.4  Dépannage fréquent")
    pdf.tableau(
        ["Symptôme", "Cause probable", "Solution"],
        [
            ["FileNotFoundError: data_sources/",
             "Aucun CSV + API non configurée",
             "Configurer .env OU déposer CSV dans data_sources/"],
            ["Authentification Odoo échouée",
             "Mauvais credentials dans .env",
             "Vérifier ODOO_URL, DB, USER, PASSWORD dans .env"],
            ["F_Charges vide après exécution",
             "Fichier charges absent + API vide",
             "Déposer export charges dans data_sources/"],
            ["CA net négatif anormal",
             "Avoirs non filtrés ou erreur export",
             "Vérifier Journal_Anomalies (critère: CA négatif)"],
            ["Territoire = DROM commun partout",
             "Analytique vide ou sans niveau B-",
             "Vérifier saisie analytique dans Odoo (niveau B)"],
            ["Power BI ne se rafraîchit pas",
             "CSV verrouillé ou chemin modifié",
             "Fermer Excel, vérifier chemin dans Power BI > Paramètres"],
            ["Anomalies HAUTE non résolues",
             "Correction Odoo non faite ou pipeline non relancé",
             "Corriger dans Odoo puis relancer python run_pipeline.py"],
        ],
        [52, 52, 68]
    )

    # ── 12. Sécurité ──────────────────────────────────────────
    pdf.h1("12", "Sécurité et bonnes pratiques")

    pdf.h2("12.1  Règles de sécurité obligatoires")
    for r in [
        "Ne JAMAIS écrire les credentials Odoo dans un fichier Python (.py) "
        "-> utiliser uniquement le fichier .env",
        "Ne JAMAIS commiter .env dans Git "
        "-> le .gitignore est déjà configuré pour l'exclure",
        "Ne JAMAIS partager le fichier .env par email ou messagerie non chiffrée",
        "Utiliser un compte Odoo dédié à l'API "
        "(différent du compte admin personnel)",
        "Renouveler le mot de passe API Odoo au minimum tous les 6 mois",
        "Les CSV avec données client sont confidentiels "
        "-> dossiers partagés sécurisés uniquement",
        "En cas de commit accidentel d'un credential dans Git : "
        "contacter immédiatement le SI pour rotation du mot de passe Odoo",
    ]:
        pdf.li(r)

    pdf.h2("12.2  Fichiers exclus de Git (déjà dans .gitignore)")
    pdf.tableau(
        ["Fichier / Dossier", "Raison de l'exclusion"],
        [
            [".env",              "Contient les credentials Odoo"],
            ["data_sources/",     "Exports CSV bruts volumineux et confidentiels"],
            ["output_data/",      "Tables CSV générées - données VPMI confidentielles"],
            ["referentiels/",     "Données commerciales (objectifs, clients) confidentielles"],
            ["logs/",             "Journaux d'exécution (peuvent contenir noms et montants)"],
        ],
        [55, 117]
    )

    pdf.h2("12.3  Contacts en cas de problème")
    pdf.tableau(
        ["Rôle", "Responsabilité", "Contact"],
        [
            ["Data analyst VPMI",     "Pipeline, anomalies, Power BI, évolutions",  "Pôle Data VPMI"],
            ["Comptable référente",   "Corrections dans Odoo, validation analytique","Service comptabilité"],
            ["Responsable SI",        "Accès API Odoo, infrastructure, sécurité",   "Direction SI VPMI"],
            ["Direction commerciale", "Objectifs, validation CA, arbitrage anomalies","Direction générale"],
        ],
        [48, 82, 42]
    )

    pdf.note(
        "Processus de validation des corrections",
        "La data analyst remonte les anomalies via Journal_Anomalies.csv. "
        "Elle propose une correction via valeur_attendue et action_odoo. "
        "La correction définitive est arbitrée par la direction commerciale "
        "ou la comptabilité selon la nature de l'anomalie. "
        "Après correction dans Odoo, le pipeline est relancé pour vérification."
    )


if __name__ == "__main__":
    import warnings
    warnings.filterwarnings("ignore")

    print("Génération du guide technique VPMI DROM...")

    pdf = Guide()
    pdf.cover()
    pdf.add_page()
    toc_page = pdf.page_no()
    build(pdf)

    total_pages = pdf.page_no()

    # Écriture de la TOC sur la page réservée (page 2)
    pdf.page = toc_page
    pdf.set_y(22)
    pdf.set_font("Arial", "B", 14)
    pdf.set_text_color(*C_BLEU)
    pdf.cell(0, 10, "Table des matières", align="C",
             new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(3)
    for niveau, titre, page in pdf._toc:
        pdf.set_font("Arial", "B" if niveau == 1 else "", 9 if niveau == 1 else 8)
        pdf.set_text_color(*C_BLEU if niveau == 1 else C_GRIS_T)
        indent = 0 if niveau == 1 else 8
        pdf.set_x(pdf.l_margin + indent)
        larg = pdf.w - pdf.l_margin - pdf.r_margin - indent - 16
        pdf.cell(larg, 6, titre)
        pdf.cell(16, 6, str(page), align="R",
                 new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        if niveau == 1:
            pdf.ln(1)

    pdf.output(str(OUTPUT_PATH))
    import os
    size_ko = os.path.getsize(OUTPUT_PATH) // 1024
    print(f"PDF généré avec succès !")
    print(f"Fichier : {OUTPUT_PATH}")
    print(f"Pages   : {total_pages}")
    print(f"Taille  : {size_ko} Ko")
