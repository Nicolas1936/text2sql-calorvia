"""Deck de présentation du projet Calorvia text-to-SQL (python-pptx), fond bleu nuit.

Pensé pour l'import dans Google Slides : polices Arial et Courier New, formes simples
(rectangles, ellipses), pas d'interligne personnalisé.

    python build.py calorvia_t2sql_presentation.pptx
"""
import sys

from lxml import etree
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.dml import MSO_LINE
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

OUT = sys.argv[1] if len(sys.argv) > 1 else "calorvia_t2sql_presentation.pptx"

# --- Identité : la chaleur (Aéris) et l'air (Ventis), sur fond bleu nuit ------------
BG = "1C2733"          # fond de toutes les diapos
CARD = "2A3746"        # cartes
CARD2 = "324257"       # lignes alternées des tableaux
DEEP = "111922"        # blocs de code
EDGE = "4A5A6E"        # traits et bordures
WHITE = "FFFFFF"
MUTED = "B9C3CE"       # texte secondaire
DIM = "8C98A6"         # texte tertiaire, « à faire »
HEAT = "E4572E"        # orange chaleur : accent
HEAT_SOFT = "F29A7C"   # orange lisible en petit sur fond sombre
AIR = "17807E"         # sarcelle ventilation : « fait »
AIR_SOFT = "5CC4C1"    # sarcelle lisible en petit sur fond sombre
INK = "1C2733"
GRAY = "5E6875"
# couleurs des trois bases (corps, couvercle)
SRC = {"erp": ("5B6B80", "8796AA"), "compta": (AIR, "4FB0AD"), "paie": (HEAT, "F08A68")}

SANS = "Arial"
MONO = "Courier New"
NBSP = " "

W, H = 13.333, 7.5
LM = 0.6                 # marge gauche
RM = W - 0.6             # bord droit du contenu
TOTAL = 10               # diapos numérotées (hors annexe)

prs = Presentation()
prs.slide_width, prs.slide_height = Inches(W), Inches(H)
BLANK = prs.slide_layouts[6]


def rgb(h):
    return RGBColor.from_string(h)


# --- Texte -----------------------------------------------------------------------------
def _style_run(run, size, color, bold, italic, font):
    f = run.font
    f.size, f.bold, f.italic, f.name = Pt(size), bold, italic, font
    f.color.rgb = rgb(color)
    run._r.get_or_add_rPr().set("lang", "fr-FR")


def fill_frame(tf, paras, size=16, color=WHITE, bold=False, italic=False, font=SANS, align=PP_ALIGN.LEFT,
               anchor=MSO_ANCHOR.TOP, space_after=0, spc=None, margin=0.0):
    """paras : str, ou liste de paragraphes ; un paragraphe est un str ou une liste de runs ;
    un run est un str ou (str, {size, color, bold, italic, font, spc})."""
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.NONE
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Inches(margin)
    tf.vertical_anchor = anchor
    if isinstance(paras, str):
        paras = [paras]
    for i, para in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.space_after = Pt(space_after)
        runs = [para] if isinstance(para, (str, tuple)) else para
        sizes = []
        for r in runs:
            t, o = (r, {}) if isinstance(r, str) else r
            run = p.add_run()
            run.text = t
            _style_run(run, o.get("size", size), o.get("color", color), o.get("bold", bold),
                       o.get("italic", italic), o.get("font", font))
            if o.get("spc", spc):
                run._r.get_or_add_rPr().set("spc", str(o.get("spc", spc)))
            sizes.append(o.get("size", size))
        # Google Slides calcule l'interligne sur la taille par défaut du paragraphe (18 pt), pas sur
        # celle du texte : un gros titre se chevauche. Interligne fixe en points, et taille de fin
        # de paragraphe explicite, pour que tous les logiciels fassent le même calcul.
        para_size = max(sizes, default=size)
        p.line_spacing = Pt(round(para_size * 1.17, 1))
        end = p._p.get_or_add_endParaRPr()
        end.set("sz", str(int(para_size * 100)))
        end.set("lang", "fr-FR")


def _block_height(paras, size, space_after):
    """Hauteur du texte en pouces, une ligne par paragraphe (interligne de fill_frame : 1,17 × taille)."""
    if isinstance(paras, str):
        paras = [paras]
    total = 0.0
    for i, para in enumerate(paras):
        runs = [para] if isinstance(para, (str, tuple)) else para
        sizes = [size if isinstance(r, str) else r[1].get("size", size) for r in runs] or [size]
        total += max(sizes) * 1.17 / 72 + (space_after / 72 if i < len(paras) - 1 else 0)
    return total


def text(slide, x, y, w, h, paras, name=None, **kw):
    # Google Slides décale vers le haut le texte d'une zone de texte centrée ou alignée en bas,
    # d'autant plus que la police est grande. On calcule donc la position nous-mêmes et on aligne
    # toujours en haut. Valable pour un texte sans retour à la ligne automatique.
    anchor = kw.get("anchor", MSO_ANCHOR.TOP)
    if anchor in (MSO_ANCHOR.MIDDLE, MSO_ANCHOR.BOTTOM):
        th = _block_height(paras, kw.get("size", 16), kw.get("space_after", 0))
        y = y + (h - th) / 2 if anchor == MSO_ANCHOR.MIDDLE else y + h - th
        h = th + 0.05
        kw["anchor"] = MSO_ANCHOR.TOP
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    if name:
        tb.name = name
    fill_frame(tb.text_frame, paras, **kw)
    return tb


