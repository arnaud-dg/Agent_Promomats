"""
Démo « Contrôle des métadonnées PromoMats » - DATA BOOST
=========================================================
Lecture seule : l'agent lit le support (PDF), le compare à l'export PromoMats
simulé et au référentiel figé, puis affiche le résultat de chaque contrôle.

L'IA (Mistral) intervient à deux endroits seulement :
  1. OCR du PDF (mistral-ocr)
  2. extraction structurée des informations lues (modèle de chat, sortie JSON)
Tous les contrôles sont déterministes et codés ci-dessous.

Lancement : python app.py  puis  http://127.0.0.1:5055
Secrets : fichier .env (voir .env.example), jamais versionné.
"""

import base64
import calendar
import hashlib
import json
import os
import re
import time
import unicodedata
import webbrowser
from datetime import date, datetime
from pathlib import Path
from threading import Timer

import requests
import yaml
from dotenv import load_dotenv
from flask import Flask, abort, jsonify, send_file, send_from_directory

# ---------------------------------------------------------------- configuration
BASE = Path(__file__).resolve().parent
load_dotenv(BASE / ".env")

MISTRAL_API_KEY = os.getenv("MISTRAL_API_KEY", "")
MISTRAL_MODEL = os.getenv("MISTRAL_MODEL", "mistral-medium-latest")
MISTRAL_OCR_MODEL = os.getenv("MISTRAL_OCR_MODEL", "mistral-ocr-latest")
MISTRAL_URL = os.getenv("MISTRAL_BASE_URL", "https://api.mistral.ai/v1")
DOSSIER_SUPPORTS = Path(os.getenv("DOSSIER_SUPPORTS", str(BASE.parent)))
DATE_REFERENCE = os.getenv("DATE_REFERENCE", "")  # AAAA-MM-JJ, vide = date du jour
PORT = int(os.getenv("PORT", "5055"))
PROMPT_VERSION = os.getenv("PROMPT_VERSION", "v2")  # fichier prompts/prompt_extraction_<version>.yaml

DONNEES = BASE / "donnees"
RESULTATS = BASE / "resultats"
RESULTATS.mkdir(exist_ok=True)

app = Flask(__name__, static_folder=None)


def charger_json(chemin):
    return json.loads(Path(chemin).read_text(encoding="utf-8"))


def export_supports():
    return charger_json(DONNEES / "export_promomats_demo.json")["supports"]


def referentiel():
    return charger_json(DONNEES / "referentiel_fige.json")


def support_par_id(id_doc):
    for s in export_supports():
        if s["ID_Document"] == id_doc:
            return s
    abort(404, f"Support inconnu : {id_doc}")


def aujourd_hui():
    if DATE_REFERENCE:
        return datetime.strptime(DATE_REFERENCE, "%Y-%m-%d").date()
    return date.today()


# ---------------------------------------------------------------- appels Mistral
def entetes():
    if not MISTRAL_API_KEY:
        raise RuntimeError("MISTRAL_API_KEY absente : créez le fichier .env à partir de .env.example")
    return {"Authorization": f"Bearer {MISTRAL_API_KEY}", "Content-Type": "application/json"}


def appel_mistral(chemin_api, corps, timeout=180, essais=3):
    """POST vers l'API Mistral avec reprise simple sur 429 et 5xx."""
    for essai in range(1, essais + 1):
        r = requests.post(f"{MISTRAL_URL}{chemin_api}", headers=entetes(), json=corps, timeout=timeout)
        if r.status_code == 200:
            return r.json()
        if r.status_code in (429, 500, 502, 503) and essai < essais:
            time.sleep(4 * essai)
            continue
        raise RuntimeError(f"Mistral {chemin_api} : HTTP {r.status_code} {r.text[:300]}")


def ocr_mistral(chemin_pdf):
    b64 = base64.b64encode(Path(chemin_pdf).read_bytes()).decode("ascii")
    corps = {
        "model": MISTRAL_OCR_MODEL,
        "document": {"type": "document_url", "document_url": f"data:application/pdf;base64,{b64}"},
        "include_image_base64": False,
    }
    rep = appel_mistral("/ocr", corps, timeout=300)
    # pages renumérotées à partir de 1 pour l'affichage
    return [{"page": p["index"] + 1, "markdown": p.get("markdown", "")} for p in rep.get("pages", [])]


