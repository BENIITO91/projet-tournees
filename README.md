# A4.7 – Outil d'aide à la décision pour les tournées logistiques

Application Python / Streamlit / Folium qui calcule les tournées de livraison
par la méthode de Clarke & Wright (écartements E(A,B) = d(O,A) + d(O,B) − d(A,B)).

## Installation et lancement

```bash
pip install -r requirements.txt
streamlit run app.py
```

L'application s'ouvre dans le navigateur avec les données de test de l'annexe déjà chargées.

Pour tester l'algorithme seul, sans interface : `python solver.py`

## Fichiers

- `solver.py` : données de test et algorithme de Clarke & Wright (sans dépendance graphique)
- `app.py` : interface Streamlit et carte Folium
- `requirements.txt` : bibliothèques nécessaires

## Ce que couvre l'outil (cahier des charges)

| Demandé | Où |
|---|---|
| Définir l'entrepôt central | Section 1 (nom + coordonnées, géocodage automatique) |
| Ajouter les clients et leurs localisations | Section 2 (tableau éditable, géocodage via Nominatim) |
| Fournir les distances routières, ou les calculer via une API | Section 3 (matrice éditable, ou bouton « API OSRM ») |
| Palettes à livrer chaque jour à chaque client | Section 2, colonne « Palettes/jour » |
| Capacité des camions | Barre latérale |
| Carte des tournées, une couleur par tournée | Onglet « Carte » (Folium) |

En plus : tableau des écartements, journal des décisions de l'algorithme (fusion ou refus,
avec la raison), indicateurs (km gagnés, taux de remplissage), export CSV, et une limite
facultative de km par tournée.

## Résultat sur les données de test (capacité 12 000 palettes)

| Tournée | Palettes | Distance |
|---|---|---|
| Lyon → Strasbourg → Lille → Lyon | 6 250 | 1 680 km |
| Lyon → Bordeaux → Nantes → Lyon | 11 250 | 1 463 km |
| Lyon → Marseille → Toulouse → Lyon | 7 500 | 1 228 km |

Total : 4 371 km, contre 6 280 km avec un aller-retour par client (−1 909 km, −30 %).

## Limites connues

- La feuille ne donne pas la capacité des camions. Avec toute valeur entre 11 250 et 13 749,
  on retrouve les 3 tournées de la carte de l'annexe.
- Clarke & Wright est une heuristique : la solution est bonne, mais pas forcément l'optimum exact.
- Si un client demande plus que la capacité d'un camion, l'outil le signale :
  la livraison fractionnée (un client servi par plusieurs camions) n'est pas gérée.
- Les API OSRM et Nominatim sont des serveurs publics gratuits. Il faut une connexion
  Internet, et ils peuvent être lents ou indisponibles. La saisie manuelle reste toujours possible.