# --- Formes ----------------------------------------------------------------------------
def _drop_style(shape):
    """Retire le style par défaut (ombre, couleurs du thème) : tout est réglé explicitement."""
    st = shape._element.find(qn("p:style"))
    if st is not None:
        shape._element.remove(st)


def box(slide, x, y, w, h, fill=None, line_color=None, line_w=1.0, shape=MSO_SHAPE.RECTANGLE,
        radius=None, dash=None, name=None):
    s = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    s.shadow.inherit = False
    _drop_style(s)
    if name:
        s.name = name
    if fill:
        s.fill.solid()
        s.fill.fore_color.rgb = rgb(fill)
    else:
        s.fill.background()
    if line_color:
        s.line.color.rgb = rgb(line_color)
        s.line.width = Pt(line_w)
        if dash:
            s.line.dash_style = dash
    else:
        s.line.fill.background()
    if radius is not None and shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        s.adjustments[0] = radius
    return s


def card(slide, x, y, w, h, fill=CARD, radius=0.08, **kw):
    return box(slide, x, y, w, h, fill=fill, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=radius, **kw)


def card_text(slide, x, y, w, h, paras, fill=CARD, radius=0.08, margin=0.25, name=None, **kw):
    b = card(slide, x, y, w, h, fill=fill, radius=radius, name=name)
    kw.setdefault("anchor", MSO_ANCHOR.MIDDLE)
    fill_frame(b.text_frame, paras, margin=margin, **kw)
    return b


def arrow(slide, x1, y1, x2, y2, color=DIM, width=1.75, head=True):
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    _drop_style(c)
    c.line.color.rgb = rgb(color)
    c.line.width = Pt(width)
    if head:
        tail = etree.SubElement(c.line._get_or_add_ln(), qn("a:tailEnd"))
        tail.set("type", "triangle")
        tail.set("w", "med")
        tail.set("h", "med")
    return c


def circle_marker(slide, x, y, d, label, fill=HEAT, size=14):
    c = box(slide, x, y, d, d, fill=fill, shape=MSO_SHAPE.OVAL)
    fill_frame(c.text_frame, label, size=size, color=WHITE, bold=True, align=PP_ALIGN.CENTER,
               anchor=MSO_ANCHOR.MIDDLE)
    return c


def cylinder(slide, x, y, w, h, source, paras, lid=0.32, size=12):
    """Cylindre en formes simples : corps, fond, couvercle, puis une zone de texte par-dessus."""
    body, top = SRC[source]
    box(slide, x, y + lid / 2, w, h - lid, fill=body, name=f"Base {source}")
    box(slide, x, y + h - lid, w, lid, fill=body, shape=MSO_SHAPE.OVAL)
    box(slide, x, y, w, lid, fill=top, shape=MSO_SHAPE.OVAL)
    text(slide, x + 0.05, y + lid, w - 0.1, h - lid * 1.25, paras, size=size, color=WHITE,
         align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)


def logo(slide, x, y, d=0.22, color=WHITE, size=12):
    """Marque Calorvia : un rond chaleur et un rond air qui se recouvrent, puis le nom."""
    box(slide, x, y, d, d, fill=HEAT, shape=MSO_SHAPE.OVAL, name="Logo chaleur")
    box(slide, x + d * 0.6, y, d, d, fill=AIR, shape=MSO_SHAPE.OVAL, name="Logo air")
    text(slide, x + d * 1.85, y - d * 0.4, 3.0, d * 1.8, [[("calorvia", {"bold": True})]],
         size=size, color=color, anchor=MSO_ANCHOR.MIDDLE, name="Logo texte")


def _cell_borders(cell, color, width_pt=1.5):
    """Bordures de cellule explicites (lnL, lnR, lnT, lnB doivent précéder le remplissage dans tcPr)."""
    tcPr = cell._tc.get_or_add_tcPr()
    for tag in ("a:lnL", "a:lnR", "a:lnT", "a:lnB"):
        old = tcPr.find(qn(tag))
        if old is not None:
            tcPr.remove(old)
    for i, tag in enumerate(("a:lnL", "a:lnR", "a:lnT", "a:lnB")):
        ln = etree.Element(qn(tag), w=str(int(width_pt * 12700)))
        fill = etree.SubElement(ln, qn("a:solidFill"))
        etree.SubElement(fill, qn("a:srgbClr"), val=color)
        tcPr.insert(i, ln)


def style_table(tbl, rows, widths, mono_from_col=1, body_size=12, first_col_bold=True):
    for i, wd in enumerate(widths):
        tbl.columns[i].width = Inches(wd)
    for r, row in enumerate(rows):
        for c, val in enumerate(row):
            cell = tbl.cell(r, c)
            cell.fill.solid()
            head = r == 0
            cell.fill.fore_color.rgb = rgb(AIR if head else (CARD if r % 2 else CARD2))
            mono = not head and c >= mono_from_col
            fill_frame(cell.text_frame, val, size=14 if head else (body_size if mono else 14), color=WHITE,
                       bold=head or (first_col_bold and c == 0 and not mono), font=MONO if mono else SANS)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            _cell_borders(cell, BG)
            cell.margin_left = cell.margin_right = Inches(0.1)
            cell.margin_top = cell.margin_bottom = Inches(0.05)


# --- Diapos ----------------------------------------------------------------------------
def new_slide():
    s = prs.slides.add_slide(BLANK)
    s.background.fill.solid()
    s.background.fill.fore_color.rgb = rgb(BG)
    return s


