"""
Démo « Contrôle des métadonnées PromoMats » - DATA BOOST
Interface Streamlit. La logique (Mistral + contrôles déterministes) est dans moteur.py.

Lancement : streamlit run app.py
"""

import os
from html import escape

import streamlit as st

st.set_page_config(page_title="Contrôle des métadonnées PromoMats · DATA BOOST", layout="wide")

# Secrets Streamlit (Cloud) exposés au moteur comme variables d'environnement, avant son import
try:
    for cle, valeur in st.secrets.items():
        if isinstance(valeur, str):
            os.environ.setdefault(cle, valeur)
except Exception:  # pas de secrets.toml en local : le .env suffit
    pass

import moteur as m  # noqa: E402

LIB = {"ecart": "Écart", "alerte": "Alerte", "a_verifier": "À vérifier", "piege": "Piège évité", "conforme": "Conforme"}
LIBP = {"ecart": "Écarts", "alerte": "Alertes", "a_verifier": "À vérifier", "piege": "Pièges évités", "conforme": "Conformes"}
ORDRE = ["ecart", "alerte", "a_verifier", "piege", "conforme"]
ETAPES = [("ocr", "Lecture OCR (Mistral)"), ("extraction", "Extraction de données (Mistral)"),
          ("controles", "Couche de contrôles")]
FAMILLES = ["Complétude", "Cohérence", "Actualité"]

st.html("""<style>
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&family=IBM+Plex+Sans:wght@400;500;600&display=swap');
:root { --ink:#253246; --ink-2:#5B6780; --ink-3:#8A94A8; --line:#E1E5EE; --paper:#FFFFFF; --ground:#F6F7FA;
  --blue:#4169E1; --blue-soft:#EBF1FD; --title:#00347A; --grey-soft:#F0F0F0;
  --ok:#1F9D6B; --ok-soft:#E3F4EC; --warn-soft:#FBF5E0; --ko:#E14169; --ko-soft:#FBE6EB;
  --sans:"IBM Plex Sans","Segoe UI",system-ui,sans-serif; --mono:"IBM Plex Mono",Consolas,"Courier New",monospace; }
.db { font-family:var(--sans); color:var(--ink); }
.db h1 { font-weight:600; color:var(--title); letter-spacing:-0.01em; line-height:1.1; margin:0; font-size:clamp(24px,2.6vw,34px); padding:0; }
.db .mono { font-family:var(--mono); }
.db .surtitre { font-size:11px; font-weight:600; letter-spacing:.12em; text-transform:uppercase; color:var(--blue); margin-bottom:6px; }
.db .sous { color:var(--ink-2); margin-top:6px; font-size:14px; }
.db .chips { display:flex; gap:8px; flex-wrap:wrap; justify-content:flex-end; }
.db .chip { font-size:12.5px; padding:5px 10px; border-radius:999px; background:var(--paper); border:1px solid var(--line); color:var(--ink-2); }
.db .meta-analyse { display:flex; flex-wrap:wrap; gap:6px 24px; font-size:12.5px; color:var(--ink-2); padding-bottom:14px; border-bottom:1px solid var(--line); }
.db .meta { display:grid; grid-template-columns:repeat(auto-fit,minmax(220px,1fr)); gap:4px 16px; font-size:12.5px; color:var(--ink-2); }
.db .meta-analyse span, .db .meta span { color:var(--ink); }
.db .kpis { display:grid; grid-template-columns:repeat(5,1fr); gap:12px; }
.db .kpi { padding:14px 16px; background:var(--paper); border:1px solid var(--line); border-radius:16px; box-shadow:0 6px 24px rgba(37,50,70,.06); }
.db .kpi .n { font-size:30px; font-weight:600; font-variant-numeric:tabular-nums; line-height:1.1; }
.db .kpi .l { font-size:13px; color:var(--ink-2); }
.db .kpi.ecart .n { color:var(--ko); } .db .kpi.alerte .n { color:#A8860F; } .db .kpi.a_verifier .n { color:var(--ink-2); }
.db .kpi.piege .n { color:var(--blue); } .db .kpi.conforme .n { color:var(--ok); }
.db .famille { font-size:11px; font-weight:600; letter-spacing:.12em; text-transform:uppercase; color:var(--blue); background:var(--blue-soft); padding:6px 10px; border-radius:8px; margin:12px 0 4px; }
.db table { width:100%; border-collapse:collapse; table-layout:fixed; font-size:13px; }
.db th { text-align:left; font-size:11.5px; font-weight:500; color:var(--ink-3); padding:6px 8px; border-bottom:1px solid var(--line); }
.db td { padding:9px 8px; vertical-align:top; border:none; }
.db tr.ctrl-l td { border-top:1px solid var(--line); }
.db tr.famille-l td { padding:0; }
.db td.nomc { font-weight:600; }
.db td.v { font-family:var(--mono); font-size:12px; overflow-wrap:anywhere; }
.db td.v.vide { color:var(--ink-3); }
.db .pg { color:var(--blue); font-family:var(--sans); font-size:11px; margin-left:4px; white-space:nowrap; }
.db .b { display:inline-flex; align-items:center; gap:6px; white-space:nowrap; font-size:11.5px; padding:2px 9px; border-radius:999px; }
.db .b::before { content:""; width:8px; height:8px; border-radius:50%; background:currentColor; }
.db .b.ecart { background:var(--ko-soft); color:#A52448; } .db .b.alerte { background:var(--warn-soft); color:#8A6D08; }
.db .b.a_verifier { background:var(--grey-soft); color:var(--ink-2); } .db .b.piege { background:var(--blue-soft); color:var(--blue); }
.db .b.conforme { background:var(--ok-soft); color:#156E4B; }
.db .page-ocr { margin-bottom:18px; }
.db .page-ocr .num { font-size:11px; font-weight:600; letter-spacing:.12em; text-transform:uppercase; color:var(--blue); margin-bottom:6px; }
.db .page-ocr pre { margin:0; white-space:pre-wrap; overflow-wrap:anywhere; font-family:var(--mono); font-size:12px; color:var(--ink); background:none; }
.db.lecture table { font-size:12px; }
.db.lecture td, .db.lecture th { border-bottom:1px solid var(--line); padding:6px 7px; overflow-wrap:break-word; }
.db .leg { font-size:12.5px; color:var(--ink-2); margin-bottom:8px; }
.db .cit { font-family:var(--mono); color:var(--ink-2); }
.db .ancre-ok { color:var(--ok); } .db .ancre-ko { color:var(--ko); }
.db.pied { margin-top:26px; text-align:center; font-size:11.5px; color:var(--ink-3); }
.db.pied .mot { font-weight:600; color:var(--blue); font-size:14px; letter-spacing:.02em; }
</style>""")


