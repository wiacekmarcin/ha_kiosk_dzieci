#!/usr/bin/env bash
# Obrazki zegarów z Twemoji (CC-BY 4.0, https://github.com/jdecked/twemoji):
# SVG z jsDelivr -> PNG 256x256 w assets/icons. Wymaga: curl, rsvg-convert (librsvg2-bin).
set -euo pipefail
cd "$(dirname "$0")/.."
BASE=https://cdn.jsdelivr.net/gh/jdecked/twemoji@15.1.0/assets/svg
OUT=assets/icons
mkdir -p "$OUT"
# nazwa pliku = kod emoji
declare -A ICONS=(
  [sen]=1f6cc            # osoba w łóżku
  [mycie]=1f9fc          # mydło
  [sniadanie]=1f963      # miska z łyżką
  [zeby]=1faa5           # szczoteczka do zębów
  [ubieranie]=1f455      # koszulka
  [przedszkole]=1f9f8    # miś
  [czas_wolny]=1f6dd     # zjeżdżalnia (też plac zabaw w weekend)
  [zabawa]=1f9e9         # puzzle - zabawa w weekend
  [obiad]=1f372          # garnek z jedzeniem
  [kolacja]=1f37d        # talerz ze sztućcami
  [kapiel]=1f6c1         # wanna
  [ksiazka]=1f4d6        # otwarta książka - czytanie przed snem
  [zima]=2744            # płatek śniegu
  [wiosna]=1f337         # tulipan
  [lato]=2600            # słońce
  [jesien]=1f342         # opadające liście
  [gra_kolko]=23-20e3    # krzyżyk w kratce (#) - kółko i krzyżyk
  [gra_warcaby]=1f3c1    # flaga w szachownicę - warcaby
  [gra_szachy]=265f      # pionek szachowy
  [gra_paint]=1f3a8      # paleta malarza - rysowanie
  [gra_kostka]=1f3b2     # kostka do gry
  [gra_kropki]=1f533     # kwadrat z ramką - kropki
  [gra_statki]=1f6a2     # statek - statki
  [gra_pkropki]=1f534    # czerwona kropka - polskie kropki
  [gra_tetris]=1f9f1     # cegła - tetris
  [gra_waz]=1f40d        # wąż
  [gra_pilkarzyki]=26bd  # piłka - piłkarzyki na papierze
  [gra_czworki]=1f7e1    # żółte kółko - czwórki
  [gra_reversi]=26ab     # czarne kółko - reversi
  [gra_memory]=1f0cf     # karta z jokerem - memory
  [gra_sudoku]=1f522     # cyfry 1234 - sudoku
  [gra_przesuwanka]=1f9e9  # puzzle - przesuwanka
  [gra_mastermind]=1f7e2   # zielone kółko - zgadnij kolory
  [gra_labirynt]=1f9ed   # kompas - labirynt
  [gra_wyscigi]=1f3ce    # wyścigówka - Pixel Wheels (osobne APK)
  [gra_sonic]=1f994      # jeż - Sonic (osobne APK)
  [gra_surge]=1f407      # królik - Open Surge (osobne APK)
  # Memory: pary zwierzątek
  [mem_pies]=1f436 [mem_kot]=1f431 [mem_mysz]=1f42d [mem_chomik]=1f439
  [mem_krolik]=1f430 [mem_lis]=1f98a [mem_mis]=1f43b [mem_panda]=1f43c
  [mem_koala]=1f428 [mem_tygrys]=1f42f [mem_lew]=1f981 [mem_krowa]=1f42e
  [mem_swinka]=1f437 [mem_zaba]=1f438 [mem_malpa]=1f435 [mem_kura]=1f414
  [mem_pingwin]=1f427 [mem_jednorozec]=1f984
  # Sudoku 4x4: owoce zamiast cyfr
  [sud_1]=1f34e [sud_2]=1f34c [sud_3]=1f347 [sud_4]=1f353
)
for name in "${!ICONS[@]}"; do
  code=${ICONS[$name]}
  curl -fsSL "$BASE/$code.svg" -o "/tmp/tw_$code.svg"
  rsvg-convert -w 256 -h 256 "/tmp/tw_$code.svg" -o "$OUT/$name.png"
  rm -f "/tmp/tw_$code.svg"
  echo "$name <- $code"
done
