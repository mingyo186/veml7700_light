# Copyright 2025 The veml7700_light Authors
#
# Use of this source code is governed by an MIT-style
# license that can be found in the LICENSE file or at
# https://opensource.org/licenses/MIT.
"""Launch file for veml7700_light package."""

import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    """Generate launch description for VEML7700 ambient light sensor node."""
    pkg_dir = get_package_share_directory('veml7700_light')
    default_params = os.path.join(pkg_dir, 'config', 'veml7700_params.yaml')

    return LaunchDescription([
        DeclareLaunchArgument(
            'params_file',
            default_value=default_params,
            description='Full path to the parameter YAML file',
        ),

        Node(
            package='veml7700_light',
            executable='veml7700_node.py',
            name='veml7700_light_node',
            output='screen',
            parameters=[LaunchConfiguration('params_file')],
            remappings=[
                ('veml7700/illuminance', 'veml7700/illuminance'),
            ],
        ),
    ])