def e(t):
    return escape("" if t is None else str(t))


def fr(iso):
    if not iso:
        return "?"
    a, mo, j = iso[:10].split("-")
    return f"{j}/{mo}/{a}"


SUPPORTS = m.export_supports()
REF = m.referentiel()
CLE = bool(m.MISTRAL_API_KEY)
if "resultats" not in st.session_state:
    st.session_state.resultats = {}

# ---------------------------------------------------------------- en-tête
gauche, droite = st.columns([3, 2], vertical_alignment="top")
with gauche:
    st.html('<div class="db"><div class="surtitre">DATA BOOST · cas pratique promotion</div>'
            '<h1>Contrôle des métadonnées PromoMats</h1>'
            '<div class="sous">Données sources : 3 supports promotionnels réels, 1 export PromoMats simulé '
            '(avec des erreurs volontaires), 1 référentiel BDPM figé/daté.</div></div>')
with droite:
    b1, b2 = st.columns(2)
    lancer = b1.button("Lancer l'analyse", type="primary", use_container_width=True)
    historique = b2.button("Historique des analyses", use_container_width=True,
                           disabled=not any(m.fichier_resultat(s["ID_Document"], "controles").exists() for s in SUPPORTS))
    st.html(f'<div class="db chips"><span class="chip">Modèles : {e(m.MISTRAL_OCR_MODEL)} · {e(m.MISTRAL_MODEL)}</span>'
            f'<span class="chip">Référentiel figé au {fr(REF.get("date_releve"))} · '
            f'contrôle au {fr(m.aujourd_hui().isoformat())}</span></div>')

if not CLE:
    st.warning("Clé Mistral absente : renseignez MISTRAL_API_KEY dans le fichier .env (local) "
               "ou dans les secrets de l'app (Streamlit Cloud). L'historique reste consultable.")


