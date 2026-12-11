"""Sudoku dla dzieci w trzech rozmiarach:
  4x4 - owoce zamiast cyfr (kwadraty 2x2), dla najmłodszych;
  6x6 - cyfry 1-6 (prostokąty 2 rzędy na 3 kolumny);
  9x9 - klasyczne sudoku (kwadraty 3x3).
W każdym rzędzie, kolumnie i kwadracie każdy znak ma być dokładnie raz. Stuknięcie w puste
pole je zaznacza, a stuknięcie znaku w panelu obok planszy go wpisuje (gumka czyści pole).
Błędny znak od razu robi się czerwony. Każda zagadka ma dokładnie jedno rozwiązanie
(generator usuwa pola tylko wtedy, gdy rozwiązanie zostaje jednoznaczne).
Obrazki owoców: assets/icons/sud_1..4.png (Twemoji, tools/make_icons.sh).
"""
import random

from kivy.factory import Factory
from kivy.graphics import Color, Line, Rectangle, RoundedRectangle
from kivy.properties import NumericProperty, ObjectProperty
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.image import Image

from dzieci.games.board import BoardWidget
from dzieci.games.textures import draw_text

# rozmiar -> (rzędy kwadratu, kolumny kwadratu, ile pól usunąć)
LEVELS = {4: (2, 2, 9), 6: (2, 3, 20), 9: (3, 3, 46)}
ORDER = (4, 6, 9)
ICON_DIR = "assets/icons/"
PAPER = (0.98, 0.97, 0.93, 1)
THIN = (0.62, 0.64, 0.72, 1)
THICK = (0.20, 0.24, 0.36, 1)
SELECTED = (1.0, 0.84, 0.40, 0.75)
SAME = (0.75, 0.85, 1.0, 0.55)
GIVEN = (0.12, 0.14, 0.22, 1)
ENTERED = (0.15, 0.40, 0.85, 1)
WRONG = (0.88, 0.20, 0.18, 1)


