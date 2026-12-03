#!/usr/bin/env python3
"""
═══════════════════════════════════════════════════════════════════════
 passeio.py — o robo anda sozinho pela sala, usando o LiDAR.

 Nao e' navegacao com mapa (isso e' o SLAM). E' um comportamento
 reativo: le o /scan, decide, publica /cmd_vel.

 ── O QUE MUDOU NESTA VERSAO, E POR QUE ───────────────────────────
 1. CORREDOR, NAO CONE.
    A versao anterior media obstaculo num setor angular de +/-24 graus.
    A 0.75 m isso cobre +/-33 cm, e o chassi tem 34 cm de largura: um
    poste a 30 graus do eixo ficava FORA do cone e DENTRO do caminho.
    O robo encostava nele pelo canto e travava. Agora cada feixe vira
    (x para frente, y lateral) e so' conta como obstaculo se |y| cabe
    na largura do robo. E' a diferenca entre "tem algo na minha frente"
    e "tem algo no caminho por onde EU passo".

 2. DETECCAO DE TRAVAMENTO QUE NAO CONFIA NA ODOMETRIA.
    Encostado num obstaculo, as rodas giram, a odometria integra, e o
    robo "anda" sem sair do lugar. Entao o travamento e' detectado pela
    distancia frontal NAO MUDAR enquanto se manda andar — o laser nao
    mente sobre isso.

 3. RECUO MAIOR E GIRO MAIOR na recuperacao, porque recuar 1.2 s e
    girar pouco devolvia o robo ao mesmo canto.

 ── Estados ───────────────────────────────────────────────────────
   ANDANDO   segue em frente, corrigindo de leve para o lado livre
   GIRANDO   o corredor fechou: para e gira para o lado mais livre
   RECUANDO  travado ou girando ha tempo demais: re' e troca de lado
   OLHANDO   o vigia confirmou uma especie: para e observa
═══════════════════════════════════════════════════════════════════════
"""
import math

import rclpy
from geometry_msgs.msg import Twist
from rcl_interfaces.msg import SetParametersResult
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import LaserScan
from std_msgs.msg import String