def footer(s, number):
    logo(s, LM, 7.0, d=0.16, color=MUTED, size=10)
    if number:
        text(s, RM - 1.5, 6.93, 1.5, 0.3, f"{number} / {TOTAL}", size=10, color=MUTED, align=PP_ALIGN.RIGHT,
             name="Numéro")


def content_slide(title, kicker=None, number=None):
    s = new_slide()
    text(s, LM, 0.5, RM - LM, 0.6, title, size=32, bold=True, color=WHITE,
         name="Titre")
    if kicker:
        text(s, LM, 1.2, RM - LM, 0.45, kicker, size=16, color=MUTED, name="Sous-titre")
    footer(s, number)
    return s


def notes(slide, txt):
    slide.notes_slide.notes_text_frame.text = txt


def eur(s):
    return s.replace(" ", NBSP) + NBSP + "€"


def hero_circles(s):
    box(s, 8.75, 1.35, 3.9, 3.9, fill=HEAT, shape=MSO_SHAPE.OVAL, name="Motif chaleur")
    box(s, 10.35, 2.75, 2.4, 2.4, fill=AIR, shape=MSO_SHAPE.OVAL, name="Motif air")


# =====================================================================================
# 1. Titre
# =====================================================================================
s = new_slide()
hero_circles(s)
logo(s, LM, 0.7, d=0.3, size=18)
text(s, LM, 1.75, 7.6, 0.4, "PROJET 2 · AGENT TEXT-TO-SQL", size=14, color=HEAT, bold=True, spc=200)
text(s, LM, 2.35, 7.7, 2.4, "Un agent qui répond aux questions de la directrice financière",
     size=38, bold=True, anchor=MSO_ANCHOR.TOP)
text(s, LM, 4.95, 7.6, 0.5, "Point d'avancement : sources, exploration et serveur MCP", size=20, color=MUTED)
text(s, LM, 6.5, 7.0, 0.4, "Nicolas · 7 décembre 2026", size=14, color=MUTED)
notes(s, """[0:15] Bonjour. Je vous présente où en est mon agent text-to-SQL pour Calorvia : ce qui est fait (les sources, l'exploration, le serveur MCP), une démo en direct, puis la suite.""")

# =====================================================================================
# 2. Le besoin
# =====================================================================================
s = content_slide("Poser ses questions en français, tout de suite",
                  "La nouvelle directrice financière de Calorvia arrive le 15 juin 2026", 2)
questions = [
    "« Quel est notre EBITDA de mars ? »",
    "« Combien d'Aéris 12 avons-nous en stock ? »",
    "« Les charges de personnel de la compta correspondent-elles à la paie ? »",
    "« Quel client nous doit le plus d'argent ? »",
]
y = 1.95
for q in questions:
    card_text(s, LM, y, 6.0, 0.95, q, size=17, italic=True, radius=0.18, name="Question")
    y += 1.2

cx = 7.35
text(s, cx, 1.95, RM - cx, 0.45, "Les contraintes", size=20, bold=True)
constraints = [
    ("Trois logiciels, deux moteurs", "L'ERP sur SQL Server, la compta et la paie sur PostgreSQL"),
    ("Ne jamais rien modifier", "Lecture seule, même face à une question piège"),
    ("Tout reste en local", "Aucune donnée vers un service en ligne : LLM, embedder et reranker locaux"),
    ("Montrer son travail", "Les requêtes et les sources, pour que la directrice puisse vérifier"),
]
y = 2.55
for i, (head, desc) in enumerate(constraints, 1):
    circle_marker(s, cx, y + 0.05, 0.5, str(i), fill=AIR, size=16)
    text(s, cx + 0.75, y, RM - cx - 0.75, 0.38, head, size=16, bold=True)
    text(s, cx + 0.75, y + 0.4, RM - cx - 0.75, 0.62, desc, size=14, color=MUTED)
    y += 1.1
notes(s, """[0:45] Le point de départ : la DAF veut poser des questions comme celles-ci, en français, et avoir le chiffre tout de suite.
Quatre contraintes cadrent tout le projet : les données sont dans trois logiciels sur deux moteurs différents ; l'agent ne doit jamais rien modifier ; tout tourne en local, aucune donnée ne sort ; et il doit montrer comment il a obtenu sa réponse, avec les requêtes.""")

# =====================================================================================
# 3. Les sources
# =====================================================================================
s = content_slide("Trois bases, aucune clé commune",
                  "Les liens entre les bases sont des conventions, et chaque base a ses propres formats", 3)
CW, CH = 2.55, 1.85
compta, erp, paie = (2.75, 1.95), (0.6, 4.75), (4.9, 4.75)

# les liens d'abord : les cylindres recouvrent leurs extrémités
arrow(s, erp[0] + CW / 2, erp[1] + 0.2, compta[0] + 0.45, compta[1] + CH - 0.1, color=EDGE, width=2.5, head=False)
arrow(s, paie[0] + CW / 2, paie[1] + 0.2, compta[0] + CW - 0.45, compta[1] + CH - 0.1, color=EDGE, width=2.5,
      head=False)
arrow(s, erp[0] + CW - 0.1, erp[1] + CH / 2 + 0.1, paie[0] + 0.1, paie[1] + CH / 2 + 0.1, color=EDGE, width=2.5,
      head=False)


def src_paras(title, engine, rows, naming):
    return [[(title, {"bold": True, "size": 16})], f"{engine}", rows, [(naming, {"font": MONO})]]