def solution_grid(n, br, bc):
    """Losowe pełne rozwiązanie: wzór bazowy przetasowany (rzędy w pasach, pasy, kolumny
    w słupkach, słupki, zamiana znaków) - każde z tych przekształceń zachowuje zasady."""
    base = [[(bc * (r % br) + r // br + c) % n + 1 for c in range(n)] for r in range(n)]
    bands = random.sample(range(n // br), n // br)
    rows = [b * br + r for b in bands for r in random.sample(range(br), br)]
    stacks = random.sample(range(n // bc), n // bc)
    cols = [s * bc + c for s in stacks for c in random.sample(range(bc), bc)]
    symbols = random.sample(range(1, n + 1), n)
    return [[symbols[base[r][c] - 1] for c in cols] for r in rows]


def count_solutions(grid, n, br, bc, limit=2) -> int:
    """Liczba rozwiązań (najwyżej limit) - przeszukiwanie z wyborem pola o najmniejszej
    liczbie możliwości; maski bitowe zajętych znaków w rzędach, kolumnach i kwadratach."""
    g = [row[:] for row in grid]
    rows, cols, boxes = [0] * n, [0] * n, [0] * n
    full = sum(1 << v for v in range(1, n + 1))

    def box(r, c):
        return (r // br) * (n // bc) + c // bc

    empties = []
    for r in range(n):
        for c in range(n):
            v = g[r][c]
            if v:
                bit = 1 << v
                rows[r] |= bit
                cols[c] |= bit
                boxes[box(r, c)] |= bit
            else:
                empties.append((r, c))
    found = 0

    def solve():
        nonlocal found
        best, best_opts, best_n = None, 0, n + 1
        for r, c in empties:
            if g[r][c]:
                continue
            opts = full & ~(rows[r] | cols[c] | boxes[box(r, c)])
            k = bin(opts).count("1")
            if k < best_n:
                best, best_opts, best_n = (r, c), opts, k
                if k <= 1:
                    break
        if best is None:
            found += 1
            return
        r, c = best
        b = box(r, c)
        for v in range(1, n + 1):
            bit = 1 << v
            if best_opts & bit:
                g[r][c] = v
                rows[r] |= bit
                cols[c] |= bit
                boxes[b] |= bit
                solve()
                g[r][c] = 0
                rows[r] &= ~bit
                cols[c] &= ~bit
                boxes[b] &= ~bit
                if found >= limit:
                    return

    solve()
    return found


def make_puzzle(n):
    """(zagadka z zerami w pustych polach, rozwiązanie)."""
    br, bc, holes = LEVELS[n]
    sol = solution_grid(n, br, bc)
    puzzle = [row[:] for row in sol]
    cells = [(r, c) for r in range(n) for c in range(n)]
    random.shuffle(cells)
    removed = 0
    for r, c in cells:
        if removed >= holes:
            break
        v, puzzle[r][c] = puzzle[r][c], 0
        if count_solutions(puzzle, n, br, bc) == 1:
            removed += 1
        else:
            puzzle[r][c] = v
    return puzzle, sol


class PadImageButton(ButtonBehavior, Image):
    """Przycisk z obrazkiem w panelu Sudoku 4x4."""


class Sudoku(BoardWidget):
    SIZE = 4
    GAME = "sudoku"
    SINGLE_PLAYER_MODE = 1
    n = NumericProperty(4)
    pad = ObjectProperty(None, allownone=True)      # panel znaków (GridLayout z gry.kv)

    def __init__(self, **kwargs):
        self.puzzle, self.solution, self.grid = [], [], []
        self.selected = None
        self.finished = False
        super().__init__(**kwargs)
        self.new_game()

    def computer_turn(self):
        return False

    def next_level(self):
        self.n = ORDER[(ORDER.index(self.n) + 1) % len(ORDER)]

    def on_n(self, *_):
        self.new_game()

    def on_pad(self, *_):
        self.build_pad()

    def new_game(self, *_):
        self.SIZE = int(self.n)
        self.puzzle, self.solution = make_puzzle(self.SIZE)
        self.grid = [row[:] for row in self.puzzle]
        self.selected = None
        self.finished = False
        self.refresh_status()
        self.build_pad()
        self.redraw()

    def refresh_status(self):
        if self.finished:
            return
        empty = sum(1 for row in self.grid for v in row if not v)
        wrong = sum(1 for r in range(self.SIZE) for c in range(self.SIZE)
                    if self.grid[r][c] and self.grid[r][c] != self.solution[r][c])
        text = f"Do uzupełnienia: {empty}"
        if wrong:
            text += f"   Błędne: {wrong}"
        self.status = text

    # --- panel znaków ------------------------------------------------------------------
    def build_pad(self):
        if self.pad is None:
            return
        self.pad.clear_widgets()
        self.pad.cols = 2 if self.SIZE <= 6 else 3
        for v in range(1, self.SIZE + 1):
            if self.SIZE == 4:
                b = PadImageButton(source=f"{ICON_DIR}sud_{v}.png", fit_mode="contain",
                                   size_hint=(None, None), size=(96, 96))
            else:
                b = Factory.BarButton(text=str(v), size=(96, 96), font_size="40sp")
            b.bind(on_release=lambda _b, val=v: self.enter(val))
            self.pad.add_widget(b)
        eraser = Factory.BarButton(text="Gumka", size=(96, 96), font_size="20sp")
        eraser.bind(on_release=lambda _b: self.enter(0))
        self.pad.add_widget(eraser)

    # --- gra -------------------------------------------------------------------------------
    def tap(self, row, col):
        if self.finished or self.puzzle[row][col]:
            return
        self.selected = (row, col)
        self.redraw()

    def enter(self, value):
        if self.finished or self.selected is None:
            return
        r, c = self.selected
        self.grid[r][c] = value
        if all(self.grid[r2][c2] == self.solution[r2][c2]
               for r2 in range(self.SIZE) for c2 in range(self.SIZE)):
            self.finished = True
            self.selected = None
            self.status = "Brawo! Sudoku rozwiązane"
            self.game_over(0)
        else:
            self.refresh_status()
        self.redraw()

    # --- rysowanie -------------------------------------------------------------------------
    def redraw(self):
        n = self.SIZE
        if not self.grid or len(self.grid) != n:
            return
        br, bc, _ = LEVELS[n]
        c = self.cell
        x0, y0 = self.origin
        side = self.side
        sel_val = self.grid[self.selected[0]][self.selected[1]] if self.selected else 0
        self.canvas.clear()
        with self.canvas:
            Color(*PAPER)
            RoundedRectangle(pos=(x0, y0), size=(side, side), radius=[c * 0.1])
            for r in range(n):
                for col in range(n):
                    x, y = self.cell_pos(r, col)
                    v = self.grid[r][col]
                    if self.selected == (r, col):
                        Color(*SELECTED)
                        Rectangle(pos=(x, y), size=(c, c))
                    elif sel_val and v == sel_val:
                        Color(*SAME)
                        Rectangle(pos=(x, y), size=(c, c))
                    if not v:
                        continue
                    wrong = v != self.solution[r][col]
                    if n == 4:
                        m = c * 0.15
                        Color(1, 1, 1, 1)
                        Rectangle(source=f"{ICON_DIR}sud_{v}.png", pos=(x + m, y + m),
                                  size=(c - 2 * m, c - 2 * m))
                        if wrong:
                            Color(*WRONG)
                            Line(rounded_rectangle=(x + 3, y + 3, c - 6, c - 6, c * 0.1),
                                 width=max(2, c * 0.04))
                    else:
                        color = GIVEN if self.puzzle[r][col] else (WRONG if wrong else ENTERED)
                        draw_text(str(v), x + c / 2, y + c / 2, c * 0.6, color,
                                  bold=bool(self.puzzle[r][col]))
            Color(*THIN)
            for k in range(1, n):
                Line(points=[x0 + k * c, y0, x0 + k * c, y0 + side], width=1.2)
                Line(points=[x0, y0 + k * c, x0 + side, y0 + k * c], width=1.2)
            Color(*THICK)
            w = max(2.5, c * 0.05)
            for k in range(0, n + 1, bc):
                Line(points=[x0 + k * c, y0, x0 + k * c, y0 + side], width=w)
            for k in range(0, n + 1, br):
                Line(points=[x0, y0 + side - k * c, x0 + side, y0 + side - k * c], width=w)
