"""Labirynt: doprowadź kulkę z lewego górnego rogu do gwiazdki w prawym dolnym. Kulkę
prowadzi się palcem (przesuwanie po sąsiednich polach, przez ściany nie przejdzie),
strzałkami obok planszy albo strzałkami klawiatury na PC. Przebyta droga zostaje na
planszy. Po dojściu do gwiazdki po chwili zaczyna się większy labirynt (następny poziom).

Każdy labirynt jest losowy i ma dokładnie jedną drogę między dowolnymi dwoma polami
(przeszukiwanie w głąb z cofaniem). Poziom 1 to 5x5 pól, każdy kolejny o 2 więcej,
najwyżej 21x21.
"""
import random

from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, Ellipse, Line, Mesh, Rectangle, RoundedRectangle
from kivy.properties import NumericProperty, StringProperty
from kivy.uix.widget import Widget

from math import cos, pi, sin

DIRS = {"up": (-1, 0), "down": (1, 0), "left": (0, -1), "right": (0, 1)}
KEYS = {273: "up", 274: "down", 276: "left", 275: "right"}
START_SIZE, STEP_SIZE, MAX_SIZE = 5, 2, 21
NEXT_LEVEL_SECONDS = 2.0
FLOOR = (0.98, 0.96, 0.88, 1)
WALL = (0.20, 0.24, 0.36, 1)
TRAIL = (0.55, 0.75, 1.0, 0.55)
BALL = (0.90, 0.24, 0.22, 1)
STAR = (1.0, 0.78, 0.10, 1)


def generate(n):
    """Labirynt n x n: dla każdego pola zbiór otwartych kierunków."""
    opened = [[set() for _ in range(n)] for _ in range(n)]
    seen = {(0, 0)}
    stack = [(0, 0)]
    while stack:
        r, c = stack[-1]
        options = [(name, r + dr, c + dc) for name, (dr, dc) in DIRS.items()
                   if 0 <= r + dr < n and 0 <= c + dc < n and (r + dr, c + dc) not in seen]
        if not options:
            stack.pop()
            continue
        name, nr, nc = random.choice(options)
        back = {"up": "down", "down": "up", "left": "right", "right": "left"}[name]
        opened[r][c].add(name)
        opened[nr][nc].add(back)
        seen.add((nr, nc))
        stack.append((nr, nc))
    return opened


