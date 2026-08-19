"""Keyboard teleoperation and colour perception for turtlesim.

Reads WASD / arrow keys and publishes velocity commands that respect the
turtle's non-holonomic constraints, while watching the turtle's colour sensor
and reporting which RGB channel dominates the background underneath it.
"""

import rclpy
from geometry_msgs.msg import Twist, TwistStamped
from rcl_interfaces.msg import ParameterDescriptor
from rclpy.node import Node
from std_msgs.msg import String
from turtlesim.msg import Color

from turtle_control.keyboard_reader import (
    FORWARD,
    LEFT,
    NullKeyboard,
    REVERSE,
    RIGHT,
    is_wayland_session,
    make_keyboard,
)


class TurtleController(Node):
    """Drive the turtle from the keyboard and classify what it drives over.

    Publisher side: held keys become ``geometry_msgs/msg/Twist`` on
    ``/cmd_vel``. Subscriber side: ``turtlesim/msg/Color`` samples from the
    turtle's colour sensor become a dominant-channel label on
    ``/dominant_color``.
    """

    def __init__(self):
        super().__init__('turtle_controller')

        # Nothing below is hardcoded: every topic name and tuning constant is
        # a ROS 2 parameter, so it can be remapped from the command line or a
        # launch file without touching this file.
        cmd_vel_topic = self._param(
            'cmd_vel_topic', '/turtle1/cmd_vel',
            'Topic the velocity commands are published on.')
        color_sensor_topic = self._param(
            'color_sensor_topic', '/turtle1/color_sensor',
            "Topic carrying the turtle's turtlesim/msg/Color samples.")
        dominant_color_topic = self._param(
            'dominant_color_topic', '/dominant_color',
            'Topic the dominant background colour is published on.')

        self.linear_speed = self._param(
            'linear_speed', 2.0, 'Forward/reverse speed in units per second.')
        self.angular_speed = self._param(
            'angular_speed', 2.0, 'Turn rate in radians per second.')
        key_hold_time = self._param(
            'key_hold_time', 0.3,
            'Seconds a key counts as held after its last keypress event.')
        publish_rate = self._param(
            'publish_rate', 20.0, 'Rate in Hz at which /cmd_vel is published.')
        self.use_stamped_vel = self._param(
            'use_stamped_vel', False,
            'Publish geometry_msgs/msg/TwistStamped instead of Twist.')
        self.frame_id = self._param(
            'frame_id', 'turtle1',
            'frame_id written into the TwistStamped header.')
        global_teleop = self._param(
            'global_teleop', False,
            'Capture keys OS-wide instead of from this terminal.')

        cmd_type = TwistStamped if self.use_stamped_vel else Twist
        self.cmd_pub = self.create_publisher(cmd_type, cmd_vel_topic, 10)
        self.color_pub = self.create_publisher(String, dominant_color_topic, 10)
        self.color_sub = self.create_subscription(
            Color, color_sensor_topic, self.color_callback, 10)
        self._last_dominant = None

        # Republish at a steady rate: turtlesim stops the turtle if it stops
        # hearing commands, so "no keys held" must be sent as an explicit zero.
        self.create_timer(1.0 / publish_rate, self._tick)
        self.get_logger().info(
            'Teleop ready. W/A/S/D or arrow keys to drive, q to quit.'
            if not global_teleop else
            'Global teleop ready. W/A/S/D or arrow keys from any window, '
            'Ctrl-C here to quit.')
        self.get_logger().info(
            f'Publishing {cmd_type.__name__} to {cmd_vel_topic}, listening on '
            f'{color_sensor_topic}, reporting on {dominant_color_topic}.')
        if self.use_stamped_vel:
            # Worth saying out loud: turtlesim itself only subscribes to plain
            # Twist, so in stamped mode the turtle will not move. Confirm the
            # messages with "ros2 topic echo <cmd_vel_topic>".
            self.get_logger().warning(
                'use_stamped_vel is set: turtlesim does not subscribe to '
                'TwistStamped, so the turtle will not move. Verify with '
                f'"ros2 topic echo {cmd_vel_topic}".')
        if global_teleop and is_wayland_session():
            self.get_logger().warning(
                'Wayland session detected: it blocks global key capture. '
                'Log in via "Ubuntu on Xorg" to use global_teleop.')

        # Started last: TerminalKeyboard puts the terminal into cbreak mode,
        # so nothing that might raise should run between here and spin().
        self.keyboard = make_keyboard(global_teleop, key_hold_time)
        try:
            self.keyboard.start()
        except RuntimeError as exc:
            # No usable keyboard source -- keep perception alive rather than
            # taking the whole node (and the launch) down with us.
            self.get_logger().warning(
                f'Keyboard teleop disabled: {exc}. Perception still runs.')
            self.keyboard = NullKeyboard()

    def _param(self, name, default, description):
        """Declare a parameter with a description and return its value."""
        self.declare_parameter(
            name, default, ParameterDescriptor(description=description))
        return self.get_parameter(name).value

    def _tick(self):
        if self.keyboard.quit_requested:
            raise SystemExit
        self.cmd_pub.publish(
            self._build_command(self.keyboard.active_actions()))

    def _build_command(self, actions):
        """Wrap the velocity in whichever message type was configured.

        ``TwistStamped`` carries the same twist plus a header, which real
        robots use to timestamp commands and name the frame they apply to.
        """
        twist = self._twist_from(actions)
        if not self.use_stamped_vel:
            return twist

        stamped = TwistStamped()
        stamped.header.stamp = self.get_clock().now().to_msg()
        stamped.header.frame_id = self.frame_id
        stamped.twist = twist
        return stamped

    def _twist_from(self, actions):
        """Map held keys to a body-frame velocity.

        The turtle is *non-holonomic*: it has three degrees of freedom in the
        plane (x, y, theta) but only two controllable inputs, so it can drive
        along its own heading and spin about its centre, yet cannot translate
        sideways -- exactly like a car, which must manoeuvre to park rather
        than sliding into the space. Only ``linear.x`` and ``angular.z`` are
        ever written; ``linear.y`` stays zero by construction.
        """
        msg = Twist()
        if FORWARD in actions:
            msg.linear.x += self.linear_speed
        if REVERSE in actions:
            msg.linear.x -= self.linear_speed
        if LEFT in actions:
            msg.angular.z += self.angular_speed
        if RIGHT in actions:
            msg.angular.z -= self.angular_speed
        return msg

    def color_callback(self, msg):
        """Classify the background colour under the turtle and republish it.

        "Major colour" is taken to be the largest of the three channels. Ties
        resolve to the earlier channel in R, G, B order, which is arbitrary but
        deterministic -- an exact tie only happens on a grey background.
        """
        channels = {'Red': msg.r, 'Green': msg.g, 'Blue': msg.b}
        dominant = max(channels, key=channels.get)

        # The colour sensor fires on every render frame (~62 Hz), so log only
        # on a transition; publishing every sample is still cheap and useful.
        if dominant != self._last_dominant:
            self.get_logger().info(
                f'Major colour: {dominant} '
                f'(r={msg.r}, g={msg.g}, b={msg.b})')
            self._last_dominant = dominant

        self.color_pub.publish(String(data=dominant))

    def destroy_node(self):
        """Always hand the terminal back, even if startup died half-way."""
        keyboard = getattr(self, 'keyboard', None)
        if keyboard is not None:
            keyboard.stop()
        super().destroy_node()


def main(args=None):
    rclpy.init(args=args)
    node = None
    try:
        node = TurtleController()
        rclpy.spin(node)
    except (KeyboardInterrupt, SystemExit):
        pass
    finally:
        if node is not None:
            node.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
