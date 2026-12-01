#!/usr/bin/env python3
"""
═══════════════════════════════════════════════════════════════════════
 salvar_frame.py — pega UM quadro da camera simulada e grava em PNG.

   ros2 run aracne_sim salvar_frame
   ros2 run aracne_sim salvar_frame --ros-args -p saida:=/tmp/outro.png

 Serve pra duas coisas: provar que a camera funciona sem depender de
 nenhuma janela (util numa VM que renderiza por software) e gerar os
 prints da camera pro relatorio.

 Nao usa cv_bridge de proposito: o cv_bridge nem sempre esta instalado,
 e uma sensor_msgs/Image e um buffer de bytes — numpy resolve.
═══════════════════════════════════════════════════════════════════════
"""
import sys

import numpy as np
import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Image

# Quantos canais tem cada codificacao que o Gazebo costuma emitir.
CANAIS = {'rgb8': 3, 'bgr8': 3, 'rgba8': 4, 'bgra8': 4, 'mono8': 1}


class SalvarFrame(Node):

    def __init__(self):
        super().__init__('salvar_frame')
        self.declare_parameter('saida', '/tmp/camera.png')
        self.declare_parameter('topico', '/camera/image_raw')
        self.declare_parameter('espera', 25.0)
        self.pronto = False
        topico = self.get_parameter('topico').value
        self.create_subscription(Image, topico, self._frame,
                                 qos_profile_sensor_data)
        self.get_logger().info(f'esperando um quadro em {topico}...')

    def _frame(self, msg):
        if self.pronto:
            return
        enc = msg.encoding
        if enc not in CANAIS:
            self.get_logger().error(f'codificacao {enc} nao prevista')
            self.pronto = True
            return

        c = CANAIS[enc]
        # msg.step e o numero de bytes por linha e pode ter enchimento no
        # fim; recortar pela largura real evita a imagem sair "inclinada".
        bruto = np.frombuffer(msg.data, dtype=np.uint8)
        img = bruto.reshape(msg.height, msg.step)[:, :msg.width * c]
        img = img.reshape(msg.height, msg.width, c)

        import cv2
        if enc in ('rgb8', 'rgba8'):
            img = cv2.cvtColor(img, cv2.COLOR_RGB2BGR if c == 3
                               else cv2.COLOR_RGBA2BGR)

        saida = self.get_parameter('saida').value
        if cv2.imwrite(saida, img):
            self.get_logger().info(
                f'gravei {saida}  ({msg.width}x{msg.height}, {enc})')
        else:
            self.get_logger().error(f'nao consegui gravar em {saida}')
        self.pronto = True


def main():
    rclpy.init()
    no = SalvarFrame()
    limite = no.get_parameter('espera').value
    inicio = no.get_clock().now().nanoseconds / 1e9
    codigo = 0
    try:
        while rclpy.ok() and not no.pronto:
            rclpy.spin_once(no, timeout_sec=0.2)
            # De proposito sem use_sim_time: este relogio e o do sistema.
            # Com o tempo da simulacao, um Gazebo pausado congelaria o
            # relogio e o laco esperaria pra sempre.
            if no.get_clock().now().nanoseconds / 1e9 - inicio > limite:
                no.get_logger().error(
                    f'nenhum quadro em {limite:.0f}s — a simulacao esta no ar?')
                codigo = 1
                break
    except KeyboardInterrupt:
        codigo = 1
    finally:
        no.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()
    sys.exit(codigo)


if __name__ == '__main__':
    main()
