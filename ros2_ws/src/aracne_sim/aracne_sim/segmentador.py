#!/usr/bin/env python3
"""
═══════════════════════════════════════════════════════════════════════
 segmentador.py — segmentacao por instancia das placas, com a classe
 vinda do classificador do TP2. Publica /vision/segmented (G3.4).

 DOIS MODOS, o mesmo miolo:

   offline, sem ROS 2 (para ajustar):
     python3 segmentador.py --imagens ~/prova-*.png ~/demo-aracne.png
     python3 segmentador.py --imagens ~/demo-aracne.png --depurar

   dentro do ROS 2:
     python3 segmentador.py --ros
       le   /camera/image_raw
       pub  /vision/segmented    imagem com mascaras por classe, alpha 0.5
       pub  /vision/instancias   quantas placas foram achadas

 ── COMO FUNCIONA ─────────────────────────────────────────────────
 1. Acha as placas: elas sao as regioes claras e grandes da cena, com
    moldura branca contra a parede cinza. Otsu no canal V do HSV,
    fecha buracos, e fica com os contornos de area e formato
    plausiveis.
 2. Classifica cada instancia: recorta e passa pelo
    classificador_aranhas.onnx, o mesmo do TP2.
 3. Pinta: uma cor por CLASSE (nao por instancia), misturada a 0.5 so'
    onde ha mascara, contorno solido por instancia, e o nome da classe
    com fundo atras.

 A cor diz DE QUE TIPO e' o objeto. Quem quiser ver QUAL objeto e'
 (para enxergar fusao de instancias) usa --saida instancia.
═══════════════════════════════════════════════════════════════════════
"""
import argparse
import glob
import json
import os
import sys

import cv2
import numpy as np

cv2.setNumThreads(1)

CLASSES = [
    ('Black Widow', 'Viuva-negra'),
    ('Blue Tarantula', 'Tarantula-azul'),
    ('Red Knee Tarantula', 'Caranguejeira-joelho-vermelho'),
    ('Spiny-backed Orb-weaver', 'Aranha-espinhosa'),
    ('Yellow Garden Spider', 'Aranha-de-jardim-amarela'),
]
MEDIA = np.array([0.485, 0.456, 0.406], np.float32)
DESVIO = np.array([0.229, 0.224, 0.225], np.float32)
# Uma cor por classe (BGR). Escolhidas distintas tambem em tons de
# cinza, para o caso de a figura do relatorio sair impressa em P&B.
CORES = [(60, 60, 220), (220, 150, 40), (60, 180, 250),
         (90, 200, 90), (200, 90, 200)]
SEM_CLASSE = (150, 150, 150)

# ─────────────────────────────────────────── ficha taxonomica
# O enunciado pede reino, filo, subfilo, classe e caracteristicas, nao
# so' o nome. O indice e' o mesmo de CLASSES.
COMUM = {
    'reino': 'Animalia',
    'filo': 'Arthropoda',
    'subfilo': 'Chelicerata',
    'classe': 'Arachnida',
    'ordem': 'Araneae',
}
TAXONOMIA = [
    {'familia': 'Theridiidae', 'genero': 'Latrodectus',
     'especie': 'Latrodectus mactans',
     'caracteristicas': 'Femea preta brilhante com marca vermelha em '
                        'ampulheta no ventre. Veneno neurotoxico '
                        '(latrotoxina). Teia irregular, em emaranhado.'},
    {'familia': 'Theraphosidae', 'genero': 'Poecilotheria',
     'especie': 'Poecilotheria metallica',
     'caracteristicas': 'Caranguejeira arboricola de coloracao azul '
                        'metalica. Endemica de uma area restrita da '
                        'India e criticamente ameacada.'},
    {'familia': 'Theraphosidae', 'genero': 'Brachypelma',
     'especie': 'Brachypelma hamorii',
     'caracteristicas': 'Caranguejeira terrestre do Mexico, com faixas '
                        'alaranjadas nas articulacoes das patas. Possui '
                        'pelos urticantes de defesa.'},
    {'familia': 'Araneidae', 'genero': 'Gasteracantha',
     'especie': 'Gasteracantha cancriformis',
     'caracteristicas': 'Abdome rigido e largo com seis projecoes '
                        'espinhosas. Constroi teia orbicular. Ocorre em '
                        'regioes tropicais, inclusive no Brasil.'},
    {'familia': 'Araneidae', 'genero': 'Argiope',
     'especie': 'Argiope aurantia',
     'caracteristicas': 'Orbitela grande com padrao preto e amarelo. '
                        'Tece um estabilimento em zigue-zague no centro '
                        'da teia.'},
]