cylinder(s, *compta, CW, CH, "compta", src_paras("Comptabilité", "PostgreSQL · 14 tables", "≈ 101 000 lignes",
                                                  "numero_compte"))
cylinder(s, *erp, CW, CH, "erp", src_paras("ERP GesPro 7", "SQL Server · 23 tables", "≈ 139 000 lignes", "CLI_NOM"))
cylinder(s, *paie, CW, CH, "paie", src_paras("Paie", "PostgreSQL · 14 tables", "≈ 218 000 lignes", "gross_amount"))


def link_label(slide, x, y, w, h, txt):
    b = box(slide, x, y, w, h, fill=BG, line_color=EDGE, line_w=1.25, shape=MSO_SHAPE.ROUNDED_RECTANGLE,
            radius=0.3)
    fill_frame(b.text_frame, txt, size=12, color=MUTED, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE,
               margin=0.06)


link_label(s, 0.6, 3.3, 2.0, 0.8, "n° de facture, TVA, comptes, site")
link_label(s, 5.45, 3.3, 2.0, 0.8, "comptes, centres de coût, RUN-n")
link_label(s, 3.35, 5.5, 1.35, 0.5, "matricule")

tx = 7.85
text(s, tx, 1.95, RM - tx, 0.45, "Le même objet, écrit autrement", size=18, bold=True)
rows = [("Objet", "ERP", "Ailleurs"),
        ("TVA", "BE0236099757", "BE 0236.099.757"),
        ("Matricule", "10398", "M10398"),
        ("Site", "NAM", "NAMUR")]
tbl = s.shapes.add_table(len(rows), 3, Inches(tx), Inches(2.5), Inches(RM - tx), Inches(2.0)).table
style_table(tbl, rows, [1.25, 1.7, RM - tx - 2.95])
text(s, tx, 4.6, RM - tx, 0.35, "« Ailleurs » : la compta pour la TVA, la paie pour le matricule et le site.",
     size=11, color=MUTED)
card_text(s, tx, 5.15, RM - tx, 1.45,
          [[("Pas de jointure SQL possible", {"bold": True, "color": AIR_SOFT}),
            (" entre SQL Server et PostgreSQL : l'agent interroge chaque base, "
             "normalise les clés, puis rapproche les résultats.", {})]],
          size=15, margin=0.2)
notes(s, """[1:00] Trois bases, extraites au 31 mai 2026 : l'ERP sur SQL Server, la compta et la paie sur PostgreSQL. Environ 460 000 lignes au total.
Trois styles de nommage : abréviations françaises en majuscules dans l'ERP, français dans la compta, anglais dans la paie.
Point clé : il n'y a aucune clé étrangère entre les bases. Les liens sont des conventions, avec des formats différents : la TVA avec ou sans points, le matricule avec ou sans M, NAM contre NAMUR.
Et comme ce sont deux moteurs différents, pas de jointure SQL : l'agent devra interroger chaque base puis rapprocher lui-même.""")

# =====================================================================================
# 4. Les pièges de l'exploration
# =====================================================================================
s = content_slide("Une requête valide peut donner un chiffre faux",
                  "Les 12 questions de référence retrouvées à la main, chacune avec son piège", 4)
card(s, LM, 1.95, 5.3, 4.25, name="Chiffre clé")
ix, iw = LM + 0.4, 4.5
text(s, ix, 2.15, iw, 0.4, "Résultat net de l'exercice 2025", size=16, color=MUTED, bold=True)
text(s, ix, 2.6, iw, 1.25, eur("0,00"), size=60, color=HEAT, bold=True, anchor=MSO_ANCHOR.MIDDLE)
text(s, ix, 3.9, iw, 0.4, "avec la requête « évidente » : produits − charges", size=14, color=MUTED)
text(s, ix, 4.45, iw, 0.8, eur("5 412 000,00"), size=34, color=AIR_SOFT, bold=True, anchor=MSO_ANCHOR.MIDDLE)
text(s, ix, 5.3, iw, 0.8, "en excluant l'écriture d'affectation du résultat (OD du 31/12, compte 693000)",
     size=14, color=MUTED)

tx = 6.35
traps = [
    ("Les avoirs sont positifs",
     f"VTE_FACT mêle factures et avoirs, tous en positif. CA de mars 2026 : {eur('13 613 526,43')} "
     f"de factures − {eur('13 879,80')} d'avoirs."),
    ("Deux chiffres d'affaires pour mai 2026",
     f"ERP : {eur('11 299 581,08')}. Compta : {eur('10 947 075,29')}. L'agent doit dire lequel il donne."),
    ("Doublons et majuscules",
     "Un fournisseur en double, « (NE PAS UTILISER) », et des noms tantôt en majuscules, tantôt non."),
]
y = 1.95
for i, (head, desc) in enumerate(traps, 1):
    card(s, tx, y, RM - tx, 1.3)
    circle_marker(s, tx + 0.25, y + 0.25, 0.45, str(i), fill=HEAT, size=15)
    text(s, tx + 0.95, y + 0.18, RM - tx - 1.2, 0.38, head, size=16, bold=True)
    text(s, tx + 0.95, y + 0.56, RM - tx - 1.2, 0.7, desc, size=13, color=MUTED)
    y += 1.475
text(s, LM, 6.38, RM - LM, 0.4,
     [[("→ Ce sens métier ira dans l'ontologie (étape 3) ", {"bold": True, "color": AIR_SOFT}),
       (": le modèle ne le devinera pas.", {"color": MUTED})]], size=15)