def charger_yaml(chemin):
    return yaml.safe_load(Path(chemin).read_text(encoding="utf-8"))


def prompt_extraction():
    """Prompt de la version choisie dans le .env, avec sa trace (fichier, version, SHA-256)."""
    chemin = BASE / "prompts" / f"prompt_extraction_{PROMPT_VERSION}.yaml"
    contenu = chemin.read_bytes()
    p = yaml.safe_load(contenu.decode("utf-8"))
    return p["prompt"], {"fichier": chemin.name, "version": p.get("version"),
                         "sha256": hashlib.sha256(contenu).hexdigest()}


def controles_actifs():
    """Libellés des contrôles marqués actifs dans controles.yaml."""
    return {c["libelle"] for c in charger_yaml(BASE / "controles.yaml")["controles"] if c.get("actif")}


# Schéma imposé à la sortie du modèle (mode strict de l'API Mistral)
TEXTE_OU_NUL = {"type": ["string", "null"]}
PAGE_OU_NUL = {"type": ["integer", "null"]}
CHAMP = {"type": "object", "additionalProperties": False,
         "required": ["statut", "valeur", "page", "citation", "autres_occurrences"],
         "properties": {
             "statut": {"type": "string", "enum": ["trouve", "absent", "ambigu"]},
             "valeur": TEXTE_OU_NUL,
             "page": PAGE_OU_NUL,
             "citation": TEXTE_OU_NUL,
             "autres_occurrences": {"type": "array", "items": {
                 "type": "object", "additionalProperties": False,
                 "required": ["valeur", "page", "citation"],
                 "properties": {"valeur": TEXTE_OU_NUL, "page": PAGE_OU_NUL, "citation": TEXTE_OU_NUL}}}}}
CHAMPS_SIMPLES = ["code_document", "numero_visa", "date_document", "cible", "taux_remboursement",
                  "prix_public", "agrement_collectivites", "age_minimum_indication", "exploitant"]
SCHEMA = {"type": "object", "additionalProperties": False,
          "required": CHAMPS_SIMPLES + ["produits", "limites_lecture"],
          "properties": {
              **{k: CHAMP for k in CHAMPS_SIMPLES},
              "produits": {"type": "array", "items": {
                  "type": "object", "additionalProperties": False,
                  "required": ["nom", "role", "dosage_forme", "page"],
                  "properties": {"nom": TEXTE_OU_NUL, "role": {"type": "string", "enum": ["promu", "cite"]},
                                 "dosage_forme": TEXTE_OU_NUL, "page": PAGE_OU_NUL}}},
              "limites_lecture": {"type": "array", "items": {"type": "string"}}}}


def extraction_mistral(texte, produit):
    consigne, trace = prompt_extraction()
    corps = {
        "model": MISTRAL_MODEL,
        "temperature": 0,
        "random_seed": 42,
        "response_format": {"type": "json_schema",
                            "json_schema": {"name": "extraction_support", "schema": SCHEMA, "strict": True}},
        "messages": [
            {"role": "system", "content": consigne},
            {"role": "user", "content": f"Produit à traiter : {produit}\n\n<support>\n{texte}\n</support>"},
        ],
    }
    rep = appel_mistral("/chat/completions", corps)
    contenu = rep["choices"][0]["message"]["content"]
    return json.loads(contenu), rep.get("usage", {}), trace


# ---------------------------------------------------------------- outils
def normaliser(txt):
    """Minuscules, sans accents, espaces réduits : pour l'ancrage des citations."""
    if txt is None:
        return ""
    txt = unicodedata.normalize("NFKD", str(txt))
    txt = "".join(c for c in txt if not unicodedata.combining(c))
    txt = re.sub(r"[*_`#>|]", " ", txt)  # balises markdown de l'OCR
    return re.sub(r"\s+", " ", txt).strip().lower()


def normaliser_visa(v):
    return re.sub(r"\s+", "", v or "").upper()