class Maze(Widget):
    status = StringProperty("")
    level = NumericProperty(1)

    def __init__(self, **kwargs):
        self.n = START_SIZE
        self.opened = []
        self.pos_rc = (0, 0)
        self.trail = [(0, 0)]
        self.steps = 0
        self.done = False
        self._next = None
        super().__init__(**kwargs)
        self.bind(pos=self.redraw, size=self.redraw)
        Window.bind(on_key_down=self._key)
        self.new_maze()

    # --- poziomy ---------------------------------------------------------------------------
    def restart(self):
        """Przycisk "Od początku": poziom 1."""
        self.level = 1
        self.new_maze()

    def new_maze(self):
        if self._next is not None:
            self._next.cancel()
            self._next = None
        self.n = min(START_SIZE + (self.level - 1) * STEP_SIZE, MAX_SIZE)
        self.opened = generate(self.n)
        self.pos_rc = (0, 0)
        self.trail = [(0, 0)]
        self.steps = 0
        self.done = False
        self._update_status()
        self.redraw()

    def _next_level(self, _dt):
        self._next = None
        self.level += 1
        self.new_maze()

    def _update_status(self):
        self.status = f"Poziom {self.level}   Labirynt {self.n}x{self.n}   Kroki: {self.steps}"

    # --- ruch ------------------------------------------------------------------------------
    def move(self, name):
        if self.done or name not in DIRS or name not in self.opened[self.pos_rc[0]][self.pos_rc[1]]:
            return False
        dr, dc = DIRS[name]
        r, c = self.pos_rc[0] + dr, self.pos_rc[1] + dc
        self.pos_rc = (r, c)
        if len(self.trail) > 1 and self.trail[-2] == (r, c):
            self.trail.pop()            # cofnięcie zjada ślad
        else:
            self.trail.append((r, c))
        self.steps += 1
        if (r, c) == (self.n - 1, self.n - 1):
            self.done = True
            self.status = f"Brawo! Poziom {self.level} ukończony w {self.steps} krokach"
            self._next = Clock.schedule_once(self._next_level, NEXT_LEVEL_SECONDS)
        else:
            self._update_status()
        self.redraw()
        return True

    def _geometry(self):
        k = min(self.width, self.height) * 0.97 / self.n
        x0 = self.center_x - self.n * k / 2
        y0 = self.center_y - self.n * k / 2
        return k, x0, y0

    def _cell_at(self, x, y):
        k, x0, y0 = self._geometry()
        if k <= 0:
            return None
        c = int((x - x0) // k)
        r = self.n - 1 - int((y - y0) // k)
        if 0 <= r < self.n and 0 <= c < self.n:
            return r, c
        return None

    def _follow(self, touch):
        """Palec na sąsiednim polu w tym samym rzędzie albo kolumnie - kulka idzie za nim,
        pole po polu, dopóki nie trafi na ścianę."""
        target = self._cell_at(*touch.pos)
        if target is None:
            return
        for _ in range(self.n * 2):
            r, c = self.pos_rc
            tr, tc = target
            if (r, c) == target or (r != tr and c != tc):
                return
            name = ("down" if tr > r else "up") if tr != r else ("right" if tc > c else "left")
            if not self.move(name):
                return

    def on_touch_down(self, touch):
        if not self.collide_point(*touch.pos):
            return super().on_touch_down(touch)
        touch.grab(self)
        self._follow(touch)
        return True

    def on_touch_move(self, touch):
        if touch.grab_current is self:
            self._follow(touch)
            return True
        return super().on_touch_move(touch)

    def on_touch_up(self, touch):
        if touch.grab_current is self:
            touch.ungrab(self)
            return True
        return super().on_touch_up(touch)

    def _key(self, _window, key, *_args):
        if self.get_root_window() is None or key not in KEYS:
            return False
        screen = self.parent
        while screen is not None and not hasattr(screen, "manager"):
            screen = screen.parent
        if screen is None or screen.manager is None or screen.manager.current != screen.name:
            return False
        self.move(KEYS[key])
        return True

    # --- rysowanie -------------------------------------------------------------------------
    def redraw(self, *_):
        if not self.opened:
            return
        k, x0, y0 = self._geometry()
        n = self.n

        def corner(r, c):
            return x0 + c * k, y0 + (n - 1 - r) * k

        self.canvas.clear()
        with self.canvas:
            Color(*FLOOR)
            RoundedRectangle(pos=(x0 - k * 0.1, y0 - k * 0.1), size=(n * k + k * 0.2, n * k + k * 0.2),
                             radius=[k * 0.2])
            Color(*TRAIL)
            for r, c in self.trail:
                x, y = corner(r, c)
                Rectangle(pos=(x + k * 0.2, y + k * 0.2), size=(k * 0.6, k * 0.6))
            if len(self.trail) > 1:
                pts = []
                for r, c in self.trail:
                    x, y = corner(r, c)
                    pts += [x + k / 2, y + k / 2]
                Line(points=pts, width=max(1.5, k * 0.18), joint="round", cap="round")
            self._star(*corner(n - 1, n - 1), k)
            Color(*WALL)
            w = max(2.0, k * 0.09)
            for r in range(n):
                for c in range(n):
                    x, y = corner(r, c)
                    if "up" not in self.opened[r][c]:
                        Line(points=[x, y + k, x + k, y + k], width=w, cap="round")
                    if "left" not in self.opened[r][c]:
                        Line(points=[x, y, x, y + k], width=w, cap="round")
                    if r == n - 1:
                        Line(points=[x, y, x + k, y], width=w, cap="round")
                    if c == n - 1:
                        Line(points=[x + k, y, x + k, y + k], width=w, cap="round")
            x, y = corner(*self.pos_rc)
            Color(*BALL)
            Ellipse(pos=(x + k * 0.18, y + k * 0.18), size=(k * 0.64, k * 0.64))
            Color(1, 1, 1, 0.5)
            Ellipse(pos=(x + k * 0.32, y + k * 0.5), size=(k * 0.16, k * 0.16))

    @staticmethod
    def _star(x, y, k):
        """Pięcioramienna gwiazdka na polu (x, y) o boku k."""
        cx, cy = x + k / 2, y + k / 2
        outer, inner = k * 0.42, k * 0.18
        verts = [cx, cy, 0, 0]
        for i in range(11):
            ang = pi / 2 + i * pi / 5
            rad = outer if i % 2 == 0 else inner
            verts += [cx + rad * cos(ang), cy + rad * sin(ang), 0, 0]
        Color(*STAR)
        Mesh(vertices=verts, indices=list(range(12)), mode="triangle_fan")
