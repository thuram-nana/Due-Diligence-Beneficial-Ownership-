#!/bin/sh
# Starts SIGIL Due Diligence for long lists: up to 20,000 people and 20,000 companies in one run. Needs Python 3.10 or newer.
# Without Python it opens SIGIL-Due-Diligence.html, which needs nothing and takes up to 5,000 of each.
cd "$(dirname "$0")" || exit 1
page="SIGIL-Due-Diligence.html"
for p in python3 python3.14 python3.13 python3.12 python3.11 python3.10 python; do
  at=$(command -v "$p" 2>/dev/null) || continue
  # A Mac without Apple's developer tools has a stand-in here that asks to install them
  if [ "$at" = /usr/bin/python3 ] && [ "$(uname)" = Darwin ] && ! xcode-select -p >/dev/null 2>&1; then continue; fi
  if "$p" -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then exec "$p" -m sigil_dd "$@"; fi
done
if [ -f "$page" ]; then
  echo "Python 3.10 or newer is not on this computer. The app opens in your browser and works without it."
  echo "Python 3.10 ou plus récent n’est pas sur cet ordinateur. L’application s’ouvre dans votre navigateur et marche sans lui."
  for o in open xdg-open; do
    if command -v "$o" >/dev/null 2>&1 && "$o" "$page" 2>/dev/null; then exit 0; fi
  done
  echo "Please open this file in your browser / Ouvrez ce fichier dans votre navigateur : $(pwd)/$page"
else
  echo "$page is not in this folder, and Python 3.10 or newer is not on this computer. Please unpack the whole ZIP first."
  echo "$page n’est pas dans ce dossier, et Python 3.10 ou plus récent n’est pas sur cet ordinateur. Décompressez d’abord tout le fichier ZIP."
fi
printf "Press Enter to close. / Appuyez sur Entrée pour fermer. "
read -r _
exit 1
