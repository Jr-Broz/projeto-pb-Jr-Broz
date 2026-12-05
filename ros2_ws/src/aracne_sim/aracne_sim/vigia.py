#!/usr/bin/env python3
"""
═══════════════════════════════════════════════════════════════════════
 vigia.py — roda o classificador do TP2 na camera da simulacao.

   ros2 run aracne_sim vigia

 Entra:  /camera/image_raw        (sensor_msgs/Image, rgb8)
 Sai:    /aracne/imagem_anotada   a mesma imagem com o rotulo escrito
         /aracne/especie          String, a cada quadro processado
         /aracne/avistamento      String, SO quando confirma especie nova

 ── Por que ha uma votacao temporal ────────────────────────────────
 Um unico quadro acima do limiar nao e avistamento. A camera balanca
 enquanto o robo gira, e um quadro desfocado no meio do giro passa
 facil de 0.70 na classe errada. Entao o nó exige a MESMA especie em
 `votos` dos ultimos `janela` quadros antes de anunciar. E a mesma
 ideia do rastreador do TP2: uma deteccao isolada nao cria um alvo.

 ── O que este nó NAO faz ──────────────────────────────────────────
 Nao e segmentacao semantica. Ele classifica o quadro inteiro — diz
 QUAL aranha esta vendo, nao QUAIS PIXELS sao aranha. O /vision/segmented
 que o enunciado do TP3 pede e um passo separado (precisa de mascara
 por pixel, nao de rotulo por imagem).

 ── Pre-processamento ──────────────────────────────────────────────
 Tem de bater com o do treino, senao a precisao cai sem dar erro. As
 duas coisas que mais quebram isso:

 1. Ordem dos canais. O treino usou RGB (torchvision). O ROS entrega
    rgb8, entao NAO ha conversao aqui. Se alguem trocar pra BGR, o
    modelo continua respondendo, com confianca alta, e errado.
 2. Normalizacao. Dividir por 255 e aplicar media/desvio do ImageNet,
    na mesma ordem.

 O tamanho de entrada e DESCOBERTO testando o modelo, nao chutado.
═══════════════════════════════════════════════════════════════════════
"""
import os
import time

import cv2
import numpy as np
import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Image
import json

from std_msgs.msg import String

# Mesmas constantes do testar.py do TP2. A ORDEM importa: e a ordem
# alfabetica das pastas do dataset, que foi a ordem dos rotulos no treino.
CLASSES = [
    ('Black Widow', 'Viuva-negra'),
    ('Blue Tarantula', 'Tarantula-azul'),
    ('Red Knee Tarantula', 'Caranguejeira-joelho-vermelho'),
    ('Spiny-backed Orb-weaver', 'Aranha-espinhosa'),
    ('Yellow Garden Spider', 'Aranha-de-jardim-amarela'),
]
# Taxonomia das 5 classes do dataset. A chave e o nome em portugues que
# CLASSES ja usa, para nao duplicar a fonte da verdade da ordem dos rotulos.
#
# DUAS RESSALVAS, registradas tambem em docs/decisoes.md:
#   "Blue Tarantula" e ambiguo: o nome comum vale para Poecilotheria
#   metallica e para Chromatopelma cyaneopubescens. Adotei a primeira.
#   "Red Knee Tarantula" era classificada como Brachypelma smithi ate uma
#   revisao recente; o nome aceito hoje e B. hamorii.
TAXONOMIA = {
    'Viuva-negra': dict(
        cientifico='Latrodectus mactans', genero='Latrodectus',
        familia='Theridiidae'),
    'Tarantula-azul': dict(
        cientifico='Poecilotheria metallica', genero='Poecilotheria',
        familia='Theraphosidae'),
    'Caranguejeira-joelho-vermelho': dict(
        cientifico='Brachypelma hamorii', genero='Brachypelma',
        familia='Theraphosidae'),
    'Aranha-espinhosa': dict(
        cientifico='Gasteracantha cancriformis', genero='Gasteracantha',
        familia='Araneidae'),
    'Aranha-de-jardim-amarela': dict(
        cientifico='Argiope aurantia', genero='Argiope',
        familia='Araneidae'),
}
# Comuns as cinco: toda aranha e Araneae / Arachnida / Arthropoda.
COMUM = dict(ordem='Araneae', classe='Arachnida', filo='Arthropoda')


def ficha(nome, conf):
    """A ficha completa da especie confirmada, como dicionario."""
    d = dict(especie=nome, confianca=round(float(conf), 4))
    d.update(TAXONOMIA.get(nome, {}))
    d.update(COMUM)
    return d