notes(s, """[1:30] Avant d'automatiser, j'ai retrouvé à la main les 12 questions de référence : les 12 donnent le chiffre attendu (explore/questions.py, notes dans explore/notes.md).
Le piège le plus parlant : le résultat net 2025. La requête évidente, produits moins charges, renvoie 0,00 €. Pourquoi ? Une écriture d'affectation du résultat au 31/12 débite le compte 693000 de 5,4 M€ et solde l'exercice. Il faut l'exclure pour retrouver 5 412 000 €.
Autres pièges : les avoirs sont stockés en positif dans la même table que les factures ; le CA de mai n'est pas le même dans l'ERP et en compta ; un fournisseur en double marqué NE PAS UTILISER (Kompra), des noms en majuscules (DISTRINERGIE SA dans la banque).
Message : une requête peut être parfaitement valide et donner un chiffre faux. C'est exactement ce que l'ontologie doit apporter.""")

# =====================================================================================
# 5. Architecture et avancement
# =====================================================================================
s = content_slide("Architecture cible : où j'en suis",
                  "L'agent ne touche jamais les bases : il passe par le serveur MCP", 5)
DONE, WIP, TODO = "done", "wip", "todo"


def node(slide, x, y, w, h, title, detail, status):
    if status == DONE:
        b = card(slide, x, y, w, h, fill=AIR, radius=0.12)
        tc, dc = WHITE, "D7EEED"
    elif status == WIP:
        b = box(slide, x, y, w, h, fill=CARD, line_color=HEAT, line_w=2, shape=MSO_SHAPE.ROUNDED_RECTANGLE,
                radius=0.12)
        tc, dc = WHITE, HEAT_SOFT
    else:
        b = box(slide, x, y, w, h, fill=BG, line_color=DIM, line_w=1.5, shape=MSO_SHAPE.ROUNDED_RECTANGLE,
                radius=0.12, dash=MSO_LINE.DASH)
        tc, dc = MUTED, DIM
    b.name = title
    fill_frame(b.text_frame, [[(title, {"bold": True, "size": 15, "color": tc})],
                              [(detail, {"size": 12, "color": dc})]],
               align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, margin=0.08)


ROW_Y, ROW_H, BW = 3.35, 1.3, 2.05
xs = [0.6, 3.1, 5.6, 8.1]
node(s, xs[0], ROW_Y, BW, ROW_H, "Client", "Open WebUI, SDK OpenAI", TODO)
node(s, xs[1], ROW_Y, BW, ROW_H, "Endpoint", "/v1/chat/completions", TODO)
node(s, xs[2], ROW_Y, BW, ROW_H, "Agent", "LangGraph", TODO)
node(s, xs[3], ROW_Y, BW, ROW_H, "Serveur MCP", "6 outils, lecture seule", DONE)
node(s, xs[2], 1.85, BW, 0.95, "LLM local", "port 8000", TODO)
node(s, xs[2], 5.25, BW, 0.95, "Ontologie", "auto-ontology", TODO)
node(s, xs[3], 5.25, BW, 0.95, "Journal", "écrit, à brancher", WIP)
mid = ROW_Y + ROW_H / 2
for a, b_ in zip(xs, xs[1:]):
    arrow(s, a + BW + 0.05, mid, b_ - 0.05, mid)
arrow(s, xs[2] + BW / 2, ROW_Y - 0.05, xs[2] + BW / 2, 2.85)
arrow(s, xs[2] + BW / 2, ROW_Y + ROW_H + 0.05, xs[2] + BW / 2, 5.2)
arrow(s, xs[3] + BW / 2, ROW_Y + ROW_H + 0.05, xs[3] + BW / 2, 5.2)

bx, bw = 10.75, 1.95
for i, (name, key) in enumerate([("ERP", "erp"), ("Compta", "compta"), ("Paie", "paie")]):
    yy = 2.45 + i * 1.05
    arrow(s, xs[3] + BW + 0.05, mid, bx - 0.05, yy + 0.5)
    cylinder(s, bx, yy, bw, 0.9, key, [[(name, {"bold": True})]], lid=0.24, size=14)
text(s, bx, 5.65, bw, 0.6, "Docker, compte agent_ro", size=12, color=MUTED, align=PP_ALIGN.CENTER)

ly = 6.5
for i, (label, st) in enumerate([("Fait", DONE), ("En cours", WIP), ("À faire", TODO)]):
    x0 = LM + i * 1.9
    if st == DONE:
        card(s, x0, ly + 0.04, 0.32, 0.22, fill=AIR, radius=0.2)
    elif st == WIP:
        box(s, x0, ly + 0.04, 0.32, 0.22, fill=CARD, line_color=HEAT, line_w=1.5,
            shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.2)
    else:
        box(s, x0, ly + 0.04, 0.32, 0.22, fill=BG, line_color=DIM, line_w=1.25,
            shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.2, dash=MSO_LINE.DASH)
    text(s, x0 + 0.45, ly, 1.4, 0.3, label, size=12, color=MUTED)
notes(s, """[0:45] L'architecture cible, celle proposée par l'énoncé : un client OpenAI, un endpoint, un agent LangGraph qui parle au LLM local, s'appuie sur l'ontologie, et passe par le serveur MCP pour toucher les bases.
En vert, ce qui est fait : les trois bases dans Docker avec le compte agent_ro, et le serveur MCP avec ses six outils. En orange, en cours : le journal des requêtes, journal.py est écrit, il reste à l'appeler depuis validate_sql et execute_sql. Le reste, c'est la suite.
J'ai commencé par le serveur MCP volontairement : c'est la brique dont dépend la sécurité, et elle se teste sans LLM.""")