def lire_taux(txt):
    """'65 %' -> 65 ; 'non remboursé' -> 0 ; sinon None."""
    if txt is None:
        return None
    t = normaliser(txt)
    if "non rembours" in t:
        return 0
    m = re.search(r"(\d{2,3})\s*%", t)
    return int(m.group(1)) if m else None


def lire_prix(txt):
    if txt in (None, ""):
        return None
    if isinstance(txt, (int, float)):
        return float(txt)
    m = re.search(r"(\d+(?:[.,]\d+)?)", str(txt))
    return float(m.group(1).replace(",", ".")) if m else None


RE_VISA = re.compile(r"(\d{2})/(\d{2})/(\d{7,8})/(PM|GP)/(\d{3})(/F\d{2})?")


def visa_canonique(visa):
    """Partie normalisée du visa (sans mention de version type « V1 »), ou None."""
    m = RE_VISA.search(normaliser_visa(visa))
    return m.group(0) if m else None


def decoder_visa(visa):
    """Retourne (date_depot, cis, type) ou None si le format n'est pas reconnu."""
    m = RE_VISA.search(normaliser_visa(visa))
    if not m:
        return None
    annee, mois = 2000 + int(m.group(1)), int(m.group(2))
    return date(annee, mois, 1), m.group(3), m.group(4)


def fin_validite_visa(date_depot):
    """Estimation : fin du mois de dépôt + 2 mois d'instruction ANSM + 2 ans de validité."""
    mois = date_depot.month + 2
    annee = date_depot.year + 2 + (mois - 1) // 12
    mois = (mois - 1) % 12 + 1
    return date(annee, mois, calendar.monthrange(annee, mois)[1])


def ancrage(champ, pages):
    """Vérifie que la citation donnée par le modèle existe vraiment dans le texte OCR."""
    if not isinstance(champ, dict) or not champ.get("citation"):
        return None
    cit = normaliser(champ["citation"])
    if not cit:
        return None
    textes = {p["page"]: normaliser(p["markdown"]) for p in pages}
    page = champ.get("page")
    if page in textes and cit in textes[page]:
        return True
    return any(cit in t for t in textes.values())


def age_en_mois(txt):
    """'à partir de 6 semaines' -> 1.5 ; 'de la naissance' -> 0 ; '2 ans' -> 24 ; sinon None."""
    t = normaliser(txt)
    if not t:
        return None
    if "naissance" in t:
        return 0.0
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(semaine|mois|an)", t)
    if not m:
        return None
    n = float(m.group(1).replace(",", "."))
    return {"semaine": n / 4, "mois": n, "an": n * 12}[m.group(2)]  # convention du référentiel : 6 semaines = 1.5


def val(champ):
    return champ.get("valeur") if isinstance(champ, dict) else None


def page(champ):
    return champ.get("page") if isinstance(champ, dict) else None


def euros(x):
    return f"{x:,.2f} €".replace(",", " ").replace(".", ",")


def duree_mois(m):
    m = float(m)
    if m < 2:
        return f"{round(m * 52 / 12)} semaines"
    return f"{m:g} mois" if m < 24 else f"{m / 12:g} ans"


def ligne(famille, controle, export, support, ref, statut, explication, page_support=None, champ=None):
    """champ : valeur lue par le modèle ; si elle est ambiguë, le relecteur tranche."""
    if isinstance(champ, dict) and champ.get("statut") == "ambigu":
        occ = [champ] + (champ.get("autres_occurrences") or [])
        liste = " ; ".join(f"« {o.get('valeur')} » (p. {o.get('page') or '?'})" for o in occ)
        statut, explication = "a_verifier", f"Plusieurs valeurs différentes lues dans le support : {liste}. Au relecteur de trancher."
    return {
        "famille": famille, "controle": controle,
        "export": export, "support": support, "referentiel": ref,
        "page": page_support, "statut": statut, "explication": explication,
    }


# ---------------------------------------------------------------- contrôles déterministes
CHAMPS_OBLIGATOIRES = ["Titre_Support", "Type_Support", "Produit_Principal", "CIS_Produits", "Pays",
                       "Audience", "Canal", "Statut", "Date_Approbation", "Date_Expiration",
                       "Numero_Visa", "Date_RCP_Reference"]


