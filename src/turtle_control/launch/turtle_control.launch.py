"""Bring up turtlesim and the keyboard controller together.

Every tunable is a launch argument, so topics, drive speeds and the turtlesim
background colour can all be changed at launch time without editing code::

    ros2 launch turtle_control turtle_control.launch.py \\
        background_r:=255 background_g:=0 background_b:=0 \\
        dominant_color_topic:=/ground_colour

Run ``ros2 launch turtle_control turtle_control.launch.py --show-args`` for the
full list with descriptions.
"""

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue

#: (name, default, description) for every argument this file accepts.
ARGUMENTS = [
    ('cmd_vel_topic', '/turtle1/cmd_vel',
     'Topic the controller publishes velocity commands on.'),
    ('color_sensor_topic', '/turtle1/color_sensor',
     "Topic carrying the turtle's turtlesim/msg/Color samples."),
    ('dominant_color_topic', '/dominant_color',
     'Topic the dominant background colour is published on.'),
    ('linear_speed', '2.0',
     'Forward/reverse speed in units per second.'),
    ('angular_speed', '2.0',
     'Turn rate in radians per second.'),
    ('global_teleop', 'false',
     'Capture keys OS-wide, so the turtle is drivable from any window.'),
    ('use_stamped_vel', 'false',
     'Publish geometry_msgs/msg/TwistStamped instead of Twist.'),
    ('background_r', '69',
     'turtlesim background red channel, 0-255.'),
    ('background_g', '86',
     'turtlesim background green channel, 0-255.'),
    ('background_b', '255',
     'turtlesim background blue channel, 0-255.'),
]


def _typed(name, value_type):
    """Launch arguments arrive as strings; node parameters need real types."""
    return ParameterValue(LaunchConfiguration(name), value_type=value_type)


def generate_launch_description():
    declared = [
        DeclareLaunchArgument(name, default_value=default, description=desc)
        for name, default, desc in ARGUMENTS
    ]

    turtlesim = Node(
        package='turtlesim',
        executable='turtlesim_node',
        name='turtlesim',
        parameters=[{
            'background_r': _typed('background_r', int),
            'background_g': _typed('background_g', int),
            'background_b': _typed('background_b', int),
        }],
    )

    # A launch-managed process does not inherit this terminal's stdin, so the
    # terminal keyboard reader has no TTY here and quietly disables itself.
    # Pass global_teleop:=true to drive the turtle from a launch file; the
    # alternative is prefix='xterm -e', which hands the node its own terminal.
    controller = Node(
        package='turtle_control',
        executable='turtle_controller',
        name='turtle_controller',
        output='screen',
        emulate_tty=True,
        parameters=[{
            'cmd_vel_topic': _typed('cmd_vel_topic', str),
            'color_sensor_topic': _typed('color_sensor_topic', str),
            'dominant_color_topic': _typed('dominant_color_topic', str),
            'linear_speed': _typed('linear_speed', float),
            'angular_speed': _typed('angular_speed', float),
            'use_stamped_vel': _typed('use_stamped_vel', bool),
            'global_teleop': _typed('global_teleop', bool),
        }],
    )

    return LaunchDescription(declared + [turtlesim, controller])