MEDIA = np.array([0.485, 0.456, 0.406], np.float32)
DESVIO = np.array([0.229, 0.224, 0.225], np.float32)

CANAIS = {'rgb8': 3, 'bgr8': 3, 'rgba8': 4, 'bgra8': 4}

# Uma thread so. Por padrao o OpenCV abre uma por nucleo e, numa VM de 4
# nucleos rodando Gazebo + ponte + RViz, elas roubam CPU do simulador: a
# taxa da imagem anotada cai pra 1/3 da taxa da camera. A inferencia
# sozinha leva ~7 ms; nao precisa de paralelismo nenhum.
cv2.setNumThreads(1)
TAMANHOS = (224, 232, 256, 192, 160, 128)   # candidatos, 224 primeiro


def procurar_modelo(extra=''):
    """Acha o classificador_aranhas.onnx sem obrigar a passar o caminho."""
    nome = 'classificador_aranhas.onnx'
    tentar = []
    if extra:
        tentar.append(extra)
    if os.environ.get('ARACNE_MODELO'):
        tentar.append(os.environ['ARACNE_MODELO'])
    casa = os.path.expanduser('~')
    try:
        from ament_index_python.packages import get_package_share_directory
        tentar.append(os.path.join(
            get_package_share_directory('aracne_sim'), 'modelo', nome))
    except Exception:
        pass
    for d in (os.getcwd(), casa,
              os.path.join(casa, 'Downloads'),
              os.path.join(casa, 'Music'),
              os.path.join(casa, 'projeto-pb')):
        tentar.append(os.path.join(d, nome))
    for c in tentar:
        if c and os.path.isfile(c):
            return c
    # ultimo recurso: varredura rasa a partir da casa (sem descer no build)
    for raiz, dirs, arqs in os.walk(casa):
        dirs[:] = [d for d in dirs
                   if d not in ('build', 'install', 'log', '.git', '.cache')
                   and not d.startswith('.')]
        if raiz[len(casa):].count(os.sep) > 3:
            dirs[:] = []
            continue
        if nome in arqs:
            return os.path.join(raiz, nome)
    return ''