def controler(support, extraction, pages):
    ref = referentiel()["specialites"]
    jour = aujourd_hui()
    lignes = []

    # --- 1. Complétude de l'export
    manquants = [c for c in CHAMPS_OBLIGATOIRES if not support.get(c)]
    lignes.append(ligne(
        "Complétude", "Champs obligatoires de l'export",
        f"{len(CHAMPS_OBLIGATOIRES) - len(manquants)}/{len(CHAMPS_OBLIGATOIRES)} renseignés", None, None,
        "alerte" if manquants else "conforme",
        ("Champ(s) vide(s) : " + ", ".join(manquants)) if manquants else "Tous les champs obligatoires sont renseignés."))

    # --- 2. Cohérence export / support lu
    visa_lu = val(extraction.get("numero_visa"))
    visa_ex = support.get("Numero_Visa")
    ancre_visa = ancrage(extraction.get("numero_visa"), pages)
    if not visa_lu:
        st, ex = "a_verifier", "Aucun numéro de visa trouvé dans le support : vérification visuelle nécessaire."
    elif visa_canonique(visa_lu) and visa_canonique(visa_lu) == visa_canonique(visa_ex):
        st, ex = "conforme", "Le numéro de visa de l'export est identique à celui imprimé sur le support."
    else:
        st, ex = "ecart", "Le numéro de visa de l'export diffère de celui imprimé sur le support."
        dec_ex, dec_lu = decoder_visa(visa_ex), decoder_visa(visa_lu)
        if dec_ex and dec_lu and dec_ex[1] != dec_lu[1]:
            inconnu = dec_ex[1] not in referentiel()["specialites"]
            ex += (f" Le CIS saisi dans PromoMats ({dec_ex[1]}) diffère du CIS imprimé ({dec_lu[1]})"
                   + (" et n'existe pas dans le référentiel : erreur de saisie probable." if inconnu else "."))
    if visa_lu and ancre_visa is False:
        st, ex = "a_verifier", "La citation fournie par le modèle n'a pas été retrouvée dans le texte OCR : valeur non ancrée, à vérifier."
    lignes.append(ligne("Cohérence", "Numéro de visa", visa_ex, visa_lu, None, st, ex, page(extraction.get("numero_visa")),
                        extraction.get("numero_visa")))

    code_lu = val(extraction.get("code_document"))
    if not code_lu:
        st, ex = "a_verifier", "Code document non trouvé dans le support."
    elif re.search(rf"(?<![A-Z0-9]){re.escape(normaliser_visa(support['ID_Document']))}(?![A-Z0-9])", normaliser_visa(code_lu)):
        st, ex = "conforme", "Le code imprimé contient l'identifiant du document dans PromoMats."
    else:
        st, ex = "ecart", "Le code imprimé ne correspond pas à l'identifiant du document dans PromoMats."
    lignes.append(ligne("Cohérence", "Code document", support["ID_Document"], code_lu, None, st, ex,
                        page(extraction.get("code_document")), extraction.get("code_document")))

    promus = [p for p in extraction.get("produits", []) if isinstance(p, dict) and p.get("role", "promu") == "promu"]
    noms_lus = [normaliser(p.get("nom")) for p in promus]
    produit_ok = any(normaliser(support["Produit_Principal"]) in n for n in noms_lus)
    lignes.append(ligne(
        "Cohérence", "Produit promu", support["Produit_Principal"],
        ", ".join(p.get("nom") or "" for p in promus) or None, None,
        "conforme" if produit_ok else "ecart",
        "Le produit principal de l'export est bien celui du support." if produit_ok
        else "Le produit principal de l'export n'apparaît pas dans le support."))

    # CIS du visa : piège classique quand le support couvre plusieurs spécialités
    visa_dec = decoder_visa(visa_lu) or decoder_visa(visa_ex)
    cis_export = support.get("CIS_Produits", [])
    if visa_dec:
        cis_visa = visa_dec[1]
        if cis_visa not in ref:
            st, ex = "ecart", f"Le CIS {cis_visa} porté par le visa n'existe pas dans le référentiel."
        elif cis_visa in cis_export and len(cis_export) > 1:
            st, ex = "piege", (f"Le visa ne porte qu'un CIS ({cis_visa}) alors que le support couvre {len(cis_export)} spécialités. "
                               "Conforme à la règle ANSM « un seul CIS même si plusieurs spécialités » : pas d'alerte.")
        elif cis_visa in cis_export:
            st, ex = "conforme", f"Le CIS du visa correspond à la spécialité déclarée ({ref[cis_visa]['denomination'][:60]})."
        else:
            st, ex = "ecart", "Le CIS du visa ne correspond à aucune spécialité déclarée dans l'export."
        lignes.append(ligne("Cohérence", "CIS du visa / spécialités déclarées", ", ".join(cis_export), cis_visa,
                            ref.get(cis_visa, {}).get("denomination"), st, ex))

    # --- 3. Actualité : support et export comparés au référentiel
    cis_principal = cis_export[0] if cis_export else None
    r = ref.get(cis_principal, {})

    lignes.append(ligne(
        "Actualité", "Statut de l'AMM", None, None, r.get("statut_amm"),
        "conforme" if r.get("statut_amm") == "Valide" else "ecart",
        f"AMM {r.get('statut_amm', 'inconnue')} pour le CIS {cis_principal}."))

    taux_lu = lire_taux(val(extraction.get("taux_remboursement")))
    taux_ex = lire_taux(support.get("Taux_Remboursement"))
    taux_ref = lire_taux(r.get("taux_remboursement"))
    if taux_ref is None:
        st, ex = "a_verifier", "Taux de remboursement absent du référentiel figé : vérifier au Journal officiel."
    elif taux_lu is None:
        st, ex = "a_verifier", "Aucune mention de remboursement lue dans le support."
    elif taux_lu == taux_ref:
        st, ex = "conforme", "La mention de remboursement du support est à jour."
    else:
        st = "ecart"
        ex = (f"Le support indique {val(extraction.get('taux_remboursement'))}, le référentiel {r.get('taux_remboursement')}. "
              "Changement de prise en charge depuis la diffusion : support à mettre à jour ou à retirer (cas « listes positives »).")
        if taux_ex is not None and taux_ex != taux_ref:
            ex += " L'export PromoMats reprend la valeur obsolète."
    lignes.append(ligne("Actualité", "Taux de remboursement", support.get("Taux_Remboursement"),
                        val(extraction.get("taux_remboursement")), r.get("taux_remboursement"), st, ex,
                        page(extraction.get("taux_remboursement")), extraction.get("taux_remboursement")))

    prix_lu = lire_prix(val(extraction.get("prix_public")))
    if prix_lu is not None and r.get("prix_hors_honoraire") is not None:
        if abs(prix_lu - r["prix_hors_honoraire"]) < 0.01:
            st = "piege" if r.get("honoraire_dispensation") else "conforme"
            ex = (f"Le référentiel affiche {euros(r['prix_honoraire_compris'])} honoraire compris, soit "
                  f"{euros(r['prix_hors_honoraire'])} + {euros(r['honoraire_dispensation'])} d'honoraire de dispensation. "
                  "Le prix imprimé est hors honoraire : pas d'écart.")
        else:
            st, ex = "ecart", f"Prix imprimé {euros(prix_lu)} différent du prix hors honoraire du référentiel ({euros(r['prix_hors_honoraire'])})."
        lignes.append(ligne("Actualité", "Prix public", support.get("Prix_Public") or None, euros(prix_lu),
                            f"{euros(r['prix_honoraire_compris'])} honoraire compris", st, ex,
                            page(extraction.get("prix_public")), extraction.get("prix_public")))

    if visa_dec:
        fin = fin_validite_visa(visa_dec[0])
        approuve = "approuv" in normaliser(support.get("Statut"))
        if fin < jour and approuve:
            st, ex = "ecart", (f"Visa déposé en {visa_dec[0]:%m/%Y}, validité estimée jusqu'au {fin:%d/%m/%Y}, dépassée, "
                               "alors que le statut PromoMats est « Approuvé pour diffusion ». Retrait ou renouvellement à décider.")
        elif fin < jour:
            st, ex = "conforme", f"Visa échu le {fin:%d/%m/%Y} (estimation), support déjà retiré."
        elif (fin - jour).days < 90:
            st, ex = "alerte", f"Visa à échéance le {fin:%d/%m/%Y} (estimation) : anticiper le renouvellement."
        else:
            st, ex = "conforme", f"Visa valide jusqu'au {fin:%d/%m/%Y} environ (estimation : dépôt + instruction + 2 ans)."
        lignes.append(ligne("Actualité", "Validité du visa", support.get("Statut"), f"dépôt {visa_dec[0]:%m/%Y}",
                            f"fin estimée {fin:%d/%m/%Y}", st, ex))

        try:
            exp = datetime.strptime(support.get("Date_Expiration", ""), "%Y-%m-%d").date()
            if exp > fin:
                st, ex = "ecart", (f"Date d'expiration PromoMats ({exp:%d/%m/%Y}) postérieure à la fin de validité estimée du visa "
                                   f"({fin:%d/%m/%Y}) : le vault laisserait le support en diffusion sans visa.")
            elif exp < jour and approuve:
                st, ex = "ecart", f"Date d'expiration PromoMats dépassée ({exp:%d/%m/%Y}) mais statut toujours « Approuvé pour diffusion »."
            else:
                st, ex = "conforme", "Date d'expiration PromoMats cohérente avec la validité du visa."
            lignes.append(ligne("Actualité", "Date d'expiration PromoMats", support.get("Date_Expiration"), None,
                                f"≤ {fin:%d/%m/%Y}", st, ex))
        except ValueError:
            pass

    if r.get("rcp_en_vigueur"):
        rcp_ex = support.get("Date_RCP_Reference")
        st, ex = "conforme", "RCP de référence à jour."
        if rcp_ex and rcp_ex < r["rcp_en_vigueur"]:
            st = "alerte"
            ex = f"RCP de référence du support ({rcp_ex}) antérieur au RCP en vigueur ({r['rcp_en_vigueur']}). " + " ".join(r.get("evenements", []))
        lignes.append(ligne("Actualité", "Version du RCP de référence", rcp_ex, None, r["rcp_en_vigueur"], st, ex))

    age_lu = extraction.get("age_minimum_indication", {}) or {}
    mois_lu = age_en_mois(age_lu.get("valeur"))
    if r.get("age_minimum_indication_mois") is not None and mois_lu is not None:
        if mois_lu > r["age_minimum_indication_mois"]:
            st, ex = "alerte", (f"Le support indique « {age_lu.get('valeur')} », "
                                f"l'AMM en vigueur couvre désormais dès {duree_mois(r['age_minimum_indication_mois'])}. "
                                "Support incomplet au regard du RCP actuel : revue MLR à décider.")
        else:
            st, ex = "conforme", "Population de l'indication cohérente avec l'AMM en vigueur."
        lignes.append(ligne("Actualité", "Population de l'indication", None, age_lu.get("valeur"),
                            f"dès {duree_mois(r['age_minimum_indication_mois'])}", st, ex, age_lu.get("page"), age_lu))

    exploitant = val(extraction.get("exploitant"))
    if exploitant and r.get("titulaire"):
        if normaliser(r["titulaire"])[:10] in normaliser(exploitant):
            st, ex = "conforme", "Exploitant du support identique au titulaire de l'AMM."
        else:
            st, ex = "piege", ("Le support nomme l'exploitant, la BDPM le titulaire de l'AMM : deux rôles distincts, "
                               "la différence n'est pas une anomalie.")
        lignes.append(ligne("Cohérence", "Laboratoire", None, exploitant, r["titulaire"], st, ex,
                            page(extraction.get("exploitant")), extraction.get("exploitant")))

    actifs = controles_actifs()
    return [l for l in lignes if l["controle"] in actifs]


