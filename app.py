"""
A4.7 – Projet RO / Supply Chain
Outil d'aide à la décision pour l'organisation des tournées logistiques.

Lancement :  streamlit run app.py
"""

from __future__ import annotations

import time

import folium
import pandas as pd
import requests
import streamlit as st
import streamlit.components.v1 as components

from solver import (COORDS_TEST, DEMANDES_TEST, DEPOT_TEST, clarke_wright,
                    distances_test)

OSRM = "https://router.project-osrm.org"
NOMINATIM = "https://nominatim.openstreetmap.org/search"
HEADERS = {"User-Agent": "projet-RO-tournees/1.0 (projet etudiant)"}
COULEURS = ["blue", "green", "red", "purple", "orange", "darkred", "cadetblue",
            "darkgreen", "pink", "darkblue", "gray", "black", "lightred", "beige"]

st.set_page_config(page_title="Optimisation des tournées", page_icon="🚚", layout="wide")


# ---------------------------------------------------------------------------
# API externes
# ---------------------------------------------------------------------------
@st.cache_data(show_spinner=False)
def geocoder(ville: str) -> tuple[float, float] | None:
    """Coordonnées GPS d'une ville via Nominatim (OpenStreetMap)."""
    r = requests.get(NOMINATIM, params={"q": ville, "format": "json", "limit": 1},
                     headers=HEADERS, timeout=10)
    r.raise_for_status()
    data = r.json()
    time.sleep(1)  # Nominatim limite à 1 requête / seconde
    return (float(data[0]["lat"]), float(data[0]["lon"])) if data else None


@st.cache_data(show_spinner=False)
def matrice_osrm(points: tuple[tuple[str, float, float], ...]) -> pd.DataFrame:
    """Matrice des distances routières (km) via l'API OSRM."""
    coords = ";".join(f"{lon},{lat}" for _, lat, lon in points)
    r = requests.get(f"{OSRM}/table/v1/driving/{coords}",
                     params={"annotations": "distance"}, headers=HEADERS, timeout=30)
    r.raise_for_status()
    data = r.json()
    if data.get("code") != "Ok":
        raise RuntimeError(data.get("message", "Réponse OSRM invalide"))
    noms = [p[0] for p in points]
    km = [[round(v / 1000) if v is not None else 0 for v in ligne] for ligne in data["distances"]]
    return pd.DataFrame(km, index=noms, columns=noms, dtype=float)


@st.cache_data(show_spinner=False)
def trace_route(points: tuple[tuple[float, float], ...]) -> list[tuple[float, float]] | None:
    """Tracé routier réel d'une tournée via OSRM (None si indisponible)."""
    coords = ";".join(f"{lon},{lat}" for lat, lon in points)
    try:
        r = requests.get(f"{OSRM}/route/v1/driving/{coords}",
                         params={"overview": "full", "geometries": "geojson"},
                         headers=HEADERS, timeout=30)
        r.raise_for_status()
        geo = r.json()["routes"][0]["geometry"]["coordinates"]
        return [(lat, lon) for lon, lat in geo]
    except Exception:
        return None


# ---------------------------------------------------------------------------
# État de l'application
# ---------------------------------------------------------------------------
def charger_test():
    st.session_state.depot = {"nom": DEPOT_TEST, "lat": COORDS_TEST[DEPOT_TEST][0],
                              "lon": COORDS_TEST[DEPOT_TEST][1]}
    st.session_state.clients = pd.DataFrame(
        [{"Ville": v, "Latitude": COORDS_TEST[v][0], "Longitude": COORDS_TEST[v][1],
          "Palettes/jour": q} for v, q in DEMANDES_TEST.items()])
    d = distances_test()
    noms = [DEPOT_TEST, *DEMANDES_TEST]
    st.session_state.distances = pd.DataFrame(
        [[d[a][b] for b in noms] for a in noms], index=noms, columns=noms)
    st.session_state.version = st.session_state.get("version", 0) + 1
    st.session_state.pop("resultat", None)


