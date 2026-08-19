"""Keyboard teleoperation for turtlesim.

Reads WASD / arrow keys and publishes velocity commands that respect the
turtle's non-holonomic constraints.
"""

import rclpy
from geometry_msgs.msg import Twist
from rclpy.node import Node

from turtle_control.keyboard_reader import (
    FORWARD,
    LEFT,
    REVERSE,
    RIGHT,
    TerminalKeyboard,
)


class TurtleController(Node):
    """Turn held keys into ``geometry_msgs/msg/Twist`` on ``/cmd_vel``."""

    def __init__(self):
        super().__init__('turtle_controller')

        self.linear_speed = 2.0
        self.angular_speed = 2.0

        self.cmd_pub = self.create_publisher(Twist, '/turtle1/cmd_vel', 10)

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
