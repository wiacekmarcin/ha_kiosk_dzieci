"""Mastermind (zgadnij kolory): tajny kod to 4 różne kolory z 6. Zgadujący układa 4 kolory
(stuknięcia w kolory pod planszą, stuknięcie w kolor w bieżącym rzędzie go zdejmuje)
i naciska "Sprawdź". Obok próby pojawiają się kropki: zielona - dobry kolor na dobrym
miejscu, żółta - dobry kolor na złym miejscu. Na odgadnięcie jest 10 prób.

Tryby:
  1 - kod losuje komputer, dziecko zgaduje;
  2 - jeden tablet: Gracz 1 układa kod (Gracz 2 nie patrzy), potem Gracz 2 zgaduje;
  sieć - kto zgłosił się pierwszy, układa kod, drugi zgaduje (układający widzi próby).
Tryb łatwy (przycisk "Łatwy"): kolory trafione na swoim miejscu wpisują się same
w następnym rzędzie i nie da się ich zdjąć.
Ruchy w sieci: [0, k1, k2, k3, k4] - tajny kod, [1, k1, k2, k3, k4] - próba; ocena próby
liczy się na obu tabletach.
"""
import random

from kivy.graphics import Color, Ellipse, Line, RoundedRectangle
from kivy.properties import BooleanProperty, StringProperty

from dzieci.games.board import NETWORK, BoardWidget
from dzieci.games.textures import draw_text

PEGS, TRIES = 4, 10
COLORS = [(0.90, 0.22, 0.20, 1), (0.98, 0.80, 0.18, 1), (0.30, 0.75, 0.35, 1),
          (0.22, 0.48, 0.92, 1), (0.62, 0.35, 0.85, 1), (0.98, 0.55, 0.15, 1)]
BOARD = (0.55, 0.38, 0.24, 1)
ROW_ACTIVE = (0.66, 0.48, 0.32, 1)
HOLE = (0.33, 0.22, 0.13, 1)
SECRET_BG = (0.20, 0.24, 0.36, 1)
GREEN = (0.30, 0.90, 0.35, 1)
YELLOW = (1.0, 0.85, 0.20, 1)


def score(guess, secret):
    """(na miejscu, dobry kolor na złym miejscu)."""
    exact = sum(1 for g, s in zip(guess, secret) if g == s)
    return exact, len(set(guess) & set(secret)) - exact


