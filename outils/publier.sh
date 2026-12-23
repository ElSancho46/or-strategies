#!/bin/bash
# publier.sh <dossier> <cible> : copie un dossier de resultats dans la branche donnees, sans toucher au reste.
# La branche ne garde qu'une seule version (pas d'historique) ; on recommence si un autre robot a publie entre-temps.
set -euo pipefail
src=$(realpath "$1"); cible=$2; url="${DEPOT:-https://x-access-token:${TOKEN}@github.com/${GITHUB_REPOSITORY}}"; t=$(mktemp -d)
for essai in 1 2 3 4 5; do
  d="$t/$essai"
  if git clone -q --depth 1 --branch donnees "$url" "$d"; then vu=$(git -C "$d" rev-parse HEAD); else mkdir -p "$d"; git init -qb donnees "$d"; git -C "$d" remote add origin "$url"; vu=; fi
  mkdir -p "$d/$cible"; cp -r "$src/." "$d/$cible/"
  cd "$d"; git config user.name "github-actions[bot]"; git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
  git add -A
  c=$(git commit-tree "$(git write-tree)" -m "Résultats des tests")
  if git push -q --force-with-lease="donnees:$vu" origin "$c:refs/heads/donnees"; then echo "publié ($essai)"; exit 0; fi
  cd "$t"; sleep $((RANDOM%10+3))
done
echo "publication impossible"; exit 1
