"""Memory (pary obrazków): karty leżą obrazkiem do dołu. Stuknięcie odkrywa kartę; dwie
odkryte karty z tym samym zwierzątkiem zostają odkryte, a różne po chwili znów się chowają.

Tryby: sam (liczą się ruchy) albo dwóch graczy na jednym tablecie na zmianę - kto znajdzie
parę, odkrywa dalej; wygrywa ten, kto znajdzie więcej par. Przycisk zmienia planszę:
4x4 (8 par) albo 6x6 (18 par). Obrazki: assets/icons/mem_*.png (Twemoji, tools/make_icons.sh).
"""
import random

from kivy.clock import Clock
from kivy.graphics import Color, Line, Rectangle, RoundedRectangle
from kivy.properties import BooleanProperty

from dzieci.games.board import BoardWidget
from dzieci.games.status import SIGN
from dzieci.games.textures import draw_text

PICTURES = ["pies", "kot", "mysz", "chomik", "krolik", "lis", "mis", "panda", "koala",
            "tygrys", "lew", "krowa", "swinka", "zaba", "malpa", "kura", "pingwin", "jednorozec"]
ICON_DIR = "assets/icons/"
HIDE_SECONDS = 1.1
BACK = (0.26, 0.36, 0.62, 1)
BACK_LINE = (0.40, 0.52, 0.82, 1)
FACE = (0.98, 0.97, 0.93, 1)
FOUND = (0.80, 0.93, 0.78, 1)
PLAYER_COLORS = ((0.90, 0.30, 0.25, 1), (0.25, 0.50, 0.90, 1))


class Memory(BoardWidget):
    SIZE = 4
    GAME = "memory"
    MARKS = (("disc", PLAYER_COLORS[0]), ("disc", PLAYER_COLORS[1]))
    SINGLE_PLAYER_MODE = 1
    big = BooleanProperty(False)        # 6x6 zamiast 4x4

    def __init__(self, **kwargs):
        self.cards, self.open, self.found = [], set(), {}
        self.first = None
        self.moves = 0
        self.scores = [0, 0]
        self.player = 0
        self.finished = False
        self._hide = None
        super().__init__(**kwargs)
        self.new_game()

    def on_big(self, *_):
        self.new_game()

    def toggle_size(self):
        self.big = not self.big

    def computer_turn(self):
        return False                    # bez gry z komputerem: 1 - sam, 2 - dwóch graczy

    def current_side(self):
        return self.player if self.players == 2 else 0

    def new_game(self, *_):
        if self._hide is not None:
            self._hide.cancel()
            self._hide = None
        self.SIZE = 6 if self.big else 4
        pairs = self.SIZE * self.SIZE // 2
        pics = random.sample(PICTURES, pairs)
        self.cards = pics + pics
        random.shuffle(self.cards)
        self.open, self.found = set(), {}
        self.first = None
        self.moves = 0
        self.scores = [0, 0]
        self.player = 0
        self.finished = False
        self.refresh_status()
        self.redraw()

    def refresh_status(self):
        if self.finished:
            return
        pairs = len(self.cards) // 2
        if self.players == 2:
            self.status = f"{self.turn_text(self.player)}     {self.score_text()}"
        else:
            self.status = f"Ruchy: {self.moves}    Pary: {len(self.found) // 2} z {pairs}"

    def score_text(self):
        return f"{SIGN[0]} {self.scores[0]} : {self.scores[1]} {SIGN[1]}"

    def tap(self, row, col):
        i = row * self.SIZE + col
        if self.finished or self._hide is not None or i in self.open or i in self.found:
            return
        self.open.add(i)
        if self.first is None:
            self.first = i
        else:
            self.moves += 1
            a, b = self.first, i
            self.first = None
            if self.cards[a] == self.cards[b]:
                self.found[a] = self.found[b] = self.player
                self.open -= {a, b}
                self.scores[self.player] += 1
                if len(self.found) == len(self.cards):
                    self.finish()
            else:
                self._hide = Clock.schedule_once(lambda _dt: self._cover(a, b), HIDE_SECONDS)
        self.refresh_status()
        self.redraw()

    def _cover(self, a, b):
        self._hide = None
        self.open -= {a, b}
        if self.players == 2:
            self.player = 1 - self.player
        self.refresh_status()
        self.redraw()

    def finish(self):
        self.finished = True
        if self.players != 2:
            self.status = f"Brawo! Wszystkie pary w {self.moves} ruchach"
            self.game_over(0)
            return
        s0, s1 = self.scores
        if s0 == s1:
            self.status = f"Remis!     {self.score_text()}"
            self.game_over(None)
        else:
            winner = 0 if s0 > s1 else 1
            self.status = f"{self.winner_text(winner)}     {self.score_text()}"
            self.game_over(winner)

    def redraw(self):
        c = self.cell
        pad = c * 0.06
        self.canvas.clear()
        with self.canvas:
            for i, pic in enumerate(self.cards):
                r, col = divmod(i, self.SIZE)
                x, y = self.cell_pos(r, col)
                x, y, s = x + pad, y + pad, c - 2 * pad
                shown = i in self.open or i in self.found
                if not shown:
                    Color(*BACK)
                    RoundedRectangle(pos=(x, y), size=(s, s), radius=[s * 0.14])
                    Color(*BACK_LINE)
                    Line(rounded_rectangle=(x + s * 0.08, y + s * 0.08, s * 0.84, s * 0.84,
                                            s * 0.1), width=max(1.5, s * 0.025))
                    draw_text("?", x + s / 2, y + s / 2, s * 0.45, (0.85, 0.90, 1, 1))
                    continue
                Color(*(FOUND if i in self.found else FACE))
                RoundedRectangle(pos=(x, y), size=(s, s), radius=[s * 0.14])
                if i in self.found and self.players == 2:
                    Color(*PLAYER_COLORS[self.found[i]])
                    Line(rounded_rectangle=(x, y, s, s, s * 0.14), width=max(2, s * 0.04))
                Color(1, 1, 1, 1)
                m = s * 0.14
                Rectangle(source=f"{ICON_DIR}mem_{pic}.png", pos=(x + m, y + m),
                          size=(s - 2 * m, s - 2 * m))
