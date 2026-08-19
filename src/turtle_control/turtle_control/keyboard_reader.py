"""Keyboard input backends for the turtle_control teleop node.

Backends expose one tiny interface -- :meth:`start`, :meth:`stop` and
:meth:`active_actions` -- so the node never has to care which one it holds.
``active_actions`` returns a subset of ``{FORWARD, REVERSE, LEFT, RIGHT}``;
turning those into velocities is the node's job.

Three backends are available: :class:`TerminalKeyboard` (reads stdin, needs a
focused TTY), :class:`GlobalKeyboard` (hooks the OS, works from any window) and
:class:`NullKeyboard` (no input at all, so the node degrades instead of dying).
"""

import os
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
        self._fd = None
        self._residual = ''
        self.quit_requested = False

    def start(self):
        """Put the terminal into cbreak mode so keys arrive unbuffered."""
        if not sys.stdin.isatty():
            raise RuntimeError(
                'terminal teleop needs a TTY: start the node with "ros2 run" '
                'in its own terminal, or set global_teleop:=true')
        self._fd = sys.stdin.fileno()
        self._settings = termios.tcgetattr(self._fd)
        tty.setcbreak(self._fd)

    def stop(self):
        """Restore the terminal. Safe to call twice."""
        if self._settings is not None:
            termios.tcsetattr(self._fd, termios.TCSADRAIN, self._settings)
            self._settings = None

    def _read_pending(self):
        """Drain every byte the terminal has ready.

        This reads the file descriptor directly rather than going through
        ``sys.stdin``. ``select`` reports readiness on the *fd*, but
        ``sys.stdin`` is a buffered text wrapper: ``read(1)`` pulls a whole
        chunk off the fd and returns one character of it, leaving the rest in
        a Python-side buffer that ``select`` can no longer see. The drain loop
        then exits and those keystrokes are lost -- which is exactly what a
        key-repeat burst produces.
        """
        chunks = []
        while select.select([self._fd], [], [], 0.0)[0]:
            data = os.read(self._fd, 1024)
            if not data:
                break
            chunks.append(data)
        if chunks:
            self._consume(b''.join(chunks).decode('utf-8', 'ignore'))

    def _consume(self, text):
        """Parse a run of terminal input into pressed-key timestamps."""
        text = self._residual + text
        self._residual = ''
        now = time.monotonic()
        index = 0
        while index < len(text):
            if text[index] == '\x1b':
                key = text[index:index + 3]
                if len(key) < 3:
                    # Escape sequence split across reads; finish it next time.
                    self._residual = key
                    return
                index += 3
            else:
                key = text[index].lower()
                index += 1
            if key in TERMINAL_QUIT_KEYS:
                self.quit_requested = True
                continue
            action = TERMINAL_BINDINGS.get(key)
            if action is not None:
                self._pressed[action] = now

    def active_actions(self):
        """Return the actions whose keys are considered currently held."""
        self._read_pending()
        now = time.monotonic()
        return {
            action for action, stamp in self._pressed.items()
            if now - stamp <= self._hold_time
        }


#: Printable keys -> action for the global backend.
GLOBAL_CHAR_BINDINGS = {'w': FORWARD, 's': REVERSE, 'a': LEFT, 'd': RIGHT}

#: pynput special-key *names* -> action, resolved without importing pynput.
GLOBAL_KEY_NAMES = {'up': FORWARD, 'down': REVERSE, 'left': LEFT, 'right': RIGHT}


def is_wayland_session():
    """True on Wayland, which blocks applications from reading global keys."""
    return os.environ.get('XDG_SESSION_TYPE', '').lower() == 'wayland'


class GlobalKeyboard:
    """Hook the keyboard at OS level, so window focus stops mattering.

    Unlike a terminal, ``pynput`` reports releases as well as presses, so held
    keys are tracked exactly and the expiry heuristic is not needed.

    Two environment caveats: on Wayland (the Ubuntu 24.04 default) global
    capture is blocked by design -- log in to an Xorg session instead -- and on
    macOS the terminal needs Accessibility permission.
    """

    def __init__(self):
        self._active = set()
        self._listener = None
        # Ctrl-C in the launching terminal is the way out of this mode; a
        # global "q" would kill the node while typing in any other window.
        self.quit_requested = False

    def start(self):
        """Start the OS-level listener on a daemon thread."""
        try:
            from pynput import keyboard
        except ImportError as exc:
            raise RuntimeError(
                'global teleop needs pynput '
                '("sudo apt install python3-pynput")') from exc

        self._listener = keyboard.Listener(
            on_press=self._on_press, on_release=self._on_release)
        self._listener.daemon = True
        self._listener.start()

    def stop(self):
        """Tear the listener down. Safe to call twice."""
        if self._listener is not None:
            self._listener.stop()
            self._listener = None

    @staticmethod
    def _resolve(key):
        """Map a pynput key event to an action, or None if unbound."""
        char = getattr(key, 'char', None)
        if char:
            return GLOBAL_CHAR_BINDINGS.get(char.lower())
        name = getattr(key, 'name', None)
        return GLOBAL_KEY_NAMES.get(name) if name else None

    def _on_press(self, key):
        action = self._resolve(key)
        if action is not None:
            self._active.add(action)

    def _on_release(self, key):
        action = self._resolve(key)
        if action is not None:
            self._active.discard(action)

    def active_actions(self):
        """Return the actions whose keys are currently held down."""
        return set(self._active)


class NullKeyboard:
    """Backend that never reports input.

    Used when no keyboard source can be opened -- most often because the node
    was started by a launch file and so has no TTY. Perception keeps running
    instead of the whole node dying on startup.
    """

    quit_requested = False

    def start(self):
        """Nothing to set up."""

    def stop(self):
        """Nothing to tear down."""

    def active_actions(self):
        """Never any input."""
        return set()


def make_keyboard(global_teleop, hold_time):
    """Return the backend matching the requested teleop mode."""
    if global_teleop:
        return GlobalKeyboard()
    return TerminalKeyboard(hold_time=hold_time)
