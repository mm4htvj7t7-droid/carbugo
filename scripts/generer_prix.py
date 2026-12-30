#!/usr/bin/env python3
"""Génère les pages « prix des carburants » de carbuplus.fr.

Source unique : flux officiel « Prix des carburants en France – flux instantané »
(data.gouv.fr / data.economie.gouv.fr, Licence Ouverte 2.0).
Usage :
  python3 scripts/generer_prix.py --essai     # n'écrit rien, affiche les contrôles
  python3 scripts/generer_prix.py             # écrit prix-carburants/ et le plan du site
"""
import json, os, re, sys, unicodedata, urllib.request, html
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
URL = ("https://data.economie.gouv.fr/api/explore/v2.1/catalog/datasets/"
       "prix-des-carburants-en-france-flux-instantane-v2/exports/json")
SOURCE_PAGE = "https://www.data.gouv.fr/fr/datasets/prix-des-carburants-en-france-flux-instantane-v2-amelioree/"
CARBURANTS = [("gazole", "Gazole"), ("e10", "SP95-E10"), ("sp95", "SP95"), ("sp98", "SP98"),
              ("e85", "Superéthanol E85"), ("gplc", "GPL")]
PARIS = ZoneInfo("Europe/Paris")
AGE_MAX_JOURS = 7          # un prix plus ancien n'est pas utilisé
PRIX_MIN, PRIX_MAX = 0.5, 4.0
MIN_STATIONS = 3           # moyenne affichée seulement avec 3 stations au moins
APPLE = "https://apps.apple.com/fr/app/id6815960297?ct="
PLAY = "https://play.google.com/store/apps/details?id=fr.carbuplus.app"


def norm(s):
    s = unicodedata.normalize("NFD", s or "")
    s = "".join(c for c in s if unicodedata.category(c) != "Mn").lower()
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    s = re.sub(r"\bsaint\b", "st", s)
    return s


def charger():
    req = urllib.request.Request(URL, headers={"User-Agent": "carbuplus.fr-generateur"})
    with urllib.request.urlopen(req, timeout=180) as r:
        brut = r.read()
    if brut[:2] == b"\x1f\x8b":
        import gzip
        brut = gzip.decompress(brut)
    return json.loads(brut.decode("utf-8"))


def parse_date(v):
    if not v:
        return None
    try:
        d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
        if d.tzinfo is None:
            d = d.replace(tzinfo=timezone.utc)
        return d
    except ValueError:
        return None


def prix_valides(stations, maintenant):
    """Retourne {carburant: [(prix, station, date)]} avec filtres de qualité."""
    out = {c: [] for c, _ in CARBURANTS}
    for s in stations:
        for c, _ in CARBURANTS:
            p, d = s.get(c + "_prix"), parse_date(s.get(c + "_maj"))
            if p is None or d is None:
                continue
            try:
                p = float(p)
            except (TypeError, ValueError):
                continue
            if not (PRIX_MIN <= p <= PRIX_MAX):
                continue
            if maintenant - d > timedelta(days=AGE_MAX_JOURS) or d > maintenant + timedelta(hours=2):
                continue
            out[c].append((p, s, d))
    return out


def eur(x):
    return f"{x:.3f}".replace(".", ",") + " €"


def eur2(x):
    return f"{x:.2f}".replace(".", ",") + " €"


def station_de_ville(s, nom, dep):
    cp = str(s.get("cp") or "")
    if not cp.startswith(dep if dep not in ("2A", "2B") else "20"):
        return False
    v = norm(s.get("ville"))
    n = norm(nom)
    return v == n or (n in ("paris", "lyon", "marseille") and re.fullmatch(n + r" ?\d{0,2}( e| er| eme)?", v) is not None)


def fmt_date(d):
    return d.astimezone(PARIS).strftime("%d/%m/%Y à %H h %M")


