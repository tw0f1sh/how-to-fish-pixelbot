# VERSION: PIXELBOT CORE + TARGET-LOCKED SHOT CYCLE (V8)
import pyMeow as pm
from configparser import ConfigParser
import ctypes
from ctypes import wintypes
import time
import math
from pathlib import Path



BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "config.ini"

# --- Win32 mouse input -------------------------------------------------------
# Uses user32.SendInput instead of pyMeow's mouse_move implementation.
ULONG_PTR = wintypes.WPARAM

INPUT_MOUSE = 0
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004

VK_LBUTTON = 0x01
VK_RBUTTON = 0x02
VK_MBUTTON = 0x04
VK_XBUTTON1 = 0x05
VK_XBUTTON2 = 0x06

MOUSE_VK = {
    "left": VK_LBUTTON,
    "lbutton": VK_LBUTTON,
    "mouse1": VK_LBUTTON,
    "m1": VK_LBUTTON,

    "right": VK_RBUTTON,
    "rbutton": VK_RBUTTON,
    "mouse2": VK_RBUTTON,
    "m2": VK_RBUTTON,

    "middle": VK_MBUTTON,
    "mbutton": VK_MBUTTON,
    "mouse3": VK_MBUTTON,
    "m3": VK_MBUTTON,

    "x1": VK_XBUTTON1,
    "xbutton1": VK_XBUTTON1,
    "mouse4": VK_XBUTTON1,
    "m4": VK_XBUTTON1,
    "back": VK_XBUTTON1,

    "x2": VK_XBUTTON2,
    "xbutton2": VK_XBUTTON2,
    "mouse5": VK_XBUTTON2,
    "m5": VK_XBUTTON2,
    "forward": VK_XBUTTON2,
}


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class INPUT_UNION(ctypes.Union):
    _fields_ = [
        ("mi", MOUSEINPUT),
    ]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [
        ("type", wintypes.DWORD),
        ("u", INPUT_UNION),
    ]


_user32 = ctypes.WinDLL("user32", use_last_error=True)
_user32.SendInput.argtypes = (
    wintypes.UINT,
    ctypes.POINTER(INPUT),
    ctypes.c_int,
)
_user32.SendInput.restype = wintypes.UINT

_user32.GetAsyncKeyState.argtypes = (ctypes.c_int,)
_user32.GetAsyncKeyState.restype = ctypes.c_short


def win32_mouse_button_held(button):
    """Return True for the entire time a configured mouse button is held."""
    name = str(button).strip().lower()
    vk = MOUSE_VK.get(name)

    if vk is None:
        raise ValueError(
            f"Unsupported aimkey '{button}'. "
            "Use left/right/middle/mouse4/mouse5 (or x1/x2)."
        )

    return bool(_user32.GetAsyncKeyState(vk) & 0x8000)


def win32_mouse_move(dx, dy):
    """Move the mouse relatively using the Windows SendInput API."""
    dx = int(dx)
    dy = int(dy)

    if dx == 0 and dy == 0:
        return

    mouse_input = MOUSEINPUT(
        dx=dx,
        dy=dy,
        mouseData=0,
        dwFlags=MOUSEEVENTF_MOVE,
        time=0,
        dwExtraInfo=0,
    )

    input_event = INPUT(
        type=INPUT_MOUSE,
        mi=mouse_input,
    )

    sent = _user32.SendInput(
        1,
        ctypes.byref(input_event),
        ctypes.sizeof(INPUT),
    )

    if sent != 1:
        raise ctypes.WinError(ctypes.get_last_error())


def win32_left_click():
    """Send one left mouse click using the Windows SendInput API."""
    inputs = (INPUT * 2)(
        INPUT(
            type=INPUT_MOUSE,
            mi=MOUSEINPUT(
                dx=0,
                dy=0,
                mouseData=0,
                dwFlags=MOUSEEVENTF_LEFTDOWN,
                time=0,
                dwExtraInfo=0,
            ),
        ),
        INPUT(
            type=INPUT_MOUSE,
            mi=MOUSEINPUT(
                dx=0,
                dy=0,
                mouseData=0,
                dwFlags=MOUSEEVENTF_LEFTUP,
                time=0,
                dwExtraInfo=0,
            ),
        ),
    )

    sent = _user32.SendInput(
        2,
        inputs,
        ctypes.sizeof(INPUT),
    )

    if sent != 2:
        raise ctypes.WinError(ctypes.get_last_error())
# ---------------------------------------------------------------------------



