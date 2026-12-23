# Toutes les stratégies de trading, testées

Site statique : 14 actifs (or, dollar index, 8 paires de devises, Nasdaq 100, S&P 500, Bitcoin, Ethereum), cours en direct et une page par stratégie.

- `gold.py` télécharge les cours (Yahoo Finance) et refait tous les calculs.
- `variantes.py` teste toutes les variantes de réglages sur un long historique intraday (de 1 minute à 1 jour, mercredi et samedi, résultats dans la branche `donnees`).
- `actifs.py` refait la même chose pour les 13 autres actifs (plusieurs fois par jour, grand test un week-end sur deux, workflow `actifs.yml`).
- `site/actifs.js` : liste des actifs, frais, sources du direct.
- `site/direct.js` et `site/moteur.js` : stratégies tracées en direct dans le navigateur, mêmes règles que `variantes.py`. Graphique : lightweight-charts (Apache 2.0).
- `site/` contient le site, `site/data/` les derniers résultats.
- `.github/workflows/maj.yml` recalcule et publie quatre fois par heure au plus (GitHub saute des créneaux), du lundi au vendredi. Le cours, les positions et les signaux sont recalculés en direct dans le navigateur (`site/direct.js`).

Essai local : `pip install -r requirements.txt && python gold.py && cp out/*.json site/data/ && python -m http.server -d site`

À but éducatif, pas un conseil en investissement.

Données : Yahoo Finance, archives publiques OANDA, Binance, et « Bitcoin Historical Data » de Zielak (CC BY-SA 4.0). Direct : OKX, Deriv, Kraken, Binance.

L'horloge (`.github/workflows/horloge.yml`) lance toutes ces mises à jour à l'heure et se relance toute seule, car les horaires programmés de GitHub sautent souvent.