def pied():
    st.html('<div class="db pied"><div class="mot">{ DATA BOOST }</div>Démo de formation. Supports promotionnels réels et '
            "publics, réservés aux professionnels de santé ; export PromoMats simulé ; référentiel figé à la date indiquée. "
            "Ne se substitue ni à la revue MLR ni aux textes officiels.<br>"
            "© 2026 DATA BOOST · CC BY-NC-ND 4.0 · v1.0 - 05-déc-2026</div>")


# ---------------------------------------------------------------- traitement
def traiter():
    resultats, total, fait = {}, len(SUPPORTS) * len(ETAPES), 0
    barre = st.progress(0.0, text=f"0/{len(SUPPORTS)} documents traités")
    for col, s in zip(st.columns(len(SUPPORTS)), SUPPORTS):
        id_doc = s["ID_Document"]
        with col, st.status(f"{s['Produit_Principal']} · {id_doc}", expanded=True) as statut:
            etape = "ocr"
            try:
                o = m.etape_ocr(id_doc)
                st.write(f"✓ {ETAPES[0][1]} : {o['pages']} p. · {o['duree']} s")
                fait += 1
                barre.progress(fait / total)
                etape = "extraction"
                x = m.etape_extraction(id_doc)
                st.write(f"✓ {ETAPES[1][1]} : {x['ancres']}/{x['champs']} ancrés · {x['duree']} s")
                fait += 1
                barre.progress(fait / total)
                etape = "controles"
                resultats[id_doc] = m.etape_controles(id_doc)
                st.write(f"✓ {ETAPES[2][1]} : {len(resultats[id_doc]['lignes'])} contrôles")
                fait += 1
                statut.update(state="complete", expanded=False)
            except Exception as err:
                st.write(f"! {dict(ETAPES)[etape]} : {err}")
                statut.update(state="error")
        barre.progress(fait / total, text=f"{list(SUPPORTS).index(s) + 1}/{len(SUPPORTS)} documents traités")
    barre.progress(1.0)
    return resultats


if lancer:
    st.session_state.resultats = traiter()
if historique:
    st.session_state.resultats = {s["ID_Document"]: r for s in SUPPORTS
                                  if (r := m.charger_resultat(s["ID_Document"], "controles"))}

R_TOUS = st.session_state.resultats
if not R_TOUS:
    pied()
    st.stop()


# ---------------------------------------------------------------- affichage
def meta_analyse(ids):
    ext = [R_TOUS[i].get("extraction") or {} for i in ids]
    horo = max((x.get("horodatage") or "" for x in ext), default="")
    p = next((x["prompt"] for x in ext if x.get("prompt")), None)
    modeles = " · ".join(dict.fromkeys([m.MISTRAL_OCR_MODEL] + [x.get("modele") for x in ext if x.get("modele")]))
    items = [
        ("Analyse du", f"{fr(horo)} à {horo[11:16]}" if horo else "?"),
        ("Documents analysés", f"{len(ids)}/{len(SUPPORTS)}"),
        ("Modèles", modeles),
        ("Prompt", f"{p['fichier']} (v{p['version']}, SHA-256 {p['sha256'][:12]}…)" if p else "non tracé"),
        ("Référentiel figé au", fr(REF.get("date_releve"))),
        ("Contrôle au", fr(R_TOUS[ids[0]].get("date_controle"))),
    ]
    return '<div class="db meta-analyse">' + "".join(f"<div>{k} : <span>{e(v)}</span></div>" for k, v in items) + "</div>"


def cellule(v, p=None):
    vide = v is None or v == ""
    lien = f'<span class="pg">p. {e(p)}</span>' if p else ""
    return f'<td class="v{" vide" if vide else ""}">{"-" if vide else e(v)}{lien}</td>'