def vider():
    st.session_state.depot = {"nom": "", "lat": None, "lon": None}
    st.session_state.clients = pd.DataFrame(
        columns=["Ville", "Latitude", "Longitude", "Palettes/jour"])
    st.session_state.distances = pd.DataFrame()
    st.session_state.version = st.session_state.get("version", 0) + 1
    st.session_state.pop("resultat", None)


if "clients" not in st.session_state:
    charger_test()

v = st.session_state.version  # change les clés des éditeurs pour les réinitialiser


def aligner_matrice(noms: list[str]) -> pd.DataFrame:
    """Matrice carrée sur la liste de villes, en gardant les valeurs déjà saisies."""
    ancienne = st.session_state.distances
    m = pd.DataFrame(0.0, index=noms, columns=noms)
    for a in noms:
        for b in noms:
            if a in ancienne.index and b in ancienne.columns:
                m.loc[a, b] = ancienne.loc[a, b]
    return m


def symetriser(m: pd.DataFrame) -> pd.DataFrame:
    """L'utilisateur peut ne remplir qu'un triangle : on complète l'autre."""
    m = m.fillna(0).astype(float)
    for i, a in enumerate(m.index):
        for b in m.index[i + 1:]:
            x, y = m.loc[a, b], m.loc[b, a]
            val = x if x > 0 else y
            m.loc[a, b] = m.loc[b, a] = val
        m.loc[a, a] = 0.0
    return m


# ---------------------------------------------------------------------------
# Barre latérale : paramètres
# ---------------------------------------------------------------------------
with st.sidebar:
    st.header("⚙️ Paramètres")
    capacite = st.number_input("Capacité d'un camion (palettes)", min_value=1,
                               value=12000, step=250,
                               help="Charge maximale par tournée. La feuille ne donne pas "
                                    "cette valeur : avec les données de test, toute capacité "
                                    "entre 11 250 et 13 749 donne les 3 tournées de la carte.")
    limiter = st.checkbox("Limiter la longueur d'une tournée")
    distance_max = st.number_input("Distance max par tournée (km)", min_value=1,
                                   value=2000, step=50) if limiter else None
    trace_reel = st.checkbox("Tracer les routes réelles (API OSRM)", value=False,
                             help="Sinon, les tournées sont tracées en lignes droites.")
    st.divider()
    st.button("📋 Charger les données de test", on_click=charger_test, use_container_width=True)
    st.button("🗑️ Tout effacer", on_click=vider, use_container_width=True)


st.title("🚚 Aide à la décision : organisation des tournées")
st.caption("Méthode de Clarke & Wright : E(A, B) = d(O, A) + d(O, B) − d(A, B)")

# ---------------------------------------------------------------------------
# 1. Entrepôt central
# ---------------------------------------------------------------------------
st.subheader("1. Entrepôt central (départ et retour)")
c1, c2, c3, c4 = st.columns([2, 1, 1, 1])
depot = st.session_state.depot
depot["nom"] = c1.text_input("Nom / ville", depot["nom"], key=f"dep_nom{v}")
depot["lat"] = c2.number_input("Latitude", value=depot["lat"], format="%.4f", key=f"dep_lat{v}")
depot["lon"] = c3.number_input("Longitude", value=depot["lon"], format="%.4f", key=f"dep_lon{v}")
c4.write("")
c4.write("")
if c4.button("📍 Géocoder", key="geo_dep"):
    try:
        pos = geocoder(depot["nom"])
        if pos:
            depot["lat"], depot["lon"] = pos
            st.session_state.version += 1
            st.rerun()
        else:
            st.warning("Ville introuvable.")
    except Exception as e:
        st.error(f"Géocodage impossible : {e}")

# ---------------------------------------------------------------------------
# 2. Clients et besoins
# ---------------------------------------------------------------------------
st.subheader("2. Clients et palettes à livrer chaque jour")
st.caption("Ajoutez une ligne par client. Laissez les coordonnées vides puis cliquez "
           "sur « Géocoder » pour les obtenir automatiquement.")
