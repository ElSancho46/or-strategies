# Or : toutes les stratégies

Site statique : cours de l'or en direct (TradingView) et stratégies rejouées sur l'or, une page par stratégie.

- `gold.py` télécharge les cours (Yahoo Finance) et refait tous les calculs.
- `variantes.py` teste toutes les variantes de réglages sur un long historique intraday (mercredi et samedi, résultats dans la branche `donnees`).
- `site/direct.js` et `site/moteur.js` : stratégies tracées en direct dans le navigateur, mêmes règles que `variantes.py`. Graphique : lightweight-charts (Apache 2.0).
- `site/` contient le site, `site/data/` les derniers résultats.
- `.github/workflows/maj.yml` recalcule et publie chaque heure, du lundi au vendredi.

Essai local : `pip install -r requirements.txt && python gold.py && cp out/*.json site/data/ && python -m http.server -d site`

À but éducatif, pas un conseil en investissement.
