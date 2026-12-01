"""
Visualisation cartographique Folium des tournées (sans Streamlit).

Lancement :  python carte_folium.py
Résultat   :  carte_tournees.html (à ouvrir dans un navigateur)
"""

import folium
import requests

from solver import COORDS_TEST, DEMANDES_TEST, DEPOT_TEST, clarke_wright, distances_test

CAPACITE = 12000          # palettes par camion (valeur supposée, absente de la feuille)
ROUTES_REELLES = True     # True : tracé sur le réseau routier (API OSRM), False : lignes droites
COULEURS = ["blue", "green", "red", "purple", "orange", "darkred", "cadetblue", "pink"]


def trace_osrm(etapes):
    """Tracé routier réel d'une tournée via l'API OSRM ; None si indisponible."""
    coords = ";".join(f"{lon},{lat}" for lat, lon in etapes)
    try:
        r = requests.get(f"https://router.project-osrm.org/route/v1/driving/{coords}",
                         params={"overview": "full", "geometries": "geojson"}, timeout=30)
        r.raise_for_status()
        return [(lat, lon) for lon, lat in r.json()["routes"][0]["geometry"]["coordinates"]]
    except Exception:
        return None


def main():
    res = clarke_wright(DEPOT_TEST, DEMANDES_TEST, distances_test(), CAPACITE)

    carte = folium.Map(location=[46.6, 2.5], zoom_start=6, tiles="OpenStreetMap")

    # Entrepôt central
    folium.Marker(COORDS_TEST[DEPOT_TEST], tooltip=f"Entrepôt : {DEPOT_TEST}",
                  icon=folium.Icon(color="black", icon="home", prefix="fa")).add_to(carte)

    # Une couleur par tournée
    for k, t in enumerate(res.tournees):
        couleur = COULEURS[k % len(COULEURS)]
        itineraire = t.itineraire(DEPOT_TEST)
        groupe = folium.FeatureGroup(
            name=f"Tournée {k + 1} : {' → '.join(itineraire)} ({t.distance:.0f} km, {t.charge:g} pal.)")

        etapes = [COORDS_TEST[v] for v in itineraire]
        ligne = trace_osrm(etapes) if ROUTES_REELLES else None
        folium.PolyLine(ligne or etapes, color=couleur, weight=5, opacity=0.85,
                        tooltip=" → ".join(itineraire)).add_to(groupe)

        for ordre, client in enumerate(t.clients, start=1):
            folium.Marker(
                COORDS_TEST[client],
                tooltip=f"{client} (tournée {k + 1}, arrêt {ordre})",
                popup=f"<b>{client}</b><br>{DEMANDES_TEST[client]:g} palettes/jour",
                icon=folium.Icon(color=couleur, icon="truck", prefix="fa"),
            ).add_to(groupe)
        groupe.add_to(carte)

    folium.LayerControl(collapsed=False, position="bottomleft").add_to(carte)
    carte.fit_bounds([[min(p[0] for p in COORDS_TEST.values()), min(p[1] for p in COORDS_TEST.values())],
                      [max(p[0] for p in COORDS_TEST.values()), max(p[1] for p in COORDS_TEST.values())]])
    carte.save("carte_tournees.html")

    print(f"Carte enregistrée : carte_tournees.html ({len(res.tournees)} tournées, "
          f"{res.distance_totale:g} km au total)")


if __name__ == "__main__":
    main()
