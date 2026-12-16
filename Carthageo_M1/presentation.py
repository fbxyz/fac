import glob
import json
import os
import re
import sqlite3
import sys
import unicodedata
import xml.etree.ElementTree as _ET

sys.path.insert(0, "/home/florian/Dropbox/git/respysive-slide")
sys.path.insert(0, "/home/florian/Dropbox/git/mappyng_v2/src")

import geopandas as gpd
import mappyng as mp
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from markdown import markdown
from mappyng.data import load_europe, load_france_departments, load_france_regions
from plotly.subplots import make_subplots
from respysive import Presentation, Slide
from respysive.utils import encode_image_to_data_uri

_ET.register_namespace("", "http://www.w3.org/2000/svg")


def sans_accents(texte):
    return "".join(c for c in unicodedata.normalize("NFD", texte)
                   if unicodedata.category(c) != "Mn")


def majuscules_sans_accent(texte):
    texte = unicodedata.normalize("NFC", texte)
    return texte.translate(str.maketrans("ÀÂÄÉÈÊËÎÏÔÖÙÛÜÇ", "AAAEEEEIIOOUUUC"))


_add_title = Slide.add_title


def _add_title_capitales(self, text, *args, **kwargs):
    return _add_title(self, sans_accents(text), *args, **kwargs)


Slide.add_title = _add_title_capitales

SOMBRE = "--clair" not in sys.argv


# ===========================================================================
# CHEMINS
# ===========================================================================

BASE = os.path.dirname(os.path.abspath(__file__))
IMG = os.path.join(BASE, "img")
ABM = os.path.join(BASE, "archive", "ABM", "assets", "img")
EFS = "/home/florian/Dropbox/EFS"
COSTRAT = os.path.join(EFS, "Presentations", "geomatique")
COSTRAT_IMG = os.path.join(COSTRAT, "img")
RESS = os.path.join(COSTRAT, "ressources")
HUFF = os.path.join(EFS, "Etudes", "2026_beta_huff", "sorties", "2025-10_2026-09")

APP_MDD = "http://localhost:5002"

OUT = os.path.join(BASE, "EFS_sombre.slides.html" if SOMBRE else "EFS.slides.html")


def img(name):
    return os.path.join(IMG, name)


def cimg(name):
    return os.path.join(COSTRAT_IMG, name)


def aimg(name):
    return os.path.join(ABM, name)


BLEU_EFS = "#002f6c"
ROUGE_EFS = "#e30015"

if SOMBRE:
    BLEU, ROUGE, ORANGE, VERT, VIOLET = "#49bdcf", "#ff5a67", "#eaab00", "#7bd35c", "#c58cff"
    GRIS = "#b9c7db"
    TITRE, TEXTE, TEXTE_2 = "#ffffff", "#e8eef7", "#b9c7db"
    CARTE, BORD, PASTILLE = "rgba(255,255,255,0.07)", "rgba(255,255,255,0.16)", "rgba(255,255,255,0.12)"
    OMBRE, GRILLE = "none", "rgba(255,255,255,0.15)"
    PLEIN = {BLEU: "#1d5fb3", ROUGE: ROUGE_EFS, ORANGE: "#c98f00", VERT: "#2d8f12",
             GRIS: "#4a5d7a", VIOLET: "#7a2bc0"}
else:
    BLEU, ROUGE, ORANGE, VERT, VIOLET = BLEU_EFS, ROUGE_EFS, "#ee9b00", "#2db40b", "#9700ee"
    GRIS = "#484847"
    TITRE, TEXTE, TEXTE_2 = BLEU_EFS, "#004f9f", "#484847"
    CARTE, BORD, PASTILLE = "#ffffff", "#e3e3e3", "#ececed"
    OMBRE, GRILLE = "0 1px 2px rgba(0,0,0,0.05)", "#ececed"
    PLEIN = {}


PLASMA = "#f28c28"
if SOMBRE:
    PLEIN[PLASMA] = "#c96a12"


def plein(accent):
    return PLEIN.get(accent, accent)


THEME = "https://raw.githack.com/fbxyz/respysive-slide/refs/heads/master/assets/css/efs.css"
LOGO = "https://raw.githubusercontent.com/fbxyz/pratik/refs/heads/main/logo_efs_sansdetourage.svg"

CSS_COMMUN = """
.reveal ul.puces { margin: 0; padding-left: 1.05em; text-align: left; }
.reveal ul.puces li { margin: 0 0 0.25em 0; line-height: 1.3; }
.reveal ul.puces li::marker { color: var(--puce); }
.reveal .modebar-container { display: none !important; }
"""

CSS_SOMBRE = f"""
:root {{
  --r-background-color: {BLEU_EFS};
  --r-main-color: #ffffff;
  --r-heading-color: #ffffff;
  --r-link-color: {BLEU};
}}
.reveal-viewport {{ background: {BLEU_EFS}; }}
.reveal blockquote {{ background: rgba(255,255,255,0.07); color: #ffffff;
  box-shadow: none; border: 1px solid rgba(255,255,255,0.16); }}
.reveal .controls {{ color: {ROUGE_EFS}; }}
.reveal .progress {{ color: {ROUGE_EFS}; }}
.reveal .slide-number {{ background: transparent; color: {TEXTE_2}; }}
"""

title_margin = {"class": "p-4", "z-index": "1000 !important", "position": "relative"}
title_stretch = {"class": ["r-fit-text", "p-4"], "z-index": "1000 !important",
                 "position": "relative"}


def st(txt, c=None):
    return f'<span style="color:{c or ROUGE};font-weight:bold">{txt}</span>'


def fr(v, n=2):
    return f"{v:.{n}f}".replace(".", ",")


def entier(v):
    return f"{v:,.0f}".replace(",", " ")


def puces(items, accent=None):
    li = "".join(f"<li>{x}</li>" for x in items)
    return f'<ul class="puces" style="--puce:{accent or ROUGE};">{li}</ul>'


def corps(desc, accent):
    return puces(desc, accent) if isinstance(desc, (list, tuple)) else desc


def para(txt, taille="52%"):
    return (f'<p style="color:{TEXTE};font-size:{taille};text-align:left;margin:0;'
            f'line-height:1.35;">{txt}</p>')


def boite(contenu, padding="9px 13px", extra=""):
    return (f'<div style="background:{CARTE};border:1px solid {BORD};border-radius:10px;'
            f'padding:{padding};box-shadow:{OMBRE};{extra}">{contenu}</div>')


def pastille(icone, accent, size="48px"):
    return (
        f'<div style="width:{size};height:{size};'
        f'display:flex;align-items:center;'
        f'justify-content:center;flex-shrink:0;">'
        f'<i class="{icone}" style="color:{accent};font-size:110%;"></i></div>'
    )


def hcard(icone, titre, desc, accent=None, size="48px", t="60%", d="50%"):
    accent = accent or ROUGE
    return boite(
        f'<div style="display:flex;align-items:center;gap:11px;">'
        f'{pastille(icone, accent, size)}'
        f'<div style="text-align:left;">'
        f'<div style="color:{accent};font-weight:bold;font-size:{t};'
        f'line-height:1.15;">{titre}</div>'
        f'<div style="color:{TEXTE};font-size:{d};margin-top:2px;'
        f'line-height:1.3;">{corps(desc, accent)}</div></div></div>'
    )


def photo(nom, h="150px"):
    return (f'<img src="{encode_image_to_data_uri(img(os.path.join("ra2025", nom)))}" '
            f'style="width:100%;height:{h};object-fit:cover;border-radius:8px;'
            f'display:block;margin-bottom:10px;">')


def role(txt, accent):
    return (f'<div style="border-left:3px solid {accent};padding:2px 0 2px 9px;'
            f'margin:0 0 8px;font-style:italic;line-height:1.3;">{txt}</div>')


def vcard(icone, titre, desc, accent=None, d="50%", image=None, h="150px"):
    accent = accent or ROUGE
    return boite(
        (photo(image, h) if image else "")
        + f'<div style="display:flex;align-items:center;gap:10px;margin-bottom:8px;">'
        f'{pastille(icone, accent, "42px")}'
        f'<div style="color:{accent};font-weight:bold;font-size:62%;line-height:1.15;">'
        f'{titre}</div></div>'
        f'<div style="color:{TEXTE};font-size:{d};line-height:1.4;">{corps(desc, accent)}</div>',
        padding="14px 16px",
        extra=f"flex:1;border-top:4px solid {accent};text-align:left;",
    )


def chiffre(valeur, libelle, accent=None):
    accent = accent or ROUGE
    return boite(
        f'<div style="color:{accent};font-weight:bold;font-size:120%;line-height:1.05;">'
        f'{valeur}</div>'
        f'<div style="color:{TEXTE};font-size:46%;margin-top:6px;line-height:1.3;">'
        f'{libelle}</div>',
        padding="12px 10px", extra="flex:1;text-align:center;",
    )


def rangee(blocs, gap=14):
    return (f'<div style="display:flex;gap:{gap}px;align-items:stretch;">'
            f'{"".join(blocs)}</div>')


def fleche():
    return (f'<div style="align-self:center;color:{TEXTE_2};font-size:70%;flex:none;">'
            f'<i class="fa-solid fa-chevron-right"></i></div>')


def etire(bloc):
    return f'<div style="flex:1;display:grid;">{bloc}</div>'


def pile(blocs, gap=10, largeur="100%"):
    return (f'<div style="display:flex;flex-direction:column;gap:{gap}px;'
            f'justify-content:center;height:100%;max-width:{largeur};margin:0 auto;">'
            f'{"".join(blocs)}</div>')


def message(txt, accent=None):
    if SOMBRE:
        fond = f"background:rgba(255,255,255,0.10);border-left:5px solid {plein(accent or ROUGE)};"
    else:
        fond = f"background:{accent or BLEU};"
    return (
        f'<div style="{fond}color:#fff;border-radius:10px;'
        f'padding:10px 18px;font-size:56%;line-height:1.35;text-align:center;'
        f'margin-top:16px;">{txt}</div>'
    )


def note(txt):
    return (f'<div style="color:{TEXTE_2};font-size:42%;font-style:italic;'
            f'text-align:left;margin-top:8px;">{txt}</div>')


def citation(texte, auteur, classe="fragment fade-out"):
    return (
        f'<div class="{classe}" style="width:1100px;">'
        f'<blockquote style="font-size:80%;width:1100px;">« {texte} »</blockquote>'
        f'<blockquote style="font-size:55%;width:1100px;font-style:normal;">{auteur}</blockquote>'
        f'</div>'
    )


def capture(image, titre, accent=None, h="215px"):
    return (
        f'<div style="background:#fff;border:1px solid {BORD};border-radius:10px;'
        f'overflow:hidden;box-shadow:{OMBRE};display:flex;flex-direction:column;">'
        f'<img src="{encode_image_to_data_uri(image)}" style="width:100%;height:{h};'
        f'object-fit:cover;object-position:top;display:block;">'
        f'<div style="background:{plein(accent or ROUGE)};color:#fff;font-weight:bold;'
        f'font-size:52%;text-align:center;padding:7px 8px;line-height:1.2;">{titre}</div></div>'
    )


def image_html(path, style=""):
    cadre = "border-radius:10px;" if SOMBRE else ""
    return f'<img src="{encode_image_to_data_uri(path)}" style="{cadre}{style}">'


OMBRE_CARTE = {"dx": 3, "dy": 3, "blur": 6, "opacity": 0.2}


def fond_france(gdf, europe, regions, bbox, width=700, height=640):
    return (
        mp.Map(gdf, bbox=bbox, width=width, height=height, padding=20,
               facecolor="#B9D9EB", border_radius=10, box_shadow=OMBRE_CARTE)
        + mp.OceanGradient(europe, opacity=0.18, width=16)
        + mp.Graticule(step=2, stroke="#ffffff", opacity=0.9, stroke_width=0.7)
        + mp.Basemap(detail=_europe2)
        + mp.Vector(regions, stroke="#4d4d4d", stroke_width=0.1,
                    detail=_regions2, on_zoom=True)
        + mp.DropShadow(europe, query="code_pays_iso3 == 'FRA'", on_zoom=True)
    )


SYMBOLES = os.path.join(IMG, "symboles")
GOUTTE_D = ("M192 512C86 512 0 426 0 320C0 228.8 130.2 57.7 166.6 11.7C172.6 4.2 181.5 0 191.1 0l1.8 0"
            "c9.6 0 18.5 4.2 24.5 11.7C253.8 57.7 384 228.8 384 320c0 106-86 192-192 192z")


