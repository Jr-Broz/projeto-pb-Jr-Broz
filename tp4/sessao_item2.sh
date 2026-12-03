#!/usr/bin/env bash
set -o pipefail; export LC_ALL=C
source ~/projeto-pb/ros2_ws/install/setup.bash
EVID=~/projeto-pb/docs/evidencias/tp4
mkdir -p "$EVID"

echo "── esperando /scan ──"
timeout 40 ros2 topic echo /scan --once >/dev/null 2>&1 \
  && echo "  /scan ok" || { echo "  /scan NAO chegou - a janela 1 subiu?"; exit 1; }

echo "── esperando /amcl_pose ──"
timeout 60 ros2 topic echo /amcl_pose --once >/dev/null 2>&1 \
  && echo "  /amcl_pose ok" || { echo "  AMCL nao localizou - a janela 2 subiu?"; exit 1; }

cd "$EVID" && rm -rf sessao-tp4
echo "── gravando o bag ──"
ros2 bag record -o sessao-tp4 \
  /odom /amcl_pose /scan /cmd_vel /estado_vigia /dist_min /tf /tf_static \
  >/tmp/bag.log 2>&1 &
BAG=$!
sleep 4

ARV=$(ros2 pkg prefix aula16_arvore)/share/aula16_arvore/arvores/com_espera.xml
echo "── vigia: objetivo (3.1, 2.5), portao 0.5 m, espera 2 s ──"
echo "   arvore: $ARV"
ros2 run aula16_arvore vigia --ros-args \
  -p objetivo:="[3.1, 2.5, 0.0]" -p limiar_m:=0.5 -p espera_s:=2.0 \
  -p arvore:="$ARV" 2>&1 | tee "$EVID/vigia-saida.txt"

echo "── fechando o bag ──"
kill -INT $BAG 2>/dev/null; wait $BAG 2>/dev/null; sleep 2
ros2 bag info "$EVID/sessao-tp4"
echo; echo "disparos do portao:"
grep -ci "interromp\|cancel" "$EVID/vigia-saida.txt" || echo 0