def jsonld(titre, desc, chemin, fil, faq, releve):
    """Données structurées fidèles au contenu visible : fil d'ariane, page datée, questions."""
    canon = "https://carbuplus.fr/" + chemin
    graphe = [
        {"@type": "WebPage", "@id": canon, "url": canon, "name": titre, "description": desc,
         "inLanguage": "fr-FR", "dateModified": releve.astimezone(PARIS).isoformat(timespec="minutes"),
         "isPartOf": {"@type": "WebSite", "name": "Carbu Plus", "url": "https://carbuplus.fr/"}},
        {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "name": n, "item": "https://carbuplus.fr/" + u}
            for i, (n, u) in enumerate(fil)]},
    ]
    if faq:
        graphe.append({"@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faq]})
    donnees = json.dumps({"@context": "https://schema.org", "@graph": graphe}, ensure_ascii=False).replace("</", "<\\/")
    return f'  <script type="application/ld+json">{donnees}</script>\n'


def entete(titre, desc, chemin, profondeur, ld=""):
    r = "../" * profondeur
    canon = "https://carbuplus.fr/" + chemin
    return f"""<!doctype html>
<html lang="fr">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
  <title>{html.escape(titre)}</title>
  <meta name="description" content="{html.escape(desc)}">
  <link rel="canonical" href="{canon}">
  <link rel="icon" href="{r}favicon.ico" sizes="48x48">
  <link rel="icon" type="image/png" sizes="192x192" href="{r}assets/favicon-192.png">
  <link rel="apple-touch-icon" href="{r}assets/apple-touch-icon.png">
  <link rel="stylesheet" href="{r}assets/style.css?v=3">
  <meta property="og:type" content="website">
  <meta property="og:locale" content="fr_FR">
  <meta property="og:site_name" content="Carbu Plus">
  <meta property="og:url" content="{canon}">
  <meta property="og:title" content="{html.escape(titre)}">
  <meta property="og:description" content="{html.escape(desc)}">
  <meta property="og:image" content="https://carbuplus.fr/assets/carbuplus-256.png">
{ld}</head>
<body>
  <main class="doc">
    <a class="brand" href="{r}"><img src="{r}assets/carbuplus-256.png" alt="" width="56" height="56"><span>Carbu Plus</span></a>
"""


def pied(profondeur):
    r = "../" * profondeur
    return f"""  </main>

  <footer>
    <nav aria-label="Liens utiles">
      <a href="{r}">Accueil</a>
      <a href="{r}application/">L’application</a>
      <a href="{r}prix-carburants/">Prix des carburants</a>
      <a href="{r}assistance/">Assistance</a>
      <a href="{r}confidentialite/">Politique de confidentialité</a>
      <a href="{r}suppression-compte/">Suppression de compte</a>
    </nav>
    <p>Carbu Plus</p>
  </footer>
</body>
</html>
"""


def bloc_appli(ct):
    return f"""    <section class="card telecharger" aria-label="Télécharger Carbu Plus">
      <p><strong>Les prix de votre quartier, dans votre poche.</strong> Carbu Plus est gratuite et sans publicité.</p>
      <p class="liens-magasins"><a class="button" href="{APPLE}{ct}">Télécharger sur iPhone</a> <a class="button" href="{PLAY}">Télécharger sur Android</a></p>
    </section>
"""


def bloc_source(releve, zone="de la commune"):
    return f"""    <section>
      <h2>Source et méthode</h2>
      <p class="muted">Données : <a href="{SOURCE_PAGE}">« Prix des carburants en France – flux instantané »</a> (data.gouv.fr, Licence Ouverte 2.0), relevé du {fmt_date(releve)}. Chaque station déclare ses prix ; seuls les prix mis à jour depuis moins de {AGE_MAX_JOURS} jours sont retenus. La moyenne est une moyenne simple des stations {zone}, sans pondération par le trafic. Page mise à jour automatiquement chaque jour.</p>
    </section>
"""


def page_ville(nom, slug, dep, stations, releve, maintenant):
    pv = prix_valides(stations, maintenant)
    lignes, resume = [], {}
    for c, lib in CARBURANTS:
        L = sorted(pv[c], key=lambda t: t[0])
        if len(L) < MIN_STATIONS:
            continue
        moy = sum(t[0] for t in L) / len(L)
        resume[c] = (lib, moy, L[0][0], len(L))
        top = "".join(
            f"<li><strong>{eur(p)}</strong> — {html.escape(str(s.get('adresse') or '').title())}, {html.escape(str(s.get('cp') or ''))} (relevé du {fmt_date(d)})</li>"
            for p, s, d in L[:5])
        lignes.append(f"""      <h3>{lib} : moyenne {eur(moy)}, le moins cher {eur(L[0][0])}</h3>
      <p class="muted">{len(L)} stations ont déclaré ce carburant.</p>
      <ol>{top}</ol>""")
    if "gazole" not in resume and "e10" not in resume:
        return None, None
    phrases = []
    for c in ("gazole", "e10"):
        if c in resume:
            lib, moy, mn, n = resume[c]
            phrases.append(f"{lib} : {eur2(moy)} le litre en moyenne (le moins cher : {eur2(mn)})")
    reponse = f"Aujourd’hui à {nom}, " + " ; ".join(phrases) + f". Relevé du {fmt_date(releve)}, sur {len(stations)} stations."
    titre = f"Prix des carburants à {nom} aujourd’hui : gazole, SP95-E10, SP98"
    desc = f"Prix du jour à {nom} : " + ", ".join(f"{resume[c][0]} {eur2(resume[c][1])}" for c in ('gazole', 'e10') if c in resume) + f" en moyenne (relevé du {releve.astimezone(PARIS).strftime('%d/%m/%Y')}). Stations les moins chères, source officielle."
    chemin = f"prix-carburants/{slug}/"
    q1 = f"Où trouver le carburant le moins cher à {nom} ?"
    a1 = "Les stations les moins chères de chaque carburant sont listées sur la page, avec la date de leur relevé. Les prix changent chaque jour : l’appli Carbu Plus les affiche autour de vous, avec l’âge de chaque prix."
    q2, a2 = "D’où viennent ces prix ?", "Du flux officiel « Prix des carburants en France », publié en données ouvertes. Carbu Plus n’est pas l’auteur des prix : ce sont ceux déclarés par les stations."
    ld = jsonld(titre, desc, chemin, [("Carbu Plus", ""), ("Prix des carburants", "prix-carburants/"), (nom, chemin)],
                [(f"Quel est le prix des carburants à {nom} aujourd’hui ?", reponse), (q1, a1), (q2, a2)], releve)
    h = entete(titre, desc, chemin, 2, ld)
    h += f"""
    <p><a href="../">← Prix des carburants par ville</a></p>
    <h1>Prix des carburants à {html.escape(nom)}</h1>
    <p class="lead"><strong>{html.escape(reponse)}</strong></p>

    <section>
      <h2>Prix par carburant et stations les moins chères</h2>
{chr(10).join(lignes)}
    </section>

{bloc_appli("prix-" + slug)}
    <section>
      <h2>Questions fréquentes</h2>
      <h3>{html.escape(q1)}</h3>
      <p class="muted">{html.escape(a1)}</p>
      <h3>{html.escape(q2)}</h3>
      <p class="muted">{html.escape(a2)}</p>
    </section>

{bloc_source(releve)}"""
    h += pied(2)
    return h, resume


def page_index(villes_ok, releve):
    titre = "Prix des carburants par ville : gazole, SP95-E10, SP98 du jour"
    desc = f"Prix des carburants du jour dans les 50 plus grandes villes de France, relevé officiel du {releve.astimezone(PARIS).strftime('%d/%m/%Y')} : moyenne, stations les moins chères."
    ld = jsonld(titre, desc, "prix-carburants/", [("Carbu Plus", ""), ("Prix des carburants", "prix-carburants/")], None, releve)
    h = entete(titre, desc, "prix-carburants/", 1, ld)
    liste = "".join(f'<li><a href="{slug}/">{html.escape(nom)}</a> — gazole {eur2(r["gazole"][1]) if "gazole" in r else "n.c."}, SP95-E10 {eur2(r["e10"][1]) if "e10" in r else "n.c."}</li>' for nom, slug, r in villes_ok)
    h += f"""
    <h1>Prix des carburants par ville</h1>
    <p class="lead"><strong>Prix moyens du jour dans {len(villes_ok)} grandes villes, d’après les déclarations officielles des stations (relevé du {fmt_date(releve)}).</strong> Choisissez votre ville pour voir les stations les moins chères.</p>
    <section>
      <h2>Choisir une ville</h2>
      <ul>{liste}</ul>
      <p><a href="france/">Prix du gazole aujourd’hui : moyenne nationale</a> · <a href="autoroute/">Combien coûte le carburant sur autoroute ?</a> · <a href="departements/">Département le moins cher</a></p>
    </section>

{bloc_appli("prix-index")}
{bloc_source(releve)}"""
    h += pied(1)
    return h


def page_autoroute(stations, releve, maintenant):
    pv = prix_valides(stations, maintenant)
    res = {}
    for c, lib in CARBURANTS:
        a = [p for p, s, d in pv[c] if s.get("pop") == "A"]
        r = [p for p, s, d in pv[c] if s.get("pop") == "R"]
        if len(a) >= 20 and len(r) >= 20:
            ma, mr = sum(a) / len(a), sum(r) / len(r)
            res[c] = (lib, ma, mr, len(a), len(r))
    if "gazole" not in res:
        return None, None
    g = res["gazole"]
    ecart = (g[1] - g[2]) * 100
    reponse = (f"Au {releve.astimezone(PARIS).strftime('%d/%m/%Y')}, le gazole coûte en moyenne {eur2(g[1])} le litre sur autoroute contre {eur2(g[2])} hors autoroute en France : "
               f"{abs(ecart):.1f}".replace(".", ",") + f" centimes de {'plus' if ecart >= 0 else 'moins'} sur autoroute.")
    def ligne(lib, ma, mr, na, nr):
        ec = f"{(ma - mr) * 100:+.1f}".replace(".", ",")
        return f"<tr><td>{lib}</td><td>{eur(ma)}</td><td>{eur(mr)}</td><td>{ec} c</td><td>{na} / {nr}</td></tr>"
    lignes = "".join(ligne(*v) for v in res.values())
    titre = "Prix du carburant sur autoroute : l’écart mesuré aujourd’hui"
    desc = f"Écart de prix entre stations d’autoroute et stations hors autoroute, mesuré le {releve.astimezone(PARIS).strftime('%d/%m/%Y')} sur les données officielles : gazole, SP95-E10, SP98."
    ld = jsonld(titre, desc, "prix-carburants/autoroute/", [("Carbu Plus", ""), ("Prix des carburants", "prix-carburants/"), ("Autoroute", "prix-carburants/autoroute/")],
                [("Combien coûte le carburant sur autoroute par rapport au reste de la France ?", reponse)], releve)
    h = entete(titre, desc, "prix-carburants/autoroute/", 2, ld)
    h += f"""
    <p><a href="../">← Prix des carburants par ville</a></p>
    <h1>Prix du carburant sur autoroute : l’écart du jour</h1>
    <p class="lead"><strong>{html.escape(reponse)}</strong></p>
    <section>
      <h2>Moyennes nationales par carburant</h2>
      <table>
        <thead><tr><th>Carburant</th><th>Autoroute</th><th>Hors autoroute</th><th>Écart</th><th>Stations (autoroute / hors)</th></tr></thead>
        <tbody>{lignes}</tbody>
      </table>
      <p class="muted">Moyenne simple des prix déclarés par les stations. L’écart varie selon les jours et les réseaux : cette page est recalculée chaque jour.</p>
    </section>

{bloc_appli("prix-autoroute")}
{bloc_source(releve, "de France")}"""
    h += pied(2)
    return h, res


DEPARTEMENTS = {
    "01": "Ain", "02": "Aisne", "03": "Allier", "04": "Alpes-de-Haute-Provence", "05": "Hautes-Alpes",
    "06": "Alpes-Maritimes", "07": "Ardèche", "08": "Ardennes", "09": "Ariège", "10": "Aube", "11": "Aude",
    "12": "Aveyron", "13": "Bouches-du-Rhône", "14": "Calvados", "15": "Cantal", "16": "Charente",
    "17": "Charente-Maritime", "18": "Cher", "19": "Corrèze", "2A": "Corse-du-Sud", "2B": "Haute-Corse",
    "21": "Côte-d'Or", "22": "Côtes-d'Armor", "23": "Creuse", "24": "Dordogne", "25": "Doubs", "26": "Drôme",
    "27": "Eure", "28": "Eure-et-Loir", "29": "Finistère", "30": "Gard", "31": "Haute-Garonne", "32": "Gers",
    "33": "Gironde", "34": "Hérault", "35": "Ille-et-Vilaine", "36": "Indre", "37": "Indre-et-Loire",
    "38": "Isère", "39": "Jura", "40": "Landes", "41": "Loir-et-Cher", "42": "Loire", "43": "Haute-Loire",
    "44": "Loire-Atlantique", "45": "Loiret", "46": "Lot", "47": "Lot-et-Garonne", "48": "Lozère",
    "49": "Maine-et-Loire", "50": "Manche", "51": "Marne", "52": "Haute-Marne", "53": "Mayenne",
    "54": "Meurthe-et-Moselle", "55": "Meuse", "56": "Morbihan", "57": "Moselle", "58": "Nièvre", "59": "Nord",
    "60": "Oise", "61": "Orne", "62": "Pas-de-Calais", "63": "Puy-de-Dôme", "64": "Pyrénées-Atlantiques",
    "65": "Hautes-Pyrénées", "66": "Pyrénées-Orientales", "67": "Bas-Rhin", "68": "Haut-Rhin", "69": "Rhône",
    "70": "Haute-Saône", "71": "Saône-et-Loire", "72": "Sarthe", "73": "Savoie", "74": "Haute-Savoie",
    "75": "Paris", "76": "Seine-Maritime", "77": "Seine-et-Marne", "78": "Yvelines", "79": "Deux-Sèvres",
    "80": "Somme", "81": "Tarn", "82": "Tarn-et-Garonne", "83": "Var", "84": "Vaucluse", "85": "Vendée",
    "86": "Vienne", "87": "Haute-Vienne", "88": "Vosges", "89": "Yonne", "90": "Territoire de Belfort",
    "91": "Essonne", "92": "Hauts-de-Seine", "93": "Seine-Saint-Denis", "94": "Val-de-Marne", "95": "Val-d'Oise",
}
MIN_STATIONS_DEP = 15      # un département n'est classé qu'avec 15 stations au moins


def code_departement(cp):
    cp = str(cp or "").strip()
    if len(cp) != 5 or not cp.isdigit():
        return None
    if cp.startswith("20"):
        return "2A" if cp < "20200" else "2B"
    return cp[:2] if cp[:2] in DEPARTEMENTS else None


def page_departements(stations, releve, maintenant):
    """Classement des départements de métropole par prix moyen du gazole. Retourne (html, csv)."""
    pv = prix_valides(stations, maintenant)
    par = {}
    for c in ("gazole", "e10"):
        for p, s, d in pv[c]:
            dep = code_departement(s.get("cp"))
            if dep:
                par.setdefault(dep, {}).setdefault(c, []).append(p)
    lignes = []
    for dep, v in par.items():
        g, e = v.get("gazole", []), v.get("e10", [])
        if len(g) >= MIN_STATIONS_DEP:
            lignes.append((dep, DEPARTEMENTS[dep], sum(g) / len(g), len(g), (sum(e) / len(e)) if len(e) >= MIN_STATIONS_DEP else None))
    if len(lignes) < 60:
        return None, None
    lignes.sort(key=lambda x: x[2])
    jour = releve.astimezone(PARIS).strftime("%d/%m/%Y")
    moins, plus = lignes[0], lignes[-1]
    reponse = (f"Au {jour}, le département le moins cher pour le gazole est {moins[1]} ({moins[0]}), à {eur2(moins[2])} le litre en moyenne, "
               f"et le plus cher est {plus[1]} ({plus[0]}), à {eur2(plus[2])} ({len(lignes)} départements classés, métropole).")
    tr = "".join(f"<tr><td>{i}</td><td>{html.escape(nom)} ({dep})</td><td>{eur(g)}</td><td>{eur(e) if e else 'n.c.'}</td><td>{n}</td></tr>"
                 for i, (dep, nom, g, n, e) in enumerate(lignes, 1))
    titre = "Département où le gazole est le moins cher aujourd’hui : classement"
    desc = f"Classement des {len(lignes)} départements de métropole par prix moyen du gazole au {jour} : le moins cher est {moins[1]} ({eur2(moins[2])}). Données officielles, fichier CSV."
    qa = reponse
    qb = f"Seuls les départements avec au moins {MIN_STATIONS_DEP} stations déclarant un prix récent sont classés. Le prix moyen est une moyenne simple des prix des stations du département, sans pondération par le trafic."
    ld = jsonld(titre, desc, "prix-carburants/departements/", [("Carbu Plus", ""), ("Prix des carburants", "prix-carburants/"), ("Départements", "prix-carburants/departements/")],
                [("Dans quel département le gazole est-il le moins cher ?", qa), ("Comment ce classement est-il calculé ?", qb)], releve)
    h = entete(titre, desc, "prix-carburants/departements/", 2, ld)
    h += f"""
    <p><a href="../">← Prix des carburants par ville</a></p>
    <h1>Gazole : le département le moins cher aujourd’hui</h1>
    <p class="lead"><strong>{html.escape(reponse)}</strong></p>
    <section>
      <h2>Classement des départements, du moins cher au plus cher</h2>
      <table>
        <thead><tr><th>Rang</th><th>Département</th><th>Gazole (moyenne)</th><th>SP95-E10 (moyenne)</th><th>Stations (gazole)</th></tr></thead>
        <tbody>{tr}</tbody>
      </table>
      <p><a href="departements.csv">Télécharger le classement en fichier CSV</a> (données ouvertes, à réutiliser en citant Carbu Plus et la source ci-dessous).</p>
    </section>
    <section>
      <h2>Questions fréquentes</h2>
      <h3>Dans quel département le gazole est-il le moins cher ?</h3>
      <p class="muted">{html.escape(qa)}</p>
      <h3>Comment ce classement est-il calculé ?</h3>
      <p class="muted">{html.escape(qb)}</p>
    </section>

{bloc_appli("prix-departements")}
{bloc_source(releve, "du département")}"""
    h += pied(2)
    csv = "rang;code_departement;departement;gazole_moyenne_eur_litre;nb_stations_gazole;sp95_e10_moyenne_eur_litre\n" + "".join(
        f"{i};{dep};{nom};{g:.3f};{n};{'' if e is None else f'{e:.3f}'}\n" for i, (dep, nom, g, n, e) in enumerate(lignes, 1))
    return h, csv


def page_france(stations, villes_ok, releve, maintenant):
    """Page nationale « prix du gazole / carburants aujourd'hui »."""
    pv = prix_valides(stations, maintenant)
    res = {}
    for c, lib in CARBURANTS:
        L = [p for p, s, d in pv[c]]
        if len(L) >= 100:
            L.sort()
            res[c] = (lib, sum(L) / len(L), L[len(L) // 2], len(L))
    if "gazole" not in res or "e10" not in res:
        return None
    jour = releve.astimezone(PARIS).strftime("%d/%m/%Y")
    g, e = res["gazole"], res["e10"]
    reponse = (f"Au {jour}, le gazole coûte en moyenne {eur2(g[1])} le litre en France (prix médian {eur2(g[2])}) "
               f"et le SP95-E10 {eur2(e[1])} (médian {eur2(e[2])}). Relevé du {fmt_date(releve)}, sur {g[3]} stations pour le gazole.")
    lignes = "".join(f"<tr><td>{lib}</td><td>{eur(moy)}</td><td>{eur(med)}</td><td>{n}</td></tr>" for lib, moy, med, n in res.values())
    titre = "Prix du gazole aujourd’hui en France : moyenne nationale du jour"
    desc = f"Prix du gazole aujourd’hui : {eur2(g[1])} le litre en moyenne en France, SP95-E10 {eur2(e[1])} (relevé officiel du {jour}). Moyenne et médiane par carburant, source data.gouv.fr."
    villes = "".join(f'<li><a href="../{slug}/">{html.escape(nom)}</a> — gazole {eur2(r["gazole"][1]) if "gazole" in r else "n.c."}</li>' for nom, slug, r in villes_ok[:12])
    qa = f"{eur2(g[1])} le litre en moyenne en France au {jour}. Le prix réel dépend de la station : consultez la page de votre ville ou l’appli pour voir les stations les moins chères autour de vous."
    qb = "Chaque station fixe librement son prix. Il varie selon la région, le type de station et le réseau."
    ld = jsonld(titre, desc, "prix-carburants/france/", [("Carbu Plus", ""), ("Prix des carburants", "prix-carburants/"), ("France", "prix-carburants/france/")],
                [("Quel est le prix du gazole aujourd’hui ?", qa), ("Pourquoi le prix varie-t-il d’une station à l’autre ?", qb)], releve)
    h = entete(titre, desc, "prix-carburants/france/", 2, ld)
    h += f"""
    <p><a href="../">← Prix des carburants par ville</a></p>
    <h1>Prix du gazole aujourd’hui en France</h1>
    <p class="lead"><strong>{html.escape(reponse)}</strong></p>
    <section>
      <h2>Prix moyens nationaux par carburant</h2>
      <table>
        <thead><tr><th>Carburant</th><th>Moyenne</th><th>Médiane</th><th>Stations</th></tr></thead>
        <tbody>{lignes}</tbody>
      </table>
      <p class="muted">La médiane est le prix du milieu : la moitié des stations est moins chère. Moyenne simple des prix déclarés par les stations, recalculée chaque jour.</p>
    </section>
    <section>
      <h2>Et dans votre ville ?</h2>
      <ul>{villes}</ul>
      <p><a href="../">Toutes les villes</a> · <a href="../autoroute/">Prix sur autoroute</a> · <a href="../departements/">Département le moins cher</a></p>
    </section>

{bloc_appli("prix-france")}
    <section>
      <h2>Questions fréquentes</h2>
      <h3>Quel est le prix du gazole aujourd’hui ?</h3>
      <p class="muted">{html.escape(f"{eur2(g[1])} le litre en moyenne en France au {jour}. Le prix réel dépend de la station : consultez la page de votre ville ou l’appli pour voir les stations les moins chères autour de vous.")}</p>
      <h3>Pourquoi le prix varie-t-il d’une station à l’autre ?</h3>
      <p class="muted">Chaque station fixe librement son prix. Il varie selon la région, le type de station et le réseau.</p>
    </section>

{bloc_source(releve, "de France")}"""
    h += pied(2)
    return h


def maj_sitemap(urls, aujourdhui):
    chemin = os.path.join(RACINE, "sitemap.xml")
    txt = open(chemin, encoding="utf-8").read()
    txt = re.sub(r"\s*<url><loc>https://carbuplus\.fr/prix-carburants/[^<]*</loc>[^\n]*</url>", "", txt)
    ajout = "".join(f"\n  <url><loc>https://carbuplus.fr/{u}</loc><lastmod>{aujourdhui}</lastmod></url>" for u in urls)
    txt = txt.replace("</urlset>", ajout.lstrip("\n") + "\n</urlset>")
    open(chemin, "w", encoding="utf-8").write(txt)


def main():
    essai = "--essai" in sys.argv
    brut = charger()
    if len(brut) < 5000:
        sys.exit(f"Flux trop petit ({len(brut)} stations) : on ne publie rien.")
    maintenant = datetime.now(timezone.utc)
    dates = []
    for s in brut:
        for c, _ in CARBURANTS:
            d = parse_date(s.get(c + "_maj"))
            if d and d <= maintenant + timedelta(hours=2):
                dates.append(d)
    if not dates:
        sys.exit("Aucune date de mise à jour exploitable : on ne publie rien.")
    releve = max(dates)
    if maintenant - releve > timedelta(days=2):
        sys.exit(f"Flux trop ancien ({releve}) : on ne publie rien.")
    print(f"Stations : {len(brut)} ; relevé le plus récent : {releve.isoformat()}")

    villes = json.load(open(os.path.join(RACINE, "scripts", "villes.json"), encoding="utf-8"))
    pages, ok = {}, []
    for nom, slug, dep in villes:
        st = [s for s in brut if station_de_ville(s, nom, dep)]
        h, r = page_ville(nom, slug, dep, st, releve, maintenant)
        if h is None:
            print(f"- {nom} : trop peu de données ({len(st)} stations), page non générée")
            continue
        pages[f"prix-carburants/{slug}/index.html"] = h
        ok.append((nom, slug, r))
        if essai and nom in ("Paris", "Lyon", "Toulouse", "Calais", "Brest"):
            print(f"CONTRÔLE {nom} : {len(st)} stations ; " + " ; ".join(f"{v[0]} moy {v[1]:.3f} min {v[2]:.3f} (n={v[3]})" for v in r.values()))
    if len(ok) < 30:
        sys.exit(f"Seulement {len(ok)} villes valides : on ne publie rien.")
    pages["prix-carburants/index.html"] = page_index(ok, releve)
    h, res = page_autoroute(brut, releve, maintenant)
    if h:
        pages["prix-carburants/autoroute/index.html"] = h
        print("AUTOROUTE : " + " ; ".join(f"{v[0]} A {v[1]:.3f} / R {v[2]:.3f} (n={v[3]}/{v[4]})" for v in res.values()))
    h = page_france(brut, ok, releve, maintenant)
    if h:
        pages["prix-carburants/france/index.html"] = h
        print("FRANCE : page nationale générée")
    h, csv = page_departements(brut, releve, maintenant)
    if h:
        pages["prix-carburants/departements/index.html"] = h
        pages["prix-carburants/departements/departements.csv"] = csv
        if essai:
            for l in csv.splitlines()[:4]:
                print("DEPARTEMENTS " + l)
            for l in csv.splitlines():
                if l.split(";")[1] in ("75", "69", "31", "29", "62"):
                    print("CONTROLE DEPARTEMENT " + l)
    print(f"{len(pages)} pages prêtes.")
    if essai:
        print("Mode essai : rien n'est écrit.")
        return
    import shutil
    dossier = os.path.join(RACINE, "prix-carburants")
    shutil.rmtree(dossier, ignore_errors=True)
    for chemin, contenu in pages.items():
        p = os.path.join(RACINE, chemin)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "w", encoding="utf-8").write(contenu)
    urls = ["prix-carburants/"] + sorted(c[:-len("index.html")] for c in pages if c.endswith("index.html") and c != "prix-carburants/index.html")
    maj_sitemap(urls, releve.astimezone(PARIS).strftime("%Y-%m-%d"))


if __name__ == "__main__":
    main()
