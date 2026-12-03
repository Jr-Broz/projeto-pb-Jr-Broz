#!/usr/bin/env python3
"""Le as placas do sala_aracne.sdf e imprime a rota no formato que o
no 'rota' da Aula 15 espera: [x, y, yaw] achatado.

Para cada placa, um ponto a 'recuo' metros dela, virado para a placa.
Assim a rota de patrulha e' a inspecao das aranhas, e nao coordenadas
inventadas a mao.
"""
import math, sys, xml.etree.ElementTree as ET
from pathlib import Path

SDF = Path.home()/"projeto-pb/ros2_ws/src/aracne_sim/worlds/sala_aracne.sdf"
RECUO = float(sys.argv[1]) if len(sys.argv) > 1 else 1.2

raiz = ET.parse(SDF).getroot()
pontos, nomes = [], []
for inc in raiz.iter('include'):
    uri = inc.findtext('uri') or ''
    if 'placa' not in uri:
        continue
    p = (inc.findtext('pose') or '0 0 0 0 0 0').split()
    x, y, yaw = float(p[0]), float(p[1]), float(p[5])
    gx, gy = x + RECUO*math.cos(yaw), y + RECUO*math.sin(yaw)
    olhar = math.atan2(y - gy, x - gx)
    pontos += [round(gx, 2), round(gy, 2), round(olhar, 2)]
    nomes.append(f"{uri.split('/')[-1].replace('placa_','')}: placa ({x:+.2f},{y:+.2f}) -> ponto ({gx:+.2f},{gy:+.2f})")

if not pontos:
    sys.exit("nenhuma placa encontrada em " + str(SDF))
for n in nomes:
    print("  " + n)
print("\nrota:=\"" + str(pontos) + "\"")
