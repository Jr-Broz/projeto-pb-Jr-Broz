#!/usr/bin/env python3
"""
═══════════════════════════════════════════════════════════════════════
 laser_virtual.py — publica /scan calculado, sem depender de GPU.

   python3 ~/laser_virtual.py
   python3 ~/laser_virtual.py --mundo /caminho/sala_aracne.sdf

 POR QUE ISTO EXISTE
 O LiDAR por GPU do Gazebo Harmonic nesta VM devolve 360 de 360 feixes
 grampeados no alcance minimo (medido: obstaculo a 1-23 mm em todas as
 direcoes, em mundo proprio E no mundo de fabrica). O mesmo sensor de
 fabrica, na mesma cena e no mesmo motor, devolve 7418 feixes validos.
 Em vez de brigar com a renderizacao, este no calcula a distancia ate a
 parede por marcha amostrada contra a geometria do proprio mundo — a
 mesma tecnica do mapa.py da Aula 11.

 O QUE ELE LE E O QUE ELE PUBLICA
   le    /odom          (do Gazebo, que funciona)
   le    sala_aracne.sdf (a geometria de verdade, na hora de subir)
   pub   /scan          sensor_msgs/LaserScan, quadro lidar_link
   pub   /mapa_real     OccupancyGrid, so para conferir no RViz2

 A pose vem da odometria, NAO da verdade absoluta. Entao a deriva da
 odometria aparece no scan exatamente como apareceria num robo real —
 que e' o buraco que o SLAM preenche publicando map -> odom.
═══════════════════════════════════════════════════════════════════════
"""
import argparse
import math
import os
import sys
import xml.etree.ElementTree as ET

import numpy as np
import rclpy
from nav_msgs.msg import OccupancyGrid, Odometry
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile
from sensor_msgs.msg import LaserScan

# Precisa bater com o URDF, senao o SLAM recebe um scan que nao e' o do robo.
LIDAR_X, LIDAR_Y, LIDAR_Z = 0.08, 0.0, 0.47
FEIXES, ALCANCE_MIN, ALCANCE_MAX = 360, 0.12, 8.0
RESOLUCAO = 0.04


def pose_de(txt):
    v = [float(x) for x in (txt or '0 0 0 0 0 0').split()]
    v += [0.0] * (6 - len(v))
    return v[0], v[1], v[2], v[5]        # x, y, z, yaw


