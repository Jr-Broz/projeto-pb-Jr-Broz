"""SLAM Toolbox do ARACNE.

Sobe o async_slam_toolbox_node com os parametros de config/slam.yaml
(base_frame: base_footprint, scan_topic: /scan). Use junto do bringup:

    ros2 launch aracne_sim bringup.launch.py motor:=ogre
    ros2 launch aracne_sim slam.launch.py
"""
import os
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    share = get_package_share_directory('aracne_sim')
    padrao = os.path.join(share, 'config', 'slam.yaml')

    params = LaunchConfiguration('params')
    use_sim_time = LaunchConfiguration('use_sim_time')

    return LaunchDescription([
        DeclareLaunchArgument('params', default_value=padrao),
        DeclareLaunchArgument('use_sim_time', default_value='true'),
        Node(
            package='slam_toolbox',
            executable='async_slam_toolbox_node',
            name='slam_toolbox',
            output='screen',
            parameters=[params, {'use_sim_time': use_sim_time}],
        ),
    ])