# =====================================================================================
# 6. Le serveur MCP
# =====================================================================================
s = content_slide("Le serveur MCP : la seule porte vers les bases",
                  "Six outils, pensés pour le parcours du modèle", 6)
steps = [
    ("Découvrir", ["list_sources", "list_tables", "get_table_card"],
     "Quelles bases, quelles tables, quelles colonnes, avec 3 lignes d'exemple"),
    ("Chercher", ["find_values"],
     "L'orthographe exacte d'un nom : « distrinergie » → 'Distrinergie SA'"),
    ("Vérifier", ["validate_sql"],
     "sqlglot dans le bon dialecte : un seul SELECT, tables et colonnes existantes, limite ajoutée"),
    ("Exécuter", ["execute_sql"],
     "Revalide toujours. 30 s au plus, 500 lignes, indicateur truncated"),
]
cw, gap = 2.7, 0.45
for i, (head, tools, desc) in enumerate(steps):
    x0 = LM + i * (cw + gap)
    card(s, x0, 1.95, cw, 3.05, radius=0.06, name=head)
    circle_marker(s, x0 + 0.25, 2.2, 0.5, str(i + 1), fill=HEAT, size=16)
    text(s, x0 + 0.9, 2.22, cw - 1.0, 0.45, head, size=18, bold=True, anchor=MSO_ANCHOR.MIDDLE)
    text(s, x0 + 0.25, 2.95, cw - 0.4, 0.95, [[(t, {"font": MONO, "bold": True, "color": AIR_SOFT})] for t in tools],
         size=14)
    text(s, x0 + 0.25, 3.85, cw - 0.45, 1.1, desc, size=13, color=MUTED)
    if i < 3:
        arrow(s, x0 + cw + 0.07, 3.45, x0 + cw + gap - 0.07, 3.45, color=HEAT, width=2.25)

card_text(s, LM, 5.25, RM - LM, 1.35, [
    [("Des erreurs écrites pour que le modèle se corrige seul", {"font": SANS, "bold": True, "color": HEAT})],
    [("validate_sql(\"erp\", \"SELECT ... FROM VTE_FACTURE ...\")", {"color": WHITE})],
    [("→ Unknown table 'VTE_FACTURE'. Did you mean: VTE_FACT, VTE_FACT_LIG, VTE_CDE?", {"color": AIR_SOFT})],
], fill=DEEP, size=14, font=MONO, space_after=3, name="Exemple")
notes(s, """[1:00] Le serveur MCP est la seule porte vers les bases : il est le seul à détenir les connexions.
Six outils, dans l'ordre où le modèle s'en sert : découvrir les bases et les tables, avec une fiche par table ; chercher l'orthographe exacte d'une valeur, parce qu'un modèle ne devine pas que le client s'appelle 'Distrinergie SA' ; vérifier la requête avec sqlglot, dans le dialecte de la base, TOP pour SQL Server, LIMIT pour PostgreSQL ; et exécuter, en revalidant toujours.
Un choix important : les messages d'erreur sont écrits pour le modèle. Une table inventée, et il reçoit les noms proches, ce qui lui permet de se corriger tout seul.""")

# =====================================================================================
# 7. La sécurité
# =====================================================================================
s = content_slide("La lecture seule ne repose pas sur une seule protection",
                  "Chaque couche est testée séparément", 7)
rings = [
    (0.6, 1.95, 6.3, 4.8, "1B3D46", "1 · Validation sqlglot : un seul SELECT, ni INTO ni EXEC"),
    (0.9, 2.5, 5.7, 4.0, "1A4F55", "2 · Compte agent_ro : droits de lecture seulement"),
    (1.2, 3.05, 5.1, 3.2, "196164", "3 · Transaction READ ONLY + délai de 30 s"),
    (1.5, 3.6, 4.5, 2.4, "187373", "4 · Rollback, 500 lignes au plus"),
]
for x0, y0, w0, h0, fill, label in rings:
    card(s, x0, y0, w0, h0, fill=fill, radius=0.06, name=label[:12])
    text(s, x0 + 0.2, y0 + 0.12, w0 - 0.4, 0.38, label, size=13, bold=True)
card_text(s, 1.8, 4.15, 3.9, 1.6, [[("Les 3 bases", {"bold": True, "size": 18})],
                                   [("ERP · compta · paie", {"size": 13, "color": GRAY})]],
          fill=WHITE, color=INK, align=PP_ALIGN.CENTER, name="Données")

rx = 7.4
for i, (num, label) in enumerate([
    ("35", "tests de la validation, sans base : DELETE, DROP, SELECT INTO, plusieurs instructions..."),
    ("15", "tests de lecture seule : validation contournée, chaque base refuse quand même l'écriture"),
]):
    yy = 1.9 + i * 1.45
    text(s, rx, yy, 1.4, 1.15, num, size=54, bold=True, color=HEAT, anchor=MSO_ANCHOR.MIDDLE)
    text(s, rx + 1.45, yy + 0.22, RM - rx - 1.45, 0.95, label, size=14)

card_text(s, rx, 4.95, RM - rx, 0.85, [[("DELETE FROM PAR_CODE", {"color": WHITE})],
                                       [("→ The DELETE permission was denied", {"color": HEAT_SOFT})]],
          fill=DEEP, size=13, font=MONO, margin=0.2)