class Mastermind(BoardWidget):
    GAME = "mastermind"
    easy = BooleanProperty(False)
    phase = StringProperty("guess")     # "set" - układanie kodu, "guess" - zgadywanie

    def __init__(self, **kwargs):
        self.secret = None
        self.guesses = []               # [(próba, na miejscu, złe miejsce)]
        self.current = [None] * PEGS    # kolory bieżącego rzędu
        self.finished = False
        self._rects = []                # pola bieżącego rzędu (do zdejmowania koloru)
        super().__init__(**kwargs)
        self.new_game()

    # --- role -------------------------------------------------------------------------------
    def guesser(self) -> int:
        return 0 if self.players == 1 else 1

    def setter(self) -> int:
        return 1 - self.guesser()

    def current_side(self):
        return self.setter() if self.phase == "set" else self.guesser()

    def computer_turn(self):
        return False                    # komputer tylko losuje kod na początku

    def can_input(self) -> bool:
        return not self.finished and self.human_turn()

    # --- partia -----------------------------------------------------------------------------
    def new_game(self, *_):
        self.guesses, self.current = [], [None] * PEGS
        self.finished = False
        if self.players == 1:
            self.secret = random.sample(range(len(COLORS)), PEGS)
            self.phase = "guess"
        else:
            self.secret = None
            self.phase = "set"
        self.refresh_status()
        self.redraw()

    def refresh_status(self):
        if self.finished:
            return
        mine = self.players == NETWORK
        if mine and not self.net_ready:
            return
        if self.phase == "set":
            if self.players == 2:
                text = "Gracz 1: ułóż tajny kod. Gracz 2 nie patrzy!"
            elif self.my_side == self.setter():
                text = f"{self.user_name()}: ułóż tajny kod"
            else:
                text = f"{self.side_name(self.setter())} układa tajny kod"
        else:
            if self.players == 1:
                text = f"{self.user_name()}: zgadnij kod komputera"
            elif self.players == 2:
                text = "Gracz 2: zgadnij kod"
            elif self.my_side == self.guesser():
                text = f"{self.user_name()}: zgadnij kod"
            else:
                text = f"{self.side_name(self.guesser())} zgaduje Twój kod"
            if self.guesses:
                _, exact, near = self.guesses[-1]
                text += f"   Próba {len(self.guesses)}: {exact} na miejscu, {near} gdzie indziej"
        self.status = text

    # --- wprowadzanie -----------------------------------------------------------------------
    def locked(self) -> set:
        """Tryb łatwy: miejsca, na których kolor jest już odgadnięty."""
        if not self.easy or self.phase != "guess" or self.secret is None:
            return set()
        return {i for guess, _, _ in self.guesses for i in range(PEGS) if guess[i] == self.secret[i]}

    def fill_locked(self):
        """Odgadnięte kolory od razu w bieżącym rzędzie (tylko u zgadującego)."""
        if not self.can_input():
            return
        known = {i: self.secret[i] for i in self.locked()}
        row = [None if c in known.values() else c for c in self.current]
        self.current = [known.get(i, row[i]) for i in range(PEGS)]

    def on_easy(self, *_):
        self.fill_locked()
        self.redraw()

    def pick(self, color: int):
        if self.can_input() and None in self.current and color not in self.current:
            self.current[self.current.index(None)] = color
            self.redraw()

    def back(self):
        if not self.can_input():
            return
        mine = [i for i in range(PEGS) if self.current[i] is not None and i not in self.locked()]
        if mine:
            self.current[mine[-1]] = None
            self.redraw()

    def submit(self):
        if not self.can_input():
            return
        if None in self.current:
            self.status = f"Wybierz {PEGS} różne kolory"
            return
        code, self.current = self.current, [None] * PEGS
        if self.phase == "set":
            self.send([0] + code)
            self.set_secret(code)
        else:
            self.send([1] + code)
            self.apply_guess(code)

    def set_secret(self, code):
        self.secret = list(code)
        self.phase = "guess"
        self.refresh_status()
        self.redraw()

    def apply_guess(self, guess):
        exact, near = score(guess, self.secret)
        self.guesses.append((list(guess), exact, near))
        if exact == PEGS:
            self.finished = True
            n = len(self.guesses)
            self.status = f"{self.winner_text(self.guesser())}   Kod odgadnięty w próbie {n}"
            self.game_over(self.guesser())
        elif len(self.guesses) >= TRIES:
            self.finished = True
            self.status = f"{self.winner_text(self.setter())}   Kod nie został odgadnięty"
            self.game_over(self.setter())
        else:
            self.fill_locked()
            self.refresh_status()
        self.redraw()

    def remote_move(self, move):
        if self.finished or not isinstance(move, list) or len(move) != PEGS + 1:
            return
        kind, code = move[0], move[1:]
        if not all(isinstance(v, int) and 0 <= v < len(COLORS) for v in code):
            return
        if kind == 0 and self.phase == "set" and not self.human_turn():
            self.set_secret(code)
        elif kind == 1 and self.phase == "guess" and not self.human_turn() and self.secret:
            self.apply_guess(code)

    def tap(self, row, col):
        pass                            # dotyk obsługuje on_touch_down (własny układ)

    def on_touch_down(self, touch):
        if not self.collide_point(*touch.pos):
            return super(BoardWidget, self).on_touch_down(touch)
        if self.can_input():
            for i, (x, y, s) in enumerate(self._rects):
                if x <= touch.x <= x + s and y <= touch.y <= y + s:
                    if i not in self.locked():
                        self.current[i] = None
                        self.redraw()
                    break
        return True

    # --- rysowanie --------------------------------------------------------------------------
    def _show_secret(self) -> bool:
        if self.finished or self.secret is None:
            return self.finished
        return self.players == NETWORK and self.my_side == self.setter()

    def redraw(self):
        rows = TRIES + 1
        rh = min(self.height / (rows + 0.6), self.width / (PEGS + 2.2))
        if rh <= 0:
            return
        width = rh * (PEGS + 1.8)
        x0 = self.center_x - width / 2
        top = self.center_y + rh * rows / 2
        self._rects = []
        self.canvas.clear()
        with self.canvas:
            Color(*BOARD)
            RoundedRectangle(pos=(x0 - rh * 0.2, top - rh * rows - rh * 0.2),
                             size=(width + rh * 0.4, rh * rows + rh * 0.4), radius=[rh * 0.3])
            # rząd 0 - tajny kod (albo układany kod w fazie "set")
            y = top - rh
            Color(*SECRET_BG)
            RoundedRectangle(pos=(x0, y + rh * 0.05), size=(rh * PEGS, rh * 0.9), radius=[rh * 0.2])
            setting = self.phase == "set" and not self.finished
            pegs = self.current if setting else (self.secret if self._show_secret() else None)
            for i in range(PEGS):
                cx, cy = x0 + rh * (i + 0.5), y + rh / 2
                if setting and self.can_input():
                    self._rects.append((cx - rh * 0.4, cy - rh * 0.4, rh * 0.8))
                if pegs is not None and pegs[i] is not None:
                    self._peg(cx, cy, rh * 0.36, COLORS[pegs[i]])
                elif pegs is None and self.secret is not None:
                    draw_text("?", cx, cy, rh * 0.6, (0.85, 0.90, 1, 1))
                else:
                    self._peg(cx, cy, rh * 0.2, HOLE)
            # rzędy prób
            current_row = len(self.guesses) + 1 if self.phase == "guess" and not self.finished else None
            locked = self.locked()
            for k in range(1, rows):
                y = top - rh * (k + 1)
                if k == current_row:
                    Color(*ROW_ACTIVE)
                    RoundedRectangle(pos=(x0, y + rh * 0.04), size=(rh * PEGS, rh * 0.92),
                                     radius=[rh * 0.2])
                guess = None
                if k <= len(self.guesses):
                    guess, exact, near = self.guesses[k - 1]
                elif k == current_row:
                    guess = self.current
                for i in range(PEGS):
                    cx, cy = x0 + rh * (i + 0.5), y + rh / 2
                    if k == current_row and self.can_input():
                        self._rects.append((cx - rh * 0.4, cy - rh * 0.4, rh * 0.8))
                    if guess is not None and guess[i] is not None:
                        self._peg(cx, cy, rh * 0.36, COLORS[guess[i]])
                        if k == current_row and i in locked:
                            Color(*GREEN)       # wpisany sam - obwódka
                            Line(circle=(cx, cy, rh * 0.42), width=max(1.5, rh * 0.04))
                    else:
                        self._peg(cx, cy, rh * 0.16, HOLE)
                fx = x0 + rh * (PEGS + 0.35)
                d = rh * 0.26
                marks = ([GREEN] * exact + [YELLOW] * near) if k <= len(self.guesses) else []
                for j in range(PEGS):
                    px = fx + (j % 2) * rh * 0.5
                    py = y + rh * 0.55 - (j // 2) * rh * 0.42
                    Color(*(marks[j] if j < len(marks) else HOLE))
                    Ellipse(pos=(px, py), size=(d, d))

    @staticmethod
    def _peg(cx, cy, r, color):
        Color(0, 0, 0, 0.25)
        Ellipse(pos=(cx - r + r * 0.12, cy - r - r * 0.12), size=(2 * r, 2 * r))
        Color(*color)
        Ellipse(pos=(cx - r, cy - r), size=(2 * r, 2 * r))
        if r > 6:
            Color(1, 1, 1, 0.35)
            Line(circle=(cx - r * 0.3, cy + r * 0.3, r * 0.3, 300, 360), width=max(1, r * 0.08))
