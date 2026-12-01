"""
Algorithme de Clarke & Wright (méthode des économies / "écartements").

E(A, B) = d(O, A) + d(O, B) - d(A, B)   avec O = entrepôt central.

Ce module ne dépend ni de Streamlit ni de Folium : il peut être testé seul
(python solver.py) et réutilisé dans l'interface.
"""

from __future__ import annotations

from dataclasses import dataclass, field


# ---------------------------------------------------------------------------
# Données de test de l'annexe
# ---------------------------------------------------------------------------
DEPOT_TEST = "Lyon"

# Coordonnées GPS (lat, lon) des villes, utilisées pour la carte
COORDS_TEST = {
    "Lyon": (45.7640, 4.8357),
    "Marseille": (43.2965, 5.3698),
    "Toulouse": (43.6047, 1.4442),
    "Bordeaux": (44.8378, -0.5792),
    "Nantes": (47.2184, -1.5536),
    "Strasbourg": (48.5734, 7.7521),
    "Lille": (50.6292, 3.0573),
}

# Palettes à livrer chaque jour (colonne "Palettes/Jour" de l'annexe)
DEMANDES_TEST = {
    "Marseille": 2500,
    "Toulouse": 5000,
    "Bordeaux": 1250,
    "Nantes": 10000,
    "Strasbourg": 1250,
    "Lille": 5000,
}

# Distances routières en km (triangle supérieur du tableau de l'annexe)
_DIST_TRIANGLE = {
    ("Lyon", "Marseille"): 306, ("Lyon", "Toulouse"): 527, ("Lyon", "Bordeaux"): 461,
    ("Lyon", "Nantes"): 666, ("Lyon", "Strasbourg"): 497, ("Lyon", "Lille"): 683,
    ("Marseille", "Toulouse"): 395, ("Marseille", "Bordeaux"): 594,
    ("Marseille", "Nantes"): 752, ("Marseille", "Strasbourg"): 840, ("Marseille", "Lille"): 1040,
    ("Toulouse", "Bordeaux"): 244, ("Toulouse", "Nantes"): 584,
    ("Toulouse", "Strasbourg"): 821, ("Toulouse", "Lille"): 833,
    ("Bordeaux", "Nantes"): 336, ("Bordeaux", "Strasbourg"): 900, ("Bordeaux", "Lille"): 780,
    ("Nantes", "Strasbourg"): 820, ("Nantes", "Lille"): 590,
    ("Strasbourg", "Lille"): 500,
}


def distances_test() -> dict[str, dict[str, float]]:
    """Matrice complète et symétrique des distances de l'annexe."""
    villes = list(COORDS_TEST)
    d = {a: {b: 0.0 for b in villes} for a in villes}
    for (a, b), km in _DIST_TRIANGLE.items():
        d[a][b] = d[b][a] = float(km)
    return d


# ---------------------------------------------------------------------------
# Structures de résultat
# ---------------------------------------------------------------------------
@dataclass
class Tournee:
    clients: list[str]          # ordre de visite, sans l'entrepôt
    charge: float               # palettes transportées
    distance: float             # km, entrepôt -> clients -> entrepôt

    def itineraire(self, depot: str) -> list[str]:
        return [depot, *self.clients, depot]


@dataclass
class Resultat:
    tournees: list[Tournee]
    ecartements: list[tuple[str, str, float]]       # triés décroissants
    journal: list[tuple[str, str, float, str]] = field(default_factory=list)
    distance_aller_retour: float = 0.0              # solution "1 camion par client"

    @property
    def distance_totale(self) -> float:
        return sum(t.distance for t in self.tournees)

    @property
    def gain(self) -> float:
        return self.distance_aller_retour - self.distance_totale


# ---------------------------------------------------------------------------
# Algorithme
# ---------------------------------------------------------------------------
def calcul_ecartements(depot: str, clients: list[str],
                       dist: dict[str, dict[str, float]]) -> list[tuple[str, str, float]]:
    """E(A,B) = d(O,A) + d(O,B) - d(A,B), triés par ordre décroissant."""
    ecarts = []
    for i, a in enumerate(clients):
        for b in clients[i + 1:]:
            e = dist[depot][a] + dist[depot][b] - dist[a][b]
            ecarts.append((a, b, e))
    ecarts.sort(key=lambda x: x[2], reverse=True)
    return ecarts