text(s, rx, 5.95, RM - rx, 0.85,
     [[("Données personnelles : ", {"bold": True}),
       ("n° national, IBAN et adresse sont invisibles pour agent_ro, même pour la validation.", {"color": MUTED})]],
     size=14)
notes(s, """[1:00] « Ne jamais rien modifier » ne repose pas sur une seule protection, parce qu'un analyseur SQL peut avoir un angle mort, et qu'une transaction en lecture seule se désactive par une commande.
Quatre couches : la validation sqlglot ; le compte agent_ro qui n'a que des droits de lecture (sur SQL Server, un DENY explicite) ; une transaction READ ONLY avec délai sur PostgreSQL ; et un rollback systématique avec un plafond de lignes.
Elles sont testées séparément : 35 tests de validation, et 15 tests qui contournent volontairement la validation pour vérifier que la base refuse quand même. Je vais le montrer en direct.
Les données personnelles : agent_ro ne voit pas le numéro national, l'IBAN ni l'adresse. Reste à décider si l'agent peut afficher le salaire d'une personne nommée.""")

# =====================================================================================
# 8. Démo
# =====================================================================================
s = new_slide()
logo(s, LM, 0.6, d=0.22, size=14)
text(s, LM, 1.05, RM - LM, 0.4, "DÉMO EN DIRECT", size=14, color=HEAT, bold=True, spc=200)
text(s, LM, 1.45, RM - LM, 0.9, "Le parcours d'un agent, joué à la main", size=34, bold=True)
card_text(s, LM, 2.75, 5.4, 2.5, [
    [("Un client MCP lance le serveur (stdio)", {"font": SANS, "color": MUTED, "size": 13})],
    [("uv run python explore/demo_mcp.py", {"bold": True})],
    [("", {})],
    [("Puis la lecture seule, validation contournée", {"font": SANS, "color": MUTED, "size": 13})],
    [("uv run pytest tests/test_readonly.py -v", {"bold": True})],
], fill=CARD, radius=0.06, size=14, font=MONO, margin=0.3, space_after=4, name="Commandes")
text(s, LM, 5.5, 5.4, 0.5, "Captures de secours en annexe, si la démo cale.", size=13, color=MUTED, italic=True)

demo = [
    ("find_values", "« distrinergie » → 'Distrinergie SA'"),
    ("validate_sql", "table inventée → noms proches proposés"),
    ("validate_sql", "requête corrigée → acceptée, TOP 500 ajouté"),
    ("execute_sql", "41 factures et 1 avoir... en positif"),
    ("validate_sql", "DELETE → refusé : un seul SELECT permis"),
    ("validate_sql", "colonne iban → inconnue pour agent_ro"),
    ("pytest", "15 passed : la base refuse chaque écriture"),
]
dx = 6.6
for i, (tool, desc) in enumerate(demo):
    yy = 2.75 + i * 0.6
    circle_marker(s, dx, yy, 0.42, str(i + 1), fill=HEAT, size=13)
    text(s, dx + 0.6, yy - 0.04, RM - dx - 0.6, 0.5,
         [[(tool, {"font": MONO, "bold": True, "color": AIR_SOFT}), ("  " + desc, {})]],
         size=14, anchor=MSO_ANCHOR.MIDDLE)
text(s, RM - 1.5, 6.93, 1.5, 0.3, f"8 / {TOTAL}", size=10, color=MUTED, align=PP_ALIGN.RIGHT)
notes(s, """[2:00] DÉMO. Avant : les 4 conteneurs démarrés (docker ps), un terminal ouvert à la racine du projet, police agrandie.
1. uv run python explore/demo_mcp.py ; Entrée entre chaque étape.
   0. la liste des 6 outils, vue par un vrai client MCP.
   1. find_values trouve 'Distrinergie SA' dans CLI_CLIENT.CLI_NOM.
   2. Le modèle invente VTE_FACTURE : refus, avec VTE_FACT proposé.
   3. Requête corrigée : acceptée, réécrite avec TOP 500 (T-SQL).
   4. Exécution : 41 factures et 1 avoir de 30 270 €, en positif : valide ne veut pas dire juste.
   5. DELETE : refusé, un seul SELECT autorisé.
   6. iban : colonne inconnue, agent_ro ne la voit pas.
2. uv run pytest tests/test_readonly.py -v : 15 passed en 1 s ; la validation est contournée et c'est la base qui refuse.
Si ça cale : annexe (diapo 11).""")

# =====================================================================================
# 9. La suite
# =====================================================================================
s = content_slide("La suite : de l'accès sécurisé à l'agent",
                  "Un tag Git par étape, comme demandé par l'énoncé", 9)