class Aimbot:
    def __init__(self):
        self.config = dict()
        self.region = dict()
        self.enemy_in_fov = bool()
        self.paused = bool()
        self.last_click_time = 0.0
        self.click_interval = 0.05  # 20 left-clicks/sec in legacy mode
        self.clickspam_start_time = None
        self.target_last_seen_time = None
        self.target_loss_grace = 0.15  # tolerate brief pixel-scan dropouts (seconds)

        # Timed single-shot mode state.
        self.sequence_start_time = None
        self.next_shot_time = None
        self.timed_shots_fired = 0
        self.aim_tolerance_px = 3.0

        self.rcs_residual_y = 0.0
        self.config_mtime_ns = None
        self.colors = {
            "blue": pm.get_color("skyblue"),
            "red": pm.get_color("red"),
            "orange": pm.get_color("orange"),
            "cyan": pm.get_color("cyan"),
        }

    def read_config(self, initial=True):
        c = ConfigParser()

        if not CONFIG_PATH.exists():
            if initial:
                quit(f"config.ini not found: {CONFIG_PATH}")
            return False

        c.read(CONFIG_PATH, encoding="utf-8")

        try:
            new_config = {
                "debug": c.getint("Main", "debug", fallback=0),
                "initial_delay_ms": c.getfloat(
                    "Main",
                    "initial_delay_ms",
                    fallback=c.getfloat("Main", "click_delay_ms", fallback=0.0),
                ),
                "reload_delay_ms": c.getfloat(
                    "Main",
                    "reload_delay_ms",
                    fallback=500.0,
                ),
                "color_name": c.get("Main", "color"),
                "color": pm.get_color(c.get("Main", "color")),
                "similarity": c.getint("Main", "similarity"),
                "fov": c.getint("Main", "fov"),
                "pause_btn": c.getint("Main", "pause_btn"),
                "autoaim": c.getboolean("Aimbot", "autoaim"),
                "aimkey": c["Aimbot"]["aimkey"],
                "mark_color_name": c.get("Aimbot", "mark_color"),
                "mark_color": pm.get_color(c.get("Aimbot", "mark_color")),
                "smooth": c.getint("Aimbot", "smooth"),
                "rcs_vertical": c.getfloat("RCS", "vertical", fallback=0.0),
            }

            if new_config["debug"] not in (0, 1):
                raise ValueError("[Main] debug must be 0 or 1")
            if new_config["initial_delay_ms"] < 0:
                raise ValueError("[Main] initial_delay_ms must be >= 0")
            if new_config["reload_delay_ms"] < 0:
                raise ValueError("[Main] reload_delay_ms must be >= 0")
            if new_config["smooth"] < 1:
                raise ValueError("[Aimbot] smooth must be >= 1")
            if not 0 <= new_config["similarity"] <= 100:
                raise ValueError("[Main] similarity must be between 0 and 100")
            if new_config["fov"] < 1:
                raise ValueError("[Main] fov must be >= 1")

            old_fov = self.config.get("fov") if self.config else None
            old_initial_delay = (
                self.config.get("initial_delay_ms") if self.config else None
            )

            self.config = new_config
            self.config_mtime_ns = CONFIG_PATH.stat().st_mtime_ns

            if (
                old_initial_delay is not None
                and old_initial_delay != self.config["initial_delay_ms"]
            ):
                self.reset_all_fire_state()

            if self.region and old_fov != self.config["fov"]:
                self.update_region()

            return True

        except Exception as e:
            if initial:
                quit(f"config.ini missing or invalid ({e})")
            print(f"Live config reload skipped: {e}")
            return False

    def reload_config_if_changed(self):
        try:
            current_mtime = CONFIG_PATH.stat().st_mtime_ns
        except OSError:
            return

        if self.config_mtime_ns != current_mtime:
            self.read_config(initial=False)

    def update_region(self):
        self.region = {
            "x": pm.get_screen_width() // 2 - self.config["fov"] // 2,
            "y": pm.get_screen_height() // 2 - self.config["fov"] // 2,
        }

    def run(self):
        pm.overlay_init()
        self.update_region()
        self.main_loop()

    def main_loop(self):
        while pm.overlay_loop():
            self.reload_config_if_changed()
            pixel = self.scan_pixel()
            self.enemy_in_fov = len(pixel) > 10
            pm.begin_drawing()
            self.draw_fov()
            self.check_pause()

            aimkey_pressed = win32_mouse_button_held(self.config["aimkey"])

            aim_point = None
            if self.enemy_in_fov:
                bounds = self.calc_bounds(pixel)
                self.draw_bounds(bounds)
                aim_point = self.calc_aim_point(bounds)

            if not self.paused:
                if self.config["initial_delay_ms"] > 0:
                    # Target-locked single-shot mode.
                    #
                    # Aimkey press starts the initial timer. After the timer,
                    # the bot waits for a detected target, moves toward it,
                    # and fires exactly once only when the target is within
                    # the aim tolerance. Each later shot must wait for
                    # reload_delay_ms and still requires a reached target.
                    self.handle_timed_shot_cycle(
                        aimkey_pressed=aimkey_pressed,
                        aim_point=aim_point,
                    )

                    # Preserve auto-aim while the timed sequence is not being
                    # controlled by the aimkey.
                    if (
                        not aimkey_pressed
                        and self.config["autoaim"]
                        and aim_point is not None
                    ):
                        self.aim(aim_point, self.config["smooth"])

                else:
                    # Legacy mode: existing immediate click-spam + RCS logic.
                    self.handle_click_spam(
                        aimkey_pressed=aimkey_pressed,
                        target_in_fov=self.enemy_in_fov,
                    )

                    if aim_point is not None:
                        if self.config["autoaim"]:
                            self.aim(aim_point, self.config["smooth"])
                        elif aimkey_pressed:
                            self.aim(aim_point, self.config["smooth"])
            else:
                self.reset_all_fire_state()
                pm.draw_text(
                    text="Pause",
                    posX=pm.get_screen_width() // 2 - pm.measure_text("Pause", 20) // 2,
                    posY=(pm.get_screen_height() // 2) - 10,
                    fontSize=20,
                    color=self.colors["orange"]
                )
            pm.end_drawing()

    def draw_fov(self):
        pm.draw_rectangle_rounded_lines(
            posX=self.region["x"],
            posY=self.region["y"],
            width=self.config["fov"],
            height=self.config["fov"],
            roundness=0.1,
            segments=5,
            color=self.colors["cyan"] if self.enemy_in_fov else self.colors["blue"],
            lineThick=1.2
        )

    def scan_pixel(self):
        return list(pm.pixel_search_colors(
            x=self.region["x"],
            y=self.region["y"],
            width=self.config["fov"],
            height=self.config["fov"],
            colors=[self.config["color"]],
            similarity=self.config["similarity"]
        ))
    
    def calc_bounds(self, pixel):
        minX, minY = float("inf"), float("inf")
        maxX, maxY = float("-inf"), float("-inf")

        for p in pixel:
            minX = min(minX, p["x"])
            minY = min(minY, p["y"])
            maxX = max(maxX, p["x"])
            maxY = max(maxY, p["y"])

        return {"x": minX, "y": minY, "width": maxX - minX, "height": maxY - minY}

    def draw_bounds(self, bounds):
        pm.draw_rectangle_lines(
            posX=self.region["x"] + bounds["x"],
            posY=self.region["y"] + bounds["y"],
            width=bounds["width"],
            height=bounds["height"],
            color=self.config["mark_color"],
            lineThick=1.2,
        )

    def calc_aim_point(self, bounds):
        point = {
            "x": self.region["x"] + bounds["x"] + bounds["width"] // 2,
            "y": self.region["y"] + bounds["y"] + bounds["height"] // 2
        }
        pm.draw_circle(
            centerX=point["x"],
            centerY=point["y"],
            radius=5,
            color=self.config["mark_color"]
        )
        return point

    def get_aim_error(self, point):
        center_x = pm.get_screen_width() // 2
        center_y = pm.get_screen_height() // 2
        return (
            point["x"] - center_x,
            point["y"] - center_y,
        )

    def aim(self, point, smooth):
        smooth = max(1, int(smooth))
        error_x, error_y = self.get_aim_error(point)

        step_x = round(error_x / smooth)
        step_y = round(error_y / smooth)

        # Prevent high smooth values from stalling one pixel away forever.
        if step_x == 0 and abs(error_x) > self.aim_tolerance_px:
            step_x = 1 if error_x > 0 else -1
        if step_y == 0 and abs(error_y) > self.aim_tolerance_px:
            step_y = 1 if error_y > 0 else -1

        win32_mouse_move(step_x, step_y)

    def aim_target_reached(self, point):
        error_x, error_y = self.get_aim_error(point)
        return math.hypot(error_x, error_y) <= self.aim_tolerance_px

    def aim_and_check_target(self, point):
        """
        Return True only when the current target is already inside the
        configured screen-center tolerance. Otherwise move toward it.
        """
        if self.aim_target_reached(point):
            return True

        self.aim(point, self.config["smooth"])
        return False

    def reset_clickspam_state(self):
        self.clickspam_start_time = None
        self.target_last_seen_time = None
        self.last_click_time = 0.0
        self.rcs_residual_y = 0.0

    def reset_timed_shot_state(self):
        self.sequence_start_time = None
        self.next_shot_time = None
        self.timed_shots_fired = 0
        self.rcs_residual_y = 0.0

    def reset_all_fire_state(self):
        self.reset_clickspam_state()
        self.reset_timed_shot_state()

    def handle_timed_shot_cycle(self, aimkey_pressed, aim_point):
        """
        Timed single-shot mode, active only while initial_delay_ms > 0.

        Sequence:
          1. Hold aimkey -> start initial delay.
          2. After initial delay -> wait for a target in the FOV.
          3. Move toward the detected target until it reaches screen center.
          4. Fire one left click + RCS.
          5. Wait reload_delay_ms.
          6. Require a detected/reached target again before the next shot.
          7. Releasing aimkey resets the complete sequence.
        """
        now = time.monotonic()

        if not aimkey_pressed:
            self.reset_timed_shot_state()
            return

        if self.sequence_start_time is None:
            self.sequence_start_time = now
            self.next_shot_time = (
                now + self.config["initial_delay_ms"] / 1000.0
            )
            self.timed_shots_fired = 0
            self.rcs_residual_y = 0.0
            return

        # During the initial delay there is no timed-mode aiming yet.
        # After at least one shot, the bot may continue tracking a current
        # target during reload, but it cannot fire before next_shot_time.
        if self.next_shot_time is None or now < self.next_shot_time:
            if self.timed_shots_fired > 0 and aim_point is not None:
                self.aim(aim_point, self.config["smooth"])
            return

        # Timer is ready, but firing still requires a current FOV target.
        if aim_point is None:
            return

        # Move first. The click is allowed only on a frame where the freshly
        # scanned target is already within the center tolerance.
        if not self.aim_and_check_target(aim_point):
            return

        win32_left_click()
        self.apply_rcs()
        self.timed_shots_fired += 1

        self.next_shot_time = (
            now + self.config["reload_delay_ms"] / 1000.0
        )

    def handle_click_spam(self, aimkey_pressed, target_in_fov):
        """
        Legacy click-spam mode. This is used only when initial_delay_ms == 0.
        Debug behavior remains unchanged from the previous version.
        """
        now = time.monotonic()

        if not aimkey_pressed:
            self.reset_clickspam_state()
            return

        if self.config["debug"] == 1:
            if self.clickspam_start_time is None:
                self.clickspam_start_time = now
                self.last_click_time = 0.0

            can_fire_now = True

        else:
            if target_in_fov:
                self.target_last_seen_time = now

                if self.clickspam_start_time is None:
                    self.clickspam_start_time = now
                    self.last_click_time = 0.0

            if self.clickspam_start_time is None:
                return

            if not target_in_fov:
                if (
                    self.target_last_seen_time is None
                    or now - self.target_last_seen_time > self.target_loss_grace
                ):
                    self.clickspam_start_time = None
                    self.target_last_seen_time = None
                    self.last_click_time = 0.0
                    self.rcs_residual_y = 0.0
                return

            can_fire_now = True

        if (
            can_fire_now
            and (
                self.last_click_time == 0.0
                or now - self.last_click_time >= self.click_interval
            )
        ):
            win32_left_click()
            self.apply_rcs()
            self.last_click_time = now

    def apply_rcs(self):
        """
        Apply vertical compensation once per generated left click.

        config.ini:
            [RCS]
            vertical = 2.0

        Positive values move the mouse down.
        Negative values move it up.
        0 disables RCS.

        Fractional values are accumulated, so e.g. 0.5 still has an
        effect over multiple clicks instead of being rounded to zero.
        """
        vertical = float(self.config.get("rcs_vertical", 0.0))

        if vertical == 0.0:
            self.rcs_residual_y = 0.0
            return

        movement = vertical + self.rcs_residual_y
        step_y = math.trunc(movement)
        self.rcs_residual_y = movement - step_y

        if step_y != 0:
            win32_mouse_move(0, step_y)

    def check_pause(self):
        if pm.key_pressed(self.config["pause_btn"]):
            self.paused = not self.paused


if __name__ == "__main__":
    aimbot = Aimbot()
    aimbot.read_config()
    aimbot.run()