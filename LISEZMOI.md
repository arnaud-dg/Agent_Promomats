# Démo « Contrôle des métadonnées PromoMats »

Interface Streamlit de démonstration, en lecture seule. Un bouton « Lancer l'analyse » enchaîne, pour chacun des trois supports réels du dossier `supports/` : lecture OCR par Mistral, extraction structurée par Mistral, puis contrôles déterministes contre l'export PromoMats simulé et le référentiel figé.
## Lancement

1. Copier `.env.example` en `.env` et y renseigner `MISTRAL_API_KEY`. Le `.env` ne doit jamais être partagé ni versionné (il est exclu par `.gitignore`).
2. Double-cliquer sur `Lancer_demo.bat`. Au premier lancement, il crée un environnement `.venv` et installe les dépendances de `requirements.txt`.
3. Le navigateur s'ouvre sur http://localhost:8501. Cliquer sur « Lancer l'analyse ».

Sans le .bat : `pip install -r requirements.txt` puis `streamlit run app.py`.

Sur Streamlit Community Cloud : fichier principal `app.py`, et la clé dans les secrets de l'app (Settings, puis Secrets) :

```toml
MISTRAL_API_KEY = "..."
```

## Où intervient l'IA

Mistral, et seulement Mistral, à deux endroits : `mistral-ocr-latest` pour lire les PDF, et le modèle de chat défini dans `MISTRAL_MODEL` (par défaut `mistral-medium-latest`, température 0, graine fixe, sortie imposée par un schéma JSON strict) pour extraire les informations lues. La consigne est versionnée dans `prompts/prompt_extraction_v1.yaml` et `prompts/prompt_extraction_v2.yaml`, la version active est choisie par `PROMPT_VERSION` dans le `.env` (v2 par défaut), et le nom du fichier et son empreinte SHA-256 sont enregistrés avec chaque extraction. Principe de la v2 : le modèle lit et recopie, le code interprète et calcule. Elle explique notamment le format du visa ANSM, pour éviter que le modèle le confonde avec un numéro de lot.

Chaque valeur extraite est accompagnée d'une citation. L'application vérifie que cette citation existe vraiment dans le texte OCR (colonne « Ancrage » de l'onglet « Affichage Extraction ») ; une valeur non retrouvée passe en « À vérifier ».

Tous les contrôles sont des règles Python dans `moteur.py`, fonction `controler` :

| Famille | Contrôle |
|---|---|
| Complétude | Champs obligatoires renseignés dans l'export |
| Cohérence | Visa, code document et produit : export comparé au support ; CIS du visa comparé aux spécialités déclarées ; laboratoire exploitant comparé au titulaire |
| Actualité | Statut de l'AMM, taux de remboursement, prix (hors honoraire), validité estimée du visa, date d'expiration PromoMats, version du RCP, population de l'indication |

Statuts affichés : Écart (anomalie certaine), Alerte (à apprécier), À vérifier (information manquante ou non ancrée), Piège évité (une règle naïve aurait levé une fausse alerte), Conforme.

## Données

`donnees/export_promomats_demo.json` : export PromoMats simulé pour les trois supports. Erreurs volontaires : canal vide (MenQuadfi), date d'expiration au-delà du visa et mention « non remboursé » obsolète (Beyfortus), visa saisi avec deux chiffres du CIS inversés et taux 30 % obsolète (Abrysvo).

`donnees/referentiel_fige.json` : valeurs relevées sur la BDPM (pages mises à jour le 30/11/2026), plus l'extension d'indication MenQuadfi (RCP du 24/07/2026). À rafraîchir avant chaque session.

La validité du visa est une estimation : fin du mois de dépôt, plus deux mois d'instruction ANSM, plus deux ans. Pour une démo reproductible, fixer `DATE_REFERENCE` dans le `.env`.

## Résultats attendus (test du 05/12/2026)

Chaîne testée avec les vrais PDF, réponses Mistral simulées à partir du texte des PDF : 7 écarts, 3 alertes, 4 pièges évités, 19 conformes. Un vrai passage avec Mistral peut différer légèrement ; c'est l'occasion d'en discuter avec les participants.

## Rejeu

Chaque analyse est enregistrée dans `resultats/` (OCR, extraction, contrôles). Le bouton « Historique des analyses » réaffiche le dernier passage sans appel à l'API : utile si le réseau de la salle est capricieux. Le dire aux participants.

## Limites à annoncer

Export PromoMats simulé, référentiel figé, aucune écriture dans Veeva. Les mentions présentes uniquement dans des visuels peuvent échapper à l'OCR. Les PDF sont réservés aux professionnels de santé : usage limité à la formation, pas de redistribution.