class Geometria:
    """Grade de ocupacao montada a partir do .sdf do mundo."""

    def __init__(self, mundo_sdf, altura, log=print):
        self.log = log
        self.caixas = []                 # (cx, cy, sx, sy, yaw)
        self.circulos = []               # (cx, cy, r)
        self.altura = altura
        raiz = ET.parse(mundo_sdf).getroot()
        w = raiz.find('world')
        base = os.path.dirname(os.path.abspath(mundo_sdf))

        for m in w.findall('model'):
            self._modelo(m, *pose_de(m.findtext('pose')))
        for inc in w.findall('include'):
            uri = (inc.findtext('uri') or '').replace('model://', '')
            px, py, pz, pyaw = pose_de(inc.findtext('pose'))
            alvo = os.path.join(base, '..', 'models', uri, 'model.sdf')
            alvo = os.path.normpath(alvo)
            if not os.path.isfile(alvo):
                alvo = os.path.normpath(os.path.join(base, 'models', uri, 'model.sdf'))
            if os.path.isfile(alvo):
                sub = ET.parse(alvo).getroot().find('model')
                if sub is not None:
                    self._modelo(sub, px, py, pz, pyaw, nome=uri)
            else:
                self.log(f'  ! nao achei o modelo incluido: {uri}')

        self._grade()

    def _modelo(self, m, mx, my, mz, myaw, nome=None):
        nome = nome or m.get('name')
        achou = 0
        for lk in m.findall('link'):
            lx, ly, lz, lyaw = pose_de(lk.findtext('pose'))
            # a pose do link gira junto com a do modelo
            c, s = math.cos(myaw), math.sin(myaw)
            wx, wy = mx + lx * c - ly * s, my + lx * s + ly * c
            wz, wyaw = mz + lz, myaw + lyaw
            for col in lk.findall('collision') or []:
                g = col.find('geometry')
                if g is None:
                    continue
                cx_, cy_, cz_, cyaw_ = pose_de(col.findtext('pose'))
                bx, by = wx + cx_, wy + cy_
                b = g.find('box')
                cil = g.find('cylinder')
                if b is not None:
                    sx, sy, sz = [float(v) for v in b.findtext('size').split()]
                    z0, z1 = wz + cz_ - sz / 2, wz + cz_ + sz / 2
                    if z0 <= self.altura <= z1:
                        self.caixas.append((bx, by, sx, sy, wyaw + cyaw_))
                        achou += 1
                elif cil is not None:
                    r = float(cil.findtext('radius'))
                    ll = float(cil.findtext('length'))
                    z0, z1 = wz + cz_ - ll / 2, wz + cz_ + ll / 2
                    if z0 <= self.altura <= z1:
                        self.circulos.append((bx, by, r))
                        achou += 1
        self.log(f'  {nome:24s} {achou} solido(s) no plano z={self.altura:.2f}')

    def _grade(self):
        if not self.caixas and not self.circulos:
            raise SystemExit('nenhuma geometria na altura do laser — mundo errado?')
        xs, ys = [], []
        for cx, cy, sx, sy, yaw in self.caixas:
            # extensao REAL da caixa girada, nao o raio circunscrito: numa
            # parede de 10 x 0.2 m o circunscrito infla a grade 3x, e o
            # raycast roda 10 vezes por segundo nesta VM.
            c, s_ = abs(math.cos(yaw)), abs(math.sin(yaw))
            ex = sx / 2 * c + sy / 2 * s_
            ey = sx / 2 * s_ + sy / 2 * c
            xs += [cx - ex, cx + ex]; ys += [cy - ey, cy + ey]
        for cx, cy, r in self.circulos:
            xs += [cx - r, cx + r]; ys += [cy - r, cy + r]
        self.x0, self.x1 = min(xs) - 0.5, max(xs) + 0.5
        self.y0, self.y1 = min(ys) - 0.5, max(ys) + 0.5
        self.res = RESOLUCAO
        self.nx = int((self.x1 - self.x0) / self.res) + 1
        self.ny = int((self.y1 - self.y0) / self.res) + 1
        gx = self.x0 + (np.arange(self.nx) + 0.5) * self.res
        gy = self.y0 + (np.arange(self.ny) + 0.5) * self.res
        X, Y = np.meshgrid(gx, gy)
        self.grade = np.zeros((self.ny, self.nx), bool)
        for cx, cy, sx, sy, yaw in self.caixas:
            c, s = math.cos(-yaw), math.sin(-yaw)
            dx, dy = X - cx, Y - cy
            lx, ly = dx * c - dy * s, dx * s + dy * c
            self.grade |= (np.abs(lx) <= sx / 2) & (np.abs(ly) <= sy / 2)
        for cx, cy, r in self.circulos:
            self.grade |= ((X - cx) ** 2 + (Y - cy) ** 2) <= r * r
        self.log(f'  grade {self.nx}x{self.ny} celulas de {self.res} m | '
                 f'x {self.x0:.2f}..{self.x1:.2f} | y {self.y0:.2f}..{self.y1:.2f} | '
                 f'{100*self.grade.mean():.1f}% ocupado')

    def medir(self, x, y, theta, angulos, passo=0.02):
        d = np.arange(passo, ALCANCE_MAX + passo, passo)
        ang = theta + angulos
        xs = x + np.cos(ang)[:, None] * d[None, :]
        ys = y + np.sin(ang)[:, None] * d[None, :]
        j = ((xs - self.x0) / self.res).astype(np.int32)
        i = ((ys - self.y0) / self.res).astype(np.int32)
        fora = (i < 0) | (i >= self.ny) | (j < 0) | (j >= self.nx)
        np.clip(i, 0, self.ny - 1, out=i); np.clip(j, 0, self.nx - 1, out=j)
        bateu = self.grade[i, j] & ~fora
        tem = bateu.any(axis=1)
        return np.where(tem, d[bateu.argmax(axis=1)], np.inf)

    def png(self, caminho):
        try:
            import cv2
        except ImportError:
            return None
        img = np.full((self.ny, self.nx, 3), 245, np.uint8)
        img[self.grade] = (60, 35, 20)
        cv2.imwrite(caminho, cv2.resize(np.flipud(img), (self.nx * 4, self.ny * 4),
                                        interpolation=cv2.INTER_NEAREST))
        return caminho