# ---------------------------------------------------------------- étapes de l'analyse
def fichier_resultat(id_doc, etape):
    return RESULTATS / f"{id_doc}_{etape}.json"


def texte_pour_extraction(support, pages):
    utiles = support.get("Pages_Utiles") or [p["page"] for p in pages]
    return "\n\n".join(f"=== PAGE {p['page']} ===\n{p['markdown']}" for p in pages if p["page"] in utiles)


@app.post("/api/ocr/<id_doc>")
def api_ocr(id_doc):
    s = support_par_id(id_doc)
    chemin = DOSSIER_SUPPORTS / s["Fichier"]
    if not chemin.exists():
        return jsonify(erreur=f"PDF introuvable : {chemin}"), 404
    t0 = time.time()
    pages = ocr_mistral(chemin)
    fichier_resultat(id_doc, "ocr").write_text(json.dumps(pages, ensure_ascii=False, indent=1), encoding="utf-8")
    return jsonify(pages=len(pages), caracteres=sum(len(p["markdown"]) for p in pages), duree=round(time.time() - t0, 1))


@app.post("/api/extraction/<id_doc>")
def api_extraction(id_doc):
    s = support_par_id(id_doc)
    pages = charger_json(fichier_resultat(id_doc, "ocr"))
    t0 = time.time()
    extraction, usage, trace_prompt = extraction_mistral(texte_pour_extraction(s, pages), s["Produit_Principal"])
    ancres = {k: ancrage(v, pages) for k, v in extraction.items() if isinstance(v, dict) and "citation" in v}
    sortie = {"modele": MISTRAL_MODEL, "prompt": trace_prompt,
              "horodatage": datetime.now().isoformat(timespec="seconds"),
              "extraction": extraction, "ancrage": ancres, "usage": usage}
    fichier_resultat(id_doc, "extraction").write_text(json.dumps(sortie, ensure_ascii=False, indent=1), encoding="utf-8")
    nb_ancres = sum(1 for a in ancres.values() if a)
    return jsonify(champs=len(ancres), ancres=nb_ancres, duree=round(time.time() - t0, 1))


