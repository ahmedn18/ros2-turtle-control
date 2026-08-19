# turtle_control

A ROS 2 Jazzy package that drives turtlesim from the keyboard while classifying
the colour of the ground beneath the turtle.

One node, `turtle_controller`, does both jobs:

| Direction | Topic | Type |
| --- | --- | --- |
| publishes | `/turtle1/cmd_vel` | `geometry_msgs/msg/Twist` (or `TwistStamped`) |
| subscribes | `/turtle1/color_sensor` | `turtlesim/msg/Color` |
| publishes | `/dominant_color` | `std_msgs/msg/String` |

Every one of those topic names is a ROS 2 parameter — none are hardcoded.

## Non-holonomic control

The turtle has three degrees of freedom in the plane (`x`, `y`, `theta`) but only
two controllable inputs: forward speed and turn rate. A system with fewer inputs
than degrees of freedom is **non-holonomic** — it can reach any pose, but not by
moving directly toward it.

Concretely, a car can end up in a parking space beside it, yet cannot slide
sideways into it; it has to manoeuvre. The turtle is the same, so this package
only ever writes `linear.x` and `angular.z`. `linear.y` stays zero by
construction, and `A`/`D` **rotate** the turtle rather than strafing it. A
holonomic controller would set `linear.y` and let the turtle slide sideways —
turtlesim will happily do that, which is exactly what this package avoids.

## Requirements

ROS 2 Jazzy on Ubuntu 24.04. Optional, for global teleop only:

```bash
sudo apt install python3-pynput
```

## Build

```bash
git clone https://github.com/ahmedn18/ros2-turtle-control.git
cd ros2-turtle-control
colcon build --symlink-install
source install/setup.bash
```

## Run

**Launch file** — starts turtlesim and the controller together:

```bash
ros2 launch turtle_control turtle_control.launch.py
```

A launch-managed process does not inherit the terminal's stdin, so terminal
keyboard reading is unavailable there; the node logs a warning and keeps the
perception half running. To drive the turtle from a launch file, use global
teleop (see below), or give the node its own terminal with `prefix='xterm -e'`.

**Two terminals** — the straightforward way to drive:

```bash
ros2 run turtlesim turtlesim_node
```

```bash
ros2 run turtle_control turtle_controller
```

`W`/`S` drive forward and back, `A`/`D` turn, arrow keys do the same, `q` quits.
Watch the perception output with:

```bash
ros2 topic echo /dominant_color
```

## Parameters

| Parameter | Default | Meaning |
| --- | --- | --- |
| `cmd_vel_topic` | `/turtle1/cmd_vel` | Where velocity commands go |
| `color_sensor_topic` | `/turtle1/color_sensor` | Where colour samples come from |
| `dominant_color_topic` | `/dominant_color` | Where the colour label goes |
| `linear_speed` | `2.0` | Forward/reverse speed |
| `angular_speed` | `2.0` | Turn rate, rad/s |
| `key_hold_time` | `0.3` | Seconds a key counts as held |
| `publish_rate` | `20.0` | `/cmd_vel` publish rate, Hz |
| `use_stamped_vel` | `false` | Publish `TwistStamped` instead of `Twist` |
| `frame_id` | `turtle1` | `frame_id` for the stamped header |
| `global_teleop` | `false` | Capture keys OS-wide |

Override at runtime:

```bash
ros2 run turtle_control turtle_controller --ros-args -p linear_speed:=4.0 -p dominant_color_topic:=/ground
```

## Launch arguments

The same parameters, plus turtlesim's own `background_r` / `background_g` /
`background_b`, are exposed as launch arguments:

```bash
ros2 launch turtle_control turtle_control.launch.py background_r:=255 background_g:=0 background_b:=0 global_teleop:=true
```

That example repaints the window background red and enables global teleop,
both from the command line with no code change. `--show-args` lists every
argument with its description.

Note that the background colour does *not* affect `/dominant_color` — see
below for why.

## How the dominant colour is chosen

The largest of the three channels wins. Ties resolve to the earlier channel in
R, G, B order — deterministic, but see the caveat below. The sensor fires on
every render frame (~62 Hz), so the node logs only when the label *changes*
while still republishing every sample.

### What the sensor actually reads

It is worth being precise, because turtlesim is not intuitive here. The sensor
does **not** read the window background. `Turtle::update()` samples the *pen
trail layer*:

```cpp
QRgb pixel = path_image.pixel((pos_ * meter_).toPoint());
```

and `TurtleFrame::clear()` fills that layer with `qRgba(255, 255, 255, 0)` —
transparent white — without consulting the `background_r/g/b` parameters. Two
consequences:

- On untouched ground the sensor reports `(255, 255, 255)`. All three channels
  tie, so the node reports `Red` by its tie rule. This is the resting state,
  not a detection.
- Changing `background_r/g/b` repaints the window but **never** changes
  `/dominant_color`.

What *does* change the reading is the pen, since the pen draws into the very
layer the sensor samples. The pen is on by default, so the reading changes as
soon as the turtle moves and starts laying a trail. To drive the perception
deliberately, set a pen colour and drive over the line:

```bash
ros2 service call /turtle1/set_pen turtlesim/srv/SetPen "{r: 0, g: 255, b: 0, width: 10, off: 0}"
```

`/dominant_color` then reports `Green`. This doubles as a movement test: if the
label changes when you press `W`, the teleop half is working.

## Design notes

`keyboard_reader.py` holds three interchangeable input backends behind one
interface (`start` / `stop` / `active_actions`), so the node itself never
branches on input mode:

- **`TerminalKeyboard`** reads raw bytes from a cbreak-mode TTY. Terminals
  report presses but never releases, so a press is treated as held for
  `key_hold_time` and then expires — OS auto-repeat refreshes it while the key
  is down, and releasing it lets it lapse.
- **`GlobalKeyboard`** hooks the keyboard through `pynput`, which reports
  presses *and* releases, so held keys are tracked exactly.
- **`NullKeyboard`** reports nothing, letting the node degrade gracefully when
  no keyboard source can be opened instead of dying at startup.

## Known limitations

- **`use_stamped_vel:=true` stops the turtle moving.** turtlesim only
  subscribes to plain `Twist`. The stamped messages are published correctly and
  can be inspected with `ros2 topic echo /turtle1/cmd_vel`; the turtle simply
  has nothing listening for them. The node logs a warning to this effect.
- **Global teleop does not work under Wayland**, the Ubuntu 24.04 default,
  which blocks applications from reading keys they aren't focused on. Select
  "Ubuntu on Xorg" from the gear menu at the login screen. The node detects a
  Wayland session and warns.

## Licence

MIT — see [LICENSE](LICENSE).
