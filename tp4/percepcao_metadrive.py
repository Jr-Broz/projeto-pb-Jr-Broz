#!/usr/bin/env python3
"""TP4 item 3 - pipeline de percepcao veicular no MetaDrive.

(a) conversao para HSV e mascara de cor
(b) Canny edge detection
(c) Hough Transform para as linhas das faixas
    + HoughCircles (sinais circulares) e Harris Corner (sinais poligonais)

Salva, por frame amostrado:
  bruto_NNN.png    - o frame da camera sintetica
  etapas_NNN.png   - as tres etapas lado a lado (evidencia do enunciado)
  anotado_NNN.png  - faixas, circulos e cantos sobrepostos
"""
import argparse
import os

import cv2
import numpy as np

SAIDA = os.path.expanduser("~/projeto-pb/tp4/saidas")


# ───────────────────────────────── (a) HSV + mascara de cor
def mascara_cor(bgr):
    """Faixas sao brancas ou amarelas. Em HSV isso separa bem do asfalto:
    branco = saturacao baixa com valor alto; amarelo = matiz 15..38."""
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    branco = cv2.inRange(hsv, (0, 0, 165), (180, 50, 255))
    amarelo = cv2.inRange(hsv, (15, 70, 110), (38, 255, 255))
    return cv2.bitwise_or(branco, amarelo)


def recorte_via(mask, topo=0.55):
    """Mantem so' a metade inferior: o resto e' ceu e horizonte, e tudo que
    o Hough achar la' em cima e' ruido garantido."""
    h, w = mask.shape[:2]
    # Trapezio, nao retangulo: a base do morro de areia fica ABAIXO do
    # horizonte e e' clara e pouco saturada, igual a faixa branca. O
    # retangulo deixava ela entrar inteira na mascara.
    poly = np.array([[(int(w * -0.10), h), (int(w * 0.38), int(h * topo)),
                      (int(w * 0.62), int(h * topo)), (int(w * 1.10), h)]], np.int32)
    janela = np.zeros_like(mask)
    cv2.fillPoly(janela, poly, 255)
    return cv2.bitwise_and(mask, janela)


# ───────────────────────────────── (b) Canny  e  (c) Hough
def detectar_faixas(bgr, topo=0.55, limiar_hough=None, comp_min=None, vao_max=None):
    """Parametros do Hough RELATIVOS a largura. Em pixels fixos eles so'
    valem na resolucao em que foram calibrados: a 480 px achavam ~38
    segmentos, a 320 px cairam para ~13 e perderam a faixa."""
    larg = bgr.shape[1]
    limiar_hough = limiar_hough or max(16, int(larg * 0.05))
    comp_min = comp_min or max(10, int(larg * 0.04))
    vao_max = vao_max or max(28, int(larg * 0.17))
    mask = recorte_via(mascara_cor(bgr), topo)
    bordas = cv2.Canny(mask, 50, 150)
    linhas = cv2.HoughLinesP(bordas, rho=1, theta=np.pi / 180,
                             threshold=limiar_hough,
                             minLineLength=comp_min, maxLineGap=vao_max)
    return mask, bordas, (linhas if linhas is not None else np.empty((0, 1, 4), int))


def separar_lados(linhas, largura):
    """Faixa da esquerda tem inclinacao negativa, a da direita positiva.
    Linhas quase horizontais sao descartadas: faixa nao fica deitada."""
    esq, dir_, meio = [], [], largura / 2.0
    for x1, y1, x2, y2 in linhas[:, 0]:
        seg = (x1, y1, x2, y2)
        cx = (x1 + x2) / 2.0
        if x2 == x1:                       # vertical: decide so' pela posicao
            (esq if cx < meio else dir_).append(seg)
            continue
        m = (y2 - y1) / (x2 - x1)
        if abs(m) < 0.18:                  # era 0.35 -- numa curva a faixa
            continue                       # fica deitada e sumia inteira
        if m < 0 and cx < meio * 1.30:
            esq.append(seg)
        elif m > 0 and cx > meio * 0.70:
            dir_.append(seg)
    return esq, dir_


# ───────────────────────────────── sinais: circulos e cantos
def sinais_circulares(bgr):
    cinza = cv2.medianBlur(cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY), 5)
    c = cv2.HoughCircles(cinza, cv2.HOUGH_GRADIENT, dp=1.2, minDist=20,
                         param1=110, param2=32, minRadius=5, maxRadius=70)
    return np.uint16(np.around(c))[0] if c is not None else []


