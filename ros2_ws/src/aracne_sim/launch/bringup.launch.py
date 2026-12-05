"""
═══════════════════════════════════════════════════════════════════════
 bringup.launch.py — sobe a simulação do ARACNE num comando só.

   ros2 launch aracne_sim bringup.launch.py

 O que ele levanta:

   1. Gazebo Harmonic com o mundo sala_aracne.sdf
   2. robot_state_publisher com o URDF (publica a TF das juntas)
   3. spawn do robô dentro do mundo
   4. ros_gz_bridge — traduz os tópicos do Gazebo para ROS
   5. ros_gz_image — a imagem da câmera, por um caminho mais leve
   6. RViz2

 Argumentos:
   gui:=true       abre a janela do Gazebo. O padrão é false: numa VM
                   isso é o que separa 2 FPS de algo utilizável, e o
                   que o TP3 pede é a visualização no RViz2.
   rviz:=false     sem RViz2, para medir o simulador sozinho.
═══════════════════════════════════════════════════════════════════════
"""
import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import (DeclareLaunchArgument, IncludeLaunchDescription,
                            SetEnvironmentVariable)
from launch.conditions import IfCondition, UnlessCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import Command, LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue

PKG = 'aracne_sim'


def generate_launch_description():
    share = get_package_share_directory(PKG)
    urdf = os.path.join(share, 'urdf', 'aracne_bot.urdf')
    mundo = os.path.join(share, 'worlds', 'sala_aracne.sdf')
    ponte = os.path.join(share, 'config', 'bridge.yaml')
    rviz_cfg = os.path.join(share, 'config', 'aracne.rviz')

    gui = LaunchConfiguration('gui')
    rviz = LaunchConfiguration('rviz')

    # O Gazebo acha as placas por aqui. Sem esta variável o mundo carrega
    # e as placas somem sem erro nenhum — o <include> falha em silêncio e
    # você fica com uma sala vazia sem saber por quê.
    recursos = SetEnvironmentVariable(
        'GZ_SIM_RESOURCE_PATH',
        os.path.join(share, 'models') + ':' + share)

    gz_launch = os.path.join(
        get_package_share_directory('ros_gz_sim'), 'launch', 'gz_sim.launch.py')

    # -r já começa a simulação rodando. Sem isso ela sobe pausada, nada
    # publica, e parece travamento.
    # Motor de renderizacao. O padrao do Gazebo e o ogre2, que numa VM
    # sem aceleracao 3D pode entregar imagem TODA PRETA — sem erro
    # nenhum no log, apenas quadros zerados no horario certo. O ogre
    # classico (1.x) e bem mais tolerante a video por software.
    #   motor:=ogre     troca o motor
    motor = LaunchConfiguration('motor')

    gz_com_janela = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(gz_launch),
        condition=IfCondition(gui),
        launch_arguments={'gz_args': [mundo, ' -r -v2 --render-engine ',
                                      motor]}.items())

    gz_sem_janela = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(gz_launch),
        condition=UnlessCondition(gui),
        launch_arguments={
            'gz_args': [mundo, ' -r -v2 -s --headless-rendering',
                        ' --render-engine ', motor]}.items())

    rsp = Node(
        package='robot_state_publisher', executable='robot_state_publisher',
        name='robot_state_publisher', output='screen',
        parameters=[{
            'robot_description': ParameterValue(
                Command(['cat ', urdf]), value_type=str),
            # Todo nó precisa disto ligado. Um só nó no tempo de parede
            # basta para a TF ficar inconsistente e o SLAM jogar o scan fora.
            'use_sim_time': True,
        }])

    spawn = Node(
        package='ros_gz_sim', executable='create', output='screen',
        arguments=['-name', 'aracne_bot', '-topic', 'robot_description',
                   '-x', '-3.0', '-y', '0.0', '-z', '0.08'],
        parameters=[{'use_sim_time': True}])

    bridge = Node(
        package='ros_gz_bridge', executable='parameter_bridge',
        name='ros_gz_bridge', output='screen',
        parameters=[{'config_file': ponte, 'use_sim_time': True}])

    # Imagem por caminho dedicado: o parameter_bridge genérico serializa
    # cada frame de 640x480 e pesa bem mais.
    imagem = Node(
        package='ros_gz_image', executable='image_bridge', output='screen',
        arguments=['/camera/image_raw'],
        parameters=[{'use_sim_time': True}])

    # Anda sozinho, reagindo ao LiDAR. Para dirigir na mao:
    #   ros2 launch aracne_sim bringup.launch.py passeio:=false
    passeio_node = Node(
        package=PKG, executable='passeio', name='passeio', output='screen',
        condition=IfCondition(LaunchConfiguration('passeio')),
        parameters=[{'use_sim_time': True}])

    # Roda o classificador do TP2 na camera simulada. Acha o .onnx
    # sozinho; pra apontar na mao:  modelo:=/caminho/arquivo.onnx
    vigia_node = Node(
        package=PKG, executable='vigia', name='vigia', output='screen',
        condition=IfCondition(LaunchConfiguration('vigia')),
        parameters=[{'use_sim_time': True,
                     'modelo': LaunchConfiguration('modelo')}])

    # O /scan NAO vem do Gazebo: o gpu_lidar do Harmonic nesta VM devolve
    # 360/360 feixes travados em range_min. Quem publica /scan e' este no,
    # que faz raycast sobre a geometria do proprio mundo. Ate hoje ele era
    # subido a mao num terminal separado -- e sem ele o AMCL nunca atualiza,
    # nao existe map->base_footprint, e o Nav2 recusa todo goal em 5 ms.
    # origem_x/origem_y: o /odom nasce em (0,0) no ponto do spawn, que
    # e' (-3.0, 0.0). Sem o deslocamento, o scan e' calculado 3 m a leste
    # do robo. Tem de casar com o -x/-y do spawn la' em cima.
    laser_node = Node(
        package=PKG, executable='laser_virtual', name='laser_virtual',
        output='screen', parameters=[{'use_sim_time': True,
                                      'origem_x': -3.0,
                                      'origem_y': 0.0,
                                      'origem_yaw': 0.0}])

    # Deteccao + classificacao POR PLACA, publicando /vision/segmented,
    # /vision/instancias e /aracne/ficha. E' este no que recorta a placa
    # antes de classificar. O vigia classifica o quadro inteiro e fica
    # como comparacao para o relatorio, nao como o reconhecimento.
    segmentador_node = Node(
        package=PKG, executable='segmentador', name='segmentador',
        output='screen',
        condition=IfCondition(LaunchConfiguration('segmentador')),
        arguments=['--ros',
                   '--topico', '/camera/image_raw',
                   '--limiar', LaunchConfiguration('limiar'),
                   '--horizonte', LaunchConfiguration('horizonte')],
        parameters=[{'use_sim_time': True}])

    rviz_node = Node(
        package='rviz2', executable='rviz2', name='rviz2', output='screen',
        condition=IfCondition(rviz),
        arguments=['-d', rviz_cfg],
        parameters=[{'use_sim_time': True}])

    return LaunchDescription([
        DeclareLaunchArgument('gui', default_value='false',
                              description='janela do Gazebo (false poupa CPU)'),
        DeclareLaunchArgument('rviz', default_value='true',
                              description='abrir o RViz2'),
        DeclareLaunchArgument('passeio', default_value='true',
                              description='o robo anda sozinho'),
        DeclareLaunchArgument('vigia', default_value='false',
                              description='classificador de quadro inteiro '
                                          '(comparacao, nao o reconhecimento)'),
        DeclareLaunchArgument('segmentador', default_value='true',
                              description='deteccao + classificacao por placa'),
        DeclareLaunchArgument('limiar', default_value='0.55',
                              description='confianca minima para anunciar'),
        DeclareLaunchArgument('horizonte', default_value='0.40',
                              description='fracao da altura mantida antes '
                                          'de segmentar'),
        DeclareLaunchArgument('modelo', default_value='',
                              description='caminho do .onnx (vazio = procura)'),
        DeclareLaunchArgument('motor', default_value='ogre',
                              description='motor de render: ogre2 ou ogre'),
        recursos, gz_com_janela, gz_sem_janela,
        rsp, spawn, bridge, imagem, laser_node, passeio_node,
        vigia_node, segmentador_node, rviz_node,
    ])
