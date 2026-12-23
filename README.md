# DocScan — Passer du scan à l’échéance

Une facture numérisée devient un rappel d’agenda sans y recopier le nom du client ni le contenu de la pièce.

**Python 3.12 · PySide6 · 14 tests sous Linux** · [Démonstration vidéo](docs/demo.mp4)

![Passer du scan à l’échéance](rappel.png)

## Architecture et arbitrages

Le traitement de lot s’exécute dans un fil Qt dédié. Tesseract lit les scans en français. Le classement réutilise des exemples corrigés et les dates détectées renvoient à leur ligne source.

[`app.py`](app.py) · [`deadlines.py`](deadlines.py) · [`documents.py`](documents.py) · [`local_writer.py`](local_writer.py) · [`privacy.py`](privacy.py)

Le stockage local reste en clair. Les erreurs de reconnaissance et de masquage exigent une relecture. Le calendrier gère les notifications.

## Guide pratique

Bibliothèque de textes locale pour suivre les imports pièce par pièce. Le signal de départ est [Paperless #14562](https://github.com/paperless-ngx/paperless-ngx/issues/14562), un incident de traitement de pièces jointes où des erreurs restaient invisibles. DocScan travaille sur une sélection explicite de fichiers locaux.

![Exemples fictifs](demo.png)

## Lancement

Python 3.12 et Qt pour Python (PySide6 Essentials, édition libre LGPLv3). Remplacer .venv/bin/python par .venv/Scripts/python.exe sous Windows. Installer Tesseract 5 pour les images, Poppler pour les PDF (pdfinfo, pdftotext et pdftoppm) dans le PATH. Sous Debian les paquets sont tesseract-ocr et poppler-utils. Les TXT UTF-8 fonctionnent sans ces outils.

```sh
python -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py --demo
```

Le mode démo charge cinq résultats fictifs en mémoire. Sans --demo, DocScan conserve les chemins, empreintes, textes et corrections dans DocScan.sqlite dans le dossier personnel, sans chiffrement. Utiliser uniquement des fichiers de confiance, des outils à jour et un compte personnel protégé. Aucun transfert réseau après installation. Vider l’index supprime les enregistrements locaux, sans agir sur les copies, sauvegardes ni originaux.

## Parcours

Importer plusieurs fichiers, dont deux copies identiques. Filtrer par état ou rechercher un mot sans tenir compte des accents. Après un échec, corriger la source au même emplacement puis relancer sa lecture. Les doublons reposent sur le contenu binaire exact. Une nouvelle numérisation peut produire une empreinte différente. Corriger le texte et la catégorie puis valider avant de changer de sélection. Exporter le texte en UTF-8.

L’OCR utilise le réseau de neurones français de [Tesseract tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast), fichier fra.traineddata non modifié, objet Git d9e2b2160be0d1ca3b8f1bf2730fae476ef3b4a6 sous licence Apache 2.0 incluse dans models/LICENSE. Le classement propose le voisin de vocabulaire le plus proche parmi cinq exemples et les 100 derniers documents validés. Une ambiguïté donne Autre. Relire le résultat, notamment les dates et montants.

Limites : 10 Mo, 150 000 caractères, 12 pages par PDF. OCR sur les pages contenant moins de 30 caractères extraits. Les pages mixtes ou les tableaux complexes peuvent être incomplets. Une page sans texte peut bloquer le document. La capture montre des données simulées.

## Contrôles

Exécuter `.venv/bin/python -m unittest -v`. Huit tests réussis sous Linux avec Qt hors écran, dont OCR réel sur image et PDF scanné synthétiques, reprise, apprentissage et persistance. Windows et macOS non testés.

## Partager un extrait

Choisir « Masquer les données sensibles ». Le traitement local cherche des formats courants de courriels, numéros français et IBAN français. Sélectionner un nom ou une référence puis cliquer sur « Masquer la sélection ». Vérifier le texte complet avant de cocher la case. Toute modification exige une nouvelle relecture. Les exports TXT refusent d’écraser un fichier existant.

La détection par motifs peut manquer des données ou masquer des chiffres utiles. Aucun contrôle de validité bancaire. Le fichier source, les images et le texte de la bibliothèque restent intacts et peuvent toujours contenir les données sensibles. Seule la nouvelle copie texte bénéficie du masquage.

![Copie fictive en cours de vérification](copie.png)

## Repérer une échéance

Ouvrir une pièce puis « Échéances ». Le bouton compte les mentions explicites dans le texte en cours. Les dates numériques françaises suivant échéance, date limite, expiration, à payer avant, à renouveler avant ou valable jusqu’au sont proposées avec leur numéro de ligne. Saisir une date manuellement reste possible. Une date dépassée ne peut pas être exportée.

Vérifier sur l’original, ajuster l’anticipation puis confirmer. Le fichier ICS ajoute après import un événement sur la journée choisie, au plus tôt aujourd’hui. Le calendrier gère les notifications. Le fichier ne contient aucun extrait du texte ni nom de fichier. La mention PRIVATE ne chiffre pas les dates. Un nouvel export crée un événement distinct.

Le brouillon facultatif peut être reformulé par un serveur Ollama local sur 127.0.0.1:11434 avec qwen2.5:1.5b. La consigne fixe dépend seulement de l’état de l’échéance. Le document reste dans DocScan. Aucun envoi automatique de message. Le connecteur a été testé avec un serveur simulé.

![Rappel de démonstration](rappel.png)
