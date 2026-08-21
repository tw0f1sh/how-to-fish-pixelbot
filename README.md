## PixelBot for the Game "How to Fish"

<p align="center">
  <img src="1.png" alt="gui" width="370">
</p>


Files:
- pixelbot_gui.py       Dark themed control GUI.
- pixelbot_core.py      Core based on the working V6 script, with live config reload.
- config.ini            Active configuration.
- presets/*.ini         Presets managed by the GUI.

Start:
    py pixelbot_gui.py

The GUI writes config.ini automatically while values are changed.
The core watches config.ini and reloads supported values while running.

Preset files contain:
    name
    fov
    aimkey
    RCS
    smooth
    initial_delay_ms
    reload_delay_ms
    color
    similarity
    debug

Notes:
- The GUI uses only Python's standard Tkinter library.
- pixelbot_core.py still requires the working pyMeow installation. (https://github.com/qb-0/pyMeow/releases/tag/1.73.42)

Target color accepts a pyMeow color name or a #RRGGBB hex value.
Vertical RCS GUI range: -100 to +100.

Timed firing mode:
- initial_delay_ms = 0 keeps the legacy click-spam/RCS behavior.
- initial_delay_ms > 0 enables target-locked single-shot mode.
- Holding the aimkey starts initial_delay_ms.
- After the initial delay, a current target must be detected in the FOV.
- The core moves toward the target and fires only after the target is within
  3 pixels of the screen center.
- After each click + RCS, reload_delay_ms must pass before another shot.
- Every later shot still requires a currently detected and reached target.
- Releasing the aimkey or pausing resets the complete timed sequence.
- In timed mode, the firing requirement is target-locked even if debug = 1.
- During reload, a visible target may continue to be tracked, but firing remains locked until reload_delay_ms has elapsed.