class Vigia(Node):

    def __init__(self):
        super().__init__('vigia')
        self.declare_parameter('modelo', '')
        self.declare_parameter('limiar', 0.70)
        self.declare_parameter('votos', 3)        # quantos iguais...
        self.declare_parameter('janela', 5)       # ...nos ultimos N
        self.declare_parameter('cada_n', 1)       # processa 1 de cada N quadros
        self.declare_parameter('topico', '/camera/image_raw')

        self.motor = ''        # 'onnxruntime' ou 'opencv'
        self.net = None        # usado so pelo motor opencv
        self.ses = None        # usado so pelo onnxruntime
        self.nome_entrada = ''
        self.entrada = 0
        self.pre_softmax = True
        self.recentes = []
        self.confirmada = ''
        self.n = 0
        self.ms = 0.0

        caminho = procurar_modelo(self.get_parameter('modelo').value)
        if caminho:
            self._carregar(caminho)
        else:
            self.get_logger().error(
                'nao achei classificador_aranhas.onnx. Passe o caminho:\n'
                '  ros2 run aracne_sim vigia --ros-args -p modelo:=/caminho/arquivo.onnx')

        self.pub_img = self.create_publisher(Image, 'aracne/imagem_anotada', 5)
        self.pub_esp = self.create_publisher(String, 'aracne/especie', 10)
        self.pub_avi = self.create_publisher(String, 'aracne/avistamento', 10)
        # A ficha taxonomica da especie confirmada, em JSON. Topico novo:
        # /aracne/especie e /aracne/avistamento seguem como estavam.
        self.pub_ficha = self.create_publisher(String, 'aracne/ficha', 10)
        self.create_subscription(Image, self.get_parameter('topico').value,
                                 self._quadro, qos_profile_sensor_data)

    # ── modelo ─────────────────────────────────────────────────────
    #
    # Dois motores possiveis, nesta ordem:
    #
    #   1. onnxruntime — o preferido. Le o MobileNetV3 sem problema e
    #      ainda informa a forma da entrada, sem precisar adivinhar.
    #   2. cv2.dnn — so como reserva. O OpenCV do Ubuntu 22.04 e o 4.5.4,
    #      que NAO implementa a camada HardSigmoid. Como o MobileNetV3
    #      usa hard-swish, o modelo do TP2 simplesmente nao carrega por
    #      ele nesta VM:
    #        Can't create layer ... of type "HardSigmoid"
    #      Em OpenCV mais novo funciona, por isso a reserva continua aqui.
    def _carregar(self, caminho):
        if self._tentar_onnxruntime(caminho):
            return
        if self._tentar_opencv(caminho):
            return
        self.get_logger().error(
            'nenhum motor conseguiu carregar o modelo.\n'
            '  O jeito mais rapido de resolver:  pip3 install --user onnxruntime')

    def _tentar_onnxruntime(self, caminho):
        try:
            import onnxruntime as ort
        except ImportError:
            self.get_logger().warn(
                'onnxruntime nao instalado; tentando pelo OpenCV '
                '(que falha com MobileNetV3 em versoes < 4.7)')
            return False
        try:
            opc = ort.SessionOptions()
            # Uma thread: numa VM de 4 nucleos com Gazebo rodando, deixar
            # o runtime abrir uma por nucleo rouba CPU do simulador.
            opc.intra_op_num_threads = 1
            opc.inter_op_num_threads = 1
            ses = ort.InferenceSession(caminho, opc,
                                       providers=['CPUExecutionProvider'])
            ent = ses.get_inputs()[0]
            forma = ent.shape                       # ex.: [1, 3, 224, 224]
            lado = next((d for d in reversed(forma) if isinstance(d, int)), 224)
            saida = ses.run(None, {ent.name:
                                   np.zeros((1, 3, lado, lado), np.float32)})[0]
        except Exception as e:
            self.get_logger().warn(f'onnxruntime nao deu conta: {e}')
            return False

        saida = np.asarray(saida).reshape(-1)
        if saida.size != len(CLASSES):
            self.get_logger().error(
                f'o modelo devolve {saida.size} valores, esperava {len(CLASSES)}')
            return False
        self.motor = 'onnxruntime'
        self.ses = ses
        self.nome_entrada = ent.name
        self.entrada = lado
        self.pre_softmax = self._precisa_softmax(saida)
        self.get_logger().info(
            f'modelo: {caminho}\n  motor onnxruntime, entrada {lado}x{lado}, '
            f'{saida.size} classes, softmax aqui: {self.pre_softmax}')
        return True

    def _tentar_opencv(self, caminho):
        try:
            net = cv2.dnn.readNetFromONNX(caminho)
        except cv2.error as e:
            self.get_logger().error(
                f'o OpenCV {cv2.__version__} nao abriu o modelo: '
                f'{str(e).strip().splitlines()[-1]}')
            return False
        # Sem a forma declarada, descobre o lado testando.
        for lado in TAMANHOS:
            try:
                net.setInput(np.zeros((1, 3, lado, lado), np.float32))
                saida = np.asarray(net.forward()).reshape(-1)
            except cv2.error:
                continue
            if saida.size != len(CLASSES):
                continue
            self.motor = 'opencv'
            self.net = net
            self.entrada = lado
            self.pre_softmax = self._precisa_softmax(saida)
            self.get_logger().info(
                f'modelo: {caminho}\n  motor OpenCV {cv2.__version__}, '
                f'entrada {lado}x{lado}, softmax aqui: {self.pre_softmax}')
            return True
        self.get_logger().error(
            f'o modelo nao aceitou nenhum dos tamanhos {TAMANHOS}')
        return False

    @staticmethod
    def _precisa_softmax(saida):
        """Se a saida ja soma 1 e nao tem negativo, e probabilidade.

        Aplicar softmax de novo achataria tudo pra perto de 0.2 e o
        limiar de 0.70 nunca mais seria atingido.
        """
        return not (abs(float(saida.sum()) - 1.0) < 1e-3 and saida.min() >= 0)

    def _prever(self, rgb):
        x = cv2.resize(rgb, (self.entrada, self.entrada),
                       interpolation=cv2.INTER_AREA).astype(np.float32) / 255.0
        x = (x - MEDIA) / DESVIO
        x = np.ascontiguousarray(np.expand_dims(x.transpose(2, 0, 1), 0))
        if self.motor == 'onnxruntime':
            y = self.ses.run(None, {self.nome_entrada: x})[0]
        else:
            self.net.setInput(x)
            y = self.net.forward()
        y = np.asarray(y).reshape(-1).astype(np.float64)
        if self.pre_softmax:
            y = y - y.max()            # estabiliza a exponencial
            y = np.exp(y); y /= y.sum()
        i = int(y.argmax())
        return i, float(y[i])

    # ── votacao ────────────────────────────────────────────────────
    def _votar(self, indice, conf):
        """Devolve a especie confirmada agora, ou '' se ainda nao ha."""
        janela = max(1, int(self.get_parameter('janela').value))
        votos = max(1, int(self.get_parameter('votos').value))
        limiar = float(self.get_parameter('limiar').value)

        self.recentes.append(indice if conf >= limiar else -1)
        del self.recentes[:-janela]
        for cand in set(self.recentes):
            if cand >= 0 and self.recentes.count(cand) >= votos:
                return CLASSES[cand][1]
        return ''

    # ── desenho ────────────────────────────────────────────────────
    def _anotar(self, rgb, texto, cor, rodape):
        img = rgb.copy()
        h, w = img.shape[:2]
        cv2.rectangle(img, (0, 0), (w, 34), (0, 0, 0), -1)
        cv2.rectangle(img, (0, h - 24), (w, h), (0, 0, 0), -1)
        # Fontes Hershey do OpenCV so tem ASCII: acento sai como "??".
        # Por isso os nomes em CLASSES ja vem sem acento.
        cv2.putText(img, texto, (8, 24), cv2.FONT_HERSHEY_SIMPLEX,
                    0.62, cor, 2, cv2.LINE_AA)
        cv2.putText(img, rodape, (8, h - 7), cv2.FONT_HERSHEY_SIMPLEX,
                    0.42, (190, 190, 190), 1, cv2.LINE_AA)
        return img

    def _publicar(self, orig, img):
        m = Image()
        m.header = orig.header
        m.height, m.width = img.shape[0], img.shape[1]
        m.encoding = 'rgb8'
        m.is_bigendian = 0
        m.step = img.shape[1] * 3
        m.data = np.ascontiguousarray(img).tobytes()
        self.pub_img.publish(m)

    # ── laco ───────────────────────────────────────────────────────
    def _quadro(self, msg):
        self.n += 1
        if self.n % max(1, int(self.get_parameter('cada_n').value)):
            return
        if msg.encoding not in CANAIS:
            self.get_logger().error(f'codificacao {msg.encoding} nao prevista')
            return

        c = CANAIS[msg.encoding]
        bruto = np.frombuffer(msg.data, np.uint8)
        # msg.step pode ter enchimento no fim da linha; recortar pela
        # largura real evita a imagem sair inclinada.
        img = bruto.reshape(msg.height, msg.step)[:, :msg.width * c]
        img = img.reshape(msg.height, msg.width, c)
        if c == 4:
            img = img[:, :, :3]
        if msg.encoding.startswith('bgr'):
            img = img[:, :, ::-1]      # para RGB, que e o que o treino usou
        rgb = np.ascontiguousarray(img)

        if not self.motor:
            self._publicar(msg, self._anotar(
                rgb, 'MODELO AUSENTE', (255, 90, 90),
                'passe -p modelo:=/caminho/classificador_aranhas.onnx'))
            return

        t0 = time.perf_counter()
        i, conf = self._prever(rgb)
        self.ms = 0.8 * self.ms + 0.2 * (time.perf_counter() - t0) * 1e3

        limiar = float(self.get_parameter('limiar').value)
        nome = CLASSES[i][1]
        self.pub_esp.publish(String(
            data=f'{nome} {conf:.2f}' if conf >= limiar else f'incerto {conf:.2f}'))

        confirmada = self._votar(i, conf)
        if confirmada and confirmada != self.confirmada:
            self.confirmada = confirmada
            self.pub_avi.publish(String(data=confirmada))
            f = ficha(confirmada, conf)
            self.pub_ficha.publish(String(data=json.dumps(f, ensure_ascii=False)))
            self.get_logger().info(f'AVISTAMENTO: {confirmada} ({conf:.0%})')
        elif not confirmada:
            self.confirmada = ''

        if conf >= limiar:
            texto, cor = f'{nome}  {conf:.0%}', (120, 255, 120)
        else:
            texto, cor = f'incerto  ({nome} {conf:.0%})', (255, 210, 80)
        rodape = (f'{self.motor} {self.entrada}px | limiar {limiar:.2f} | '
                  f'{self.ms:.1f} ms | confirmada: {self.confirmada or "-"}')
        self._publicar(msg, self._anotar(rgb, texto, cor, rodape))


def main():
    rclpy.init()
    no = Vigia()
    try:
        rclpy.spin(no)
    except KeyboardInterrupt:
        pass
    finally:
        no.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