def cantos_harris(bgr, fracao=0.14, maximo=60, topo=0.45):
    """Harris so' na faixa de altura onde um sinal de transito apareceria.
    Sem isso, 300 a 470 pontos caiam no morro e no ceu -- evidencia que
    parece detectar tudo e nao distingue nada."""
    h = bgr.shape[0]
    cinza = np.float32(cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY))
    resposta = cv2.dilate(cv2.cornerHarris(cinza, 2, 3, 0.04), None)
    resposta[: int(h * topo), :] = 0.0
    resposta[int(h * 0.92) :, :] = 0.0
    ys, xs = np.where(resposta > fracao * resposta.max())
    pts = list(zip(xs.tolist(), ys.tolist()))
    return pts[:: max(1, len(pts) // maximo)] if pts else []


# ───────────────────────────────── desenho
def anotar(bgr, esq, dir_, circulos, cantos):
    out = bgr.copy()
    for x1, y1, x2, y2 in esq:
        cv2.line(out, (x1, y1), (x2, y2), (0, 230, 0), 3)
    for x1, y1, x2, y2 in dir_:
        cv2.line(out, (x1, y1), (x2, y2), (0, 170, 255), 3)
    for x, y, r in circulos:
        cv2.circle(out, (int(x), int(y)), int(r), (255, 80, 0), 2)
        cv2.circle(out, (int(x), int(y)), 2, (255, 80, 0), 3)
    for x, y in cantos:
        cv2.circle(out, (int(x), int(y)), 1, (190, 0, 190), -1)
    txt = f"faixas esq {len(esq)} | dir {len(dir_)} | circulos {len(circulos)} | cantos {len(cantos)}"
    cv2.rectangle(out, (0, 0), (out.shape[1], 22), (0, 0, 0), -1)
    cv2.putText(out, txt, (6, 15), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (255, 255, 255), 1)
    return out


def montagem(bgr, mask, bordas):
    def rotular(img, t):
        if img.ndim == 2:
            img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
        img = img.copy()
        cv2.rectangle(img, (0, 0), (img.shape[1], 20), (0, 0, 0), -1)
        cv2.putText(img, t, (5, 14), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (255, 255, 255), 1)
        return img
    return np.hstack([rotular(bgr, "(a) frame + HSV"),
                      rotular(mask, "(a) mascara de cor"),
                      rotular(bordas, "(b) Canny")])


# ───────────────────────────────── captura do MetaDrive
def abrir_env(largura, altura, semente):
    from metadrive.envs.metadrive_env import MetaDriveEnv
    from metadrive.component.sensors.rgb_camera import RGBCamera
    from metadrive.policy.idm_policy import IDMPolicy

    base = dict(use_render=False, image_observation=True,
                sensors={"rgb_camera": (RGBCamera, largura, altura)},
                vehicle_config=dict(image_source="rgb_camera"),
                stack_size=1, agent_policy=IDMPolicy,
                traffic_density=0.15, num_scenarios=2, start_seed=semente,
                accident_prob=0.3)
    for extra in ({"norm_pixel": False}, {}):
        try:
            return MetaDriveEnv({**base, **extra})
        except Exception as e:
            print("  config rejeitada:", type(e).__name__, str(e)[:120])
    raise SystemExit("nao consegui criar o env")


def pegar_frame(env, obs):
    """Tenta a camera frontal explicita (capo do carro). Se a assinatura
    do perceive for outra nesta versao, cai para a observacao padrao."""
    try:
        agente = getattr(env, "agent", None) or env.vehicle
        cam = env.engine.get_sensor("rgb_camera")
        img = cam.perceive(to_float=False, new_parent_node=agente.origin,
                           position=(0.0, 0.0, 2.2), hpr=(0, -3, 0))
        return np.asarray(img), "camera frontal"
    except Exception:
        img = obs["image"][..., -1]
        if img.dtype != np.uint8:
            img = (img * 255).clip(0, 255).astype(np.uint8)
        return img, "observacao padrao"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames", type=int, default=60, help="passos de simulacao")
    ap.add_argument("--salvar-cada", type=int, default=15)
    ap.add_argument("--largura", type=int, default=480)
    ap.add_argument("--altura", type=int, default=320)
    ap.add_argument("--topo", type=float, default=0.55, help="onde comeca o recorte da via")
    ap.add_argument("--semente", type=int, default=0)
    a = ap.parse_args()

    os.makedirs(SAIDA, exist_ok=True)
    env = abrir_env(a.largura, a.altura, a.semente)
    obs, _ = env.reset()
    origem = None
    n = 0

    for passo in range(a.frames):
        obs, r, term, trunc, info = env.step([0.0, 0.6])
        if passo % a.salvar_cada:
            continue

        bgr, origem = pegar_frame(env, obs)
        if bgr.ndim == 3 and bgr.shape[2] == 3:
            bgr = np.ascontiguousarray(bgr[..., ::-1]) if bgr[..., 0].mean() < bgr[..., 2].mean() else np.ascontiguousarray(bgr)

        mask, bordas, linhas = detectar_faixas(bgr, a.topo)
        esq, dir_ = separar_lados(linhas, bgr.shape[1])
        circ = sinais_circulares(bgr)
        cantos = cantos_harris(bgr)

        cv2.imwrite(f"{SAIDA}/bruto_{n:03d}.png", bgr)
        cv2.imwrite(f"{SAIDA}/etapas_{n:03d}.png", montagem(bgr, mask, bordas))
        cv2.imwrite(f"{SAIDA}/anotado_{n:03d}.png", anotar(bgr, esq, dir_, circ, cantos))
        print(f"  {n:03d}  Hough={len(linhas):3d}  esq={len(esq):2d} dir={len(dir_):2d}"
              f"  circulos={len(circ):2d}  cantos={len(cantos):3d}")
        n += 1

        if term or trunc:
            obs, _ = env.reset()

    env.close()
    print(f"\nfonte da imagem: {origem}")
    print(f"{n} frames salvos em {SAIDA}")


if __name__ == "__main__":
    main()