class LaserVirtual(Node):

    def __init__(self, mundo_sdf):
        super().__init__('laser_virtual')
        # use_sim_time NAO se declara aqui: o rclpy ja declara sozinho, e
        # declarar de novo lanca ParameterAlreadyDeclaredException. Vem por
        # linha de comando:  --ros-args -p use_sim_time:=true
        self.get_logger().info(f'lendo a geometria de {mundo_sdf}')
        self.geo = Geometria(mundo_sdf, LIDAR_Z, log=lambda s: self.get_logger().info(s))
        p = self.geo.png(os.path.expanduser('~/mapa-do-laser.png'))
        if p:
            self.get_logger().info(f'mapa desenhado em {p} — confira se e\' a sua sala')

        # ── origem do odom no mundo ────────────────────────────────
        # O /odom do Gazebo nasce em (0,0) no ponto onde o robo foi
        # criado, e o bringup cria em (-3.0, 0.0). Este no marcha raios
        # contra a geometria do MUNDO, entao a pose crua do odom calcula
        # o scan para um ponto 3 m a leste do robo. Perto da largada
        # ainda cai dentro da sala e o Nav2 aguenta; no waypoint de
        # x=+3.1 o odom marca +6.1, FORA da parede leste (x=5), e todo
        # feixe vira lixo — foi o que gerou as 12 recuperacoes e os
        # caminhos de 11 m onde a reta tem 7,9 m.
        self.declare_parameter('origem_x', -3.0)
        self.declare_parameter('origem_y', 0.0)
        self.declare_parameter('origem_yaw', 0.0)

        self.angulos = np.linspace(-math.pi, math.pi, FEIXES, endpoint=False)
        self.pose = None
        self.pub = self.create_publisher(LaserScan, 'scan', 10)
        self.create_subscription(Odometry, 'odom', self._odom, 10)
        self.pub_mapa = self.create_publisher(
            OccupancyGrid, 'mapa_real',
            QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL))
        self.create_timer(0.1, self._passo)
        self.create_timer(2.0, self._mapa)
        self.n = 0

    def _odom(self, m):
        q = m.pose.pose.orientation
        yaw = math.atan2(2 * (q.w * q.z + q.x * q.y),
                         1 - 2 * (q.y * q.y + q.z * q.z))
        ox = float(self.get_parameter('origem_x').value)
        oy = float(self.get_parameter('origem_y').value)
        oyaw = float(self.get_parameter('origem_yaw').value)
        px, py = m.pose.pose.position.x, m.pose.pose.position.y
        c, sn = math.cos(oyaw), math.sin(oyaw)
        self.pose = (ox + c * px - sn * py,
                     oy + sn * px + c * py,
                     yaw + oyaw)

    def _passo(self):
        if self.pose is None:
            return
        x, y, th = self.pose
        # o laser nao fica no centro do robo
        lx = x + LIDAR_X * math.cos(th) - LIDAR_Y * math.sin(th)
        ly = y + LIDAR_X * math.sin(th) + LIDAR_Y * math.cos(th)
        r = self.geo.medir(lx, ly, th, self.angulos)
        r[r < ALCANCE_MIN] = np.inf

        m = LaserScan()
        m.header.stamp = self.get_clock().now().to_msg()
        m.header.frame_id = 'lidar_link'
        m.angle_min = float(self.angulos[0])
        m.angle_max = float(self.angulos[-1])
        m.angle_increment = float(self.angulos[1] - self.angulos[0])
        m.time_increment = 0.0
        m.scan_time = 0.1
        m.range_min = ALCANCE_MIN
        m.range_max = ALCANCE_MAX
        m.ranges = [float(v) for v in r]
        self.pub.publish(m)

        self.n += 1
        if self.n % 100 == 1:
            fin = r[np.isfinite(r)]
            self.get_logger().info(
                f'pose ({x:+.2f}, {y:+.2f}, {math.degrees(th):+.0f}deg) | '
                f'{len(fin)}/{FEIXES} feixes | '
                + (f'{fin.min():.2f}..{fin.max():.2f} m' if len(fin) else 'nada'))

    def _mapa(self):
        g = self.geo
        m = OccupancyGrid()
        m.header.stamp = self.get_clock().now().to_msg()
        m.header.frame_id = 'odom'
        m.info.resolution = g.res
        m.info.width, m.info.height = g.nx, g.ny
        m.info.origin.position.x = g.x0
        m.info.origin.position.y = g.y0
        m.info.origin.orientation.w = 1.0
        m.data = (g.grade.astype(np.int8) * 100).flatten().tolist()
        self.pub_mapa.publish(m)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--mundo', default=os.path.expanduser(
        '~/projeto-pb/ros2_ws/src/aracne_sim/worlds/sala_aracne.sdf'))
    args, resto = ap.parse_known_args()
    if not os.path.isfile(args.mundo):
        sys.exit(f'nao achei o mundo: {args.mundo}')
    rclpy.init(args=resto)
    no = LaserVirtual(args.mundo)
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
