# VERSION: WIN32 MOVEMENT + HELD AIMKEY + LEFT-CLICK SPAM (V2)
import pyMeow as pm
from configparser import ConfigParser
import ctypes
from ctypes import wintypes
import time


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
        self.click_interval = 0.05  # 20 left-clicks/sec while aimkey is HELD
        self.colors = {
            "blue": pm.get_color("skyblue"),
            "red": pm.get_color("red"),
            "orange": pm.get_color("orange"),
            "cyan": pm.get_color("cyan"),
        }

    def read_config(self):
        c = ConfigParser()
        c.read("config.ini")
        try:
            self.config = {
                "fps": c.getint("Main", "fps"),
                "draw_fps": c.getboolean("Main", "draw_fps"),
                "color": pm.get_color(c.get("Main", "color")),
                "similarity": c.getint("Main", "similarity"),
                "fov": c.getint("Main", "fov"),
                "pause_btn": c.getint("Main", "pause_btn"),
                "autoaim": c.getboolean("Aimbot", "autoaim"),
                "aimkey": c["Aimbot"]["aimkey"],
                "mark_color": pm.get_color(c.get("Aimbot", "mark_color")),
                "smooth": c.getint("Aimbot", "smooth"),
            }
        except Exception as e:
            quit(f"config.ini missing or invalid ({e})")

    def run(self):
        pm.overlay_init(fps=self.config["fps"])
        self.region = {
            "x": pm.get_screen_width() // 2 - self.config["fov"] // 2,
            "y": pm.get_screen_height() // 2 - self.config["fov"] // 2,
        }
        self.main_loop()

    def main_loop(self):
        while pm.overlay_loop():
            pixel = self.scan_pixel()
            self.enemy_in_fov = len(pixel) > 10
            pm.begin_drawing()
            if self.config["draw_fps"]:
                pm.draw_fps(0, 0)
            self.draw_fov()
            self.check_pause()

            aimkey_pressed = win32_mouse_button_held(self.config["aimkey"])

            if not self.paused:
                self.handle_click_spam(aimkey_pressed)

                if self.enemy_in_fov:
                    bounds = self.calc_bounds(pixel)
                    self.draw_bounds(bounds)
                    aim_point = self.calc_aim_point(bounds)
                    if self.config["autoaim"]:
                        self.aim(aim_point, self.config["smooth"])
                    elif aimkey_pressed:
                        self.aim(aim_point, self.config["smooth"])
            else:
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

    def aim(self, point, smooth):
        smooth = max(1, int(smooth))

        dx = (point["x"] - pm.get_screen_width() // 2) / smooth
        dy = (point["y"] - pm.get_screen_height() // 2) / smooth

        win32_mouse_move(
            round(dx),
            round(dy)
        )

    def handle_click_spam(self, aimkey_pressed):
        if not aimkey_pressed:
            # Reset so the next press fires immediately.
            self.last_click_time = 0.0
            return

        now = time.monotonic()
        if self.last_click_time == 0.0 or now - self.last_click_time >= self.click_interval:
            win32_left_click()
            self.last_click_time = now

    def check_pause(self):
        if pm.key_pressed(self.config["pause_btn"]):
            self.paused = not self.paused


if __name__ == "__main__":
    aimbot = Aimbot()
    aimbot.read_config()
    aimbot.run()