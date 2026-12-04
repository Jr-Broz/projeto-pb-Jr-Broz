#!/usr/bin/env python3
"""Teleporta o robo para a frente de cada placa e grava o que a camera ve.

Usa o servico set_pose do gz-sim-user-commands-system, que o mundo ja carrega.
As poses sao as mesmas que o rota_das_placas.py gera: 1,2 m de recuo, virado
para a placa.
"""
import math, os, subprocess, sys, time

import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Image
import numpy as np, cv2

MUNDO = 'sala_aracne'
ROBO = 'aracne_bot'
SAIDA = os.path.expanduser('~/projeto-pb/tp4/vistas-placas')

# (nome, x, y, yaw) -- o ponto de observacao, nao a placa
POSES = [
    ('viuva_negra',       -3.10,  2.50,  3.1416),
    ('tarantula_azul',    -3.10, -2.50,  3.1416),
    ('joelho_vermelho',    3.10,  2.50,  0.0),
    ('aranha_espinhosa',   3.10, -2.50,  0.0),
    ('jardim_amarela',     0.00,  2.10,  1.5708),
]


def teleportar(x, y, yaw):
    req = ('name: "%s", position: {x: %.3f, y: %.3f, z: 0.08}, '
           'orientation: {z: %.6f, w: %.6f}'
           % (ROBO, x, y, math.sin(yaw / 2), math.cos(yaw / 2)))
    r = subprocess.run(
        ['gz', 'service', '-s', '/world/%s/set_pose' % MUNDO,
         '--reqtype', 'gz.msgs.Pose', '--reptype', 'gz.msgs.Boolean',
         '--timeout', '3000', '--req', req],
        capture_output=True, text=True)
    return 'true' in (r.stdout + r.stderr).lower(), (r.stdout + r.stderr).strip()[:120]


class Pega(Node):
    def __init__(self):
        super().__init__('capturar_placas')
        self.ultima = None
        self.create_subscription(Image, '/camera/image_raw', self.cb, 5)

    def cb(self, m):
        c = 3 if m.encoding.startswith(('rgb8', 'bgr8')) else 1
        b = np.frombuffer(m.data, np.uint8)
        img = b.reshape(m.height, m.step)[:, :m.width * c].reshape(m.height, m.width, c)
        if m.encoding.startswith('rgb'):
            img = img[:, :, ::-1]
        self.ultima = np.ascontiguousarray(img)

    def esperar(self, seg=6.0):
        self.ultima = None
        fim = time.time() + seg
        while time.time() < fim and self.ultima is None:
            rclpy.spin_once(self, timeout_sec=0.2)
        return self.ultima


def main():
    os.makedirs(SAIDA, exist_ok=True)
    rclpy.init()
    no = Pega()
    print('esperando a primeira imagem da camera...')
    if no.esperar(25.0) is None:
        sys.exit('ERRO: nenhuma imagem em /camera/image_raw. O bringup esta no ar?')
    print('  camera ok\n')

    for nome, x, y, yaw in POSES:
        ok, saida = teleportar(x, y, yaw)
        if not ok:
            print('  %-20s TELEPORTE FALHOU: %s' % (nome, saida)); continue
        # deixa a fisica assentar e a camera renderizar o novo ponto de vista
        fim = time.time() + 2.5
        while time.time() < fim:
            rclpy.spin_once(no, timeout_sec=0.1)
        img = no.esperar(8.0)
        if img is None:
            print('  %-20s sem imagem' % nome); continue
        p = os.path.join(SAIDA, 'vista_%s.png' % nome)
        cv2.imwrite(p, img)
        print('  %-20s %s  brilho %.1f  %s' %
              (nome, img.shape, float(np.mean(img)), p))

    no.destroy_node(); rclpy.try_shutdown()
    print('\nvistas em', SAIDA)


if __name__ == '__main__':
    main()
