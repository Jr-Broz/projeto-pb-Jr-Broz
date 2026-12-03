#!/usr/bin/env bash
export LC_ALL=C
source ~/md-tp4/bin/activate
cd ~/projeto-pb/tp4
for S in 11 23 42; do
  echo "═══ semente $S ═══"
  xvfb-run -a -s "-screen 0 1280x1024x24" \
    python capturar_frames.py --frames 400 --saida "quadros-s$S" --semente "$S"
  echo "  -> $(ls quadros-s$S 2>/dev/null | wc -l) arquivos"
done
echo "TOTAL: $(cat quadros-s*/estado.csv 2>/dev/null | grep -vc '^indice') quadros"