def longueur(depot: str, clients: list[str], dist) -> float:
    chemin = [depot, *clients, depot]
    return sum(dist[chemin[k]][chemin[k + 1]] for k in range(len(chemin) - 1))


def clarke_wright(depot: str, demandes: dict[str, float],
                  dist: dict[str, dict[str, float]], capacite: float,
                  distance_max: float | None = None) -> Resultat:
    """
    Clarke & Wright version parallèle.

    - capacite     : nombre maximal de palettes par camion (par tournée)
    - distance_max : longueur maximale d'une tournée en km (optionnel)
    """
    clients = list(demandes)

    trop_gros = [c for c in clients if demandes[c] > capacite]
    if trop_gros:
        raise ValueError(
            "Demande supérieure à la capacité d'un camion pour : "
            + ", ".join(f"{c} ({demandes[c]:g})" for c in trop_gros)
            + ". Augmentez la capacité (la livraison fractionnée n'est pas gérée)."
        )

    # Départ : un aller-retour par client
    routes: dict[int, list[str]] = {k: [c] for k, c in enumerate(clients)}
    route_de: dict[str, int] = {c: k for k, c in enumerate(clients)}
    charge: dict[int, float] = {k: demandes[c] for k, c in enumerate(clients)}

    ecarts = calcul_ecartements(depot, clients, dist)
    journal = []

    for a, b, e in ecarts:
        if e <= 0:
            journal.append((a, b, e, "Ignoré : écartement ≤ 0 (aucun gain)"))
            continue

        ra, rb = route_de[a], route_de[b]
        if ra == rb:
            journal.append((a, b, e, "Refusé : déjà dans la même tournée"))
            continue

        A, B = routes[ra], routes[rb]
        # a et b doivent être en extrémité de leur tournée (reliés à l'entrepôt)
        if a not in (A[0], A[-1]) or b not in (B[0], B[-1]):
            journal.append((a, b, e, "Refusé : une ville n'est pas en bout de tournée"))
            continue

        nouvelle_charge = charge[ra] + charge[rb]
        if nouvelle_charge > capacite:
            journal.append((a, b, e,
                            f"Refusé : capacité dépassée ({nouvelle_charge:g} > {capacite:g})"))
            continue

        # Orientation pour obtenir ... a, b ...
        A2 = A if A[-1] == a else A[::-1]
        B2 = B if B[0] == b else B[::-1]
        fusion = A2 + B2

        if distance_max is not None and longueur(depot, fusion, dist) > distance_max:
            journal.append((a, b, e,
                            f"Refusé : tournée trop longue (> {distance_max:g} km)"))
            continue

        routes[ra] = fusion
        charge[ra] = nouvelle_charge
        del routes[rb], charge[rb]
        for c in B:
            route_de[c] = ra
        journal.append((a, b, e,
                        f"Fusion → {' - '.join(fusion)} ({nouvelle_charge:g} palettes)"))

    tournees = [Tournee(r, charge[k], longueur(depot, r, dist)) for k, r in routes.items()]
    tournees.sort(key=lambda t: t.distance, reverse=True)

    aller_retour = sum(2 * dist[depot][c] for c in clients)
    return Resultat(tournees, ecarts, journal, aller_retour)


# ---------------------------------------------------------------------------
# Test rapide sur les données de l'annexe
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    res = clarke_wright(DEPOT_TEST, DEMANDES_TEST, distances_test(), capacite=12000)

    print("Écartements :")
    for a, b, e in res.ecartements:
        print(f"  {a:>10} - {b:<10} {e:6.0f}")
    print("\nJournal :")
    for a, b, e, msg in res.journal:
        print(f"  {a}-{b} ({e:.0f}) : {msg}")
    print("\nTournées :")
    for t in res.tournees:
        print(f"  {' → '.join(t.itineraire(DEPOT_TEST))} | {t.charge:g} pal. | {t.distance:g} km")
    print(f"\nTotal : {res.distance_totale:g} km (aller-retours : "
          f"{res.distance_aller_retour:g} km, gain : {res.gain:g} km)")
