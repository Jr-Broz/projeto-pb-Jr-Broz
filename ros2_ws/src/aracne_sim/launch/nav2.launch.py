"""Nav2 do ARACNE sobre o mapa do TP3.

Params: config/nav2.yaml, adaptado do aula15_nav2 do professor.
Sobe DEPOIS do bringup, que precisa estar com passeio:=false --
os dois disputam /cmd_vel.

    ros2 launch aracne_sim bringup.launch.py motor:=ogre passeio:=false
    ros2 launch aracne_sim nav2.launch.py
"""
import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node

PKG = 'aracne_sim'


def generate_launch_description():
    share = get_package_share_directory(PKG)
    params_padrao = os.path.join(share, 'config', 'nav2.yaml')
    mapa_padrao = os.path.expanduser('~/projeto-pb/maps/mapa.yaml')

    mapa = LaunchConfiguration('mapa')
    params = LaunchConfiguration('params')
    comum = {'use_sim_time': True}

    # ESTRUTURAL, nao cosmetico: o controller publica em cmd_vel_nav e quem
    # entrega em /cmd_vel e' o velocity_smoother. Tirar o smoother sem
    # desfazer o remap deixa o robo parado SEM nenhum no reclamar.
    remap_controlador = [('cmd_vel', 'cmd_vel_nav')]
    remap_suavizador = [('cmd_vel', 'cmd_vel_nav'),
                        ('cmd_vel_smoothed', 'cmd_vel')]

    pose = {'set_initial_pose': True,
            'initial_pose.x': LaunchConfiguration('pose_x'),
            'initial_pose.y': LaunchConfiguration('pose_y'),
            'initial_pose.yaw': LaunchConfiguration('pose_yaw')}

    loc = ['map_server', 'amcl']
    nav = ['controller_server', 'smoother_server', 'planner_server',
           'behavior_server', 'bt_navigator', 'waypoint_follower',
           'velocity_smoother']

    return LaunchDescription([
        DeclareLaunchArgument('mapa', default_value=mapa_padrao),
        DeclareLaunchArgument('params', default_value=params_padrao),
        DeclareLaunchArgument('pose_x', default_value='-3.0'),
        DeclareLaunchArgument('pose_y', default_value='0.0'),
        DeclareLaunchArgument('pose_yaw', default_value='0.0'),
        DeclareLaunchArgument('rviz', default_value='false'),

        Node(package='nav2_map_server', executable='map_server',
             name='map_server', output='screen',
             parameters=[params, comum, {'yaml_filename': mapa}]),
        Node(package='nav2_amcl', executable='amcl', name='amcl',
             output='screen', parameters=[params, comum, pose]),
        Node(package='nav2_lifecycle_manager', executable='lifecycle_manager',
             name='lifecycle_manager_localization', output='screen',
             parameters=[comum, {'autostart': True, 'node_names': loc}]),

        Node(package='nav2_controller', executable='controller_server',
             name='controller_server', output='screen',
             parameters=[params, comum], remappings=remap_controlador),
        Node(package='nav2_smoother', executable='smoother_server',
             name='smoother_server', output='screen', parameters=[params, comum]),
        Node(package='nav2_planner', executable='planner_server',
             name='planner_server', output='screen', parameters=[params, comum]),
        Node(package='nav2_behaviors', executable='behavior_server',
             name='behavior_server', output='screen', parameters=[params, comum]),
        Node(package='nav2_bt_navigator', executable='bt_navigator',
             name='bt_navigator', output='screen', parameters=[params, comum]),
        Node(package='nav2_waypoint_follower', executable='waypoint_follower',
             name='waypoint_follower', output='screen', parameters=[params, comum]),
        Node(package='nav2_velocity_smoother', executable='velocity_smoother',
             name='velocity_smoother', output='screen',
             parameters=[params, comum], remappings=remap_suavizador),
        Node(package='nav2_lifecycle_manager', executable='lifecycle_manager',
             name='lifecycle_manager_navigation', output='screen',
             parameters=[comum, {'autostart': True, 'node_names': nav}]),
    ])