def symbole(nom, contenu, viewbox):
    os.makedirs(SYMBOLES, exist_ok=True)
    f = os.path.join(SYMBOLES, nom + ".svg")
    with open(f, "w", encoding="utf-8") as g:
        g.write(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{viewbox}">{contenu}</svg>')
    return f


def goutte(couleur):
    return symbole(f"goutte_{couleur.lstrip('#').lower()}",
                   f'<path d="{GOUTTE_D}" transform="translate(22,26)" fill="#000000" '
                   f'fill-opacity="0.3" stroke="#000000" stroke-opacity="0.3" '
                   f'stroke-width="80" stroke-linejoin="round"/>'
                   f'<path d="{GOUTTE_D}" fill="#ffffff" stroke="#ffffff" stroke-width="80" '
                   f'stroke-linejoin="round"/><path d="{GOUTTE_D}" fill="{couleur}"/>',
                   "-130 -70 660 660")


def trait_legende(nom, couleur, epaisseur, opacite):
    return symbole(nom, f'<line x1="4" y1="20" x2="36" y2="20" stroke="{couleur}" '
                        f'stroke-width="{epaisseur}" stroke-opacity="{opacite}" '
                        f'stroke-linecap="round"/>', "0 0 40 40")


ECHELLE_FINE = {"bar_height": 1, "tick_height": 4, "tick_width": 0.8}


def source(texte):
    return mp.Source(texte, position={"x": 1.025, "y": 1.0}, rotation=90)


def echelle_france():
    return mp.ScaleBar(length=100000, label="100 km", position=(0.55, 0.855), opacity=0.8,
                       **ECHELLE_FINE)


ZOOM_PC = [626000, 6838000, 680000, 6884000]


def zoom_pc():
    return mp.Zoom(ZOOM_PC, x=438, y=62, width=96, height=82, border_radius=6,
                   box_shadow=OMBRE_CARTE)


def regions_dessus():
    return mp.Vector(_regions, stroke="#333333", stroke_width=0.4, position="top",
                     detail=_deps2, on_zoom=True)


_N_CARTES = [0]


def ids_uniques(html):
    import re
    _N_CARTES[0] += 1
    suffixe = f"-c{_N_CARTES[0]}"
    ids = set(re.findall(r'\bid="([^"]+)"', html))
    return re.sub(r'(\bid="|url\(#|href="#)([^")]+)',
                  lambda m: m.group(1) + m.group(2) + (suffixe if m.group(2) in ids else ""),
                  html)


def symboles_dessus(svg):
    if "_situation_" not in svg:
        return svg
    debut = svg.index("<svg")
    ns = 'xmlns="http://www.w3.org/2000/svg"'
    racine = _ET.fromstring(svg[debut:].replace(f"{ns} {ns}", ns, 1).encode("utf-8"))
    for parent in list(racine.iter("{http://www.w3.org/2000/svg}g")):
        symb = [g for g in parent if re.search(r"_situation_\d+$", g.get("id") or "")]
        for g in symb:
            parent.remove(g)
            parent.append(g)
    return svg[:debut] + _ET.tostring(racine, encoding="unicode")


def carte_statique(carte):
    return ('<div style="display:inline-block;border-radius:12px;overflow:hidden;">'
            + ids_uniques(symboles_dessus(carte.to_string())) + '</div>')


def interactive(carte, colonnes, alias):
    return ('<div style="display:inline-block;border-radius:12px;overflow:hidden;">'
            + ids_uniques(carte.to_interactive(
        columns=colonnes, aliases=alias,
        tooltip={"background": BLEU_EFS, "text_color": "#fff", "font_size": 15}
    )._repr_html_()) + '</div>')


def fond_courbe(nom, taille="cover", position="center"):
    if not SOMBRE:
        return {}
    return {"data-background-image": img(nom), "data-background-size": taille,
            "data-background-position": position}


def section(numero, titre, sous_titre, icone):
    s = Slide(center=True, **fond_courbe("charte_courbe_section.png", "auto 100%", "right"))
    num = "rgba(255,255,255,0.18)" if SOMBRE else "rgba(0,47,108,0.12)"
    s.add_content([
        f'<div style="text-align:left;margin-left:60px;max-width:520px;">'
        f'<div style="color:{num};font-weight:bold;font-size:260%;line-height:1;">'
        f'{numero:02d}</div>'
        f'<div style="color:{TITRE};font-weight:bold;font-size:120%;margin-top:10px;'
        f'line-height:1.15;"><i class="{icone}" style="color:{ROUGE};margin-right:16px;">'
        f'</i>{titre}</div>'
        f'<div style="color:{TEXTE_2};font-size:66%;margin-top:14px;">{sous_titre}</div>'
        f'</div>'
    ], columns=[12])
    return s


def layout_plotly(fig, titre=None, h=None):
    fig.update_layout(
        title=dict(text=titre, x=0.5, xanchor="center",
                   font=dict(color=TITRE, size=17)) if titre else None,
        font=dict(color=TEXTE_2, size=13),
        margin=dict(l=10, r=10, t=50 if titre else 10, b=10),
        plot_bgcolor="rgba(0,0,0,0)" if SOMBRE else "white",
        paper_bgcolor="rgba(0,0,0,0)",
        autosize=True, height=h, separators=", ",
        hoverlabel=dict(bgcolor=BLEU_EFS if SOMBRE else "white", font_size=13),
    )
    fig.update_xaxes(showgrid=False, linecolor=GRILLE)
    fig.update_yaxes(showgrid=True, gridcolor=GRILLE, zeroline=False)
    return fig


def page_titre(titre, sous_titre, auteurs):
    s = Slide(center=True)
    styles = [
        {"color": "#ffffff" if SOMBRE else ROUGE, "text-align": "left", "font-weight": "bold",
         "font-size": "80%", "margin-left": "80px", "margin-top": "65px" if SOMBRE else "110px"},
        {"font-size": "62%", "text-align": "left", "margin-left": "80px",
         "color": BLEU if SOMBRE else TITRE},
        {"font-size": "60%", "color": TEXTE_2, "margin-left": "80px"},
        {"width": "200px", "opacity": "0.95", "background": "#ffffff",
         "border-radius": "50%", "padding": "18px"} if SOMBRE
        else {"width": "200px", "opacity": "0.9"},
    ]
    k = "min(100vw, 177.78vh) * 0.96 / 1280"
    if SOMBRE:
        taille, haut = f"calc(549 * {k})", f"calc(50vh - 18 * {k})"
    else:
        taille, haut = "100vh", "0px"
    s.add_title_page(
        {"title": titre, "subtitle": markdown(sous_titre), "authors": auteurs, "logo": LOGO},
        styles=styles,
        background_image=img("charte_courbe_large.png") if SOMBRE else img("ligne_etiree.svg"),
        background_style={"background-size": f"100% {taille}",
                          "background-position": f"left 0 top {haut}",
                          "background-repeat": "no-repeat"},
    )
    return s


QUESTION = ("Le don est bénévole et les donneurs sont inégalement répartis. Comment l'EFS "
            "peut-il organiser sa collecte dans l'espace pour garantir l'autosuffisance ?")
SOUS_QUESTIONS = ["Où donne-t-on et qui donne ?",
                  "Les écarts tiennent-ils aux populations ou aux lieux ?",
                  "Sur quoi l'EFS peut-il agir ?"]
Q = ["Missions, produits sanguins, lieux de collecte",
     "Données, outils, architecture",
     "Indices de générosité par département et par hexagone",
     "Un indice de défaveur au carreau de 200 mètres",
     "Retour au don, chaleur, malaises",
     "Géoscoring, MDD-O-Matic, modèle de Huff"]
P = ["L'EFS", "La géomatique", "La générosité", "La défaveur sociale", "L'épidémiologie",
     "L'implantation des maisons du don"]
Q_PUCES = [["Missions", "Produits sanguins", "Lieux de collecte"],
           ["Données", "Outils", "Architecture"],
           ["Indices de générosité", "Par département et par hexagone"],
           ["Un indice de défaveur", "Au carreau de 200 mètres"],
           ["Retour au don", "Chaleur et malaises"],
           ["Géoscoring", "MDD-O-Matic", "Modèle de Huff"]]

slides = []
presentation = Presentation()
presentation.add_custom_css(CSS_COMMUN + (CSS_SOMBRE if SOMBRE else ""))


# ===========================================================================
# INTRODUCTION
# ===========================================================================

slides.append(page_titre(
    "La géomatique à l'Etablissement français du sang",
    "Géographie de la santé, modélisation spatiale et don de sang",
    "Florian Bayer<br>Séminaire M1 Carthagéo, « La carte et sa pratique »"))

# --- La géographie, repris d'ABM
s = Slide()
s.add_title("La géographie", icon="fas fa-globe", **title_margin)
s.add_content([
    '<div class="r-stack">'
    + citation("Tout le monde croit que la géographie n'est qu'une discipline scolaire et "
               "universitaire dont la fonction serait de fournir des éléments d'une "
               "description du monde, dans une certaine conception « désintéressée » de "
               "la culture dite générale",
               "Yves Lacoste. La géographie, ça sert, d'abord, à faire la guerre. "
               "La Découverte ; 1976")
    + '<div class="fragment fade-in" style="width:1100px;">'
      '<blockquote style="font-size:85%;width:1100px;">La science qui applique '
      "l'approche spatiale à l'ensemble des autres sciences</blockquote></div>"
    + '</div>'
], columns=[12])
s.add_notes(markdown(
    "Même ouverture qu'en 2025. La géographie n'est pas qu'une description du monde. "
    "Elle sert à agir : à faire la guerre, à organiser la collecte de sang."))
slides.append(s)

# --- La santé
def citation_courte(texte, auteur, taille="56%"):
    return (f'<blockquote style="font-size:{taille};width:100%;margin:0;">« {texte} »'
            f'<br><span style="font-size:78%;font-style:normal;color:{TEXTE_2};">{auteur}'
            f'</span></blockquote>')


s = Slide()
s.add_title("Qu'est-ce que la santé ?", icon="fas fa-heart-pulse", **title_margin)
s.add_content([
    rangee([
        vcard("fa-solid fa-earth-europe", "OMS, 1946", [
            "« Un état de complet bien-être physique, mental et social »",
            "Pas seulement une absence de maladie"], BLEU, d="44%"),
        fleche(),
        vcard("fa-solid fa-scroll", "Charte d'Ottawa, 1986", [
            "Une ressource de la vie quotidienne",
            "« Evoluer avec le milieu ou s'adapter à celui&#8209;ci »"], ORANGE, d="44%"),
        fleche(),
        vcard("fa-solid fa-leaf", "Charte de Genève, 2021", [
            "OMS, dans la suite d'Ottawa",
            "Des « sociétés du bien-être »",
            "Une santé équitable, sans dépasser les limites écologiques"], VERT, d="44%"),
    ], gap=10)
    + '<div style="height:18px"></div>'
    + '<div class="fragment">'
    + citation_courte("Etre en bonne santé c'est pouvoir tomber malade et s'en relever, "
                      "c'est un luxe biologique",
                      "Georges Canguilhem, médecin et philosophe. Thèse de 1943, reprise dans "
                      "Le normal et le pathologique. PUF ; 1966", "62%")
    + '</div>'
], columns=[12])
s.add_notes(markdown(
    "Avant de parler de sang, je m'arrête sur la santé. L'OMS la définit en 1946 comme un "
    "état de complet bien-être (préambule de sa constitution, en vigueur en 1948). Le "
    "terme reste flou. L'OMS le reprend en 1986 avec la charte d'Ottawa : la santé devient "
    "une ressource, la capacité d'un groupe à réaliser ses ambitions et à évoluer avec son "
    "milieu.\n\n"
    "La définition de 1946 n'a jamais été modifiée. En 1998, le conseil exécutif de l'OMS "
    "propose d'y ajouter « dynamique » et « spirituel » ; l'Assemblée mondiale de la santé "
    "ne l'adopte pas.\n\n"
    "En décembre 2021, la 10e conférence mondiale sur la promotion de la santé adopte la "
    "charte de Genève pour le bien-être, dans la suite d'Ottawa. Elle appelle à des "
    "sociétés du bien-être, avec une santé équitable pour les générations actuelles et "
    "futures sans dépasser les limites écologiques. Pour l'OMS, le bien-être est un état "
    "positif vécu par les individus et les sociétés, déterminé par les conditions "
    "sociales, économiques et environnementales.\n\n"
    "On retrouve Canguilhem dans la définition de 1986 : la santé n'est pas "
    "une norme fixe, c'est une marge, la capacité à tomber malade et à s'en relever."))
slides.append(s)

# --- Géographie de la santé en France et dans le monde anglophone
s = Slide()
s.add_title("Deux géographies de la santé", icon="fas fa-earth-europe",
            **title_margin)
s.add_content([
    rangee([
        vcard("fa-solid fa-map", "En France : le territoire", [
            "Héritage de Max Sorre : les complexes pathogènes (1933)",
            "Picheral : de la géographie médicale à la géographie de la santé (1982)",
            "L'offre de soins, l'accès, les inégalités entre territoires",
            "Proche de l'action publique : Datar, Irdes, observatoires régionaux de santé, "
            "planification régionale des soins",
            "Les atlas de la santé (Salem, Rican, 1999 et 2006)"], BLEU, d="50%"),
        vcard("fa-solid fa-location-dot", "Dans le monde anglophone : le lieu", [
            "Medical geography : écologie des maladies, répartition des soins",
            "Kearns (1993) : réformer la géographie médicale autour du lieu",
            "Kearns et Moon (2002) : de la medical à la health geography",
            "Les effets de lieu sur la santé, le lieu vécu (Macintyre, 2002 ; Cummins, 2007)",
            "Des enquêtes souvent qualitatives : entretiens, récits des habitants"],
              ROUGE, d="50%"),
    ], gap=18)
    + message("En France, on étudie l'offre de soins sur un territoire pour guider "
              "l'action publique. Dans le monde anglophone, on étudie comment le lieu de "
              "vie agit sur la santé de ceux qui l'habitent.", BLEU)
    + note("Hoyez, Collins et Fleuret. Parallel worlds? French and anglophone perspectives "
           "on health geography. Social Science & Medicine ; 2016.")
], columns=[12])
s.add_notes(markdown(
    "Hoyez, Collins et Fleuret comparent les deux traditions en 2016. Ils ne veulent pas "
    "opposer deux blocs, mais ils relèvent trois différences : une théorie « la même, mais "
    "différente », deux façons de regarder l'espace (le territoire contre le lieu) et des "
    "lectures très différentes des différences sociales.\n\n"
    "En France, la discipline descend de Max Sorre et de son écologie humaine. Henri "
    "Picheral l'élargit à partir de 1982 : des maladies infectieuses à la santé en général. "
    "Elle s'est développée avec l'aménagement du territoire et la planification des soins "
    "(Datar, Credes devenu Irdes, observatoires régionaux de santé, territoires de santé). "
    "Dans le monde anglophone, Kearns propose en 1993 de passer d'une géographie des "
    "maladies et des soins à une géographie de la santé centrée sur le lieu. Le débat avec "
    "Mayer et Meade (1994) montre que ce tournant n'allait pas de soi. Les déterminants "
    "non médicaux de la santé, théorisés surtout par des auteurs anglophones, ont ensuite "
    "essaimé en France.\n\n"
    "Le travail à l'EFS relève plutôt de la tradition française : territoire, offre, accès. "
    "Sources : Picheral (1982), Kearns (1993), Kearns et Moon (2002), Hoyez et al. (2016), "
    "synthèse documentaire de l'Irdes (2024)."))
slides.append(s)

# --- Vidal de la Blache, Sorre, Canguilhem
s = Slide()
s.add_title("Le vivant et son milieu",
            icon="fas fa-seedling", **title_margin)
s.add_content([
    pile([
        hcard("fa-solid fa-water", "Hippocrate", "Des airs, des eaux et des lieux", GRIS,
              d="46%"),
        hcard("fa-solid fa-map-pin", "John Snow, 1855", "Le choléra cartographié à Soho",
              GRIS, d="46%"),
        hcard("fa-solid fa-mountain-sun", "Paul Vidal de la Blache, 1903",
              "Géographie humaine et géographie de la vie", BLEU, d="46%"),
        hcard("fa-solid fa-mosquito", "Max Sorre, 1933",
              "Les complexes pathogènes, fondement de la géographie médicale", ORANGE,
              d="46%"),
        hcard("fa-solid fa-stethoscope", "Georges Canguilhem, 1943",
              "La santé comme capacité d'adaptation", ROUGE, d="46%"),
    ], gap=7, largeur="500px"),
    pile([
        citation_courte("L'homme n'est pas comme un empire dans un empire ; il fait partie "
                        "de la création vivante, il en est le collaborateur le plus actif. "
                        "Il n'agit sur la nature qu'en elle et par elle",
                        "Paul Vidal de la Blache. La géographie humaine : ses rapports avec "
                        "la géographie de la vie ; 1903", "50%"),
        hcard("fa-solid fa-scale-balanced", "Le parallèle", [
            "Vidal : la nature propose, l'homme dispose (le possibilisme)",
            "Canguilhem : la santé, c'est composer avec son milieu et s'en relever",
            "Deux refus du déterminisme"], VERT, d="46%"),
    ], gap=12, largeur="560px"),
], columns=[5, 7])
s.add_notes(markdown(
    "Vidal de la Blache cherche les relations entre l'homme et son milieu, à contre-courant "
    "du déterminisme de son époque. Il cite Spinoza : l'homme n'est pas un empire dans un "
    "empire. Febvre appellera cette pensée le possibilisme. Max Sorre, son disciple, en "
    "tire les complexes pathogènes et fonde la géographie médicale. Canguilhem est "
    "influencé par Sorre. Chez les deux, le vivant n'est pas soumis à son milieu, il "
    "compose avec lui. C'est aussi ce que fait la géographie de la santé : décrire comment "
    "l'organisation des soins, ici de la collecte, modèle les territoires."))
slides.append(s)

# --- Définitions des disciplines
s = Slide()
s.add_title("Epidémiologie, santé publique, géographie de la santé",
            icon="fas fa-suitcase-medical", **title_stretch)
s.add_content([
    rangee([
        vcard("fa-solid fa-virus", "Epidémiologie", role(
            "L'étude de la fréquence des problèmes de santé dans les populations et de "
            "leurs facteurs.", ROUGE) + puces([
            "Fréquence des problèmes de santé dans une population (prévalence, incidence)",
            "Recherche de leurs facteurs, mesurée par un risque relatif ou un odds-ratio",
            "Cohorte, étude cas-témoins, essai randomisé",
            "Neutraliser les facteurs de confusion par l'ajustement",
            "Exemple : la chaleur est un facteur de malaise au don, 14 % de malaises en "
            "plus au-delà de 31&nbsp;°C, à département et semaine égaux"], ROUGE),
              ROUGE, d="46%"),
        vcard("fa-solid fa-people-group", "Santé publique", role(
            "Les actions collectives qui protègent et améliorent la santé d'une "
            "population.", ORANGE) + puces([
            "Prévention, dépistage et offre de soins à l'échelle d'une population",
            "Etendre un résultat d'échantillon à la population (inférence)",
            "Dépistage jugé sur sa sensibilité, sa spécificité et ses valeurs prédictives",
            "Exemple : la qualification biologique du don (VIH, hépatites)",
            "Evaluer l'effet d'une mesure sur la population",
            "Exemple : en vigilance orange, les mesures prises en collecte réduisent les "
            "malaises de 12&nbsp;%"], ORANGE),
              ORANGE, d="46%"),
        vcard("fa-solid fa-map-location-dot", "Géographie de la santé", role(
            "L'étude de la répartition de la santé et des soins dans l'espace, en lien "
            "avec les milieux et les sociétés.", BLEU) + puces([
            "Répartition de la santé, de l'offre et des besoins",
            "Accès aux soins",
            "Inégalités territoriales",
            "Exemple : la générosité baisse quand le site de don s'éloigne"], BLEU),
              BLEU, d="46%"),
    ])
], columns=[12])
s.add_notes(markdown(
    "L'épidémiologie décrit la fréquence d'un problème de santé (prévalence à un instant, "
    "incidence sur une période) puis en cherche les facteurs. Le risque relatif compare "
    "la fréquence chez les exposés et les non exposés. Dans une étude cas-témoins, le "
    "nombre de malades est fixé par l'enquêteur et le risque relatif n'est plus "
    "calculable ; l'odds-ratio l'est toujours et en est proche pour une maladie rare. "
    "Le facteur de confusion est la notion centrale de la discipline (en science des "
    "données, ce serait plutôt le surajustement). Par exemple, l'effet de la chaleur sur "
    "les malaises est estimé à département et semaine égaux.\n\n"
    "La santé publique agit sur une population. Un résultat observé sur un échantillon "
    "n'a d'intérêt pour elle que s'il peut être étendu à la population, d'où les tests et "
    "les intervalles de confiance. Pour un dépistage, la sensibilité et la spécificité "
    "décrivent le test ; les valeurs prédictives dépendent en plus de la prévalence. "
    "Pour le VIH, la sensibilité doit être très élevée, quitte à confirmer chaque "
    "positif par un second test plus lourd. C'est la logique de la qualification "
    "biologique des dons.\n\n"
    "L'étude sur la chaleur relève des deux disciplines. Mesurer l'effet de la chaleur "
    "sur les malaises, c'est de l'épidémiologie. Mesurer ce que changent les mesures "
    "prises en vigilance orange, c'est de la santé publique.\n\n"
    "Source : Falissard B, Gillibert A. Comprendre et utiliser les statistiques en "
    "médecine."))
slides.append(s)

_DEROULE = [("fa-solid fa-droplet", ROUGE), ("fa-solid fa-server", BLEU),
            ("fa-solid fa-hand-holding-droplet", ORANGE), ("fa-solid fa-people-roof", ROUGE),
            ("fa-solid fa-virus", BLEU), ("fa-solid fa-magnet", VERT)]
_TEMPS = ["Le contexte", "Décrire les territoires", "Expliquer et agir"]


def deroule(textes, taille="44%"):
    temps = "".join(
        f'<div style="grid-column:span 2;color:{TEXTE_2};font-size:46%;font-weight:bold;'
        f'text-transform:uppercase;letter-spacing:0.05em;padding-bottom:6px;'
        f'border-bottom:3px solid {GRILLE};margin:0 6px;">{sans_accents(t)}</div>' for t in _TEMPS)
    pastilles = (
        f'<div style="position:relative;display:grid;grid-template-columns:repeat(6,1fr);'
        f'gap:12px;margin:14px 0 12px;">'
        f'<div style="position:absolute;top:50%;left:8%;right:8%;height:3px;'
        f'background:{TEXTE_2};opacity:0.3;"></div>'
        + "".join(f'<div style="position:relative;display:flex;justify-content:center;">'
                  f'<div style="width:46px;height:46px;border-radius:50%;background:{plein(ac)};'
                  f'color:#fff;font-size:52%;font-weight:bold;line-height:46px;'
                  f'text-align:center;">{k + 1:02d}</div></div>'
                  for k, (_, ac) in enumerate(_DEROULE))
        + '</div>')
    cartes = "".join(
        f'<div style="background:{CARTE};border:1px solid {BORD};border-top:5px solid {ac};'
        f'border-radius:8px;padding:10px 12px;box-shadow:{OMBRE};text-align:left;'
        f'box-sizing:border-box;">'
        f'<div style="color:{ac};font-size:54%;font-weight:bold;line-height:1.2;'
        f'margin-bottom:8px;"><i class="{ic}" style="margin-right:6px;"></i>{P[k]}</div>'
        f'<div style="color:{TEXTE};font-size:{taille};line-height:1.35;">'
        f'{puces([x.replace(" %", "&nbsp;%").replace(" °C", "&nbsp;°C") for x in textes[k]], ac)}'
        f'</div></div>'
        for k, (ic, ac) in enumerate(_DEROULE))
    return (f'<div style="display:grid;grid-template-columns:repeat(6,1fr);gap:12px;">'
            f'{temps}</div>{pastilles}'
            f'<div style="display:grid;grid-template-columns:repeat(6,1fr);gap:12px;'
            f'align-items:stretch;">{cartes}</div>')


# --- Le fil de la séance
s = Slide()
s.add_title("Problématique", icon="fas fa-route", **title_margin)
s.add_content([
    f'<div style="font-size:60%;color:{TITRE};font-weight:bold;margin:0 0 12px;'
    f'line-height:1.25;text-align:left;">{QUESTION}</div>'
    + f'<div style="display:flex;gap:28px;font-size:48%;color:{TEXTE};margin:0 0 18px;'
    f'text-align:left;">'
    + "".join(f'<div><b style="color:{TITRE};">{k + 1}.</b> {q}</div>'
              for k, q in enumerate(SOUS_QUESTIONS))
    + '</div>'
    + deroule(Q_PUCES, "46%")
], columns=[12])
s.add_notes(markdown(
    "L'EFS doit garantir l'autosuffisance en produits sanguins. Le don est bénévole : "
    "l'EFS ne choisit pas qui donne. Il agit seulement sur l'offre de collecte, c'est-à-dire "
    "où et quand on peut donner.\n\n"
    "Trois questions suivent. Où donne-t-on et qui donne : les indices de générosité. Les "
    "écarts tiennent-ils aux populations ou aux lieux : c'est la distinction entre effet de "
    "composition et effet de contexte. L'ajustement sur l'âge retire un effet de "
    "composition ; la défaveur sociale et la distance au site relèvent du contexte. Sur "
    "quoi l'EFS peut-il agir : il ne change pas les populations, seulement l'accès au don. "
    "Ouvrir un site, c'est choisir entre le lieu où la collecte rapporte le plus et celui "
    "où l'accès est le plus faible.\n\n"
    "La séance suit trois temps. D'abord le contexte : l'EFS et ses outils. Puis décrire "
    "les territoires : la générosité et la défaveur. Enfin expliquer et agir : "
    "l'épidémiologie, puis l'implantation des maisons du don. On reprend la même frise à "
    "la fin, avec ce qu'il faut retenir de chaque partie."))
slides.append(s)

# ===========================================================================
# L'EFS, DU DONNEUR AU PATIENT
# ===========================================================================

slides.append(section(1, "L'Etablissement français du sang",
                      Q[0],
                      "fa-solid fa-droplet"))

# --- L'établissement
s = Slide()
s.add_title("L'opérateur unique", icon="fas fa-building-columns",
            **title_margin)
s.add_content([
    pile([
        hcard("fa-solid fa-landmark", "Un établissement public", [
            "Créé en 2000, sous tutelle du ministère de la Santé",
            "Seul opérateur civil de la transfusion en France"], BLEU),
        hcard("fa-solid fa-hand-holding-heart", "Une éthique du don", [
            "Bénévolat, volontariat, anonymat",
            "Aucun profit sur le corps humain"], ROUGE),
        hcard("fa-solid fa-sitemap", "Une organisation régionale", [
            "13 établissements régionaux, dont 3 en outre-mer",
            "9 833 salariés"], ORANGE),
    ], largeur="540px"),
    pile([
        photo("accueil.jpg", "150px"),
        rangee([chiffre("2,69 M", "dons en 2025", ROUGE),
                chiffre("1,50 M", "donneurs", BLEU)], gap=10),
        rangee([chiffre("3,4 %", "de la population en âge de donner", ORANGE),
                chiffre("1 M", "de patients soignés par an", VERT)], gap=10),
    ], gap=10, largeur="540px"),
], columns=[6, 6])
s.add_notes(markdown(
    "Source : rapport d'activité 2025 de l'EFS. 53 % des donneurs sont des femmes, "
    "près de 30 % ont moins de 30 ans. Le sang ne se fabrique pas : toute la chaîne "
    "dépend de donneurs bénévoles qu'il faut recruter et fidéliser.\n\n"
    "Le million de patients soignés chaque année est l'estimation donnée par l'EFS "
    "(guide du donneur 2025), avec 10 000 dons nécessaires par jour."))
slides.append(s)

# --- Les trois dons
s = Slide()
s.add_title("Les produits sanguins", icon="fas fa-vials", **title_margin)
s.add_content([
    boite(
        '<div style="display:flex;align-items:center;gap:18px;text-align:left;">'
        f'<img src="{encode_image_to_data_uri(img(os.path.join("ra2025", "don_sang.jpg")))}" '
        'style="width:190px;height:110px;object-fit:cover;border-radius:8px;flex:none;">'
        f'<div><div style="color:{ROUGE};font-weight:bold;font-size:62%;">Le don de sang total</div>'
        f'<div style="color:{TEXTE};font-size:48%;line-height:1.4;margin-top:4px;">'
        "Environ un demi-litre de sang, prélevé de 18 à 70 ans, 4 fois par an pour une "
        "femme et 6 pour un homme. La poche est centrifugée puis séparée en trois "
        "produits. 2,15 millions de dons en 2025, 8 sur 10 en collecte mobile.</div></div>"
        "</div>", padding="12px 16px", extra=f"border-left:5px solid {ROUGE};")
    + f'<div style="text-align:center;color:{TEXTE_2};font-size:70%;margin:4px 0;">'
    '<i class="fa-solid fa-arrows-split-up-and-left fa-rotate-180"></i></div>'
    + rangee([
        vcard("fa-solid fa-droplet", "Globules rouges (CGR)", role(
            "Ils portent l'oxygène des poumons vers les organes.", ROUGE) + puces([
            "Concentré de globules rouges, conservé 42 jours",
            "Hémorragies, anémies, chirurgie, cancers",
            "Uniquement issus du sang total"], ROUGE), ROUGE, d="42%"),
        vcard("fa-solid fa-flask", "Plasma", role(
            "La partie liquide du sang (55 % de son volume). Il transporte les protéines, "
            "les anticorps et les facteurs de coagulation.", PLASMA) + puces([
            "Congelé, conservé un an",
            "Transfusion et médicaments dérivés (immunoglobulines, albumine)"], PLASMA), PLASMA, d="42%"),
        vcard("fa-solid fa-circle-dot", "Plaquettes", role(
            "De petits fragments de cellules qui s'agglutinent sur une plaie pour arrêter "
            "le saignement.", BLEU) + puces([
            "Conservées 7 jours",
            "Leucémies, chimiothérapies, greffes de moelle"], BLEU), BLEU, d="42%"),
    ], gap=18)
], columns=[12])
s.add_notes(markdown(
    "Le point de départ est le don de sang total. Centrifugée, la poche se sépare en "
    "couches (globules rouges au fond, plaquettes au milieu, plasma au-dessus). Chaque "
    "produit a ensuite son usage et sa durée de conservation.\n\n"
    "Les globules rouges soignent le manque d'oxygène (hémorragie, anémie). Le plasma "
    "apporte les facteurs de coagulation et les anticorps (grands brûlés, hémophilie, "
    "déficits immunitaires). Les plaquettes évitent les saignements des malades dont la "
    "moelle ne produit plus (leucémie, chimiothérapie).\n\n"
    "Le plasma et les plaquettes se prélèvent aussi par aphérèse. Une machine ne garde que "
    "le composant voulu et rend le reste du sang au donneur, d'où des dons plus fréquents. "
    "Ce don se fait seulement en maison du don. Un donneur fait en moyenne 1,5 don de sang "
    "par an, 2,4 de plasma, 2,2 de plaquettes."))
slides.append(s)

# --- L'autosuffisance
s = Slide()
s.add_title("L'autosuffisance", icon="fas fa-scale-balanced",
            **title_margin)
s.add_content([
    rangee([
        vcard("fa-solid fa-boxes-stacked", "En quantité", [
            "Assez de poches chaque jour",
            "Creux en janvier et en juin",
            "Aucun appel d'urgence en 2025"], ROUGE, d="50%"),
        vcard("fa-solid fa-dna", "En qualité", [
            "Le bon groupe, le bon phénotype",
            "Groupes rares : recruter des donneurs de toutes origines"], BLEU, d="50%"),
        vcard("fa-solid fa-flask", "Plasma", [
            "Autosuffisance non atteinte",
            "Une partie des médicaments dérivés est importée"], PLASMA, d="50%"),
    ], gap=16)
    + '<div style="height:16px"></div>'
    + rangee([
        chiffre("85 000", "poches de globules rouges : le seuil d'alerte des réserves", ROUGE),
        chiffre("7 jours", "de conservation des plaquettes : un stock à refaire en continu",
                BLEU),
        chiffre("30 à 35 %", "des besoins en médicaments dérivés couverts par le plasma "
                "français", PLASMA),
    ], gap=16)
], columns=[12])
s.add_notes(markdown(
    "L'autosuffisance quantitative, c'est avoir assez de poches. En 2025, elle a été tenue "
    "sans appel d'urgence aux donneurs. Le seuil d'alerte a été abaissé de 90 000 à 85 000 "
    "poches. L'autosuffisance qualitative, c'est avoir le bon groupe et le bon phénotype "
    "pour chaque patient : un O- ne peut recevoir que du O-. C'est là que la géographie "
    "compte : ces donneurs ne sont pas répartis comme la population."))
slides.append(s)

# --- La chaîne transfusionnelle
s = Slide()
s.add_title("La chaîne transfusionnelle",
            icon="fas fa-link", **title_margin)
s.add_content([
    rangee([
        vcard("fa-solid fa-user-doctor", "Collecte", [
            "Entretien avant le don",
            "107 maisons du don, 30 670 collectes mobiles"], ROUGE, d="42%",
            image="collecte_mobile.jpg", h="105px"),
        fleche(),
        vcard("fa-solid fa-flask-vial", "Préparation", [
            "Séparation des composants",
            "18 plateaux de préparation"], ORANGE, d="42%",
            image="preparation.jpg", h="105px"),
        fleche(),
        vcard("fa-solid fa-microscope", "Qualification biologique du don (QBD)", [
            "Groupe sanguin, dépistage du VIH, des hépatites, de la syphilis",
            "7 plateaux"], BLEU, d="42%", image="qualification.jpg", h="105px"),
        fleche(),
        vcard("fa-solid fa-truck-medical", "Distribution et délivrance", [
            "Vers les hôpitaux et cliniques",
            "131 sites, 24 h sur 24"], VERT, d="42%",
            image="distribution.jpg", h="105px"),
    ], gap=8)
    + '<div style="height:12px"></div>'
    + rangee([
        etire(hcard("fa-solid fa-stethoscope", "Direction médicale", [
            "Sélection des donneurs, hémovigilance",
            "Effets graves : 7 sur 10 sont des malaises"], GRIS, d="46%")),
        etire(hcard("fa-solid fa-hospital-user", "Soins et laboratoires", [
            "18 centres de soins",
            "Compatibilité pour la greffe (HLA)"], GRIS, d="46%")),
        etire(hcard("fa-solid fa-dna", "Thérapie cellulaire et tissulaire", [
            "15 unités, 8 banques de tissus",
            "Moelle osseuse, CAR-T"], GRIS, d="46%")),
    ], gap=12)
], columns=[12])
s.add_notes(markdown(
    "Hémovigilance 2025 : 118,8 effets indésirables graves pour 100 000 prélèvements, "
    "dont 71 % de malaises vagaux. La cellule géomatique travaille surtout pour la "
    "collecte, aussi avec la direction médicale (malaises par forte chaleur)."))
slides.append(s)

# --- Les débouchés
s = Slide()
s.add_title("Que deviennent les dons ?", icon="fas fa-right-from-bracket", **title_margin)
s.add_content([
    rangee([
        vcard("fa-solid fa-hospital", "Hôpitaux et cliniques", [
            "Globules rouges, plaquettes, plasma thérapeutique",
            "594 M€, deux tiers du chiffre d'affaires",
            "Globules rouges cédés : - 2,5 % en 2025"], ROUGE, d="48%",
            image="distribution.jpg", h="120px"),
        vcard("fa-solid fa-industry", "Fractionnement (LFB)", [
            "922 605 litres de plasma livrés en 2025",
            "95 M€, + 21 % en un an",
            "Immunoglobulines, albumine, facteurs de coagulation"], PLASMA, d="48%",
            image="preparation.jpg", h="120px"),
        vcard("fa-solid fa-microscope", "Hors transfusion", [
            "Produits non conformes ou à antigènes particuliers",
            "Recherche, formation des étudiants",
            "Fabricants de réactifs"], BLEU, d="48%",
            image="qualification.jpg", h="120px"),
    ], gap=16)
], columns=[12])
s.add_notes(markdown(
    "Les produits sanguins sont cédés aux établissements de santé à un tarif fixé par "
    "l'Etat. La baisse des globules rouges cédés vient d'une meilleure préparation des "
    "interventions chirurgicales. Le plasma pour fractionnement part au LFB, qui en tire "
    "les médicaments dérivés du sang. Depuis janvier 2026, le litre est cédé 160 euros "
    "contre 140."))
slides.append(s)

# --- Les lieux du don
_mdd = gpd.read_parquet(os.path.join(RESS, "mdd.geoparquet"))
_mdd = _mdd[(_mdd["annee_don"] == 2025) & _mdd["lat"].notna()].copy()
_mdd = gpd.GeoDataFrame(_mdd, geometry=gpd.points_from_xy(_mdd.lon, _mdd.lat), crs=4326)
_mdd = _mdd.to_crs(2154)
_mdd["nom"] = _mdd["lib_ens"].str.replace("-MDD", "").str.title()

_deps = load_france_departments().to_crs(2154)
_metro = _deps[_deps["COD_GEO"].astype(str).str.len() == 2]
_regions = load_france_regions().to_crs(2154)
_europe = load_europe().to_crs(2154)
_bbox_metro = [90000, 6040000, 1280000, 7150000]
_FONDS2 = os.path.join(BASE, "data", "fonds")
_europe2 = gpd.read_file(os.path.join(_FONDS2, "abm_pays_europe_gen2.geojson")).to_crs(2154)
_regions2 = gpd.read_file(os.path.join(_FONDS2, "abm_region_gen2.geojson")).to_crs(2154)
_deps2 = gpd.read_file(os.path.join(_FONDS2, "abm_pays_departement_gen2.geojson")).to_crs(2154)

CARTO = os.path.expanduser("~/Dropbox/EFS/serveur/apps/carto")


def carto_serveur():
    import importlib
    import types
    if "carto" not in sys.modules:
        pkg = types.ModuleType("carto")
        pkg.__path__ = [CARTO]
        sys.modules["carto"] = pkg
        sql = types.ModuleType("SQL_Query.query_export")
        sql.connect = None
        sys.modules.setdefault("SQL_Query", types.ModuleType("SQL_Query"))
        sys.modules["SQL_Query.query_export"] = sql
    return (importlib.import_module("carto.situation_mdd"),
            importlib.import_module("carto.donnees"))


_ETS_REG = {"84": "AURA", "27": "BFCT", "53": "BRET", "24": "CPDL", "52": "CPDL",
            "44": "GEST", "32": "HFNO", "28": "HFNO", "11": "IDFR", "75": "NVAQ",
            "76": "OCPM", "93": "PACC", "94": "PACC"}
_ACTIVITES = {"st": "sang total", "plas": "plasma", "plaq": "plaquettes"}
_COULEURS_CARTO = {"st": "#c8102e", "plas": "#f28c28", "st+plas": "#7ec8c8",
                   "st+plaq": "#3d6f96", "st+plas+plaq": "#1f3a5f", "plas+plaq": "#8e6bb0",
                   "plaq": "#d4a017"}


def _lib_combinaison(c):
    noms = [_ACTIVITES[a] for a in c.split("+")]
    texte = (", ".join(noms[:-1]) + " et " + noms[-1]) if len(noms) > 1 else noms[0]
    return texte[0].upper() + texte[1:]


def carte_mdd():
    pts = _mdd.copy()
    pts["cat"] = ["+".join(a for a in ("st", "plas", "plaq") if getattr(r, f"n_{a}") > 0)
                  for r in pts.itertuples()]
    ordre = ["st", "st+plas", "st+plaq", "st+plas+plaq", "plas", "plas+plaq", "plaq"]
    presentes = [c for c in ordre if (pts["cat"] == c).any()]
    pts["lib"] = pts["cat"].map(_lib_combinaison)
    symb = {_lib_combinaison(c): {"marker": goutte(_COULEURS_CARTO[c]), "size": 15}
            for c in presentes}
    return (
        fond_france(_europe, _europe, _regions, _bbox_metro, width=600, height=560)
        + mp.Situation(pts, column="lib", symbol=symb, z_index=50,
                       legend={"title": "Prélèvements", "columns_n": 2,
                               "col_gap": -70})
        + regions_dessus()
        + zoom_pc()
        + mp.Title("Les maisons du don en 2025", subtitle="Zoom : Paris et petite couronne")
        + echelle_france()
        + source("Source : EFS 2025")
    )


_carte_mdd = carte_mdd()

_coll = pd.read_parquet(os.path.join(BASE, "data", "collectes_2025.parquet"))
_coll = _coll[_coll["code_dep"].str.len() == 2].copy()
_coll["dons"] = _coll[["nb_dons_st", "nb_dons_plas", "nb_dons_plaq"]].sum(axis=1)
_coll = (_coll.groupby(["id_lieu_prel", "type_collecte"])
         .agg(lat=("lat", "first"), lon=("lon", "first"), dons=("dons", "sum"),
              collectes=("nb_collectes", "sum"))
         .reset_index())
_coll = _coll[_coll["dons"] > 0]
_coll = gpd.GeoDataFrame(_coll, geometry=gpd.points_from_xy(_coll.lon, _coll.lat),
                         crs=4326).to_crs(2154)
_mob = _coll[_coll["type_collecte"] == "M"].copy()
_LIB_MOB = f"Collecte mobile ({entier(len(_mob))} lieux)"
_mob["lieu"] = _LIB_MOB

from shapely.geometry import LineString
import h3 as _h3

_flux = pd.read_parquet(os.path.join(BASE, "data", "flux_2025.parquet"))
_flux = _flux[(_flux["type_collecte"] == "M") & (_flux["type_don_agg"] == "ST")
              & (_flux["lat_c"] > 41)]
_flux = (_flux.groupby(["h3_residence", "id_ens", "lat_c", "lon_c"], as_index=False)
         [["n_donneurs", "n_dons"]].sum())
_flux["geometry"] = [LineString([_h3.cell_to_latlng(h)[::-1], (lo, la)])
                     for h, lo, la in zip(_flux.h3_residence, _flux.lon_c, _flux.lat_c)]
_flux = gpd.GeoDataFrame(_flux, crs=4326).to_crs(2154)
_flux = _flux[_flux.length <= 100000]
_CLASSES_FLUX = [(0, 10, 0.3, 0.35), (10, 50, 0.7, 0.6), (50, 1e9, 1.4, 0.85)]

_PNG_COLL = img(f"carte_collectes_flux{'_sombre' if SOMBRE else ''}.png")


_LIB_FLUX = ["Moins de 10 donneurs", "10 à 50 donneurs", "Plus de 50 donneurs"]
_SYMB_FLUX = {lib: {"marker": trait_legende(f"trait_{k}", ROUGE_EFS, 2 + 2.5 * ep, op),
                    "size": 22}
              for k, (lib, (_, _, ep, op)) in enumerate(zip(_LIB_FLUX, _CLASSES_FLUX))}
_leg_flux = gpd.GeoDataFrame({"classe": _LIB_FLUX},
                             geometry=gpd.points_from_xy([-500000] * 3, [5000000] * 3),
                             crs=2154)


def carte_collectes_png(chemin):
    m = fond_france(_europe, _europe, _regions, _bbox_metro, width=600, height=560)
    for bas, haut, ep, op in _CLASSES_FLUX:
        c = _flux[(_flux["n_donneurs"] >= bas) & (_flux["n_donneurs"] < haut)]
        m = m + mp.Vector(c, stroke=ROUGE_EFS, stroke_width=ep, stroke_opacity=op,
                          z_index=5)
    m = (m
         + mp.Situation(_mob, column="lieu", symbol={
             _LIB_MOB: {"marker": "circle", "fill": "#7a0c12", "size": 1.5,
                        "stroke": "none", "stroke_width": 0, "fill_opacity": 0.6}},
             legend=False, z_index=4)
         + mp.Situation(_leg_flux, column="classe", symbol=_SYMB_FLUX,
                        legend={"title": "Donneurs de sang total par trajet", "columns_n": 2}, z_index=1)
         + mp.Vector(_regions, stroke="#333333", stroke_width=0.4, position="top")
         + mp.Title("Les trajets des donneurs vers les collectes mobiles", max_chars=70,
                    subtitle="Sang total, 2025, trajets de moins de 100 km")
         + echelle_france()
         + source("Source : EFS 2026"))
    svg = m.to_string()
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        nav = p.chromium.launch()
        page = nav.new_page(device_scale_factor=2.5)
        page.set_content('<body style="margin:0;background:transparent">' + svg + "</body>")
        page.locator("svg").first.screenshot(path=chemin, omit_background=True,
                                             timeout=300000)
        nav.close()
    from PIL import Image
    im = Image.open(chemin)
    fond = im.convert("RGBA")
    haut = next(y for y in range(fond.height)
                if any(fond.getpixel((x, y))[3] > 0 and fond.getpixel((x, y))[:3] != (255, 255, 255)
                       for x in range(0, fond.width, 3)))
    im.crop((0, max(0, haut - 25), im.width, im.height)).save(chemin)


if not os.path.exists(_PNG_COLL):
    carte_collectes_png(_PNG_COLL)

def panneau_carte(titre, corps, retrait=0):
    return ('<div style="background:#ffffff;border-radius:12px;padding:12px 16px;'
            'height:530px;box-sizing:border-box;display:flex;flex-direction:column;overflow:hidden;">'
            '<div style="color:#2c3e50;font-weight:bold;font-size:17px;text-align:left;'
            f'margin:4px 0 2px {retrait}px;font-family:sans-serif;line-height:1.25;height:44px;'
            'display:flex;align-items:center;">'
            f'{titre}</div>{corps}</div>')


s = Slide()
s.add_title("Les lieux du don", icon="fas fa-route",
            **title_margin)
s.add_content([
    '<div style="display:flex;gap:40px;justify-content:center;align-items:flex-start;">'
    '<div style="display:inline-block;border-radius:12px;overflow:hidden;">'
    + image_html(_PNG_COLL, "width:600px;height:auto;display:block;border-radius:0;margin:0;")
    + '</div>' + carte_statique(_carte_mdd) + '</div>',
], columns=[12])
s.add_notes(markdown(
    f"A gauche, les {entier(len(_mob))} lieux de collecte mobile de 2025 (mairies, salles "
    "des fêtes, entreprises, universités). Chaque trait relie un hexagone de résidence "
    "(36 km²) à la collecte où ses donneurs sont venus, dans un rayon de 100 km. "
    "L'épaisseur suit le nombre de donneurs (moins de 10, 10 à 50, plus de 50). On donne son sang près de chez soi. Près de 8 dons de sang "
    "total sur 10 se font en collecte mobile. Le plasma et les plaquettes, prélevés par "
    "aphérèse, ne se donnent qu'en maison du don, en ville (à droite).\n\n"
    "1 680 348 dons en collecte mobile contre 1 008 410 en maison du don (2025). "
    "Implanter une maison du don, c'est choisir qui pourra donner son plasma. "
    "En 2025, 98 maisons du don sur 106 prélèvent du plasma, 53 aussi des plaquettes. "
    "Carte de droite produite par l'outil de cartographie du portail."))
slides.append(s)

# --- Ambition plasma
_plasma = pd.DataFrame({
    "annee": ["2024", "2025", "2026", "2027", "2028"],
    "litres": [867_127, 922_605, 1_000_000, 1_200_000, 1_400_000],
    "statut": ["Livré au LFB"] * 2 + ["Objectif"] * 3,
})
fig_plasma = go.Figure()
for statut, fond in [("Livré au LFB", PLASMA), ("Objectif", "rgba(0,0,0,0)")]:
    d = _plasma[_plasma["statut"] == statut]
    fig_plasma.add_trace(go.Bar(
        x=d["annee"], y=d["litres"] / 1e6, name=statut,
        marker=dict(color=fond, line=dict(color=PLASMA, width=2), cornerradius=4),
        text=[f"{v / 1e6:.2f} M".replace(".", ",") for v in d["litres"]],
        textposition="outside", textfont=dict(color=TEXTE),
        hovertemplate="%{x} : %{y:.2f} million de litres<extra>" + statut + "</extra>"))
layout_plotly(fig_plasma, "Plasma pour fractionnement, en millions de litres", h=470)
fig_plasma.update_layout(legend=dict(orientation="h", y=-0.12, x=0.5, xanchor="center"))
fig_plasma.update_yaxes(range=[0, 1.65], title="Millions de litres")

s = Slide()
s.add_title("Ambition plasma", icon="fas fa-flask",
            **title_margin)
s.add_content([
    fig_plasma,
    pile([
        chiffre("30 à 35 %", "des besoins en médicaments dérivés du plasma couverts "
                "par le plasma français, le reste vient surtout des Etats-Unis", PLASMA),
        chiffre("66 203", "nouveaux donneurs de plasma en 2025, sur 188\u00a0943", PLASMA),
        hcard("fa-solid fa-screwdriver-wrench", "Les moyens", [
            "Plus de 20 chantiers de maisons du don",
            "60 automates d'aphérèse en plus",
            "350 recrutements d'ici 2028"], GRIS, d="46%"),
    ], gap=10, largeur="400px"),
], columns=[7, 5], styles=[{"class": "stretch"}, None], content_types=["plotly", None])
s.add_notes(markdown(
    "Source : rapport d'activité 2025 de l'EFS. Objectif fixé par l'Etat dans le contrat "
    "d'objectifs et de performance 2025-2028. Le plasma est fractionné par le LFB en "
    "immunoglobulines, albumine et facteurs de coagulation. Depuis janvier 2026, le litre "
    "de plasma d'aphérèse est cédé 160 euros contre 140."))

s_chantiers = Slide()
s_chantiers.add_title("Les chantiers de maisons du don",
                      icon="fas fa-map-location-dot", **title_margin)
s_chantiers.add_content([
    f'<div style="background:#ffffff;border-radius:12px;padding:10px;display:inline-block;">'
    f'{image_html(img("ra2025/chantiers_plasma.png"), "max-height:540px;max-width:100%;")}'
    f'</div>',
    pile([
        hcard("fa-solid fa-star", "Créations", "Rennes, Nantes, Bordeaux, Toulouse, "
              "Marseille, Ile-de-France", ROUGE, d="46%"),
        hcard("fa-solid fa-up-right-and-down-left-from-center", "Extensions",
              "Caen, Rouen, Angers, Poitiers, Dijon", BLEU, d="46%"),
        hcard("fa-solid fa-truck-moving", "Déménagements",
              "Lorient, Mulhouse, Anglet, Béziers, Evry", ORANGE, d="46%"),
        hcard("fa-solid fa-rotate", "Reprise du plasma",
              "Agen, Albi, Auch, Cahors, Mont-de-Marsan, Rodez", GRIS, d="46%"),
    ], gap=9, largeur="560px"),
], columns=[5, 7])
s_chantiers.add_notes(markdown(
    "Carte du rapport d'activité 2025, chantiers validés au 15 mars 2026. Pour chaque "
    "projet, on se demande où ouvrir et à quels sites voisins le nouveau site prendra "
    "des donneurs. C'est la question de l'étude de la dernière partie."))
slides.append([s, s_chantiers])


# ===========================================================================
# POURQUOI ET COMMENT
# ===========================================================================

slides.append(section(2, "La géomatique à l'EFS",
                      Q[1],
                      "fa-solid fa-circle-question"))

# --- Evaluer / Optimiser / Communiquer
s = Slide()
s.add_title("A quoi sert la géomatique à l'EFS ?", icon="fas fa-bullseye", **title_margin)
s.add_content([
    rangee([
        vcard("fa-solid fa-scale-balanced", "Evaluer", [
            "Générosité des territoires",
            "Accès aux sites de collecte",
            "Inégalités sociales du don",
            "Effet de la chaleur sur les donneurs"], BLEU, d="56%"),
        vcard("fa-solid fa-sliders", "Optimiser", [
            "Ouvrir, déménager ou agrandir une maison du don",
            "Cibler les collectes mobiles",
            "Simuler avant de décider"], ROUGE, d="56%"),
        vcard("fa-solid fa-bullhorn", "Communiquer", [
            "Rendre lisible une donnée massive",
            "Direction générale, régions, équipes de collecte",
            "Direction médicale"], ORANGE, d="56%"),
    ], gap=24)
], columns=[12])
slides.append(s)

# --- Compétences
s = Slide()
s.add_title("Quelles compétences ?", icon="fas fa-toolbox", **title_margin)
s.add_content([
    rangee([
        vcard("fa-solid fa-earth-europe", "Géographie", [
            "Analyse spatiale",
            "Géographie de la santé",
            "Sémiologie graphique",
            "Modèles d'interaction spatiale",
            "Effets de maille"], BLEU, d="54%"),
        vcard("fa-solid fa-chart-line", "Statistique", [
            "Epidémiologie, standardisation",
            "Régression de Poisson",
            "Modèles mixtes",
            "Analyse de survie",
            "ACP"], ROUGE, d="54%"),
        vcard("fa-solid fa-code", "Informatique", [
            "Python, SQL et PostGIS",
            "Calcul d'itinéraires (Valhalla)",
            "Applications web (Flask, Django)",
            "git, tests, automatisation"], ORANGE, d="54%"),
    ], gap=20)
    + note("Aussi : dossier d'architecture avec la DSI, gestion de projet, présentations "
           "en comité de direction, articles.")
], columns=[12])
slides.append(s)

# --- Les données
s = Slide()
s.add_title("Quelles données ?", icon="fas fa-database", **title_margin)
s.add_content([
    rangee([
        vcard("fa-solid fa-droplet", "EFS", [
            "Dons de sang total, plasma, plaquettes",
            "Adresse du donneur, géocodée à dix mètres",
            "Parcours de chaque donneur",
            "Maisons du don : lits, horaires"], ROUGE, d="54%"),
        vcard("fa-solid fa-people-roof", "Socio-démographie", [
            "Population INSEE aux 49 000 IRIS",
            "Carroyage de 200 mètres (Filosofi)",
            "Age, CSP, revenus",
            "Quartiers prioritaires"], ORANGE, d="54%"),
        vcard("fa-solid fa-bus", "Transports et environnement", [
            "Réseau routier OpenStreetMap",
            "Horaires des transports (GTFS)",
            "Navettes domicile-travail",
            "Vigilance canicule Météo France"], BLEU, d="54%"),
    ], gap=20)
], columns=[12])
slides.append(s)

# --- Architecture et chiffres du serveur
_archi = (f'<div style="background:#ffffff;border-radius:12px;padding:10px;">'
          f'{image_html(cimg("archi.svg"), "width:100%;max-height:380px;")}</div>' if SOMBRE
          else image_html(cimg("archi.svg"), "width:100%;max-height:380px;"))
s = Slide()
s.add_title("Quelle architecture informatique ?",
            icon="fas fa-server", **title_stretch)
s.add_content([
    _archi
    + '<div style="height:14px"></div>'
    + rangee([
        chiffre("11", "tables extraites chaque nuit de l'entrepôt métier", BLEU),
        chiffre("27", "vues PostGIS recalculées", BLEU),
        chiffre("48 M", "temps de trajet calculés avec Valhalla", ROUGE),
        chiffre("10", "applications web, dont trois tableaux de bord", ORANGE),
    ], gap=12)
], columns=[12])
s.add_notes(markdown(
    "PostgreSQL et PostGIS, portail Django. Les données sont personnelles : la maille "
    "la plus fine diffusée est l'hexagone H3 de 66 mètres. Une part importante du "
    "travail est l'ingénierie des données et le dialogue avec la DSI."))
slides.append(s)

# ===========================================================================
# QUELQUES EXEMPLES
# ===========================================================================

slides.append(section(3, "La générosité",
                      Q[2],
                      "fa-solid fa-layer-group"))

# --- Indices de générosité par département
_ig = gpd.read_parquet(os.path.join(RESS, "dep_ig.geoparquet"))
_ig = pd.DataFrame(_ig.drop(columns="geometry")).drop_duplicates("cod_geo")
_dep_ig = _metro.merge(_ig, left_on="COD_GEO", right_on="cod_geo", how="left")
_dep_ig["LIB_GEO"] = _dep_ig["LIB_GEO"].str.title()


ORANGES5 = ["#feedde", "#fdbe85", "#fd8d3c", "#e6550d", "#a63603"]


def carte_ig(colonne, titre, legende, cmap):
    return (
        fond_france(_europe, _europe, _regions, _bbox_metro, width=600, height=560)
        + mp.Choropleth(_dep_ig, column=colonne, cmap=cmap, method="FisherJenks",
                        num_classes=5, stroke_width=0.15, detail=_deps2, detail_join="COD_GEO",
                        legend=mp.Legend(legende, orientation="horizontal", decimals=2,
                                         nodata_label="Non calculable",
                                         swatch_shape="rounded"))
        + regions_dessus()
        + zoom_pc()
        + mp.Title(titre, subtitle="Par département, 2025")
        + echelle_france()
        + source("Sources : EFS 2026, Insee RP 2022")
    )


_carte_ig_st = carte_ig("ig_st", "Indice de générosité sang total",
                        "Donneurs de sang total pour 100 habitants de 18 à 70 ans", "Reds")
_carte_ig_plas = carte_ig("ig_plas", "Indice de générosité plasma",
                          "Donneurs de plasma pour 100 habitants de 18 à 65 ans", ORANGES5)

s = Slide()
s.add_title("Où donne-t-on son sang et son plasma ?", icon="fas fa-hand-holding-droplet",
            **title_margin)
s.add_content([
    interactive(_carte_ig_st, ["LIB_GEO", "ig_st"],
                {"LIB_GEO": "Département", "ig_st": "IG sang total (%)"}),
    interactive(_carte_ig_plas, ["LIB_GEO", "ig_plas"],
                {"LIB_GEO": "Département", "ig_plas": "IG plasma (%)"}),
], columns=[6, 6])
s.add_notes(markdown(
    "L'indice de générosité rapporte les donneurs distincts de l'année à la population "
    "en âge de donner, qui n'est pas la même pour les deux dons (18 à 70 ans pour le "
    "sang total, 18 à 65 ans pour le plasma). En métropole, 3,2 % des 18-70 ans ont "
    "donné leur sang en 2025 et 0,5 % des 18-65 ans leur plasma.\n\n"
    "Le sang total va de 1,1 % en Seine-Saint-Denis à 5,8 % dans le Cantal. La "
    "collecte mobile touche le rural, les grandes villes donnent moins. Le plasma "
    "suit une autre carte, celle des maisons du don qui le prélèvent. Les plus forts "
    "indices (de 1,0 à 1,25 %) sont en Côte-d'Or, dans le Haut-Rhin, le Morbihan, le "
    "Finistère et le Territoire de Belfort."))
slides.append(s)

# --- Indice ajusté sur l'âge
_age = pd.read_parquet(os.path.join(BASE, "data", "ig_age_dep.parquet"))
_age["ecart_pct"] = 100 * _age["ecart"]
_dep_age = _metro.merge(_age, left_on="COD_GEO", right_on="dep", how="left")
_dep_age["LIB_GEO"] = _dep_age["LIB_GEO"].str.title()
_BRBG5 = ["#a6611a", "#dfc27d", "#e8e8e8", "#80cdc1", "#018571"]


def carte_age(colonne, titre, legende, cmap, methode, decimales):
    return (
        fond_france(_europe, _europe, _regions, _bbox_metro, width=600, height=560)
        + mp.Choropleth(_dep_age, column=colonne, cmap=cmap, method=methode,
                        num_classes=5, stroke_width=0.15, detail=_deps2, detail_join="COD_GEO",
                        legend=mp.Legend(legende, orientation="horizontal",
                                         decimals=decimales, swatch_shape="rounded"))
        + regions_dessus()
        + zoom_pc()
        + mp.Title(titre, subtitle="Par département, 2025")
        + echelle_france()
        + source("Sources : EFS 2026, Insee RP 2022 et Filosofi 2021")
    )


_carte_ig_std = carte_age("ig_std", "IG sang total standardisé sur l'âge",
                          "Donneurs pour 100 habitants de 18 à 70 ans", "Reds",
                          "FisherJenks", 2)
_carte_ig_ecart = carte_age("ecart_pct", "Ecart entre IG standardisé et IG brut",
                            "Ecart en %", _BRBG5, [-5, -3, -1, 1, 3, 9], 0)
_age_min = _age.loc[_age["ecart"].idxmin()]
_age_max = _age.loc[_age["ecart"].idxmax()]

s = Slide()
s.add_title("L'indice de générosité ajusté sur l'âge", icon="fas fa-person-cane",
            **title_margin)
s.add_content([
    interactive(_carte_ig_std, ["LIB_GEO", "ig_brut", "ig_std"],
                {"LIB_GEO": "Département", "ig_brut": "IG brut (%)",
                 "ig_std": "IG standardisé (%)"}),
    interactive(_carte_ig_ecart, ["LIB_GEO", "ecart_pct", "part_18_39"],
                {"LIB_GEO": "Département", "ecart_pct": "Ecart (%)",
                 "part_18_39": "Part des 18-39 ans (%)"}),
], columns=[6, 6])
s.add_content([
    '<div style="max-width:1100px;">' + para("Standardiser, c'est calculer l'indice qu'aurait chaque département avec la "
         "pyramide des âges de la France. En épidémiologie, c'est la règle pour comparer "
         "des populations d'âges différents : sans elle, un territoire jeune paraît plus "
         "généreux parce qu'il est jeune.", "48%") + '</div>',
], columns=[12])
s.add_notes(markdown(
    "On donne plus son sang jeune : en 2025, 5,2 % des 18-24 ans ont donné, contre "
    "2,5 % des 55-64 ans et 2,0 % des 65-70 ans. Un département jeune a donc "
    "mécaniquement un "
    "indice plus élevé. La standardisation directe applique les taux par âge de chaque "
    "département à une même structure d'âge, celle des 18-70 ans de France "
    "métropolitaine.\n\n"
    f"L'âge change peu la carte. L'écart va de {fr(100 * _age_min['ecart'], 0)} % "
    f"({_age_min['dep']}) à +{fr(100 * _age_max['ecart'], 0)} % ({_age_max['dep']}). Les "
    "départements jeunes (Paris, petite couronne, métropoles) perdent un peu, les "
    "départements âgés (Corse, Lot, Alpes-de-Haute-Provence) gagnent un peu. Le classement "
    "des départements bouge à peine (corrélation des rangs de 0,996). Les écarts de "
    "générosité ne viennent donc pas de la pyramide des âges.\n\n"
    "L'IG brut est celui de la carte précédente : donneurs de 2025 et population du "
    "RP 2022. Seule la répartition par âge vient d'ailleurs : celle des donneurs de 2025 "
    "rattachés à leur carreau de résidence, celle des habitants dans le carroyage "
    "Filosofi 2021."))
slides.append(s)

# --- Indices par hexagone et LISA
_HEX_SRC = os.path.join(EFS, "data", "dashboards", "ig_H3_9.parquet")
_HEX_RES = 5
_HEX_CACHE = os.path.join(BASE, "data", f"hex_lisa_2025_r{_HEX_RES}.parquet")
_LISA_LIB = {1: "Forte, entourée de fortes", 3: "Faible, entourée de faibles",
             4: "Forte, isolée", 2: "Faible, isolée", 0: "Non significatif"}


def hex_lisa():
    import esda
    import h3
    import libpysal
    from shapely.geometry import Polygon
    d = pd.read_parquet(_HEX_SRC, columns=["h3_9", "nb_18_70_2025", "nb_18_65_2025",
                                           "nb_donneurs_st_2025", "nb_donneurs_plasma_2025"])
    d["h3"] = [h3.cell_to_parent(x, _HEX_RES) for x in d["h3_9"]]
    a = d.groupby("h3")[["nb_18_70_2025", "nb_18_65_2025", "nb_donneurs_st_2025",
                         "nb_donneurs_plasma_2025"]].sum()
    a = a[a["nb_18_70_2025"] >= 300].copy()
    a["ig_st"] = 100 * a["nb_donneurs_st_2025"] / a["nb_18_70_2025"]
    a["ig_plas"] = 100 * a["nb_donneurs_plasma_2025"] / a["nb_18_65_2025"]
    cles = set(a.index)
    w = libpysal.weights.W({x: [v for v in h3.grid_disk(x, 1) if v != x and v in cles]
                            for x in a.index}, silence_warnings=True)
    w.transform = "r"
    for col in ("ig_st", "ig_plas"):
        lm = esda.Moran_Local(a[col].values, w, permutations=999, seed=1)
        a[f"lisa_{col}"] = np.where(lm.p_sim < 0.05, lm.q, 0)
        a.attrs[f"moran_{col}"] = esda.Moran(a[col].values, w, permutations=999).I
    geom = [Polygon([(lng, lat) for lat, lng in h3.cell_to_boundary(x)]) for x in a.index]
    g = gpd.GeoDataFrame(a.reset_index(), geometry=geom, crs=4326).to_crs(2154)
    g["moran_st"], g["moran_plas"] = a.attrs["moran_ig_st"], a.attrs["moran_ig_plas"]
    os.makedirs(os.path.dirname(_HEX_CACHE), exist_ok=True)
    g.to_parquet(_HEX_CACHE)
    return g


_hex = gpd.read_parquet(_HEX_CACHE) if os.path.exists(_HEX_CACHE) else hex_lisa()
for _col in ("lisa_ig_st", "lisa_ig_plas"):
    _hex[_col + "_lib"] = _hex[_col].map(_LISA_LIB)


def carte_hex(colonne, titre, legende, cmap):
    return (
        fond_france(_europe, _europe, _regions, _bbox_metro, width=600, height=560)
        + mp.Choropleth(_hex, column=colonne, cmap=cmap, method="FisherJenks", num_classes=5,
                        stroke="none", stroke_width=0,
                        legend=mp.Legend(legende, orientation="horizontal", decimals=1,
                                         swatch_shape="rounded"))
        + regions_dessus()
        + zoom_pc()
        + mp.Title(titre, subtitle="Par hexagone de 250 km², 2025")
        + echelle_france()
        + source("Sources : EFS 2026, Insee (population carroyée)")
    )


def carte_lisa(colonne, titre, fort, fort_isole):
    couleurs = {_LISA_LIB[1]: fort, _LISA_LIB[4]: fort_isole,
                _LISA_LIB[3]: "#2c7bb6", _LISA_LIB[2]: "#abd9e9", _LISA_LIB[0]: "#e6e6e6"}
    return (
        fond_france(_europe, _europe, _regions, _bbox_metro, width=600, height=560)
        + mp.Category(_hex, column=colonne, fill_map=couleurs, stroke="none",
                      stroke_width=0, dissolve=True,
                      legend={"title": "Générosité de l'hexagone et de ses voisins",
                              "orientation": "vertical"})
        + regions_dessus()
        + zoom_pc()
        + mp.Title(titre, subtitle="LISA, voisinage des six hexagones contigus, p < 0,05")
        + echelle_france()
        + source("Sources : EFS 2026, Insee (population carroyée)")
    )


s = Slide()
s.add_title("L'indice de générosité par hexagone", icon="fas fa-border-all", **title_margin)
s.add_content([
    carte_statique(carte_hex("ig_st", "Indice de générosité sang total",
                             "Donneurs pour 100 habitants de 18 à 70 ans", "Reds")),
    carte_statique(carte_hex("ig_plas", "Indice de générosité plasma",
                             "Donneurs pour 100 habitants de 18 à 65 ans", ORANGES5)),
], columns=[6, 6])
s.add_notes(markdown(
    f"Même calcul que par département, sur {entier(len(_hex))} hexagones H3 de "
    "résolution 5 (250 km² environ). Les hexagones de moins de 300 habitants de 18 à "
    "70 ans sont retirés, leur taux étant trop instable. Le découpage en hexagones ne "
    "dépend pas des limites administratives, il évite une partie de l'effet de "
    "découpage (MAUP).\n\n"
    "Le département masquait de forts contrastes internes. Le sang total reste fort dans "
    "le rural de l'ouest et du centre. Le plasma dessine des taches autour des maisons du "
    "don qui le prélèvent."))
slides.append(s)

s = Slide()
s.add_title("Zones de forte et de faible générosité", icon="fas fa-object-group",
            **title_margin)
s.add_content([
    carte_statique(carte_lisa("lisa_ig_st_lib", "Sang total", "#d7191c", "#f4a6a6")),
    carte_statique(carte_lisa("lisa_ig_plas_lib", "Plasma", "#d94801", "#fdd0a2")),
], columns=[6, 6])
s.add_notes(markdown(
    "Le LISA (Anselin, 1995) est la version locale de l'indice de Moran. Il compare la "
    "générosité d'un hexagone à celle de ses six voisins et teste l'écart par 999 "
    "permutations. Une zone « forte, entourée de fortes » est un regroupement de "
    "générosité élevée ; « forte, isolée » est un hexagone au-dessus de son voisinage.\n\n"
    f"Le Moran global vaut {fr(_hex['moran_st'].iloc[0])} pour le sang total et "
    f"{fr(_hex['moran_plas'].iloc[0])} pour le plasma. Autrement dit, la générosité "
    "d'un hexagone ressemble à celle de ses voisins. Pour le plasma, les regroupements "
    "forts suivent les maisons du don. Les tests sont multiples, une partie des zones "
    "significatives l'est par hasard."))
slides.append(s)

# ===========================================================================
# LA DEFAVEUR SOCIALE
# ===========================================================================

slides.append(section(4, "La défaveur sociale",
                      Q[3],
                      "fa-solid fa-people-roof"))

# --- Défaveur sociale au carreau de 200 m
def vimg(nom):
    return img(os.path.join("vannes", nom))


def panneau(html):
    return f'<div style="background:#ffffff;border-radius:12px;padding:8px;">{html}</div>'


def dimg(nom):
    return img(os.path.join("defaveur", nom))


s = Slide()
s.add_title("Motifs à agir", icon="fas fa-circle-question", **title_margin)
s.add_content([
    f'<div style="font-size:62%;color:{TITRE};font-weight:bold;text-align:left;'
    f'margin:0 0 20px;line-height:1.3;">Le don varie-t-il selon la défaveur du lieu de '
    f'résidence ?<br><span style="color:{TEXTE_2};font-weight:normal;">Quel est l\'effet '
    f'de la maille sur la mesure ?</span></div>'
    + rangee([
        vcard("fa-solid fa-droplet", "Enjeu pour l'EFS", [
            "Comprendre les déterminants du don",
            "Cibler les collectes vers les donneurs d'intérêt, dont les phénotypes rares",
            "Mieux choisir l'implantation des maisons du don"], ROUGE, d="48%"),
        vcard("fa-solid fa-people-group", "Enjeu de santé publique", [
            "Suivre les inégalités sociales de santé",
            "A une maille encore jamais utilisée"], BLEU, d="48%"),
        vcard("fa-solid fa-ruler-combined", "Les indices existants", [
            "FDep : analyse en composantes principales, à la commune",
            "F-EDI : régressions multiples, à l'IRIS",
            "Des mailles trop larges pour voir les quartiers"], ORANGE, d="48%"),
        vcard("fa-solid fa-dollar-sign", "Le contre-exemple américain", [
            "Plasma rémunéré, collecté par des entreprises privées",
            "Des centres plus souvent implantés dans les quartiers pauvres",
            "En France, le don reste bénévole et non rémunéré"], GRIS, d="48%"),
    ], gap=12)
    + note("Stage de M2 Carthagéo de Nolhan Charpentier, EFS, 2026.")
], columns=[12])
s.add_notes(markdown(
    "La défaveur est une situation de désavantage observable par rapport au contexte de "
    "vie d'une population. On la mesure de façon écologique : on décrit le lieu de "
    "résidence, pas la personne. En France, deux indices servent de référence. Le FDep "
    "est calculé à la commune par une analyse en composantes principales. Le F-EDI part "
    "de données individuelles et se calcule à l'IRIS. L'idée du stage : construire un "
    "indice indépendant au carreau de 200 mètres, puis mesurer son lien avec le don.\n\n"
    "L'indice sert aussi à étudier les déterminants du don et à cibler des collectes "
    "vers des donneurs d'intérêt, par exemple les donneurs de phénotype R0r, recherchés "
    "pour les patients drépanocytaires.\n\n"
    "Aux Etats-Unis, le plasma est payé et collecté par des entreprises privées. Les centres sont plus souvent implantés dans les quartiers urbains pauvres, "
    "où la rémunération attire des donneurs qui en ont besoin (Journal of Sociology & "
    "Social Welfare, 2021). Le modèle français repose sur le bénévolat, l'anonymat et la "
    "gratuité."))
slides.append(s)

# --- QPV
s = Slide()
s.add_title("Don et précarité en Ile-de-France", icon="fas fa-city", **title_margin)
s.add_content([
    pile([
        hcard("fa-solid fa-location-dot", "298", "quartiers prioritaires (QPV)", ROUGE),
        hcard("fa-solid fa-users", "1,7 million", "d'habitants, 14 % de la région", ORANGE),
        hcard("fa-solid fa-map-pin", "1 sur 4", "situé en Seine-Saint-Denis", BLEU),
        rangee([chiffre("1,99 %", "indice de générosité en Ile-de-France", ROUGE),
                chiffre("3,27 %", "au national", BLEU)], gap=10),
    ], largeur="460px"),
    image_html(cimg("def_anim.gif"), "max-height:540px;max-width:100%;"),
], columns=[6, 6])
slides.append(s)

s = Slide()
s.add_title("Les données", icon="fas fa-database", **title_margin)
s.add_content([
    rangee([
        vcard("fa-solid fa-table-cells", "Carroyage Insee (Filosofi 2021)", [
            "2,30 millions de carreaux de 200 mètres",
            "62,6 millions d'habitants",
            "78,7 % des carreaux imputés (19,7 % de la population)",
            "Trois maillages : 200&nbsp;m, 1&nbsp;km, niveau naturel"], BLEU, d="52%"),
        vcard("fa-solid fa-hand-holding-droplet", "Don de sang total (2023-2025)", [
            "3,87 millions de donneurs-années",
            "42,5 millions de personnes de 18 à 70 ans",
            "Indice de générosité par carreau"], ROUGE, d="52%"),
        vcard("fa-solid fa-city", "Grille de densité (Insee 2022)", [
            "Sept niveaux, des grands centres urbains au rural très dispersé",
            "Sert à comparer chaque carreau à des territoires du même type"],
              ORANGE, d="52%"),
        vcard("fa-solid fa-scale-balanced", "Indices de référence", [
            "FDep 2009 et 2020, reconstruit",
            "F-EDI 2021",
            "Fournis par Santé publique France"], GRIS, d="52%"),
    ], gap=14)
], columns=[12])
s.add_notes(markdown(
    "Le carroyage de l'Insee est diffusé avec des valeurs imputées dans les carreaux de "
    "moins de 11 ménages, pour le secret statistique. Près de 80 % des carreaux sont "
    "imputés, mais ils ne regroupent que 20 % de la population. Les résultats restent "
    "proches sans les carreaux imputés."))
slides.append(s)

s = Slide()
s.add_title("La construction du F-GDI", icon="fas fa-calculator", **title_margin)
s.add_content([
    rangee([
        vcard("fa-solid fa-list-ol", "1. Quatre variables", [
            "Niveau de vie moyen",
            "Part des ménages pauvres",
            "Part des ménages en insécurité de logement",
            "Part des ménages fragiles"], BLEU, d="52%"),
        fleche(),
        vcard("fa-solid fa-city", "2. Standardiser", [
            "Centrer et réduire chaque variable dans chacun des sept niveaux de densité",
            "Le rural est comparé au rural, l'urbain à l'urbain"], ORANGE, d="52%"),
        fleche(),
        vcard("fa-solid fa-chart-line", "3. Analyse en composantes principales", [
            "Pondérée par la population, comme le FDep",
            "L'indice est le score sur le premier axe",
            "Découpé en quintiles, du moins au plus défavorisé"], ROUGE, d="52%"),
    ], gap=12)
    + '<div style="height:18px"></div>'
    + rangee([
        chiffre("23 % → 38 %", "part des ruraux dans les deux quintiles les plus "
                "défavorisés, sans puis avec standardisation", ORANGE),
        chiffre("68 % / 50 %", "de l'information du FDep sur le premier axe, avec puis "
                "sans pondération", BLEU),
    ], gap=14)
], columns=[12])
s.add_notes(markdown(
    "Le revenu, la pauvreté ou le logement ne se lisent pas de la même façon en ville et "
    "à la campagne. Sans correction, l'indice classe surtout les villes comme "
    "défavorisées. La standardisation par niveau de densité est l'apport principal du "
    "travail : ni le FDep ni le F-EDI ne la font. On retient le carreau de 200 mètres "
    "parce qu'il garde le plus de variance."))
slides.append(s)

s = Slide()
s.add_title("L'indice de défaveur F-GDI", icon="fas fa-people-roof",
            **title_margin)
s.add_content([
    panneau(image_html(dimg("fgdi_france.jpg"), "max-height:500px;max-width:100%;")),
    pile([
        boite(f'<div style="color:{BLEU};font-weight:bold;font-size:56%;text-align:left;'
              f'margin-bottom:4px;">Contribution au premier axe</div>'
              f'<table style="font-size:48%;color:{TEXTE};width:100%;border:none;">'
        f'<tr><td style="text-align:left;padding:3px 8px;">Niveau de vie moyen</td>'
        f'<td style="text-align:right;padding:3px 8px;">24,3 %</td></tr>'
        f'<tr><td style="text-align:left;padding:3px 8px;">Ménages pauvres</td>'
        f'<td style="text-align:right;padding:3px 8px;">27,5 %</td></tr>'
        f'<tr><td style="text-align:left;padding:3px 8px;">Insécurité de logement</td>'
        f'<td style="text-align:right;padding:3px 8px;">25,4 %</td></tr>'
        f'<tr><td style="text-align:left;padding:3px 8px;">Ménages fragiles</td>'
        f'<td style="text-align:right;padding:3px 8px;">22,7 %</td></tr>'
              f'</table>'),
        rangee([chiffre("68,8 %", "de l'information sur le premier axe", BLEU),
                chiffre("+27 %", "de mortalité par insuffisance cardiaque, à âge égal, "
                        "dans les EPCI les plus défavorisés", ROUGE)], gap=10),
    ], gap=10, largeur="460px"),
], columns=[7, 5])
s.add_notes(markdown(
    "Les quatre variables contribuent presque à parts égales. L'indice reste le même au "
    "kilomètre et au niveau naturel. Il est validé sur la mortalité : à structure d'âge "
    "égale, la mortalité par insuffisance cardiaque est 27 % plus élevée dans les EPCI les "
    "plus défavorisés que dans les moins défavorisés (rapport 1,27, IC 95 % 1,15 à 1,39). "
    "Le F-GDI s'accorde avec le FDep et le F-EDI autant que ces deux indices entre eux "
    "(corrélations de 0,55 à 0,57 à la commune)."))
slides.append(s)

s = Slide()
s.add_title("L'effet de la maille",
            icon="fas fa-border-all", **title_margin)
s.add_content([
    panneau(image_html(dimg("fgdi_mailles.jpg"), "max-height:330px;max-width:100%;"))
    + '<div style="height:12px"></div>'
    + rangee([
        chiffre("27 %", "de la variance du carreau conservée à la commune", ROUGE),
        chiffre("87 %", "des quartiers prioritaires dans les 20 % les plus défavorisés, "
                "au carreau", BLEU),
        chiffre("40 %", "avec l'indice communal FDep", GRIS),
    ], gap=14)
], columns=[12])
s.add_notes(markdown(
    "C'est le problème de l'unité spatiale modifiable. Au carreau de 200 mètres, au "
    "kilomètre ou au niveau naturel, l'indice reste le même (corrélation de 0,97 entre 200 m "
    "et 1 km). A la commune, il ne garde que 27 % de la variance : près des trois quarts des "
    "écarts de défaveur se jouent à l'intérieur des communes. Les quartiers prioritaires le "
    "montrent : 87 % tombent dans les 20 % les plus défavorisés au carreau, 40 % avec le "
    "FDep communal."))
slides.append(s)

_q5q1 = pd.DataFrame({
    "indice": ["F-GDI, carreau 200 m", "F-GDI, carreau 1 km", "F-GDI, commune",
               "FDep, commune", "F-EDI, IRIS", "F-EDI, commune"],
    "rapport": [0.57, 0.68, 0.69, 0.78, 0.50, 0.52],
})
fig_q5q1 = go.Figure(go.Bar(
    y=_q5q1["indice"], x=_q5q1["rapport"], orientation="h",
    marker=dict(color=ROUGE, cornerradius=4),
    text=[fr(v) for v in _q5q1["rapport"]], textposition="outside",
    textfont=dict(color=TEXTE),
    hovertemplate="%{y} : %{x:.2f}<extra></extra>"))
fig_q5q1.add_vline(x=1, line=dict(color=TEXTE_2, dash="dash", width=1.5))
layout_plotly(fig_q5q1, "Sang total : le plus défavorisé / le moins défavorisé", h=440)
fig_q5q1.update_layout(margin=dict(l=170))
fig_q5q1.update_xaxes(range=[0, 1.08], title="Rapport Q5 / Q1 (1 = pas d'écart)")
fig_q5q1.update_yaxes(autorange="reversed", showgrid=False)

s = Slide()
s.add_title("Mesurer le lien entre défaveur et don", icon="fas fa-scale-unbalanced",
            **title_margin)
s.add_content([
    pile([
        boite(f'<div style="font-size:62%;color:{TITRE};text-align:center;margin:4px 0;">'
              r"\( \dfrac{Q5}{Q1} = \dfrac{\text{IG du quintile le plus défavorisé}}"
              r"{\text{IG du quintile le moins défavorisé}} \)</div>"
              + para("1 : pas d'écart. 0,57 : 57 donneurs dans le quintile le plus "
                     "défavorisé pour 100 dans le moins défavorisé, à population égale.",
                     "44%")),
        boite(f'<table style="font-size:46%;color:{TEXTE};width:100%;border:none;'
              f'text-align:right;">'
              f'<tr style="color:{TEXTE_2};"><th style="text-align:left;">Indice et maille</th>'
              '<th>IG Q1</th><th>IG Q5</th><th>Q5/Q1</th></tr>'
    + '<tr><td style="text-align:left;">F-GDI, carreau 200 m</td><td>3,64 %</td><td>2,09 %</td>'
      '<td style="font-weight:bold;">0,57</td></tr>'
    + '<tr><td style="text-align:left;">F-GDI, carreau 1 km</td><td>3,45 %</td><td>2,35 %</td>'
      '<td style="font-weight:bold;">0,68</td></tr>'
    + '<tr><td style="text-align:left;">F-GDI, commune</td><td>3,45 %</td><td>2,40 %</td>'
      '<td style="font-weight:bold;">0,69</td></tr>'
    + '<tr><td style="text-align:left;">FDep, commune</td><td>3,13 %</td><td>2,43 %</td>'
      '<td style="font-weight:bold;">0,78</td></tr>'
    + '<tr><td style="text-align:left;">F-EDI, IRIS</td><td>3,77 %</td><td>1,90 %</td>'
      '<td style="font-weight:bold;">0,50</td></tr>'
    + '<tr><td style="text-align:left;">F-EDI, commune</td><td>4,01 %</td><td>2,07 %</td>'
      '<td style="font-weight:bold;">0,52</td></tr>'
              + '</table>'),
        note("Sang total, donneurs de 2023 à 2025 rapportés aux 18-70 ans. Soutenance de "
             "Nolhan Charpentier, EFS, 2026."),
    ], gap=10, largeur="640px"),
    pile([
        f'<div style="color:{TITRE};font-weight:bold;font-size:56%;text-align:left;">'
        "Le gradient varie selon la région</div>",
        rangee([chiffre("0,38", "en Ile-de-France, gradient le plus fort, F-GDI au carreau",
                        ROUGE),
                chiffre("0,79", "en Bretagne, gradient le plus faible", BLEU)], gap=10),
        rangee([chiffre("0,46", "en Ile-de-France, F-GDI à la commune", ROUGE),
                chiffre("0,84", "en Normandie", BLEU)], gap=10),
    ], gap=10, largeur="440px"),
], columns=[7, 5])
s.add_notes(markdown(
    "La mesure est un rapport de taux : l'indice de générosité du quintile le plus "
    "défavorisé divisé par celui du moins défavorisé. Les quintiles sont faits en "
    "population, chacun regroupe un cinquième des habitants.\n\n"
    "Le F-EDI donne l'écart le plus fort, mais il est construit à partir de données "
    "individuelles. Le FDep donne le plus faible : la commune mélange les voisinages. "
    "Le gradient existe dans toutes les régions, avec une intensité très différente. "
    "Pour séparer le niveau de don d'un territoire et la force du gradient, la suite du "
    "travail prévoit un modèle mixte."))
slides.append(s)

s = Slide()
s.add_title("Défaveur et générosité",
            icon="fas fa-hand-holding-droplet", **title_margin)
s.add_content([
    fig_q5q1,
    pile([
        chiffre("3,6 % → 2,1 %", "de donneurs de sang total chez les 18-70 ans, du "
                "quintile le moins au plus défavorisé, au carreau", ROUGE),
        chiffre("256 000", "donneurs de plus par an si chaque quintile donnait comme le "
                "moins défavorisé, 20 % de la collecte", BLEU),
        panneau(image_html(dimg("maille_schema.png"), "max-width:100%;")),
    ], gap=10, largeur="400px"),
], columns=[8, 4], styles=[{"class": "stretch"}, None], content_types=["plotly", None])
s.add_notes(markdown(
    "Rapporté à la population de 18 à 70 ans, le quintile le plus défavorisé compte 57 "
    "donneurs pour 100 dans le quintile le moins défavorisé. Avec le F-GDI, l'écart est plus "
    "fort au carreau (0,57) qu'à la commune (0,69) : la maille fine révèle la défaveur. Le "
    "schéma le montre : trois donneurs dans la même commune tombent dans des carreaux très "
    "différents. Le gradient le plus fort est en Ile-de-France (0,38 au carreau), le plus "
    "faible en Bretagne (0,79).\n\n"
    "Limites : pas de données sur le diplôme ni la catégorie socioprofessionnelle, 80 % de "
    "carreaux imputés, des communes de moins de trois carreaux. Perspectives : une ACP "
    "géographiquement pondérée, un article, puis un modèle mixte de l'effet de la défaveur "
    "sur le don, en tenant compte du territoire."))
slides.append(s)

# ===========================================================================
# L'EPIDEMIOLOGIE
# ===========================================================================

slides.append(section(5, "L'épidémiologie",
                      Q[4],
                      "fa-solid fa-virus"))

# --- Retour au don après un premier plasma, par ETS
with open(os.path.join(BASE, "data", "retour_ets.json")) as _f:
    _ret = json.load(_f)
_jours = _ret["grid"]
_G = _ret["groupes"]
_NOM_ETS = {"AURA": "Auvergne-Rhône-Alpes", "BFCT": "Bourgogne-Franche-Comté",
            "BRET": "Bretagne", "CPDL": "Centre-Pays de la Loire", "GEST": "Grand Est",
            "HFNO": "Hauts-de-France-Normandie", "IDFR": "Ile-de-France",
            "NVAQ": "Nouvelle-Aquitaine", "OCPM": "Occitanie Pyrénées-Méditerranée",
            "PACC": "Provence-Alpes-Côte d'Azur-Corse", "France": "France"}
_PANNEAUX = ["France", "BRET", "IDFR", "NVAQ"]

fig_retour = make_subplots(rows=1, cols=4, shared_yaxes=True, horizontal_spacing=0.03,
                           subplot_titles=[f"{_NOM_ETS[g]}<br><sup>n = {entier(_G[g]['n'])}</sup>"
                                           for g in _PANNEAUX])
for col, g in enumerate(_PANNEAUX, start=1):
    for cle, nom, coul in [("st", "sang total", ROUGE), ("pl", "plasma", PLASMA)]:
        if g != "France":
            fig_retour.add_trace(go.Scatter(
                x=_jours, y=_G["France"][cle + "_std"], mode="lines",
                line=dict(color=coul, width=1.5, dash="dot"), name=f"France, {nom}",
                legendgroup=cle + "fr", showlegend=col == 2,
                hovertemplate=f"France, {nom}<br>J%{{x}} : %{{y:.1f}} %<extra></extra>"),
                row=1, col=col)
        fig_retour.add_trace(go.Scatter(
            x=_jours, y=_G[g][cle + "_std"], mode="lines", line=dict(color=coul, width=2.5),
            name=f"Premier retour au {nom}", legendgroup=cle, showlegend=col == 1,
            hovertemplate=f"{_NOM_ETS[g]}, {nom}<br>J%{{x}} : %{{y:.1f}} %<extra></extra>"),
            row=1, col=col)
layout_plotly(fig_retour, None, h=470)
fig_retour.update_layout(legend=dict(orientation="h", y=-0.22, x=0.5, xanchor="center"),
                         margin=dict(t=60))
fig_retour.update_annotations(font=dict(color=TITRE, size=14))
fig_retour.update_xaxes(tickvals=[0, 180, 365], range=[0, 365])
fig_retour.update_xaxes(title="Jours depuis le premier plasma", row=1, col=1)
fig_retour.update_yaxes(title="Premier retour (%)", range=[0, 52], row=1, col=1)

s = Slide()
s.add_title("Le retour au don après un premier plasma",
            icon="fas fa-rotate-left", **title_margin)
s.add_content([
    fig_retour,
    pile([
        chiffre(f"{fr(_G['BRET']['pl_std'][365], 0)} %",
                "des nouveaux donneurs bretons redonnent d'abord du plasma dans l'année, "
                f"{fr(_G['IDFR']['pl_std'][365], 0)} % en Ile-de-France", PLASMA),
        chiffre(f"{fr(_G['NVAQ']['st_std'][365], 0)} %",
                "reviennent d'abord au sang total en Nouvelle-Aquitaine, "
                f"{fr(_G['BRET']['st_std'][365], 0)} % en Bretagne", ROUGE),
        note("Premier don suivant le premier plasma. Courbes ajustées sur l'âge et le sexe."),
    ], gap=10, largeur="330px"),
], columns=[9, 3], styles=[{"class": "stretch"}, None], content_types=["plotly", None])
s.add_content([
    '<div style="max-width:1100px;">' + note("Premier don de plasma en 2024, sans plasma depuis 2021 ; métropole ; hors "
                 "contre-indication temporaire au sang total dans les 180 jours (voyage, "
                 "risque infectieux, anémie). Suivi de 365 jours, sang total et plasma seuls.")
    + '</div>',
], columns=[12])
s.add_notes(markdown(
    f"Les donneurs : les {entier(_G['France']['n'])} personnes dont le premier don de "
    "plasma date de 2024, sans plasma dans la base depuis janvier 2021. Beaucoup avaient "
    "déjà donné leur sang total. Groupe ABO connu, établissements de métropole, "
    "établissement du premier plasma. Sont exclus ceux qui ont eu, dans les 180 jours "
    "autour d'un don de plasma, une contre-indication au sang total : séjour en zone "
    "d'endémie du paludisme ou de la maladie de Chagas, risque West Nile, dengue, "
    "chikungunya ou Zika, infection récente, anémie au pré-don. Ces donneurs ont pu être "
    "orientés vers le plasma sans pouvoir revenir au sang total.\n\n"
    "Ce qui est mesuré : le premier don dans les 365 jours après le premier plasma, sang "
    "total ou plasma. Les plaquettes ne sont pas comptées. Un sang total et un plasma le "
    "même jour comptent comme un retour au sang total. C'est une incidence cumulée avec risques concurrents (Aalen-Johansen) : "
    "un retour au plasma empêche le premier retour au sang total, et inversement.\n\n"
    f"En France, {fr(_G['France']['pl'][365], 0)} % redonnent d'abord du plasma et "
    f"{fr(_G['France']['st'][365], 0)} % reviennent d'abord au sang total. La Bretagne a "
    f"la plus forte part de retour au plasma ({fr(_G['BRET']['pl_std'][365], 0)} %), "
    f"l'Ile-de-France la plus faible ({fr(_G['IDFR']['pl_std'][365], 0)} %). La "
    "Nouvelle-Aquitaine a la plus forte part de retour au sang total "
    f"({fr(_G['NVAQ']['st_std'][365], 0)} %).\n\n"
    "Les courbes sont ajustées sur l'âge et le sexe par standardisation directe : dans "
    "chaque établissement, on calcule la courbe de chaque groupe (cinq tranches d'âge au "
    "premier plasma, hommes et femmes), puis on les pondère par la structure de la cohorte "
    "nationale. L'ajustement change les valeurs à un an de moins d'un point : les écarts "
    "entre établissements ne viennent pas de l'âge ni du sexe des donneurs.\n\n"
    "La même étude porte sur les donneurs d'intérêt. Vrais O- (groupe O, RH:-1,-2,-3,4,5, Kell négatif ; n = 3 242) : "
    "47 % reviennent d'abord au sang total en un an, contre 34 % des autres donneurs O "
    "(n = 22 472). R0r (RH:1,-2,-3,4,5, Kell négatif ; n = 1 929) : 31 % reviennent d'abord "
    "au sang total, contre 32 % des autres donneurs (n = 60 389) ; 39 % redonnent d'abord "
    "du plasma, contre 41 %. Ces chiffres sont bruts, non ajustés sur l'âge et le sexe."))
slides.append(s)

# --- Situation à 12 mois des nouveaux donneurs de plasma, par ETS
def _rgba(hx, a):
    hx = hx.lstrip("#")
    return f"rgba({int(hx[0:2], 16)},{int(hx[2:4], 16)},{int(hx[4:6], 16)},{a})"


_ETATS = [("plasma", "Plasma seul", PLASMA), ("les_deux", "Plasma et sang total", VIOLET),
          ("sang_total", "Sang total seul", ROUGE)]
_DOM = [((0.0, 0.48), (0.54, 1.0)), ((0.52, 1.0), (0.54, 1.0)),
        ((0.0, 0.48), (0.0, 0.46)), ((0.52, 1.0), (0.0, 0.46))]
fig_traj = go.Figure()
_annot = []
for g, (dx, dy) in zip(_PANNEAUX, _DOM):
    e = _G[g]["etat"]
    redon = 100 - e["aucun"]
    lab = ["Premier plasma", f"A redonné {fr(redon, 0)} %",
           f"Ni sang total ni plasma {fr(e['aucun'], 0)} %"]
    lab += [f"{nom} {fr(e[cle], 0)} %" for cle, nom, _ in _ETATS]
    coul = [TEXTE_2, BLEU, GRIS] + [c for _, _, c in _ETATS]
    fig_traj.add_trace(go.Sankey(
        domain=dict(x=dx, y=dy), arrangement="fixed",
        node=dict(label=lab, color=coul, pad=8, thickness=12, line=dict(width=0),
                  x=[0.001, 0.45, 0.999, 0.999, 0.999, 0.999],
                  y=[0.5, 0.36, 0.93, 0.08, 0.38, 0.66],
                  hovertemplate="%{label}<extra></extra>"),
        link=dict(source=[0, 0, 1, 1, 1], target=[1, 2, 3, 4, 5],
                  value=[redon, e["aucun"]] + [e[cle] for cle, _, _ in _ETATS],
                  color=[_rgba(BLEU, 0.3), _rgba(GRIS, 0.3)]
                  + [_rgba(c, 0.4) for _, _, c in _ETATS],
                  hovertemplate="%{target.label}<extra></extra>"),
        textfont=dict(color=TEXTE, size=11)))
    _annot.append(dict(x=(dx[0] + dx[1]) / 2, y=dy[1] + 0.035, xref="paper", yref="paper",
                       showarrow=False, font=dict(color=TITRE, size=14),
                       text=f"{_NOM_ETS[g]} <span style='font-size:11px'>"
                            f"(n = {entier(_G[g]['n'])})</span>"))
layout_plotly(fig_traj, None, h=520)
fig_traj.update_layout(annotations=_annot, margin=dict(l=10, r=10, t=30, b=10))

s = Slide()
s.add_title("Que font les nouveaux donneurs de plasma l'année suivante ?",
            icon="fas fa-diagram-project", **title_stretch)
s.add_content([
    fig_traj,
    pile([
        chiffre(f"{fr(_G['IDFR']['etat']['aucun'], 0)} %",
                "ne redonnent ni sang total ni plasma dans l'année en Ile-de-France, "
                f"{fr(_G['France']['etat']['aucun'], 0)} % en France", GRIS),
        chiffre(f"{fr(_G['BRET']['etat']['plasma'], 0)} %",
                "ne donnent que du plasma dans l'année en Bretagne", PLASMA),
    ], gap=10, largeur="300px"),
], columns=[9, 3], styles=[{"class": "stretch"}, None], content_types=["plotly", None])
s.add_content([
    '<div style="max-width:1100px;">' + note("Mêmes donneurs que la diapo précédente. Tous les dons de sang total et de plasma "
         "faits dans les 365 jours après le premier plasma ; les plaquettes ne sont pas "
         "comptées.") + '</div>',
], columns=[12])
s.add_notes(markdown(
    f"Mêmes donneurs que la diapo précédente : les {entier(_G['France']['n'])} personnes "
    "dont le premier don de plasma date de 2024, avec les mêmes exclusions. Ici, on "
    "compte tous les dons de sang total et de plasma faits dans les 365 jours après le "
    "premier plasma, pas seulement le premier. Premier niveau : au moins un don de sang "
    "total ou de plasma, ou aucun. Second niveau : uniquement du plasma, du plasma et du "
    "sang total, uniquement du sang total. Un donneur qui n'a donné que des plaquettes "
    "est compté sans don.\n\n"
    f"En Ile-de-France, {fr(_G['IDFR']['etat']['aucun'], 0)} % des nouveaux donneurs ne "
    f"reviennent pas, contre {fr(_G['France']['etat']['aucun'], 0)} % en France. En "
    f"Bretagne, {fr(_G['BRET']['etat']['plasma'], 0)} % ne donnent plus que du plasma. "
    "La question de l'étude est celle du transfert : le plasma recrute-t-il de nouveaux "
    "donneurs ou déplace-t-il des donneurs de sang total ?"))
slides.append(s)

# --- Passage au plasma
def rimg(nom):
    return img(os.path.join("retour", nom))


s = Slide()
s.add_title("Les vrais O- par établissement",
            icon="fas fa-sitemap", **title_margin)
s.add_content([
    image_html(rimg("f12_forest_om.png"), "max-width:100%;max-height:540px;"),
    pile([
        chiffre("0,51 → 0,71", "odds ratio national des vrais O-, de 2022 à 2025", BLEU),
        note("Une ligne par établissement régional. L'écart se réduit dans 9 ETS sur 10 "
             "et reste démontré partout."),
    ], gap=10, largeur="380px"),
], columns=[8, 4])
s.add_notes(markdown(
    "Au national, 17 vrais O- sur 1 000 passaient au plasma en 2022, 41 en 2025. Chez les "
    "autres O, 33 puis 58. L'écart se réduit surtout là où il était le plus marqué : de 0,35 "
    "à 0,71 en Occitanie Pyrénées-Méditerranée, de 0,37 à 0,63 en Auvergne-Rhône-Alpes. "
    "Seule la Nouvelle-Aquitaine évolue dans l'autre sens.\n\n"
    "Pour les R0r (RH:1,-2,-3,4,5, Kell négatif), la même figure par ETS, ajustée aussi sur "
    "le groupe ABO, compare leur passage au plasma à celui des autres donneurs. L'odds "
    "ratio national est de 0,91 en 2022 et 1,01 en 2025 : pas d'écart d'ensemble. Seule l'Ile-de-France reste au-dessus, "
    "à 1,18 en 2022 comme en 2025, avant la montée en charge d'Ambition Plasma.\n\n"
    "Intérêt géographique : un résultat national peut cacher des écarts entre régions, "
    "d'où la stratification par ETS."))
slides.append(s)

# --- Canicule 2025
s = Slide()
s.add_title("Chaleur et fréquentation",
            icon="fas fa-temperature-high", **title_margin)
s.add_content([
    image_html(cimg("analyse_canicule.png"), "max-height:540px;max-width:100%;"),
    pile([
        chiffre("1,7 million", "de passages en collecte, janvier à août 2025", BLEU),
        chiffre("96", "départements, 239 jours", ORANGE),
        hcard("fa-solid fa-layer-group", "Modèle mixte", [
            "Un niveau de base par département",
            "Une sensibilité propre à la vigilance",
            "Saison et type de collecte ajustés"], ROUGE),
    ], largeur="400px"),
], columns=[7, 5])
slides.append(s)

# --- Canicule 2026
s = Slide()
s.add_title("Chaleur et malaises au don",
            icon="fas fa-sun", **title_margin)
s.add_content([image_html(img("c17.png"),
                          "max-height:560px;max-width:100%;")], columns=[12])
s.add_notes(markdown(
    "Retour d'expérience 2026 avec la direction médicale. Régression de Poisson à effets "
    "fixes département et semaine. Au-delà de 31 °C, 14 % de réactions en plus. "
    "En vigilance orange, 12 % de moins à température égale : les mesures prises en "
    "collecte compensent l'effet de la chaleur."))
slides.append(s)

# ===========================================================================
# L'IMPLANTATION DES MAISONS DU DON
# ===========================================================================

slides.append(section(6, "L'implantation des maisons du don",
                      Q[5],
                      "fa-solid fa-magnet"))

# --- L'étude de Vannes
_poids = {
    ("Accessibilité", ROUGE): [("Transports en commun", "40 %"), ("Stationnement", "35 %"),
                               ("Accès en voiture", "25 %")],
    ("Attractivité", ORANGE): [("Entreprises", "30 %"), ("Commerces et loisirs", "30 %"),
                               ("Lieux d'études", "25 %"), ("Population", "10 %"),
                               ("Donneurs", "5 %")],
}


def poids_card(critere, poids, accent):
    return boite(
        f'<div style="display:flex;align-items:center;gap:10px;">'
        f'<div style="background:{plein(accent)};color:#fff;font-weight:bold;font-size:50%;'
        f'border-radius:7px;padding:4px 7px;min-width:42px;text-align:center;">{poids}</div>'
        f'<div style="color:{TEXTE};font-size:50%;text-align:left;">{critere}</div></div>',
        padding="5px 11px",
    )


_cols_poids = "".join(
    f'<div style="flex:1;display:flex;flex-direction:column;gap:6px;">'
    f'<div style="color:{a};font-weight:bold;font-size:56%;text-align:left;">'
    f'{f} (50 %)</div>{"".join(poids_card(c, p, a) for c, p in crit)}</div>'
    for (f, a), crit in _poids.items()
)


s = Slide()
s.add_title("D'où viennent les donneurs de plasma de Vannes ?", icon="fas fa-route",
            **title_stretch)
s.add_content([
    panneau(image_html(vimg("provenance_plasma.jpg"), "max-height:520px;max-width:100%;")),
    pile([
        panneau(image_html(vimg("ig_distance.png"), "max-width:100%;")),
        note("Générosité plasma selon le temps d'accès à la maison du don, 2024 et 2025. "
             "Source : EFS."),
    ], gap=10, largeur="430px"),
], columns=[7, 5])
s.add_notes(markdown(
    "5 711 dons de plasma à Vannes en 2025, en hausse chaque année depuis 2021. A moins "
    "de 15 minutes en voiture, l'indice de générosité plasma passe de 1,47 % en 2024 à "
    "1,63 % en 2025. On retrouve la décroissance avec la distance que l'étude Huff "
    "mesurera à l'échelle nationale."))
slides.append(s)

s = Slide()
s.add_title("Le géoscoring de Vannes", icon="fas fa-border-all",
            **title_margin)
s.add_content([
    panneau(image_html(vimg("geoscoring.jpg"), "max-height:500px;max-width:100%;"))
    + note("Sources : EFS, Insee (RP 2022, BPE, Sirene), Enseignement supérieur, SNCF, "
           "Kicéo, OpenStreetMap, IGN."),
    pile([
        f'<div style="font-size:50%;color:{TEXTE};">'
        + puces(["Analyse multicritère à l'hexagone de 200 mètres",
                 "Deux familles de critères à poids égal",
                 "Quatre secteurs : centre historique, avenue de la Marne, Sainte-Anne, "
                 "route de Nantes"]) + '</div>',
        f'<div style="display:flex;gap:12px;">{_cols_poids}</div>',
    ], gap=10, largeur="500px"),
], columns=[7, 5])
s.add_notes(markdown(
    "Les poids sont fixés avec les métiers. C'est la limite de la méthode : un autre jeu "
    "de poids donne une autre carte. Le centre historique capte les résidents et les "
    "actifs ; une entrée de ville capte les navetteurs, avec un meilleur accès en voiture."))
slides.append(s)

# --- MDD-O-Matic
def vignette(nom):
    return (f'<img src="{encode_image_to_data_uri(img(os.path.join("serveur", nom)))}" '
            f'style="width:100%;border-radius:6px;display:block;background:#fff;">')


s = Slide()
s.add_title("MDD-O-Matic", icon="fas fa-file-powerpoint",
            **title_margin)
s.add_content([
    pile([
        hcard("fa-solid fa-pen", "1. Décrire le projet",
              "Le site étudié, la zone, l'année des donneurs", BLEU, size="40px"),
        hcard("fa-solid fa-list-check", "2. Choisir les diapos",
              "Contexte, générosité, état des lieux de la maison du don, mobilités", ORANGE,
              size="40px"),
        hcard("fa-solid fa-file-arrow-down", "3. Récupérer l'étude",
              "Un PowerPoint d'une soixantaine de diapos au plus", VERT, size="40px"),
    ], gap=10),
    pile([
        f'<div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;">'
        f'{vignette("vannes_01.png")}{vignette("vannes_25.png")}'
        f'{vignette("vannes_40.png")}{vignette("vannes_47.png")}</div>',
        note("MDD-O-Matic, maison du don de Vannes, étude produite le 2 décembre 2026."),
    ], gap=4),
], columns=[5, 7])
s.add_notes(markdown(
    "L'étude de Vannes a été faite à la main en mars. MDD-O-Matic la produit maintenant "
    "en quelques minutes : on décrit le projet, on choisit les diapos, on récupère un "
    "PowerPoint. Ses résultats ont été comparés à l'étude faite à la main."))
slides.append(s)


# --- Question de recherche
s = Slide()
s.add_title("Simuler une ouverture", icon="fas fa-location-crosshairs", **title_margin)
s.add_content([
    f'<div style="font-size:62%;color:{TITRE};font-weight:bold;text-align:left;'
    f'margin:0 0 22px;line-height:1.3;">Si l&#39;on ouvre une maison du don à un endroit '
    f'donné, combien de donneurs gagne-t-on ?<br><span style="color:{TEXTE_2};'
    f'font-weight:normal;">Combien en perdent les maisons du don voisines ?</span></div>'
    + rangee([
        vcard("fa-solid fa-map-location-dot", "Le réseau actuel", [
            "Les maisons du don existantes",
            "Leurs donneurs, géocodés au domicile",
            "La population et les temps de trajet"], BLEU, d="52%"),
        fleche(),
        vcard("fa-solid fa-plus", "Une ouverture", [
            "Un lieu",
            "Une taille : lits, heures d'ouverture",
            "Un accès : stationnement, transports"], ORANGE, d="52%"),
        fleche(),
        vcard("fa-solid fa-scale-balanced", "Les effets", [
            "Les donneurs gagnés : des habitants qui ne donnaient pas",
            "Les donneurs pris aux maisons du don voisines",
            "Les dons attendus sur chaque site"], ROUGE, d="52%"),
    ], gap=12)
    + note("Plus de 20 chantiers de maisons du don sont prévus d'ici 2028 (Ambition plasma).")
], columns=[12])
s.add_notes(markdown(
    "Chaque projet de maison du don pose la même question : où ouvrir, combien de "
    "donneurs attendre, et quel effet sur les sites voisins. Un donneur qui change de "
    "site n'est pas un donneur de plus. Pour y répondre, il faut d'abord mesurer la "
    "générosité autour d'un site, puis modéliser le choix du site par les donneurs. "
    "C'est l'objet des diapos qui suivent : les isochrones, l'effet de la distance, puis "
    "le modèle de Huff et le simulateur."))
slides.append(s)

# --- Motifs à agir
s = Slide()
s.add_title("Mesurer la générosité autour d'un site", icon="fas fa-circle-question",
            **title_margin)
s.add_content([
    f'<div style="font-size:70%;color:{TITRE};text-align:center;margin:10px 0 24px;">'
    r"\( \text{Indice de générosité} = \dfrac{\text{donneurs de la zone}}"
    r"{\text{population de la zone}} \)</div>"
    + rangee([
        vcard("fa-solid fa-draw-polygon", "Quelle zone ?", [
            "Jusqu'où va l'aire d'une maison du don ?",
            "15 minutes, 30 minutes ?"], BLEU, d="54%"),
        vcard("fa-solid fa-users-between-lines", "Quelle population ?", [
            "Un habitant atteint deux sites en moins d'une demi-heure",
            "A qui le rattacher ?"], ORANGE, d="54%"),
        vcard("fa-solid fa-plus", "Et si l'on ouvre ?", [
            "Combien un nouveau site prend-il à ses voisins ?",
            "Combien de personnes nouvellement couvertes ?"], ROUGE, d="54%"),
    ], gap=20)
], columns=[12])
s.add_notes(markdown(
    "L'indice de générosité sert à comparer les sites et à prévoir le potentiel d'un "
    "projet. Le numérateur est connu, ce sont les dons observés. Tout le problème est "
    "dans le dénominateur."))
slides.append(s)

# --- Double compte
s = Slide()
s.add_title("La limite des isochrones",
            icon="fas fa-clone", **title_margin)
_cercles = (
    '<svg viewBox="0 0 420 260" style="width:100%;max-width:420px;">'
    f'<circle cx="150" cy="130" r="110" fill="{BLEU}" fill-opacity="0.18" stroke="{BLEU}" stroke-width="2"/>'
    f'<circle cx="270" cy="130" r="110" fill="{ROUGE}" fill-opacity="0.18" stroke="{ROUGE}" stroke-width="2"/>'
    f'<circle cx="150" cy="130" r="9" fill="{BLEU}"/><circle cx="270" cy="130" r="9" fill="{ROUGE}"/>'
    f'<text x="150" y="160" text-anchor="middle" font-size="15" fill="{BLEU}">Site A</text>'
    f'<text x="270" y="160" text-anchor="middle" font-size="15" fill="{ROUGE}">Site B</text>'
    f'<text x="210" y="95" text-anchor="middle" font-size="14" fill="{TEXTE}">compté</text>'
    f'<text x="210" y="112" text-anchor="middle" font-size="14" fill="{TEXTE}">deux fois</text>'
    '</svg>'
)
s.add_content([
    _cercles,
    pile([
        rangee([chiffre("46,3 M", "habitants en sommant les zones à 30 minutes de "
                        "98 maisons du don", ROUGE),
                chiffre("21,6 M", "habitants réellement couverts", BLEU)], gap=12),
        boite(f'<div style="font-size:52%;color:{TEXTE};">' + puces([
            "La somme des zones dépasse le double de la population couverte",
            "L'indice est faux pour deux sites voisins",
            "D'autant plus faux qu'ils sont proches"]) + '</div>'),
    ], largeur="560px"),
], columns=[5, 7])
slides.append(s)

# --- Décroissance observée
_zones = pd.concat([
    gpd.read_file(_f, columns=["minute", "pop", "pop_ponderee", "donneurs_plasma"],
                  ignore_geometry=True)
    for _f in glob.glob(os.path.join(HUFF, "geojson", "*_iris.geojson"))])
_zones["tranche"] = pd.cut(_zones["minute"], np.arange(0, 35, 5))
_dec = _zones.groupby("tranche", observed=True)[["donneurs_plasma", "pop"]].sum()
_dec["taux"] = 1000 * _dec["donneurs_plasma"] / _dec["pop"]
_dec["lib"] = [f"{int(b.left)}-{int(b.right)} min" for b in _dec.index]
_ratio = _dec["taux"].iloc[0] / _dec["taux"].iloc[-1]

fig_dec = go.Figure(go.Bar(
    x=_dec["lib"], y=_dec["taux"], marker=dict(color=PLASMA, cornerradius=4),
    text=[f"{v:.1f}".replace(".", ",") for v in _dec["taux"]], textposition="outside",
    textfont=dict(color=TEXTE),
    hovertemplate="%{x} : %{y:.1f} donneurs pour 1 000 habitants<extra></extra>"))
layout_plotly(fig_dec, "Donneurs de plasma pour 1 000 habitants", h=480)
fig_dec.update_xaxes(title="Temps de trajet depuis l'IRIS de résidence")
fig_dec.update_yaxes(title="Donneurs pour 1 000 habitants",
                     range=[0, _dec["taux"].max() * 1.18])

s = Slide()
s.add_title("L'effet de la distance", icon="fas fa-arrow-trend-down",
            **title_margin)
s.add_content([
    fig_dec,
    pile([
        para(f"Le taux est divisé par {st(f'{_ratio:.0f}', PLASMA)} entre moins de 5 minutes "
             "et 25 à 30 minutes.",
             "54%"),
        boite(f'<div style="font-size:50%;color:{TEXTE};">' + puces([
            "Décroissance avec la distance",
            "Population brute, sans tenir compte des sites voisins"], PLASMA) + '</div>'),
        note("Zones de 30 minutes des maisons du don, octobre 2025 à septembre 2026."),
    ], largeur="360px"),
], columns=[8, 4], styles=[{"class": "stretch"}, None], content_types=["plotly", None])
s.add_notes(markdown(
    "Tous sites confondus, chaque IRIS est rapporté au site considéré. Avant 5 minutes, "
    "peu d'habitants : la première barre est la plus fragile."))
slides.append(s)

# --- Modèle de Huff en trois étapes
_ex = {"pop": 2000, "beta": 1.91,
       "A": {"cap": 1, "t": 10}, "B": {"cap": 2, "t": 15}}
for _k in ("A", "B"):
    _ex[_k]["u"] = _ex[_k]["cap"] * (5 / (_ex[_k]["t"] + 5)) ** _ex["beta"]
_somme_u = _ex["A"]["u"] + _ex["B"]["u"]
for _k in ("A", "B"):
    _ex[_k]["p"] = _ex[_k]["u"] / _somme_u
    _ex[_k]["hab"] = _ex[_k]["p"] * _ex["pop"]


def c(tex, couleur):
    return r"{\color{" + couleur + "}{" + tex + "}}"


_U = c("U_{is}", GRIS)
_A = c("A_s", ROUGE)
_T = c("T_{is}", ORANGE)
_B = c(r"\beta_s", BLEU)
_P = c("p_{is}", VERT)


def etape(num, icone, titre, tex, texte, exemple, accent):
    return vcard(icone, f"{num}. {titre}",
                 f'<div style="font-size:150%;color:{TITRE};text-align:center;'
                 f'margin:2px 0 12px;">\\( {tex} \\)</div>'
                 f'<div>{texte}</div>'
                 f'<div style="color:{accent};font-weight:bold;margin-top:10px;">{exemple}</div>',
                 accent, d="48%")


a, b = _ex["A"], _ex["B"]
s = Slide()
s.add_title("Le modèle de Huff",
            icon="fas fa-magnet", **title_margin)
s.add_content([
    para(f"Prenons un lieu de {entier(_ex['pop'])} habitants, le site A à {a['t']} minutes "
         f"(capacité {a['cap']}), le site B à {b['t']} minutes (capacité {b['cap']}), "
         f"β = {fr(_ex['beta'])}.", "50%")
    + '<div style="height:14px"></div>'
    + rangee([
        etape(1, "fa-solid fa-magnet", "L'attrait",
              rf"{_U} = {_A} \left( \dfrac{{5}}{{{_T} + 5}} \right)^{{{_B}}}",
              "Il croît avec la capacité du site (lits d'aphérèse × heures d'ouverture) "
              "et baisse avec le temps de trajet. Le frein β règle la vitesse de cette baisse.",
              f"A = {fr(a['u'])} et B = {fr(b['u'])}", ROUGE),
        fleche(),
        etape(2, "fa-solid fa-divide", "Le partage",
              rf"{_P} = \dfrac{{{_U}}}{{\sum_{{k}} U_{{ik}}}}",
              "Le lieu se partage entre les sites à moins de 30 minutes, au prorata de leur "
              "attrait. Les parts somment à 1, l'habitant n'est donc compté qu'une fois.",
              f"A = {fr(100 * a['p'], 0)} % et B = {fr(100 * b['p'], 0)} %", VERT),
        fleche(),
        etape(3, "fa-solid fa-people-group", "La population du site",
              rf"P_s = \sum_{{i}} {_P} \times \text{{pop}}_i",
              "Chaque site additionne les parts de population qu'il reçoit. P devient le "
              "dénominateur de l'indice de générosité.",
              f"A = {entier(a['hab'])} et B = {entier(b['hab'])} habitants", BLEU),
    ], gap=10)
], columns=[12])
s.add_notes(markdown(
    "Le modèle de Huff (1963) vient du géomarketing. Le terme 5 / (T + 5) vaut 1 à "
    "0 minute, 0,5 à 5 minutes et 0,2 à 20 minutes. Le 5 évite qu'un temps nul donne un "
    "attrait infini.\n\n"
    "Dans l'exemple, B est plus loin mais deux fois plus grand. Son attrait reste un peu "
    "plus fort. Avec des isochrones de 30 minutes, le lieu compterait entièrement pour A "
    "et entièrement pour B. Ici, il se partage.\n\n"
    "Le temps de trajet retenu est le plus court des trois modes (voiture sur le réseau "
    "OpenStreetMap, transports en commun sur les horaires GTFS à moins de 20 km du site, "
    "marche). Les lieux sont des IRIS pour calibrer le frein, des hexagones H3 de "
    "66 mètres pondérés par la population pour le reste. La somme des populations "
    "pondérées égale la population couverte, sinon le calcul s'arrête. Reste une "
    "inconnue, le frein β."))
slides.append(s)


# --- Les intrants du modèle
s = Slide()
s.add_title("Les intrants du modèle", icon="fas fa-gears", **title_margin)
s.add_content([
    rangee([
        vcard("fa-solid fa-database", "Données", [
            "Habitants de 18 à 65 ans par IRIS (Insee), répartis sur des hexagones H3",
            "Donneurs géocodés, avec le site et la date de chaque don",
            "Temps de trajet de chaque IRIS vers chaque site : voiture, transports en "
            "commun, marche",
            "Navettes domicile-travail (Insee), de commune à commune en Ile-de-France"],
              BLEU, d="48%"),
        fleche(),
        vcard("fa-solid fa-sliders", "Paramètres", [
            "Attrait du site : lits × heures d'ouverture × stationnement × montée en charge",
            "Frein β, calibré site par site sur les dons",
            "Le trajet compte moins pour ceux qui travaillent dans la commune du site",
            "Un site qui attire moins de 5 % des habitants d'un hexagone n'en reçoit aucun",
            "Taux de don de référence par région et densité"], ORANGE, d="48%"),
        fleche(),
        vcard("fa-solid fa-chart-column", "Résultats", [
            "Population pondérée de chaque site",
            "Donneurs gagnés, donneurs pris aux sites voisins",
            "Gain net du réseau : scénario moins situation actuelle"], VERT, d="48%"),
    ], gap=12)
], columns=[12])
s.add_notes(markdown(
    "Le temps perçu est réduit pour les habitants qui travaillent dans la commune du "
    "site : F = max(1 − α × part de navetteurs ; 0,3). A Lyon, on prend la part de "
    "navetteurs vers le centre. En Ile-de-France, ville à plusieurs centres, on prend les "
    "navettes de commune à commune.\n\n"
    "Chaque site existant reçoit un coefficient d'attrait, calé pour retrouver les "
    "donneurs observés. Le simulateur calcule toujours deux situations, avec et sans le "
    "nouveau site, pour séparer les nouveaux donneurs de ceux pris aux voisins. Les taux "
    "de référence par région et densité viennent de l'étude nationale des zones blanches."))
slides.append(s)

# --- Calibrer sur l'observé
_lyon = gpd.read_parquet(os.path.join(RESS, "mdd.geoparquet"))
_lyon = (pd.DataFrame(_lyon[_lyon["id_ens"].isin(["TA0014", "TA0015"])
                            & _lyon["lat"].notna() & _lyon["annee_don"].between(2021, 2025)])
         .groupby(["annee_don", "id_ens"])["n_plas"].sum().unstack(fill_value=0))
_ligne_barre = BLEU_EFS if SOMBRE else "white"
fig_lyon = go.Figure()
for code, lib, coul in [("TA0014", "Confluence", BLEU), ("TA0015", "Part-Dieu", ROUGE)]:
    fig_lyon.add_trace(go.Bar(
        x=_lyon.index.astype(int).astype(str), y=_lyon[code], name=lib, marker_color=coul,
        marker_line_color=_ligne_barre, marker_line_width=2,
        hovertemplate=f"{lib}<br>%{{x}} : %{{y:,.0f}} dons<extra></extra>"))
layout_plotly(fig_lyon, "Dons de plasma à Lyon", h=470)
fig_lyon.update_layout(barmode="stack", separators=", ",
                       legend=dict(orientation="h", y=-0.12, x=0.5, xanchor="center"))
fig_lyon.update_yaxes(title="Dons de plasma par an")

_b = pd.read_excel(os.path.join(HUFF, "beta_par_mdd.xlsx"), sheet_name="Beta_par_MDD")
_n_prevus = int((~_b["origine"].isin(["calibration jointe", "app (publié)"])).sum())


def attrait20(beta):
    return 100 * (5 / 25) ** beta


_att_tls, _att_par = attrait20(0.33), attrait20(4.74)

s = Slide()
s.add_title("Le calibrage sur Part-Dieu", icon="fas fa-flask",
            **title_margin)
s.add_content([
    fig_lyon,
    pile([
        photo("plasma_part_dieu.jpg", "150px"),
        para("En 2024, Part-Dieu ouvre à 3 km de Confluence. Confluence ne perd pas de "
             f"dons. Cette {st('expérience naturelle')} permet de calibrer le frein. La "
             f"valeur retenue (β = {fr(_ex['beta'])}) est celle qui reproduit au mieux "
             "les dons observés.", "50%"),
        boite(para(f"Le frein change d'une ville à l'autre. A 20 minutes, un site garde "
                   f"{st(f'{_att_tls:.0f} %')} de son attrait à Toulouse, "
                   f"{st('moins de 1 %', BLEU)} à Paris.", "100%"), extra="font-size:50%;"),
    ], largeur="400px"),
], columns=[7, 5], styles=[{"class": "stretch"}, None], content_types=["plotly", None])
s.add_notes(markdown(
    "Calibration sur la fenêtre d'octobre 2025 à septembre 2026, en cherchant l'écart "
    "minimal entre dons simulés et dons observés. Les freins d'un groupe de sites voisins "
    "sont estimés ensemble.\n\n"
    f"Freins de Toulouse 0,33, de Paris 4,74 (médianes). A Paris, l'offre est dense et le "
    f"donneur va au site le plus proche ({fr(_att_par, 2)} % de l'attrait à 20 minutes). "
    "A Toulouse, il accepte un trajet plus long.\n\n"
    "Le frein ne s'estime que là où des sites sont en concurrence. Sans voisin, un site "
    "prend tous les habitants de sa zone, quel que soit β. "
    f"{_n_prevus} sites sur 102 reçoivent donc un frein prévu (médiane de leur type "
    "d'aire ou frein du voisin)."))
slides.append(s)

# --- Carte de Lyon
_conf = gpd.read_file(os.path.join(HUFF, "geojson", "TA0014_iris.geojson"))
_pd = gpd.read_file(os.path.join(HUFF, "geojson", "TA0015_iris.geojson"))
_l = _conf[["code_iris", "p", "pop", "geometry"]].merge(
    _pd[["code_iris", "p"]], on="code_iris", how="outer", suffixes=("_conf", "_pd"))
_l["geometry"] = _l["geometry"].fillna(
    _pd.set_index("code_iris").reindex(_l["code_iris"])["geometry"].reset_index(drop=True))
_l = gpd.GeoDataFrame(_l, geometry="geometry", crs=_conf.crs).to_crs(2154)
_l[["p_conf", "p_pd"]] = _l[["p_conf", "p_pd"]].fillna(0)
_l = _l[(_l["p_conf"] + _l["p_pd"]) > 0].copy()
_l["part_pd"] = 100 * _l["p_pd"] / (_l["p_conf"] + _l["p_pd"])
_l["p_conf_pct"] = (100 * _l["p_conf"]).round(0)
_l["p_pd_pct"] = (100 * _l["p_pd"]).round(0)
_sites_lyon = gpd.GeoDataFrame(
    {"nom": ["Confluence", "Part-Dieu"]},
    geometry=gpd.points_from_xy([4.8249, 4.8614], [45.7472, 45.7578]), crs=4326).to_crs(2154)

_cx, _cy = _sites_lyon.geometry.x.mean(), _sites_lyon.geometry.y.mean()
_contour_lyon = gpd.GeoDataFrame(geometry=[_l.union_all()], crs=_l.crs)
_carte_lyon = (
    mp.Map(_l, bbox=[_cx - 14000, _cy - 9500, _cx + 14000, _cy + 9500], width=820,
           height=560, padding=15, facecolor="#eef2f5", border_radius=10,
           box_shadow=OMBRE_CARTE)
    + mp.DropShadow(_contour_lyon)
    + mp.Choropleth(_l, column="part_pd", cmap="RdBu", reverse=True, method="EqualInterval",
                    num_classes=5, stroke="#ffffff", stroke_width=0.2,
                    legend=mp.Legend("Part de Part-Dieu entre les deux sites (%)",
                                     orientation="horizontal", decimals=0,
                                     swatch_shape="rounded"))
    + mp.Situation(_sites_lyon, marker="circle", fill="#484847", size=14, stroke="#ffffff",
                   stroke_width=2)
    + mp.Label(_sites_lyon, column="nom", font_size=14, font_weight="bold",
               color="#222222", halo_color="#ffffff", halo_width=3)
    + mp.Title("Confluence ou Part-Dieu ?",
               subtitle="Par IRIS, octobre 2025 à septembre 2026")
    + mp.ScaleBar(length=5000, label="5 km", opacity=0.8, **ECHELLE_FINE)
    + source("Source : EFS, modèle de Huff")
)

_t = pd.read_excel(os.path.join(HUFF, "zones_mdd.xlsx"), sheet_name="Tableaux")
_t = _t[_t["tranche"].isin(["0-15", "]15-30]"])]
_ig_tr = _t.groupby(["type_don_agg", "tranche"])[["donneurs", "pop_ponderee"]].sum()
_ig_tr = 100 * _ig_tr["donneurs"] / _ig_tr["pop_ponderee"]


def rapport(produit):
    return fr(_ig_tr[(produit, "0-15")] / _ig_tr[(produit, "]15-30]")], 1)

s = Slide()
s.add_title("Lyon, Confluence et Part-Dieu", icon="fas fa-map",
            **title_margin)
s.add_content([
    '<div style="text-align:center;">'
    + interactive(_carte_lyon, ["code_iris", "p_conf_pct", "p_pd_pct"],
                  {"code_iris": "IRIS", "p_conf_pct": "Probabilité Confluence (%)",
                   "p_pd_pct": "Probabilité Part-Dieu (%)"})
    + '</div>',
], columns=[12])
s.add_notes(markdown(
    "Le reste de la probabilité va aux autres sites de la zone, ou à aucun au-delà de "
    "l'horizon. Les IRIS centraux se partagent, les périphéries basculent vers un site.\n\n"
    "Une fois les habitants partagés, la générosité plasma passe de "
    f"{fr(_ig_tr[('PLAS', '0-15')])} % à moins de 15 minutes à "
    f"{fr(_ig_tr[('PLAS', ']15-30]')])} % de 15 à 30 minutes. La baisse est plus douce que "
    "sur la population brute. Ce qui reste est l'effet propre de l'éloignement."))
slides.append(s)

# --- Simuler une implantation
s = Slide()
s.add_title("L'application de simulation", icon="fas fa-laptop-code",
            **title_margin)
s.add_content([
    pile([
        para("Trois méthodes indépendantes sont comparées. Le potentiel (chaque habitant va "
             "au site le plus proche), le modèle de Huff et l'analogie avec Part-Dieu. Un "
             "lieu est retenu quand elles convergent.", "50%"),
        f'<a href="{APP_MDD}" target="_blank" style="font-size:52%;color:{ROUGE};'
        f'font-weight:bold;"><i class="fa-solid fa-play"></i> Démonstration</a>',
    ], largeur="440px"),
    image_html(img("lyon_top8.png"), "max-width:100%;border-radius:10px;"),
], columns=[5, 7])
s.add_notes(markdown(
    "Etude présentée à Lyon en mai 2026 pour une troisième maison du don. Huit IRIS "
    "candidats, Villeurbanne et Bron en tête. L'application a été généralisée à Paris puis "
    "à Strasbourg.\n\n"
    "Le modèle donne une population potentielle, pas une fréquentation. Il repose sur un "
    "seul précédent, Part-Dieu. Il ne voit ni le stationnement réel, ni la visibilité du "
    "site, ni les pratiques locales de recrutement. La décision d'ouvrir revient aux "
    "régions."))

s_video = Slide()
s_video.add_title("Simulation d'implantation à Paris", icon="fas fa-film", **title_margin)
s_video.add_content([cimg("anim_huff.mp4")], columns=[12], content_types=["video"],
                    max_height="600px")
slides.append([s, s_video])

_HUFF_INF = os.path.join(BASE, "data", "huff_influence")
_LIB_HORS = "A plus de 45 minutes de toute maison du don plasma"


def _hexagones(df):
    from shapely.geometry import Polygon
    return gpd.GeoDataFrame(
        df, geometry=[Polygon([(lo, la) for la, lo in _h3.cell_to_boundary(h)])
                      for h in df["h_agg"]], crs=4326).to_crs(2154)


def carte_bassins():
    dom = _hexagones(pd.read_parquet(os.path.join(_HUFF_INF, "dominante.parquet")))
    hors = _hexagones(pd.read_parquet(os.path.join(_HUFF_INF, "hors.parquet")))
    hors["acces"] = _LIB_HORS
    sites = pd.read_parquet(os.path.join(_HUFF_INF, "mdd.parquet"))
    sites = gpd.GeoDataFrame(sites, geometry=gpd.points_from_xy(sites.lon, sites.lat),
                             crs=4326).to_crs(2154)
    return (
        fond_france(_europe, _europe, _regions, _bbox_metro, width=600, height=560)
        + mp.Category(dom, column="mdd_idx", fill_map=dict(zip(dom.mdd_idx, dom.couleur)),
                      stroke="none", stroke_width=0, dissolve=True, legend=False,
                      opacity_column="proba_moy", opacity_bins=6, min_opacity=0.2,
                      max_opacity=1.0, blend_background="#ebeced")
        + mp.Category(hors, column="acces", fill_map={_LIB_HORS: "#d9d9d9"}, stroke="none",
                      stroke_width=0, dissolve=True, z_index=1, legend=False)
        + mp.Vector(_regions, stroke="#333333", stroke_width=0.4, position="top")
        + mp.Situation(sites, marker=goutte(ROUGE_EFS), size=11, legend=False, z_index=50)
        + mp.Label(sites[sites["top"]], column="nom_court", font_size=9, font_weight="bold",
                   halo_color="#ffffff", halo_width=2.5, z_index=60)
        + mp.Title("Les bassins d'influence des maisons du don plasma",
                   subtitle="Gris : à plus de 45 minutes de toute maison du don plasma")
        + echelle_france()
        + source("Source : EFS 2026")
    )


# --- Modèle de Huff et zones blanches
s = Slide()
s.add_title("Le modèle de Huff dans d'autres études", icon="fas fa-share-nodes",
            **title_margin)
s.add_content([
    carte_statique(carte_bassins()),
    pile([
        hcard("fa-solid fa-map", "Zones blanches du don de plasma",
              ["Un bassin pour chaque maison du don plasma",
               "Hors bassin : 8,8 millions d'habitants, 23 % de la population, "
               "45 % du rural"], PLASMA),
        hcard("fa-solid fa-bullseye", "Contrôler le potentiel",
              ["Une maison du don au centre d'une zone blanche",
               "Elle récupère la moitié des donneurs potentiels"], ROUGE),
        hcard("fa-solid fa-truck-medical", "Collectes temporaires de plasma",
              ["Zone de chalandise de 30 minutes",
               "Nombre de donneurs attendus"], BLEU),
        hcard("fa-solid fa-rotate", "Retour vers le simulateur",
              ["Baisse du don avec le trajet, mesurée sur la France entière",
               "Sert à compter les donneurs gagnés"], VERT),
        note("Etude des zones blanches du don de plasma, cellule géomatique, décembre 2026."),
    ], gap=8, largeur="500px"),
], columns=[6, 6])
s.add_notes(markdown(
    "L'étude des zones blanches cherche les territoires mal couverts par les maisons du "
    "don plasma. Elle chiffre aussi les donneurs perdus faute d'accès. Le modèle de Huff y sert "
    "trois fois. D'abord pour tracer le bassin de chaque site : 8,8 millions d'habitants "
    "en restent en dehors. Ensuite comme contrôle : même un site parfaitement placé ne "
    "récupère que la moitié du potentiel, car il ne ramène pas une zone étendue à zéro "
    "minute. Enfin pour encadrer les donneurs attendus d'une collecte temporaire.\n\n"
    "Chaque hexagone prend la couleur du site le plus probable. Une teinte pâle signale "
    "un secteur partagé avec un site voisin."))
slides.append(s)


# ===========================================================================
# CONCLUSION
# ===========================================================================

# --- Messages à retenir
s = Slide()
s.add_title("Messages à retenir", icon="fas fa-flag-checkered", **title_margin)
s.add_content([
    deroule([
        ["Des produits en quantité, du bon groupe, chaque jour",
         "Le sang ne se fabrique pas et se conserve peu"],
        ["Les dons géocodés, croisés avec la population et les temps de trajet",
         "Un serveur qui alimente les tableaux de bord"],
        ["Le sang total est fort dans le rural de l'ouest et du centre",
         "Le plasma se donne autour des maisons du don"],
        ["Le quintile le plus défavorisé compte 43 % de donneurs en moins",
         "La commune efface les trois quarts des écarts"],
        [f"Après un premier plasma, {fr(_G['IDFR']['etat']['aucun'], 0)} % des nouveaux "
         f"donneurs ne reviennent pas en Ile-de-France, "
         f"{fr(_G['France']['etat']['aucun'], 0)} % en France",
         "Plus de malaises au-delà de 31 °C"],
        [f"La générosité plasma est {rapport('PLAS')} fois plus forte à moins de 15 minutes",
         "Le modèle de Huff répartit les donneurs entre les sites selon leur attrait et le "
         "temps de trajet"],
    ], "42%"),
], columns=[12])
s.add_notes(markdown(
    f"Je reprends la question du début : {QUESTION} La distance n'est pas qu'une variable "
    "statistique, c'est un objet géographique qui porte les interactions. « Tout interagit "
    "avec tout, mais deux objets proches ont plus de chances de le faire que deux objets "
    "éloignés » (Tobler)."))
slides.append(s)


s = Slide()
s.add_title("Quelle place de la géographie en santé publique ?", icon="fas fa-globe",
            **title_stretch)
s.add_content([
    '<div class="r-stack">'
    + citation("La géographie de la santé est une mal-aimée de la géographie française "
               "[…] mais elle est également une mal-aimée des spécialistes français de "
               "l'épidémiologie et de la santé publique",
               "Gérard Salem. Géographie de la santé, santé de la géographie. "
               "Espace Populations Sociétés ; 1995")
    + citation("L'épidémiologie attend de la géographie qu'elle fasse preuve de son "
               "aptitude à décrire et expliquer l'organisation et la dynamique "
               "d'espaces, et les inégalités spatiales variées qui en sont la "
               "manifestation",
               "Emmanuel Vigneron. La géographie de la santé : un agenda qui se précise. "
               "Espace Populations Sociétés ; 1995", "fragment fade-in")
    + '</div>'
], columns=[12])
s.add_notes(markdown(
    "En 1995, Salem parle d'une mal-aimée, de la géographie comme de l'épidémiologie. "
    "Vigneron dit ce que l'épidémiologie attend d'elle."))
slides.append(s)

s = Slide()
s.add_title("La géographie de la santé depuis 1995", icon="fas fa-timeline", **title_margin)
s.add_content([
    citation_courte("La géographie de la santé est une mal-aimée de la géographie "
                    "française […] mais elle est également une mal-aimée des spécialistes "
                    "français de l'épidémiologie et de la santé publique",
                    "Gérard Salem, 1995", "46%")
    + '<div style="height:14px"></div>'
    + rangee([
        vcard("fa-solid fa-landmark", "Des politiques territorialisées", [
            "1997 : premier appel à projets « santé et territoires » du ministère",
            "2003 : les territoires de santé",
            "2009 : loi HPST, les ARS définissent les territoires de santé"], BLEU, d="46%"),
        vcard("fa-solid fa-users", "Une discipline organisée", [
            "Une commission géographie de la santé au Comité national français de "
            "géographie",
            "Des équipes à Nanterre, Rennes, Angers, Créteil, Rouen",
            "De nombreuses thèses",
            "2015 : la Revue francophone sur la santé et les territoires"], ORANGE, d="46%"),
        vcard("fa-solid fa-building-columns", "Des géographes dans les institutions", [
            "Irdes : accès aux soins, zones sous-denses",
            "Observatoires régionaux de la santé",
            "Des équipes de géomatique : environ 5 personnes à Santé publique France, "
            "2 à l'Agence de la biomédecine, 4 à l'EFS",
            "Atlasanté pour les ARS, avec au moins un référent géomatique par agence"],
            VERT, d="46%"),
    ], gap=14)
    + note("Fleuret, Hellequin, Lucas-Gabrielli et Rican. Géographie de la santé en France, "
           "regards rétrospectifs et actuels. Fragments de géo ; 2022")
], columns=[12])
s.add_notes(markdown(
    "Fleuret et ses coauteurs (2022) décrivent un autre tournant à partir des "
    "années 2000. Le Haut Comité de la santé publique souligne en 1994 l'ampleur des "
    "inégalités sociales de santé, avec un chapitre sur les disparités régionales de "
    "mortalité. Le ministère lance en 1997 un premier appel à projets sur la santé et les "
    "territoires (Drees-Mire). Les territoires de santé arrivent en 2003, la loi HPST en "
    "2009 inscrit le mot territoire et confie leur définition aux ARS.\n\n"
    "La discipline s'organise : commission du CNFG, équipes à Nanterre (Mosaïques), "
    "Rennes et Angers (ESO), Créteil (Lab'Urba), Rouen. Faute de revue française "
    "spécialisée, elle crée en 2015 la Revue francophone sur la santé et les territoires. "
    "Les géographes travaillent aussi hors de l'université : l'Irdes sur l'accès aux "
    "soins, les ORS avec leurs tableaux de bord. Les agences sanitaires ont des "
    "équipes de géomatique : environ 5 personnes à Santé publique France, 2 à l'Agence "
    "de la biomédecine, 4 à l'EFS. Les ARS s'appuient sur Atlasanté, avec au moins un "
    "référent géomatique par agence."))
slides.append(s)

s = Slide()
s.add_title("Un carambolage des disciplines", icon="fas fa-shuffle", **title_margin)
s.add_content([
    f'<div style="background:#ffffff;border-radius:12px;padding:10px;display:inline-block;">'
    f'{image_html(aimg("C_carambolage.png"), "max-height:500px;max-width:100%;")}</div>',
    f'<div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;">'
    + vcard("fa-solid fa-layer-group", "Thématiques", [
        "Don de sang et de plasma",
        "Défaveur sociale",
        "Chaleur et malaises"], BLEU, d="48%")
    + vcard("fa-solid fa-toolbox", "Compétences", [
        "Géographie, cartographie",
        "Epidémiologie, statistique",
        "Informatique"], ROUGE, d="48%")
    + vcard("fa-solid fa-user-doctor", "Métiers", [
        "Collecte, direction médicale",
        "Marketing, DSI",
        "Direction générale"], ORANGE, d="48%")
    + vcard("fa-solid fa-bullseye", "Missions", [
        "Evaluer",
        "Optimiser",
        "Communiquer"], VERT, d="48%")
    + '</div>',
], columns=[6, 6])
s.add_notes(markdown(
    "Dans ma thèse, je parlais de la rencontre, voire du carambolage des concepts entre "
    "disciplines. Le modèle de Huff en est un exemple : une loi de la physique, devenue "
    "physique sociale avec le modèle gravitaire, puis outil de santé publique. Ce "
    "carambolage se joue sur quatre axes : thématiques, compétences, métiers, missions."))
slides.append(s)

s = Slide(center=True)
s.add_content([
    f'<blockquote style="font-size:90%;width:1100px;">La géographie, ça sert, d\'abord, '
    f'à faire la guerre</blockquote>'
    f'<div class="fragment">'
    f'<blockquote style="font-size:90%;width:1100px;">La géographie, '
    f'ça sauve aussi des <b style="color:{ROUGE}">vies</b></blockquote>'
    f'<div style="display:flex;gap:24px;justify-content:center;margin-top:18px;">'
    + "".join(f'<img src="{encode_image_to_data_uri(img(os.path.join("ra2025", f)))}" '
              f'style="width:520px;height:340px;object-fit:cover;border-radius:8px;margin:0;">'
              for f in ["don_sang.jpg", "soins.jpg"])
    + '</div></div>'
], columns=[12])
slides.append(s)

s.add_notes(markdown(
    "Je paraphrasais déjà Lacoste à la fin de ma thèse : si la géographie, ça sert, "
    "d'abord, à faire la guerre, elle sert aussi à faire la greffe et à sauver des vies. "
    "A l'EFS, elle sert à organiser la collecte, pour que chaque patient reçoive le "
    "produit dont il a besoin."))

slides.append(page_titre(
    "Merci de votre attention",
    "Questions et échanges",
    "Florian Bayer<br>Direction Collecte et Production nationale"))


# ===========================================================================
# EXPORT HTML
# ===========================================================================

presentation.slides = []
presentation.add_slide(slides)
presentation.save_html(OUT, theme="custom", custom_theme=THEME)

_VIDEO_KEY_JS = """
<script>
(function () {
  document.addEventListener('keydown', function (e) {
    if (e.key !== 'a' && e.key !== 'A') return;
    var s = (window.Reveal && Reveal.getCurrentSlide) ? Reveal.getCurrentSlide() : null;
    var v = (s || document).querySelector('video');
    if (!v) return;
    e.preventDefault(); e.stopImmediatePropagation();
    if (v.paused) { v.play(); } else { v.pause(); }
  }, true);
})();
</script>
"""
with open(OUT, encoding="utf-8") as fh:
    html = fh.read()
with open(OUT, "w", encoding="utf-8") as fh:
    fh.write(html.replace("</body>", _VIDEO_KEY_JS + "</body>", 1))

print(f"Présentation générée : {OUT} ({len(slides)} diapos)")