def ficha(indice, confianca):
    """Dicionario completo da especie, pronto para virar JSON."""
    d = dict(COMUM)
    d['nome_comum'] = CLASSES[indice][1]
    d['nome_ingles'] = CLASSES[indice][0]
    d.update(TAXONOMIA[indice])
    d['confianca'] = round(float(confianca), 3)
    return d


# ─────────────────────────────────────────────────── o detector
def _candidatos_otsu(bgr, depurar=None):
    """Caminho 1: a placa e' clara contra a parede."""
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    v = cv2.GaussianBlur(hsv[:, :, 2], (5, 5), 0)
    _, claro = cv2.threshold(v, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    nucleo = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
    claro = cv2.morphologyEx(claro, cv2.MORPH_CLOSE, nucleo, iterations=2)
    claro = cv2.morphologyEx(claro, cv2.MORPH_OPEN, nucleo, iterations=1)
    if depurar is not None:
        depurar['otsu'] = claro
    c, _ = cv2.findContours(claro, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    return list(c)


def _candidatos_otsu_escuro(bgr, depurar=None):
    """Caminho 3: a placa e' ESCURA contra a parede.

    Existe porque a placa da tarantula-azul dava zero candidatos em
    todas as nove combinacoes de filtro testadas: nao era filtro, era
    que os dois outros caminhos so' procuravam regiao clara. Uma placa
    mais escura que a parede vira buraco, e RETR_EXTERNAL entrega o
    contorno da PAREDE, que o filtro de area descarta.
    """
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    v = cv2.GaussianBlur(hsv[:, :, 2], (5, 5), 0)
    _, escuro = cv2.threshold(v, 0, 255,
                              cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    nucleo = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
    escuro = cv2.morphologyEx(escuro, cv2.MORPH_CLOSE, nucleo, iterations=2)
    escuro = cv2.morphologyEx(escuro, cv2.MORPH_OPEN, nucleo, iterations=1)
    if depurar is not None:
        depurar['otsu_escuro'] = escuro
    c, _ = cv2.findContours(escuro, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    return list(c)


def _candidatos_borda(bgr, depurar=None):
    """Caminho 2: a placa e' um quadrilatero com borda forte.

    Existe porque o Otsu sozinho falha quando a placa e' pequena na
    tela: ele separa os dois MAIORES grupos de pixels, que ai' passam a
    ser parede-contra-chao, e a placa some. Um detector que depende da
    proporcao do objeto na imagem nao serve num robo que se aproxima e
    se afasta. Este nao depende de histograma.
    """
    g = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    g = cv2.GaussianBlur(g, (5, 5), 0)
    med = float(np.median(g))
    baixo = int(max(10, 0.66 * med))
    alto = int(min(255, 1.33 * med))
    bordas = cv2.Canny(g, baixo, alto)
    nucleo = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
    bordas = cv2.dilate(bordas, nucleo, iterations=2)
    bordas = cv2.morphologyEx(bordas, cv2.MORPH_CLOSE, nucleo, iterations=2)
    if depurar is not None:
        depurar['bordas'] = bordas
    c, _ = cv2.findContours(bordas, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    saida = []
    for cc in c:
        per = cv2.arcLength(cc, True)
        ap = cv2.approxPolyDP(cc, 0.03 * per, True)
        if 4 <= len(ap) <= 8:
            saida.append(cv2.convexHull(cc))
    return saida


def achar_placas(bgr, area_min_pct=0.5, area_max_pct=70.0, depurar=None,
                 preenchimento=0.40, horizonte=0.40):
    """Contornos das placas, por dois caminhos independentes."""
    h_total, w = bgr.shape[:2]
    # O chao ocupa a metade de baixo do quadro e entra no histograma do
    # Otsu. Com ele dentro, o limiar poe parede, chao e placa todos do
    # lado claro, e o Caminho 1 devolve um contorno so', de 95% da tela,
    # que o filtro de area descarta. Pior: a ponta do mastro do robo
    # desce ate y~262 e fica colada na moldura preta da placa, entao a
    # caixa da regiao escura vai do topo ate la e o preenchimento cai
    # para 0.24-0.36 sempre que a FOTO da aranha e' clara. Foi isso que
    # zerou joelho-vermelho, tarantula-azul e viuva-negra, e nao as
    # escuras. Cortar em 0.40 da altura tira o chao e a ponta do mastro.
    # Medido nas tres: 0/3 antes, 3/3 depois, sem mexer em filtro nenhum.
    # Plato de 0.35 a 0.45; em 0.50 a ponta do mastro volta e zera de novo.
    h = h_total
    if 0.0 < horizonte < 1.0:
        bgr = bgr[:int(h_total * horizonte), :]
        h = bgr.shape[0]
    area_img = float(h * w)
    brutos = (_candidatos_otsu(bgr, depurar)
              + _candidatos_otsu_escuro(bgr, depurar)
              + _candidatos_borda(bgr, depurar))

    aceitos = []
    for c in brutos:
        a = cv2.contourArea(c)
        pct = 100.0 * a / area_img
        if not (area_min_pct <= pct <= area_max_pct):
            continue
        x, y, cw, ch = cv2.boundingRect(c)
        if cw < 20 or ch < 20:
            continue
        if not (0.25 <= cw / float(ch) <= 4.0):
            continue
        if a / float(cw * ch) < preenchimento:
            continue
        # Chao e parede encostam em MUITAS bordas; uma placa, no maximo
        # em duas. O chao toca esquerda+direita+baixo (3), a parede as
        # quatro. O limiar e' 3 de proposito: com 2, uma placa perto da
        # camera, que transborda em cima e embaixo, era descartada — e
        # foi exatamente isso que zerou a deteccao nas cinco provas.
        bordas = ((x <= 2) + (y <= 2) + (x + cw >= w - 2) + (y + ch >= h - 2))
        if bordas >= 3:
            continue
        aceitos.append((a, c, (x, y, cw, ch)))

    # Os dois caminhos costumam achar a MESMA placa. Fica o maior de
    # cada grupo que se sobrepoe muito, senao a mesma placa aparece
    # duas vezes na contagem de instancias.
    aceitos.sort(key=lambda t: -t[0])
    final = []
    for a, c, caixa in aceitos:
        x, y, cw, ch = caixa
        repetido = False
        for _, _, (x2, y2, w2, h2) in final:
            ix = max(0, min(x + cw, x2 + w2) - max(x, x2))
            iy = max(0, min(y + ch, y2 + h2) - max(y, y2))
            inter = ix * iy
            uniao = cw * ch + w2 * h2 - inter
            # Dois criterios. Sobreposicao mutua pega a MESMA placa vinda
            # de dois caminhos. Contencao pega o aninhado: a aranha
            # escura DENTRO da placa tem sobreposicao baixa com ela e
            # escapava, virando uma segunda instancia fantasma.
            contido = inter / float(cw * ch) if cw * ch else 0.0
            if (uniao > 0 and inter / uniao > 0.3) or contido > 0.7:
                repetido = True
                break
        if not repetido:
            final.append((a, c, caixa))

    saida = []
    for _, c, caixa in final:
        m = np.zeros((h_total, w), np.uint8)
        cv2.drawContours(m, [c], -1, 255, cv2.FILLED)
        saida.append((m.astype(bool), caixa, c))
    return saida


# ─────────────────────────────────────────────────── o classificador
class Classificador:

    def __init__(self, caminho=''):
        self.motor = ''
        self.lado = 224
        self.ses = self.net = None
        self.nome_entrada = ''
        c = caminho or self._procurar()
        if not c:
            return
        try:
            import onnxruntime as ort
            o = ort.SessionOptions()
            o.intra_op_num_threads = 1
            o.inter_op_num_threads = 1
            self.ses = ort.InferenceSession(c, o, providers=['CPUExecutionProvider'])
            ent = self.ses.get_inputs()[0]
            self.nome_entrada = ent.name
            self.lado = next((d for d in reversed(ent.shape) if isinstance(d, int)), 224)
            self.motor = 'onnxruntime'
        except Exception as e:
            print(f'  (classificador indisponivel: {e})', file=sys.stderr)

    @staticmethod
    def _procurar():
        nome = 'classificador_aranhas.onnx'
        casa = os.path.expanduser('~')
        for d in (os.getcwd(), casa, os.path.join(casa, 'Downloads'),
                  os.path.join(casa, 'Music')):
            p = os.path.join(d, nome)
            if os.path.isfile(p):
                return p
        return ''

    def prever(self, bgr):
        """(indice, confianca). (-1, 0.0) se nao ha classificador."""
        if not self.motor:
            return -1, 0.0
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        x = cv2.resize(rgb, (self.lado, self.lado),
                       interpolation=cv2.INTER_AREA).astype(np.float32) / 255.0
        x = (x - MEDIA) / DESVIO
        x = np.ascontiguousarray(np.expand_dims(x.transpose(2, 0, 1), 0))
        y = np.asarray(self.ses.run(None, {self.nome_entrada: x})[0]).reshape(-1)
        y = y.astype(np.float64)
        if abs(y.sum() - 1.0) > 1e-3 or y.min() < 0:
            y = np.exp(y - y.max()); y /= y.sum()
        i = int(y.argmax())
        return i, float(y[i])



# ═══════════════════════════════════════════════════════════════════
#  DETECTOR 2: YOLOv8-seg, em onnxruntime puro
#
#  Validado contra o ultralytics na mesma imagem: com limiar 0.25 e
#  0.10, mesma contagem e caixa com 1 px de diferenca. Em 0.05 aparecem
#  candidatos fracos que o ultralytics descarta e este nao — por isso o
#  padrao e' 0.25.
#
#  Roda sem PyTorch e sem ultralytics: o .onnx tem 13,8 MB e o
#  onnxruntime ja' esta' instalado para o classificador do TP2.
# ═══════════════════════════════════════════════════════════════════
import numpy as np


def letterbox(bgr, lado=640):
    """Redimensiona mantendo proporcao e preenche com cinza."""
    h, w = bgr.shape[:2]
    r = min(lado / h, lado / w)
    nh, nw = int(round(h * r)), int(round(w * r))
    import cv2
    red = cv2.resize(bgr, (nw, nh), interpolation=cv2.INTER_LINEAR)
    tela = np.full((lado, lado, 3), 114, np.uint8)
    dy, dx = (lado - nh) // 2, (lado - nw) // 2
    tela[dy:dy + nh, dx:dx + nw] = red
    return tela, r, dx, dy


class YoloSeg:

    def __init__(self, caminho, conf=0.25, iou=0.45, lado=640):
        import onnxruntime as ort
        o = ort.SessionOptions()
        o.intra_op_num_threads = 1
        o.inter_op_num_threads = 1
        self.ses = ort.InferenceSession(caminho, o,
                                        providers=['CPUExecutionProvider'])
        self.entrada = self.ses.get_inputs()[0].name
        self.conf, self.iou, self.lado = conf, iou, lado

    def detectar(self, bgr):
        """[(mascara_bool, (x,y,w,h), contorno, classe, confianca)]"""
        import cv2
        H, W = bgr.shape[:2]
        tela, r, dx, dy = letterbox(bgr, self.lado)
        x = cv2.cvtColor(tela, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        x = np.ascontiguousarray(x.transpose(2, 0, 1)[None])
        saidas = self.ses.run(None, {self.entrada: x})
        pred = saidas[0][0]                      # (116, 8400)
        protos = saidas[1][0]                    # (32, 160, 160)
        pred = pred.T                            # (8400, 116)

        caixas_xywh = pred[:, :4]
        classes = pred[:, 4:4 + 80]
        coefs = pred[:, 4 + 80:]
        melhores = classes.argmax(axis=1)
        pontos = classes.max(axis=1)
        fica = pontos >= self.conf
        if not fica.any():
            return []
        caixas_xywh, coefs = caixas_xywh[fica], coefs[fica]
        melhores, pontos = melhores[fica], pontos[fica]

        # xywh (centro) -> xyxy, ainda na tela de 640
        cx, cy, bw, bh = caixas_xywh.T
        x1, y1 = cx - bw / 2, cy - bh / 2
        caixas_nms = np.stack([x1, y1, bw, bh], axis=1).tolist()
        idx = cv2.dnn.NMSBoxes(caixas_nms, pontos.astype(float).tolist(),
                               self.conf, self.iou)
        if len(idx) == 0:
            return []
        idx = np.array(idx).reshape(-1)

        pc, ph, pw = protos.shape
        plano = protos.reshape(pc, -1).astype(np.float32)
        saida = []
        for i in idx:
            m = 1.0 / (1.0 + np.exp(-(coefs[i] @ plano)))
            m = m.reshape(ph, pw)
            m = cv2.resize(m, (self.lado, self.lado), interpolation=cv2.INTER_LINEAR)
            # a mascara so' vale dentro da caixa: fora dela o prototipo
            # costuma responder a outras instancias da mesma classe
            mb = np.zeros_like(m, bool)
            a, b = int(max(0, x1[i])), int(max(0, y1[i]))
            c, d = int(min(self.lado, x1[i] + bw[i])), int(min(self.lado, y1[i] + bh[i]))
            mb[b:d, a:c] = m[b:d, a:c] > 0.5
            # desfaz o letterbox
            rec = mb[dy:self.lado - dy if dy else self.lado,
                     dx:self.lado - dx if dx else self.lado]
            if rec.size == 0:
                continue
            final = cv2.resize(rec.astype(np.uint8), (W, H),
                               interpolation=cv2.INTER_NEAREST).astype(bool)
            if final.sum() < 40:
                continue
            cont, _ = cv2.findContours(final.astype(np.uint8), cv2.RETR_EXTERNAL,
                                       cv2.CHAIN_APPROX_SIMPLE)
            if not cont:
                continue
            maior = max(cont, key=cv2.contourArea)
            # A caixa e' a da DETECCAO, convertida de volta do letterbox,
            # nao a do contorno da mascara. A mascara pode vazar alguns
            # pixels e a caixa saia 60 px fora do que o ultralytics da'.
            bx1 = int(round((x1[i] - dx) / r))
            by1 = int(round((y1[i] - dy) / r))
            bx2 = int(round((x1[i] + bw[i] - dx) / r))
            by2 = int(round((y1[i] + bh[i] - dy) / r))
            bx1, by1 = max(0, bx1), max(0, by1)
            bx2, by2 = min(W, bx2), min(H, by2)
            if bx2 - bx1 < 8 or by2 - by1 < 8:
                continue
            saida.append((final, (bx1, by1, bx2 - bx1, by2 - by1), maior,
                          int(melhores[i]), float(pontos[i])))
        return saida


# ─────────────────────────────────────────────────── o desenho
def sobrepor(bgr, achados, limiar=0.70, saida='classe_alpha'):
    """Mistura 0.5 SO' onde ha mascara, cor por classe, contorno solido."""
    out = bgr.copy()
    camada = bgr.copy()
    for n, (m, caixa, cont, idx, conf) in enumerate(achados):
        if saida == 'instancia':
            cor = CORES[n % len(CORES)]
        else:
            cor = CORES[idx] if (idx >= 0 and conf >= limiar) else SEM_CLASSE
        camada[m] = cor
    # A mistura acontece so' nos pixels de alguma mascara: misturar a
    # imagem inteira lavaria o fundo e a figura do relatorio fica ruim.
    qualquer = np.zeros(bgr.shape[:2], bool)
    for m, *_ in achados:
        qualquer |= m
    out[qualquer] = cv2.addWeighted(bgr, 0.5, camada, 0.5, 0)[qualquer]

    for n, (m, (x, y, w, h), cont, idx, conf) in enumerate(achados):
        cor = (CORES[n % len(CORES)] if saida == 'instancia' else
               (CORES[idx] if (idx >= 0 and conf >= limiar) else SEM_CLASSE))
        cv2.drawContours(out, [cont], -1, cor, 2, cv2.LINE_AA)
        if idx >= 0:
            # nomes ja' vem sem acento: as fontes Hershey do OpenCV sao
            # ASCII e acento sai como "??"
            txt = (f'{CLASSES[idx][1]} {conf:.0%}' if conf >= limiar
                   else f'incerto {conf:.0%}')
        else:
            txt = f'instancia {n + 1}'
        (tw, th), _ = cv2.getTextSize(txt, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
        ty = max(th + 4, y - 4)
        cv2.rectangle(out, (x, ty - th - 4), (x + tw + 6, ty + 2), (0, 0, 0), -1)
        cv2.putText(out, txt, (x + 3, ty - 2), cv2.FONT_HERSHEY_SIMPLEX,
                    0.5, cor, 1, cv2.LINE_AA)
    return out


def recortar_dentro(bgr, caixa, fracao):
    """Recorta para dentro da caixa, descartando a moldura branca.

    O classificador do TP2 foi treinado com a FOTO preenchendo o quadro.
    Entregar a placa inteira muda o enquadramento e derruba a confianca
    (medido: 0.80 com a foto cheia contra 0.65 com a moldura junto).
    """
    x, y, w, h = caixa
    dx, dy = int(w * fracao), int(h * fracao)
    x0, y0 = x + dx, y + dy
    x1, y1 = x + w - dx, y + h - dy
    if x1 - x0 < 16 or y1 - y0 < 16:        # recorte agressivo demais
        x0, y0, x1, y1 = x, y, x + w, y + h
    return bgr[y0:y1, x0:x1]


def processar(bgr, clf, limiar=0.70, saida='classe_alpha', depurar=None,
              recorte=0.18, deteccao=None, yolo=None):
    """Detecta instancias e classifica cada uma com o modelo do TP2.

    Quem propoe as instancias e' intercambiavel — contorno ou YOLO. A
    CLASSE sempre sai do classificador do TP2, porque o YOLO e' treinado
    em COCO e nao conhece especie de aranha. E' o mesmo contrato das
    interfaces do TP2: o miolo troca, o contrato fica.
    """
    if yolo is not None:
        cruas = [(m, caixa, cont) for m, caixa, cont, _, _ in yolo.detectar(bgr)]
    else:
        cruas = achar_placas(bgr, depurar=depurar, **(deteccao or {}))
    achados = []
    for m, caixa, cont in cruas:
        idx, conf = clf.prever(recortar_dentro(bgr, caixa, recorte))
        achados.append((m, caixa, cont, idx, conf))
    return sobrepor(bgr, achados, limiar, saida), achados


# ─────────────────────────────────────────────────── modo offline
def rodar_offline(args):
    arquivos = []
    for p in args.imagens:
        arquivos += sorted(glob.glob(os.path.expanduser(p)))
    # nao reprocessar a propria saida: rodar duas vezes na mesma pasta
    # faria o seg- virar entrada e o resultado iria degradando sozinho
    arquivos = [a for a in arquivos
                if not os.path.basename(a).startswith(('seg-', 'dep-'))]
    if not arquivos:
        sys.exit('nenhuma imagem encontrada')
    clf = Classificador(args.modelo)
    print(f'classificador: {clf.motor or "AUSENTE"} '
          f'({clf.lado}x{clf.lado})' if clf.motor else 'classificador: AUSENTE')

    def abrir_yolo():
        if not os.path.isfile(args.modelo_yolo):
            print(f'  (yolo ausente: {args.modelo_yolo})')
            return None
        y = YoloSeg(args.modelo_yolo)
        print(f'  yolo: {os.path.basename(args.modelo_yolo)}')
        return y

    if args.comparar:
        y = abrir_yolo()
        print()
        print(f'{"imagem":32s} {"contorno":>22s} {"yolo":>22s}')
        print(f'{"":32s} {"inst  melhor conf":>22s} {"inst  melhor conf":>22s}')
        print('-' * 78)
        tot = {'contorno': [0, 0], 'yolo': [0, 0]}
        for f in arquivos:
            bgr = cv2.imread(f)
            if bgr is None:
                continue
            linha = []
            for nome, yy in (('contorno', None), ('yolo', y)):
                if nome == 'yolo' and y is None:
                    linha.append(f'{"-":>22s}'); continue
                _, ac = processar(bgr, clf, args.limiar, args.saida, None,
                                  args.recorte,
                                  {'area_min_pct': args.area_min,
                                   'preenchimento': args.preenchimento,
                                   'horizonte': args.horizonte}, yy)
                melhor = max((c for *_, c in ac), default=0.0)
                tot[nome][0] += len(ac)
                tot[nome][1] += 1 if melhor >= args.limiar else 0
                linha.append(f'{len(ac):4d}  {melhor:17.2f}')
            print(f'{os.path.basename(f):32s} {linha[0]} {linha[1]}')
        print('-' * 78)
        print(f'{"TOTAL":32s} {tot["contorno"][0]:4d} inst, '
              f'{tot["contorno"][1]} acima do limiar'
              f'{"":6s} {tot["yolo"][0]:4d} inst, {tot["yolo"][1]} acima')
        return

    yolo = abrir_yolo() if args.detector == 'yolo' else None
    print(f'{"arquivo":34s} {"inst":>4s}  classes encontradas')
    print('-' * 78)
    for f in arquivos:
        bgr = cv2.imread(f)
        if bgr is None:
            print(f'{os.path.basename(f):34s}  nao consegui abrir')
            continue
        dep = {} if args.depurar else None
        det = {'area_min_pct': args.area_min,
               'preenchimento': args.preenchimento,
               'horizonte': args.horizonte}
        if args.varrer_recorte:
            linha = []
            for r in (0.0, 0.06, 0.10, 0.14, 0.18, 0.22):
                _, ac = processar(bgr, clf, args.limiar, args.saida, None, r, det)
                melhor = max((c for *_, c in ac), default=0.0)
                linha.append(f'{r:.2f}:{melhor:.2f}')
            print(f'{os.path.basename(f):34s} {" ".join(linha)}')
            continue
        out, achados = processar(bgr, clf, args.limiar, args.saida, dep,
                                 args.recorte, det, yolo)
        nomes = ', '.join(
            (f'{CLASSES[i][1]} {c:.0%}' if i >= 0 and c >= args.limiar
             else f'incerto {c:.0%}') for _, _, _, i, c in achados) or '(nada)'
        print(f'{os.path.basename(f):34s} {len(achados):4d}  {nomes}')
        pref = 'seg-' if args.detector == 'contorno' else 'seg-yolo-'
        destino = os.path.join(args.saida_dir, pref + os.path.basename(f))
        cv2.imwrite(destino, out)
        if dep:
            for k, v in dep.items():
                cv2.imwrite(os.path.join(args.saida_dir,
                                         f'dep-{k}-{os.path.basename(f)}'), v)
    print(f'\nimagens segmentadas em {args.saida_dir}/seg-*.png')


# ─────────────────────────────────────────────────── modo ROS 2
def rodar_ros(args, resto):
    import rclpy
    from rclpy.node import Node
    from rclpy.qos import qos_profile_sensor_data
    from sensor_msgs.msg import Image
    from std_msgs.msg import Int32, String

    class No(Node):
        def __init__(self):
            super().__init__('segmentador')
            self.clf = Classificador(args.modelo)
            self.yolo = None
            if args.detector == 'yolo' and os.path.isfile(args.modelo_yolo):
                self.yolo = YoloSeg(args.modelo_yolo)
                self.get_logger().info(f'detector: yolo ({args.modelo_yolo})')
            else:
                self.get_logger().info('detector: contorno')
            self.get_logger().info(
                f'classificador: {self.clf.motor or "AUSENTE"}')
            self.pub = self.create_publisher(Image, '/vision/segmented', 5)
            self.pub_n = self.create_publisher(Int32, '/vision/instancias', 5)
            # A ficha sai DAQUI, e nao do vigia, porque aqui a
            # classificacao e' feita sobre o RECORTE da placa. O vigia
            # classifica o quadro inteiro: com parede e chao dentro do
            # enquadramento a confianca nunca alcanca o limiar, a
            # votacao nunca confirma e nenhuma ficha e' publicada. Foi
            # isso que deu zero ficha no percurso completo.
            self.pub_ficha = self.create_publisher(String, '/aracne/ficha', 10)
            self.recentes = []
            self.confirmada = ''
            self.create_subscription(Image, args.topico, self._quadro,
                                     qos_profile_sensor_data)
            self.n = 0

        def _quadro(self, m):
            if m.encoding not in ('rgb8', 'bgr8'):
                return
            # Processar os 10 quadros/s da camera custa contorno + ONNX a
            # cada 100 ms e rouba CPU do Gazebo numa VM de poucos
            # nucleos, derrubando o FPS da propria simulacao. A 0,22 m/s
            # o robo anda 2 cm entre quadros: reconhecer 1 de cada 3 nao
            # perde placa e devolve dois tercos da CPU.
            self.pulo = getattr(self, 'pulo', 0) + 1
            if self.pulo % max(1, args.cada_n):
                return
            a = np.frombuffer(m.data, np.uint8)
            img = a.reshape(m.height, m.step)[:, :m.width * 3]
            img = img.reshape(m.height, m.width, 3)
            bgr = (cv2.cvtColor(np.ascontiguousarray(img), cv2.COLOR_RGB2BGR)
                   if m.encoding == 'rgb8' else np.ascontiguousarray(img))
            out, achados = processar(bgr, self.clf, args.limiar, args.saida,
                                     None, args.recorte,
                                     {'area_min_pct': args.area_min,
                                      'preenchimento': args.preenchimento,
                                      'horizonte': args.horizonte},
                                     self.yolo)
            rgb = cv2.cvtColor(out, cv2.COLOR_BGR2RGB)
            s = Image()
            s.header = m.header
            s.height, s.width = rgb.shape[0], rgb.shape[1]
            s.encoding = 'rgb8'
            s.is_bigendian = 0
            s.step = rgb.shape[1] * 3
            s.data = np.ascontiguousarray(rgb).tobytes()
            self.pub.publish(s)
            self.pub_n.publish(Int32(data=len(achados)))

            # Votacao temporal: a mesma especie em 3 dos ultimos 5
            # quadros antes de anunciar. Um quadro isolado acima do
            # limiar, tirado no meio de um giro, nao e' avistamento.
            conf, idx = max(((c, i) for *_, i, c in achados),
                            default=(0.0, -1))
            self.recentes.append(idx if conf >= args.limiar else -1)
            del self.recentes[:-5]
            atual, achou = '', -1
            for cand in set(self.recentes):
                if cand >= 0 and self.recentes.count(cand) >= 3:
                    atual, achou = CLASSES[cand][1], cand
                    break
            if atual and atual != self.confirmada:
                self.confirmada = atual
                self.pub_ficha.publish(String(
                    data=json.dumps(ficha(achou, conf), ensure_ascii=False)))
                self.get_logger().info(f'AVISTAMENTO: {atual} ({conf:.0%})')
            elif not atual:
                self.confirmada = ''

            self.n += 1
            if self.n % 50 == 1:
                self.get_logger().info(f'{len(achados)} instancia(s) no quadro')

    rclpy.init(args=resto)
    no = No()
    try:
        rclpy.spin(no)
    except KeyboardInterrupt:
        pass
    finally:
        no.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--imagens', nargs='*', default=[])
    ap.add_argument('--ros', action='store_true')
    ap.add_argument('--topico', default='/camera/image_raw')
    ap.add_argument('--modelo', default='')
    ap.add_argument('--detector', default='contorno',
                    choices=['contorno', 'yolo'])
    ap.add_argument('--modelo-yolo',
                    default=os.path.expanduser('~/yolov8n-seg.onnx'))
    ap.add_argument('--comparar', action='store_true')
    ap.add_argument('--limiar', type=float, default=0.55)
    ap.add_argument('--saida', default='classe_alpha',
                    choices=['classe_alpha', 'instancia'])
    ap.add_argument('--saida-dir', default=os.path.expanduser('~'))
    ap.add_argument('--depurar', action='store_true')
    # 0.18 saiu de medir: media de confianca 0.566 contra 0.482 sem
    # recorte, e a viuva-negra foi de 0.65 para 0.91.
    ap.add_argument('--recorte', type=float, default=0.22)
    ap.add_argument('--varrer-recorte', action='store_true')
    ap.add_argument('--area-min', type=float, default=0.5)
    ap.add_argument('--preenchimento', type=float, default=0.40)
    ap.add_argument('--horizonte', type=float, default=0.40,
                    help='corta o quadro nesta fracao da altura '
                         'antes de segmentar; 0 ou 1 desliga')
    ap.add_argument('--cada-n', type=int, default=3,
                    help='no modo --ros, processa 1 de cada N quadros')
    args, resto = ap.parse_known_args()
    if args.ros:
        rodar_ros(args, resto)
    elif args.imagens:
        rodar_offline(args)
    else:
        ap.error('use --imagens <arquivos> ou --ros')


if __name__ == '__main__':
    main()