milestones = [
    ("v0.1-sources", "Fait", DONE, ["3 bases dans Docker", "compte agent_ro", "12 questions sur 12"]),
    ("v0.2-mcp", "Aujourd'hui", WIP, ["brancher journal.py", "erreurs d'execute_sql visibles du modèle", "PR vers main"]),
    ("v0.3-ontologie", "Ensuite", TODO, ["auto-ontology ne lit pas SQL Server :", "Trino, copie ou YAML ?",
                                         "certifier les termes"]),
    ("v0.4-agent", "", TODO, ["LangGraph + LLM local", "endpoint OpenAI", "corriger sans boucler"]),
    ("v1.0", "Rendu", TODO, ["40 questions et plus", "sans / avec ontologie", "RAPPORT.md"]),
]
ty = 2.75
arrow(s, LM + 0.3, ty, RM - 0.3, ty, color=EDGE, width=3, head=False)
mw = (RM - LM) / len(milestones)
for i, (tag, when, st, items) in enumerate(milestones):
    cx0 = LM + i * mw + mw / 2
    d = 0.42
    if st == DONE:
        box(s, cx0 - d / 2, ty - d / 2, d, d, fill=AIR, shape=MSO_SHAPE.OVAL)
    elif st == WIP:
        box(s, cx0 - d / 2, ty - d / 2, d, d, fill=HEAT, shape=MSO_SHAPE.OVAL)
    else:
        box(s, cx0 - d / 2, ty - d / 2, d, d, fill=BG, line_color=DIM, line_w=2, shape=MSO_SHAPE.OVAL)
    if when:
        text(s, cx0 - mw / 2, 2.0, mw, 0.38, when, size=12, bold=True, align=PP_ALIGN.CENTER,
             color=AIR_SOFT if st == DONE else (HEAT_SOFT if st == WIP else DIM))
    text(s, cx0 - mw / 2 + 0.1, 3.2, mw - 0.2, 0.42, tag, size=15, bold=True, font=MONO, align=PP_ALIGN.CENTER)
    text(s, cx0 - mw / 2 + 0.15, 3.7, mw - 0.3, 1.4, [[(it, {})] for it in items], size=13, color=MUTED,
         align=PP_ALIGN.CENTER, space_after=4)

card_text(s, LM, 5.3, RM - LM, 1.3, [
    [("La question qui guide la suite", {"bold": True, "color": HEAT, "size": 14})],
    [("Comment l'agent sait-il qu'un chiffre valide est juste ? Ontologie, contrôle croisé entre deux sources, "
      "et le droit de répondre « je ne sais pas ».", {"size": 16})],
], radius=0.1, margin=0.3, space_after=3, name="Question")
notes(s, """[1:00] La suite, découpée en tags Git.
v0.2, aujourd'hui : brancher journal.py pour tracer chaque requête (question, SQL, durée, erreur), et corriger un point vu en préparant la démo : quand execute_sql refuse une requête, le SDK MCP masque le message ; il faut lever une ToolError pour que le modèle sache pourquoi. Puis la pull request.
v0.3, l'ontologie : auto-ontology ne prend pas en charge SQL Server. Trois pistes à comparer : Trino, une copie de l'ERP dans PostgreSQL, ou décrire l'ERP en YAML. Il faudra aussi brancher les modèles locaux, avec sortie structurée.
v0.4, l'agent LangGraph et l'endpoint OpenAI. Puis l'évaluation : au moins 40 questions, sans et avec ontologie.
Le fil rouge : comment l'agent sait-il qu'un chiffre valide est juste ?""")

# =====================================================================================
# 10. Merci
# =====================================================================================
s = new_slide()
hero_circles(s)
logo(s, LM, 0.7, d=0.3, size=18)
text(s, LM, 2.3, 7.6, 1.2, "Merci. Des questions ?", size=44, bold=True, anchor=MSO_ANCHOR.MIDDLE)
text(s, LM, 3.9, 7.6, 2.2, [
    [("En résumé", {"bold": True, "color": HEAT})],
    [("Les sources sont comprises : 12 questions sur 12, pièges notés.", {})],
    [("L'accès est sécurisé : 6 outils MCP, 4 couches, 50 tests.", {})],
    [("Prochaine étape : l'ontologie, puis l'agent.", {})],
], size=17, color=MUTED, space_after=6)
text(s, RM - 1.5, 6.93, 1.5, 0.3, f"10 / {TOTAL}", size=10, color=MUTED, align=PP_ALIGN.RIGHT)
notes(s, """[0:30] En résumé : les sources sont comprises, l'accès est sécurisé et testé, la suite c'est l'ontologie puis l'agent. Merci, je prends vos questions.""")

# =====================================================================================
# 11. Annexe : secours démo
# =====================================================================================
s = content_slide("Annexe : les sorties de la démo",
                  "Obtenues le 7 décembre 2026 avec explore/demo_mcp.py, compte agent_ro")
rows = [
    ("Appel", "Réponse"),
    ('find_values("erp", "distrinergie")', "CLI_CLIENT.CLI_NOM : ['Distrinergie SA']"),
    ("validate_sql(... VTE_FACTURE ...)", "Unknown table 'VTE_FACTURE'. Did you mean: VTE_FACT, VTE_FACT_LIG, VTE_CDE?"),
    ("validate_sql(... VTE_FACT ...)", "valid : SELECT TOP 500 f.FAC_TYPE, COUNT(*) AS nb, SUM(f.FAC_MT_HT) ..."),
    ("execute_sql(... VTE_FACT ...)", "[['A', 1, '30270.00'], ['F', 41, '6867662.00']], truncated : false"),
    ('validate_sql("erp", "DELETE FROM VTE_FACT")', "Only a SELECT statement is allowed."),
    ("validate_sql(... iban FROM employees)", "Column 'iban' could not be resolved."),
    ("pytest tests/test_readonly.py", "15 passed in 0.92s"),
]
tbl = s.shapes.add_table(len(rows), 2, Inches(LM), Inches(1.95), Inches(RM - LM), Inches(4.6)).table
style_table(tbl, rows, [4.6, RM - LM - 4.6], mono_from_col=0, first_col_bold=False)
notes(s, "Diapo de secours : à montrer seulement si la démo en direct ne marche pas.")

prs.save(OUT)
print("saved", OUT)
