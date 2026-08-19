"""Keyboard teleoperation and colour perception for turtlesim.

Reads WASD / arrow keys and publishes velocity commands that respect the
turtle's non-holonomic constraints, while watching the turtle's colour sensor
and reporting which RGB channel dominates the background underneath it.
"""

import rclpy
from geometry_msgs.msg import Twist
from rclpy.node import Node
from std_msgs.msg import String
from turtlesim.msg import Color

from turtle_control.keyboard_reader import (
    FORWARD,
    LEFT,
    REVERSE,
    RIGHT,
    TerminalKeyboard,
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

        self.linear_speed = 2.0
        self.angular_speed = 2.0

        self.cmd_pub = self.create_publisher(Twist, '/turtle1/cmd_vel', 10)
        self.color_pub = self.create_publisher(String, '/dominant_color', 10)
        self.create_subscription(
            Color, '/turtle1/color_sensor', self.color_callback, 10)
        self._last_dominant = None

        self.keyboard = TerminalKeyboard(hold_time=0.3)
        self.keyboard.start()

        # Republish at a steady rate: turtlesim stops the turtle if it stops
        # hearing commands, so "no keys held" must be sent as an explicit zero.
        self.create_timer(1.0 / 20.0, self._tick)
        self.get_logger().info(
            'Teleop ready. W/A/S/D or arrow keys to drive, q to quit.')

    def _tick(self):
        if self.keyboard.quit_requested:
            raise SystemExit
        self.cmd_pub.publish(self._twist_from(self.keyboard.active_actions()))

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
        """Always hand the terminal back before going away."""
        self.keyboard.stop()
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
