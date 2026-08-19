"""Bring up turtlesim and the keyboard controller together."""

from launch import LaunchDescription
from launch_ros.actions import Node


def generate_launch_description():
    turtlesim = Node(
        package='turtlesim',
        executable='turtlesim_node',
        name='turtlesim',
    )

    # NOTE: a launch-managed process does not inherit this terminal's stdin,
    # so the keyboard reader has no TTY to read from here. See the README --
    # global_teleop:=true (added later) is the fix.
    controller = Node(
        package='turtle_control',
        executable='turtle_controller',
        name='turtle_controller',
        output='screen',
        emulate_tty=True,
    )

    return LaunchDescription([turtlesim, controller])
