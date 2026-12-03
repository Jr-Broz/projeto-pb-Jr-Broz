#!/usr/bin/env bash
set -o pipefail; export LC_ALL=C
source ~/projeto-pb/ros2_ws/install/setup.bash
EVID=~/projeto-pb/docs/evidencias/tp4
cd "$EVID" || exit 1

echo "── gravar_pose escutando (use_sim_time, para o relogio do bag) ──"
ros2 launch aula16_arvore analise.launch.py saida:="$EVID/sessao.csv" \
  >/tmp/gravar_pose.log 2>&1 &
GP=$!
sleep 5

echo "── tocando o bag com --clock ──"
ros2 bag play sessao-tp4 --clock 2>&1 | tail -5

sleep 3
kill -INT $GP 2>/dev/null; wait $GP 2>/dev/null
echo; echo "── CSV ──"; wc -l "$EVID/sessao.csv"

cd ~/projeto-pb/tp4
echo; echo "── a regua ──"
python3 medir_sessao.py "$EVID/sessao.csv" | tee "$EVID/medir-sessao.txt"
echo; echo "── a figura ──"
python3 plotar_trajetoria.py "$EVID/sessao.csv" --saida "$EVID/trajetoria.png"
ls -la "$EVID"