def tableau_controles(lignes):
    h = ('<div class="db"><table><colgroup><col style="width:19%"><col style="width:22%"><col style="width:22%">'
         '<col style="width:22%"><col style="width:15%"></colgroup><thead><tr><th>Contrôle</th><th>Export PromoMats</th>'
         '<th>Lu dans le support</th><th>Référentiel</th><th>Conformité</th></tr></thead><tbody>')
    for f in FAMILLES:
        ls = sorted((l for l in lignes if l["famille"] == f), key=lambda l: ORDRE.index(l["statut"]))
        if not ls:
            continue
        h += f'<tr class="famille-l"><td colspan="5"><div class="famille">{f}</div></td></tr>'
        h += "".join(f'<tr class="ctrl-l"><td class="nomc">{e(l["controle"])}</td>{cellule(l["export"])}'
                     f'{cellule(l["support"], l["page"])}{cellule(l["referentiel"])}'
                     f'<td><span class="b {l["statut"]}">{LIB[l["statut"]]}</span></td></tr>' for l in ls)
    return h + "</tbody></table></div>"


def lecture(ext):
    ex, a = ext.get("extraction") or {}, ext.get("ancrage") or {}
    rows = ""
    for k, v in ex.items():
        if not isinstance(v, dict):
            continue
        anc = ('<span class="ancre-ok">✓ retrouvée</span>' if a.get(k) is True
               else '<span class="ancre-ko">✗ introuvable</span>' if a.get(k) is False else "-")
        rows += (f'<tr><td>{e(k.replace("_", " "))}</td><td class="mono">{e(v.get("valeur") or "-")}</td>'
                 f'<td>{"p. " + e(v["page"]) if v.get("page") else "-"}</td>'
                 f'<td class="cit">{e(v.get("citation"))}</td><td>{anc}</td></tr>')
    return (f'<div class="db lecture"><div class="leg">Lu par {e(ext.get("modele"))}, le '
            f'{e((ext.get("horodatage") or "").replace("T", " à "))}</div>'
            '<table><colgroup><col style="width:18%"><col style="width:22%"><col style="width:8%">'
            '<col style="width:39%"><col style="width:13%"></colgroup>'
            f'<tr><th>Champ</th><th>Valeur</th><th>Page</th><th>Citation</th><th>Ancrage</th></tr>{rows}</table></div>')


ids = [s["ID_Document"] for s in SUPPORTS if s["ID_Document"] in R_TOUS]
produits = {s["ID_Document"]: s["Produit_Principal"] for s in SUPPORTS}

with st.container(border=True):
    st.html(meta_analyse(ids))
    actif = st.selectbox("Document", ids, format_func=lambda i: f"{produits[i]} · {i}")
    R = R_TOUS[actif]
    s = R["support"]
    st.html(f'<div class="db meta"><div>Titre : <span>{e(s.get("Titre_Support"))}</span></div>'
            f'<div>Statut PromoMats : <span>{e(s.get("Statut"))}</span></div>'
            f'<div>Visa (export) : <span class="mono">{e(s.get("Numero_Visa"))}</span></div>'
            f'<div>Audience : <span>{e(s.get("Audience"))}</span></div>'
            f'<div>Expiration : <span>{e(s.get("Date_Expiration"))}</span></div></div>')

    toutes = [l for i in ids for l in R_TOUS[i]["lignes"]]
    st.html('<div class="db kpis">' + "".join(
        f'<div class="kpi {k}"><div class="n">{sum(l["statut"] == k for l in toutes)}</div><div class="l">{LIBP[k]}</div></div>'
        for k in ORDRE) + "</div>")

    vue, panneau = st.columns([1, 1.3])
    with vue:
        t_pdf, t_ocr, t_ext = st.tabs(["Affichage pdf", "Affichage OCR", "Affichage Extraction"])
        with t_pdf:
            chemin = m.DOSSIER_SUPPORTS / s["Fichier"]
            if chemin.exists():
                st.caption(f"Support {actif} · les numéros de page cités renvoient à ce PDF")
                st.pdf(str(chemin), height=800, key=f"pdf-{actif}")
            else:
                st.error(f"PDF introuvable : {chemin.name}")
        with t_ocr, st.container(height=800):
            pages = m.charger_resultat(actif, "ocr")
            if pages:
                st.html('<div class="db">' + "".join(
                    f'<div class="page-ocr"><div class="num">Page {p["page"]}</div><pre>{e(p["markdown"])}</pre></div>'
                    for p in pages) + "</div>")
            else:
                st.info("Aucun texte OCR enregistré pour ce support.")
        with t_ext, st.container(height=800):
            st.html(lecture(R.get("extraction") or {}))
    with panneau:
        st.html(tableau_controles(R["lignes"]))

pied()