clients = st.data_editor(
    st.session_state.clients, num_rows="dynamic", use_container_width=True, key=f"cli{v}",
    column_config={
        "Ville": st.column_config.TextColumn(required=True),
        "Latitude": st.column_config.NumberColumn(format="%.4f"),
        "Longitude": st.column_config.NumberColumn(format="%.4f"),
        "Palettes/jour": st.column_config.NumberColumn(min_value=0, step=1, required=True),
    })
clients = clients.dropna(subset=["Ville"])
clients = clients[clients["Ville"].astype(str).str.strip() != ""].reset_index(drop=True)
st.session_state.clients = clients

if st.button("📍 Géocoder les coordonnées manquantes"):
    manquants = clients[clients["Latitude"].isna() | clients["Longitude"].isna()]
    with st.spinner("Recherche des coordonnées..."):
        for i, row in manquants.iterrows():
            try:
                pos = geocoder(str(row["Ville"]))
            except Exception as e:
                st.error(f"{row['Ville']} : {e}")
                continue
            if pos:
                clients.loc[i, ["Latitude", "Longitude"]] = pos
            else:
                st.warning(f"{row['Ville']} introuvable.")
    st.session_state.clients = clients
    st.session_state.version += 1
    st.rerun()

# ---------------------------------------------------------------------------
# 3. Distances routières
# ---------------------------------------------------------------------------
st.subheader("3. Distances routières (km)")
noms = [depot["nom"], *clients["Ville"].astype(str).tolist()]
doublons = {n for n in noms if noms.count(n) > 1}
if doublons:
    st.error(f"Noms en double : {', '.join(doublons)}. Chaque ville doit être unique.")
    st.stop()

st.session_state.distances = aligner_matrice(noms)
st.caption("Remplissez au moins un triangle de la matrice (l'autre est complété), "
           "ou calculez les distances automatiquement.")
if st.button("🌐 Calculer les distances via l'API OSRM"):
    if clients[["Latitude", "Longitude"]].isna().any().any() or depot["lat"] is None:
        st.error("Il manque des coordonnées GPS : géocodez d'abord les villes.")
    else:
        points = tuple([(depot["nom"], depot["lat"], depot["lon"])] +
                       [(r.Ville, r.Latitude, r.Longitude) for r in clients.itertuples()])
        try:
            with st.spinner("Appel de l'API OSRM..."):
                st.session_state.distances = matrice_osrm(points)
            st.session_state.version += 1
            st.rerun()
        except Exception as e:
            st.error(f"API indisponible ({e}). Saisissez les distances à la main.")

dist_df = st.data_editor(st.session_state.distances, use_container_width=True,
                         key=f"dist{v}")
dist_df = symetriser(dist_df)
st.session_state.distances = dist_df

# ---------------------------------------------------------------------------
# 4. Calcul
# ---------------------------------------------------------------------------
st.subheader("4. Calcul des tournées optimales")

if st.button("🚀 Calculer les tournées", type="primary", use_container_width=True):
    erreurs = []
    if clients.empty:
        erreurs.append("Ajoutez au moins un client.")
    zeros = [f"{a} – {b}" for i, a in enumerate(noms) for b in noms[i + 1:]
             if dist_df.loc[a, b] <= 0]
    if zeros:
        erreurs.append("Distances manquantes : " + ", ".join(zeros[:8]) +
                       (" ..." if len(zeros) > 8 else ""))
    if erreurs:
        for e in erreurs:
            st.error(e)
    else:
        demandes = dict(zip(clients["Ville"].astype(str), clients["Palettes/jour"].astype(float)))
        try:
            st.session_state.resultat = clarke_wright(
                depot["nom"], demandes, dist_df.to_dict(orient="index"),
                float(capacite), distance_max)
        except ValueError as e:
            st.error(str(e))
            st.session_state.pop("resultat", None)

res = st.session_state.get("resultat")
if res is None:
    st.stop()

# Indicateurs
m1, m2, m3, m4 = st.columns(4)
m1.metric("Camions / tournées", len(res.tournees))
m2.metric("Distance totale", f"{res.distance_totale:,.0f} km".replace(",", " "))
m3.metric("Sans optimisation", f"{res.distance_aller_retour:,.0f} km".replace(",", " "),
          help="Un aller-retour entrepôt → client par client")