class Passeio(Node):

    def __init__(self):
        super().__init__('passeio')

        self.declare_parameter('velocidade', 0.22)       # m/s
        self.declare_parameter('giro', 0.7)              # rad/s
        # Para a 0.75 m: a essa distancia a placa ocupa ~61% da altura
        # da imagem, que e' onde o classificador do TP2 acerta.
        self.declare_parameter('parar_em', 0.75)         # m
        self.declare_parameter('soltar_em', 0.95)        # m  (histerese)
        # Meia largura do corredor varrido. 0.17 e' o meio-chassi; a
        # folga cobre erro de pose e o fato de o robo girar enquanto anda.
        self.declare_parameter('meia_largura', 0.25)     # m
        self.declare_parameter('paciencia', 5.0)         # s girando
        self.declare_parameter('travado_em', 4.0)        # s sem mudar
        self.declare_parameter('olhar', 5.0)             # s observando
        self.add_on_set_parameters_callback(self._mudou_param)

        self.pub = self.create_publisher(Twist, 'cmd_vel', 10)
        self.pub_estado = self.create_publisher(String, 'aracne/passeio_estado', 10)
        # best effort e' o certo para sensor: num pico de CPU e melhor
        # perder um scan do que atrasar a fila toda.
        self.create_subscription(LaserScan, 'scan', self._scan,
                                 qos_profile_sensor_data)
        self.create_subscription(String, 'aracne/avistamento',
                                 self._avistou, 10)

        self.scan = None
        self.estado = 'ESPERANDO'
        self.lado = 1.0              # +1 esquerda, -1 direita
        self.desde = self._agora()
        self.visto = ''
        self.frente_ref = None       # distancia frontal da ultima checagem
        self.quando_ref = self._agora()
        self.create_timer(0.1, self._passo)

        self.get_logger().info(
            'passeio no ar — esperando o /scan. '
            'Para dirigir na mao: ros2 param set /passeio velocidade 0.0')

    # ── utilidades ─────────────────────────────────────────────────
    def _agora(self):
        return self.get_clock().now().nanoseconds / 1e9

    def _par(self, nome):
        return self.get_parameter(nome).value

    def _mudou_param(self, params):
        for p in params:
            if p.name in ('velocidade', 'giro') and p.value < 0:
                return SetParametersResult(
                    successful=False, reason=f'{p.name} nao pode ser negativo')
            if p.name in ('parar_em', 'meia_largura') and p.value <= 0:
                return SetParametersResult(
                    successful=False, reason=f'{p.name} tem de ser > 0')
        return SetParametersResult(successful=True)

    def _scan(self, msg):
        self.scan = msg

    def _avistou(self, msg):
        if self.estado == 'OLHANDO':
            return
        self.visto = msg.data
        self.get_logger().info(f'avistou {self.visto} — parando pra olhar')
        self._manda(0.0, 0.0, 'OLHANDO')

    def _validos(self, msg):
        """(angulo, distancia) dos feixes que valem alguma coisa.

        Leitura exatamente no range_min quase nunca e' obstaculo real: e'
        o simulador grampeando um feixe que bateu perto demais, quase
        sempre numa peca do proprio robo.
        """
        piso = msg.range_min * 1.05
        fora = []
        for i, r in enumerate(msg.ranges):
            if math.isfinite(r) and piso <= r <= msg.range_max:
                fora.append((msg.angle_min + i * msg.angle_increment, r))
        return fora

    def _corredor(self, feixes, limite):
        """Menor distancia A FRENTE dentro da largura do robo.

        Cada feixe vira x (para frente) e y (lateral). So' conta quem
        esta' adiante e cabe no corredor — e' isso que faz o robo
        enxergar o poste que o cone angular deixava passar pelo canto.
        """
        meia = self._par('meia_largura')
        menor = float('inf')
        for ang, r in feixes:
            x, y = r * math.cos(ang), r * math.sin(ang)
            if 0.0 < x < limite and abs(y) <= meia:
                menor = min(menor, x)
        return menor

    def _lado_livre(self, feixes, de_graus, ate_graus):
        a0, a1 = math.radians(de_graus), math.radians(ate_graus)
        vals = [r for ang, r in feixes if a0 <= ang <= a1]
        return min(vals) if vals else float('inf')

    def _manda(self, frente, giro, estado, dists=None):
        t = Twist()
        t.linear.x = float(frente)
        t.angular.z = float(giro)
        self.pub.publish(t)
        if estado != self.estado:
            self.get_logger().info(f'{self.estado} -> {estado}')
            self.estado = estado
            self.desde = self._agora()
            self.frente_ref = None          # zera o detector de travamento
        texto = estado
        if dists:
            f, e, d = dists
            texto += (f' frente={f:.2f} esq={e:.2f} dir={d:.2f}'
                      .replace('inf', '---'))
        self.pub_estado.publish(String(data=texto))

    def _travado(self, frente):
        """Mandei andar e a distancia frontal nao mudou: estou preso.

        Nao olha a odometria de proposito. Encostado num obstaculo as
        rodas giram, a odometria integra, e ela jura que o robo andou.
        """
        agora = self._agora()
        if self.frente_ref is None:
            self.frente_ref, self.quando_ref = frente, agora
            return False
        if abs(frente - self.frente_ref) > 0.05:
            self.frente_ref, self.quando_ref = frente, agora
            return False
        return (agora - self.quando_ref) > self._par('travado_em')

    # ── o laco ─────────────────────────────────────────────────────
    def _passo(self):
        msg = self.scan
        if msg is None:
            self._manda(0.0, 0.0, 'ESPERANDO')
            return

        feixes = self._validos(msg)
        if not feixes:
            self._manda(0.0, 0.0, 'ESPERANDO')
            return

        v = self._par('velocidade')
        w = self._par('giro')
        frente = self._corredor(feixes, msg.range_max)
        esq = self._lado_livre(feixes, 35.0, 85.0)
        dir_ = self._lado_livre(feixes, -85.0, -35.0)
        medidas = (frente, esq, dir_)

        if self.estado == 'OLHANDO':
            if self._agora() - self.desde < self._par('olhar'):
                self._manda(0.0, 0.0, 'OLHANDO', medidas)
            else:
                # sai girando: a placa que acabou de ver ainda esta' na
                # frente, e seguir reto so' daria de cara nela
                self.lado = 1.0 if esq >= dir_ else -1.0
                self._manda(0.0, w * self.lado, 'GIRANDO', medidas)
            return

        if self.estado == 'RECUANDO':
            if self._agora() - self.desde < 1.8:
                self._manda(-0.14, 0.5 * self.lado, 'RECUANDO', medidas)
            else:
                self.lado = -self.lado          # tenta o outro lado
                self._manda(0.0, w * self.lado, 'GIRANDO', medidas)
            return

        if self.estado == 'GIRANDO':
            if self._agora() - self.desde > self._par('paciencia'):
                self.get_logger().warn('girando ha muito tempo — recuando')
                self._manda(-0.14, 0.5 * self.lado, 'RECUANDO', medidas)
            elif frente > self._par('soltar_em'):
                self._manda(v, 0.0, 'ANDANDO', medidas)
            else:
                self._manda(0.0, w * self.lado, 'GIRANDO', medidas)
            return

        # ANDANDO / ESPERANDO
        if self._travado(frente):
            self.get_logger().warn(
                f'travado: a frente ficou em {frente:.2f} m sem mudar — recuando')
            self._manda(-0.14, 0.5 * self.lado, 'RECUANDO', medidas)
            return

        if frente < self._par('parar_em'):
            self.lado = 1.0 if esq >= dir_ else -1.0
            self._manda(0.0, w * self.lado, 'GIRANDO', medidas)
        else:
            # correcao suave: desvia antes de o corredor fechar
            desvio = 0.0
            if min(esq, dir_) < 0.7:
                desvio = 0.35 * (1.0 if esq > dir_ else -1.0)
            self._manda(v, desvio, 'ANDANDO', medidas)


def main():
    rclpy.init()
    no = Passeio()
    try:
        rclpy.spin(no)
    except KeyboardInterrupt:
        pass
    finally:
        # sem isto o robo sai com o ultimo comando ate bater: o Gazebo
        # nao zera a velocidade quando o no morre
        try:
            no.pub.publish(Twist())
        except Exception:
            pass
        no.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
