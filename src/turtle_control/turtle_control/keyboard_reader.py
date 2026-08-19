"""Keyboard input backends for the turtle_control teleop node.

Backends expose one tiny interface -- :meth:`start`, :meth:`stop` and
:meth:`active_actions` -- so the node never has to care which one it holds.
``active_actions`` returns a subset of ``{FORWARD, REVERSE, LEFT, RIGHT}``;
turning those into velocities is the node's job.
"""

import select
import sys
import termios
import time
import tty

FORWARD = 'forward'
REVERSE = 'reverse'
LEFT = 'left'
RIGHT = 'right'

#: Raw stdin sequences -> action. Arrow keys arrive as three-byte escapes.
TERMINAL_BINDINGS = {
    'w': FORWARD,
    's': REVERSE,
    'a': LEFT,
    'd': RIGHT,
    '\x1b[A': FORWARD,
    '\x1b[B': REVERSE,
    '\x1b[D': LEFT,
    '\x1b[C': RIGHT,
}

#: Keys that ask the node to shut down: "q" and Ctrl-C.
TERMINAL_QUIT_KEYS = {'q', '\x03'}


class TerminalKeyboard:
    """Read WASD / arrow keys as raw bytes from the controlling terminal.

    A terminal reports key *presses* -- repeated by the OS auto-repeat while a
    key is held -- but never key *releases*. A press is therefore treated as
    held for ``hold_time`` seconds and then allowed to expire: auto-repeat
    refreshes the timestamp before it lapses (continuous motion), and letting
    go lets it lapse (the turtle stops).

    Requires a TTY and only sees keys while its terminal has focus. Use
    :class:`GlobalKeyboard` when neither of those holds.
    """

    def __init__(self, hold_time=0.3):
        self._hold_time = hold_time
        self._pressed = {}
        self._settings = None
        self.quit_requested = False

    def start(self):
        """Put the terminal into cbreak mode so keys arrive unbuffered."""
        if not sys.stdin.isatty():
            raise RuntimeError(
                'terminal teleop needs a TTY: start the node with "ros2 run" '
                'in its own terminal, or set global_teleop:=true')
        self._settings = termios.tcgetattr(sys.stdin)
        tty.setcbreak(sys.stdin.fileno())

    def stop(self):
        """Restore the terminal. Safe to call twice."""
        if self._settings is not None:
            termios.tcsetattr(sys.stdin, termios.TCSADRAIN, self._settings)
            self._settings = None

    def _read_pending(self):
        """Drain everything stdin has buffered into the pressed-key table."""
        while select.select([sys.stdin], [], [], 0.0)[0]:
            key = sys.stdin.read(1)
            if key == '\x1b' and select.select([sys.stdin], [], [], 0.01)[0]:
                key += sys.stdin.read(2)  # arrow key escape sequence
            if len(key) == 1:
                key = key.lower()
            if key in TERMINAL_QUIT_KEYS:
                self.quit_requested = True
                continue
            action = TERMINAL_BINDINGS.get(key)
            if action is not None:
                self._pressed[action] = time.monotonic()

    def active_actions(self):
        """Return the actions whose keys are considered currently held."""
        self._read_pending()
        now = time.monotonic()
        return {
            action for action, stamp in self._pressed.items()
            if now - stamp <= self._hold_time
        }