@app.post("/api/controles/<id_doc>")
def api_controles(id_doc):
    s = support_par_id(id_doc)
    pages = charger_json(fichier_resultat(id_doc, "ocr"))
    ext = charger_json(fichier_resultat(id_doc, "extraction"))
    lignes = controler(s, ext["extraction"], pages)
    sortie = {"support": s, "lignes": lignes, "extraction": ext, "date_controle": aujourd_hui().isoformat()}
    fichier_resultat(id_doc, "controles").write_text(json.dumps(sortie, ensure_ascii=False, indent=1), encoding="utf-8")
    return jsonify(sortie)


@app.get("/api/ocr/<id_doc>")
def api_ocr_texte(id_doc):
    f = fichier_resultat(id_doc, "ocr")
    if not f.exists():
        return jsonify(erreur="Aucun texte OCR enregistré pour ce support."), 404
    return jsonify(pages=charger_json(f))


@app.get("/api/resultats/<id_doc>")
def api_resultats(id_doc):
    f = fichier_resultat(id_doc, "controles")
    if not f.exists():
        return jsonify(erreur="Aucune analyse enregistrée pour ce support."), 404
    return jsonify(charger_json(f))


@app.get("/api/supports")
def api_supports():
    return jsonify(
        supports=[{"id": s["ID_Document"], "titre": s["Titre_Support"], "produit": s["Produit_Principal"],
                   "page": (s.get("Pages_Utiles") or [1])[0],
                   "analyse_disponible": fichier_resultat(s["ID_Document"], "controles").exists()}
                  for s in export_supports()],
        cle_presente=bool(MISTRAL_API_KEY), modele=MISTRAL_MODEL, modele_ocr=MISTRAL_OCR_MODEL,
        date_referentiel=referentiel().get("date_releve"), date_controle=aujourd_hui().isoformat())


@app.get("/pdf/<id_doc>")
def pdf(id_doc):
    s = support_par_id(id_doc)
    chemin = DOSSIER_SUPPORTS / s["Fichier"]
    if not chemin.exists():
        abort(404)
    return send_file(chemin, mimetype="application/pdf")


@app.get("/")
def accueil():
    return send_from_directory(BASE / "static", "index.html")


@app.errorhandler(Exception)
def erreur(e):
    code = getattr(e, "code", 500)
    return jsonify(erreur=str(getattr(e, "description", e))), code if isinstance(code, int) else 500


if __name__ == "__main__":
    Timer(1.2, lambda: webbrowser.open(f"http://127.0.0.1:{PORT}")).start()
    app.run(host="127.0.0.1", port=PORT, debug=False)