m4.metric("Gain", f"{res.gain:,.0f} km".replace(",", " "),
          f"-{100 * res.gain / res.distance_aller_retour:.1f} %"
          if res.distance_aller_retour else None, delta_color="inverse")

tab_carte, tab_tournees, tab_ecarts, tab_journal = st.tabs(
    ["🗺️ Carte", "🚚 Tournées", "📊 Écartements", "📝 Détail de l'algorithme"])

with tab_tournees:
    tableau = pd.DataFrame([{
        "Tournée": f"{k + 1}",
        "Couleur": COULEURS[k % len(COULEURS)],
        "Itinéraire": " → ".join(t.itineraire(depot["nom"])),
        "Palettes": int(t.charge),
        "Taux de remplissage": f"{100 * t.charge / capacite:.0f} %",
        "Distance (km)": round(t.distance),
    } for k, t in enumerate(res.tournees)])
    st.dataframe(tableau, hide_index=True, use_container_width=True)
    st.download_button("⬇️ Exporter en CSV", tableau.to_csv(index=False, sep=";").encode("utf-8-sig"),
                       "tournees.csv", "text/csv")

with tab_ecarts:
    st.dataframe(pd.DataFrame([{"Paire": f"{a} - {b}", "Écartement E(A,B) (km)": round(e)}
                               for a, b, e in res.ecartements]),
                 hide_index=True, use_container_width=True)

with tab_journal:
    st.caption("Paires examinées dans l'ordre décroissant des écartements.")
    st.dataframe(pd.DataFrame([{"Paire": f"{a} - {b}", "E(A,B)": round(e), "Décision": msg}
                               for a, b, e, msg in res.journal]),
                 hide_index=True, use_container_width=True)

with tab_carte:
    pos = {depot["nom"]: (depot["lat"], depot["lon"])}
    pos.update({r.Ville: (r.Latitude, r.Longitude) for r in clients.itertuples()})
    if any(p[0] is None or pd.isna(p[0]) for p in pos.values()):
        st.warning("Coordonnées GPS manquantes : impossible d'afficher la carte.")
    else:
        lats = [p[0] for p in pos.values()]
        lons = [p[1] for p in pos.values()]
        carte = folium.Map(location=[sum(lats) / len(lats), sum(lons) / len(lons)],
                           zoom_start=6, tiles="OpenStreetMap")
        carte.fit_bounds([[min(lats), min(lons)], [max(lats), max(lons)]])

        folium.Marker(pos[depot["nom"]], tooltip=f"Entrepôt : {depot['nom']}",
                      icon=folium.Icon(color="black", icon="home", prefix="fa")).add_to(carte)

        for k, t in enumerate(res.tournees):
            couleur = COULEURS[k % len(COULEURS)]
            groupe = folium.FeatureGroup(
                name=f"Tournée {k + 1} : {t.distance:.0f} km, {t.charge:g} palettes")
            etapes = [pos[n] for n in t.itineraire(depot["nom"])]
            ligne = trace_route(tuple(etapes)) if trace_reel else None
            folium.PolyLine(ligne or etapes, color=couleur, weight=5, opacity=0.85,
                            tooltip=" → ".join(t.itineraire(depot["nom"]))).add_to(groupe)
            for ordre, c in enumerate(t.clients, start=1):
                demande = clients.loc[clients["Ville"] == c, "Palettes/jour"].iloc[0]
                folium.Marker(pos[c], tooltip=f"{c} (tournée {k + 1}, arrêt {ordre})",
                              popup=f"<b>{c}</b><br>{demande:g} palettes/jour",
                              icon=folium.Icon(color=couleur, icon="truck", prefix="fa")
                              ).add_to(groupe)
            groupe.add_to(carte)
        folium.LayerControl(collapsed=False, position="bottomleft").add_to(carte)

        components.html(carte.get_root().render(), height=600)
