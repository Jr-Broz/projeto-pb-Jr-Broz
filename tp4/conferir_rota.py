#!/usr/bin/env python3
"""Confere cada ponto da rota contra o mapa que o Nav2 vai usar.

Um goal dentro de obstaculo, ou a menos de robot_radius dele, e' recusado
pelo planejador -- e a mensagem nao diz que o problema e' o ponto.
"""
import sys, yaml, numpy as np
from pathlib import Path

ROTA = [-3.1, 2.5, 3.14, -3.1, -2.5, 3.14, 3.1, 2.5, -0.0,
        3.1, -2.5, -0.0, -0.0, 2.1, 1.57]
RAIO = 0.22

mapa_yaml = Path.home()/"projeto-pb/maps/mapa.yaml"
m = yaml.safe_load(mapa_yaml.read_text())
pgm = mapa_yaml.parent / m['image']
res, ox, oy = m['resolution'], m['origin'][0], m['origin'][1]
ocup_thr = m.get('occupied_thresh', 0.65)

with open(pgm, 'rb') as f:
    assert f.readline().strip() in (b'P5', b'P2'), "PGM inesperado"
    linha = f.readline()
    while linha.startswith(b'#'):
        linha = f.readline()
    w, h = map(int, linha.split())
    maxv = int(f.readline())
    img = np.frombuffer(f.read(w*h), dtype=np.uint8).reshape(h, w)

ocupado = ((255 - img.astype(float)) / 255.0) > ocup_thr
print(f"mapa {w}x{h} px, res {res} m/px, origem ({ox}, {oy})")
print(f"{ocupado.sum()} celulas ocupadas\n")

raio_px = int(np.ceil(RAIO / res))
ruim = 0
for i in range(0, len(ROTA), 3):
    x, y, yaw = ROTA[i:i+3]
    col = int(round((x - ox) / res))
    row = h - 1 - int(round((y - oy) / res))
    if not (0 <= col < w and 0 <= row < h):
        print(f"  ({x:+.2f},{y:+.2f})  FORA DO MAPA"); ruim += 1; continue
    r0, r1 = max(0, row-raio_px), min(h, row+raio_px+1)
    c0, c1 = max(0, col-raio_px), min(w, col+raio_px+1)
    viz = ocupado[r0:r1, c0:c1]
    if ocupado[row, col]:
        print(f"  ({x:+.2f},{y:+.2f})  DENTRO DE OBSTACULO"); ruim += 1
    elif viz.any():
        print(f"  ({x:+.2f},{y:+.2f})  a menos de {RAIO} m de obstaculo"); ruim += 1
    else:
        print(f"  ({x:+.2f},{y:+.2f})  ok")

print(f"\n{ruim} ponto(s) problematico(s)" if ruim else "\ntodos os pontos livres")
