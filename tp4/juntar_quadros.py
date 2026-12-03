#!/usr/bin/env python3
"""Junta os quadros das varias sementes num conjunto so'.

Cada episodio do MetaDrive termina sozinho (~178 quadros), entao os 500 do
enunciado vem de varias sementes. Os nomes de arquivo se repetem entre as
pastas, por isso o prefixo: sem ele, quadro000.png de uma semente apaga o da
outra e o estado.csv passa a apontar para a imagem errada.
"""
import csv, shutil
from pathlib import Path

base = Path.home()/"projeto-pb/tp4"
destino = base/"quadros-todos"
destino.mkdir(exist_ok=True)

linhas, cab = [], None
for pasta in sorted(base.glob("quadros-s*")):
    csv_in = pasta/"estado.csv"
    if not csv_in.exists():
        print(f"  pulei {pasta.name}: sem estado.csv"); continue
    sem = pasta.name.split("-s")[-1]
    with open(csv_in, newline="") as f:
        r = csv.DictReader(f)
        cab = cab or r.fieldnames
        n = 0
        for lin in r:
            velho = pasta/lin["arquivo"]
            if not velho.exists():
                continue
            novo = f"s{sem}_{lin['arquivo']}"
            shutil.copy2(velho, destino/novo)
            lin["arquivo"] = novo
            linhas.append(lin); n += 1
    print(f"  {pasta.name}: {n} quadros")

with open(destino/"estado.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=cab); w.writeheader(); w.writerows(linhas)

print(f"\nTOTAL: {len(linhas)} quadros em {destino}")
from collections import Counter
print("rotulo sugerido:", dict(Counter(l["rotulo_sugerido"] for l in linhas)))
