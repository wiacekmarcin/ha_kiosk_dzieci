"""Czwórki (Connect Four): plansza 7 kolumn na 6 rzędów. Gracze na zmianę wrzucają krążki
do kolumny - krążek spada na najniższe wolne miejsce. Wygrywa ten, kto ułoży cztery swoje
krążki w linii: poziomo, pionowo albo po skosie. Pełna plansza bez czwórki to remis.

Tryby: z komputerem, dwóch graczy na jednym tablecie albo przez sieć (zaczyna ten, kto
wybierał kolor). Stuknięcie w dowolne miejsce kolumny wrzuca do niej krążek; nad kolumnami,
w które można wrzucić, w swojej kolejce widać zielone kropki. Ruch w sieci: [kolumna].

Komputer (poziom łatwy-średni): wygrywa, gdy może; blokuje czwórkę przeciwnika; nie wrzuca
krążka, po którym przeciwnik od razu wygra; poza tym woli środek planszy, z odrobiną losowości.
"""
import random

from kivy.graphics import Color, Ellipse, Line, RoundedRectangle

from dzieci.games.board import BoardWidget

COLS, ROWS = 7, 6
FRAME = (0.18, 0.36, 0.78, 1)
HOLE = (0.10, 0.12, 0.19, 1)
DISCS = ((0.90, 0.24, 0.22, 1), (0.98, 0.80, 0.18, 1))
WIN = (1, 1, 1, 1)
HINT = (0.35, 0.85, 0.40, 1)
LAST = (1, 1, 1, 0.55)


def drop_row(grid, col):
    """Najniższy wolny rząd w kolumnie albo None, gdy kolumna pełna."""
    for r in range(ROWS - 1, -1, -1):
        if grid[r][col] is None:
            return r
    return None


def four(grid, r, c):
    """Lista pól czwórki (lub dłuższej linii) przechodzącej przez (r, c) albo None."""
    side = grid[r][c]
    for dr, dc in ((0, 1), (1, 0), (1, 1), (1, -1)):
        line = [(r, c)]
        for s in (1, -1):
            rr, cc = r + dr * s, c + dc * s
            while 0 <= rr < ROWS and 0 <= cc < COLS and grid[rr][cc] == side:
                line.append((rr, cc))
                rr, cc = rr + dr * s, cc + dc * s
        if len(line) >= 4:
            return line
    return None


def wins_with(grid, col, side) -> bool:
    """Czy krążek strony side wrzucony do kolumny col daje czwórkę."""
    r = drop_row(grid, col)
    if r is None:
        return False
    grid[r][col] = side
    ok = four(grid, r, col) is not None
    grid[r][col] = None
    return ok


def choose_column(grid, side) -> int:
    """Ruch komputera grającego stroną side."""
    valid = [c for c in range(COLS) if drop_row(grid, c) is not None]
    for c in valid:                                 # wygrana
        if wins_with(grid, c, side):
            return c
    for c in valid:                                 # blokada czwórki przeciwnika
        if wins_with(grid, c, 1 - side):
            return c
    safe = []
    for c in valid:                                 # bez prezentu dla przeciwnika
        r = drop_row(grid, c)
        grid[r][c] = side
        if not any(wins_with(grid, c2, 1 - side) for c2 in range(COLS)):
            safe.append(c)
        grid[r][c] = None
    pool = safe or valid
    return max(pool, key=lambda c: 3 - abs(c - 3) + random.random() * 1.6)


class Connect4(BoardWidget):
    SIZE = COLS                         # górny rząd planszy: miejsce na podpowiedzi
    GAME = "connect4"
    MARKS = (("disc", DISCS[0]), ("disc", DISCS[1]))
    CHOICES = ("Czerwone", "Żółte")

    def __init__(self, **kwargs):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.player = 0
        self.finished = False
        self.win_line = None
        self.last = None
        super().__init__(**kwargs)
        self.new_game()

    # --- partia ------------------------------------------------------------------------
    def new_game(self, *_):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.player = self.starter
        self.finished = False
        self.win_line = None
        self.last = None
        self.refresh_status()
        self.redraw()
        self.schedule_ai()

    def current_side(self):
        return self.player

    def refresh_status(self):
        if not self.finished:
            self.status = self.turn_text(self.player)

    def tap(self, row, col):
        if self.finished or drop_row(self.grid, col) is None:
            return
        self.send([col])
        self.drop(col)

    def remote_move(self, move):
        if self.finished or self.human_turn() or not move:
            return
        col = move[0]
        if isinstance(col, int) and 0 <= col < COLS and drop_row(self.grid, col) is not None:
            self.drop(col)

    def ai_move(self):
        if not self.finished and self.computer_turn():
            self.drop(choose_column(self.grid, self.player))

    def drop(self, col):
        r = drop_row(self.grid, col)
        self.grid[r][col] = self.player
        self.last = (r, col)
        line = four(self.grid, r, col)
        if line:
            self.win_line = line
            self.finished = True
            self.status = self.winner_text(self.player)
            self.game_over(self.player)
        elif all(self.grid[0][c] is not None for c in range(COLS)):
            self.finished = True
            self.status = "Remis!"
            self.game_over(None)
        else:
            self.player = 1 - self.player
            self.refresh_status()
            self.schedule_ai()
        self.redraw()

    # --- rysowanie ---------------------------------------------------------------------
    def redraw(self):
        c = self.cell
        x0, y0 = self.origin
        self.canvas.clear()
        with self.canvas:
            Color(*FRAME)
            RoundedRectangle(pos=(x0, y0), size=(COLS * c, ROWS * c), radius=[c * 0.25])
            for r in range(ROWS):
                for col in range(COLS):
                    x, y = self.cell_pos(r + 1, col)
                    side = self.grid[r][col]
                    Color(*(DISCS[side] if side is not None else HOLE))
                    Ellipse(pos=(x + c * 0.1, y + c * 0.1), size=(c * 0.8, c * 0.8))
            if self.last and not self.win_line:
                x, y = self.cell_pos(self.last[0] + 1, self.last[1])
                Color(*LAST)
                Line(circle=(x + c / 2, y + c / 2, c * 0.42), width=max(c * 0.03, 1.5))
            if self.win_line:
                Color(*WIN)
                for r, col in self.win_line:
                    x, y = self.cell_pos(r + 1, col)
                    Line(circle=(x + c / 2, y + c / 2, c * 0.42), width=max(c * 0.06, 2))
            if not self.finished and self.show_hints:
                Color(*HINT)
                for col in range(COLS):
                    if drop_row(self.grid, col) is not None:
                        x, y = self.cell_pos(0, col)
                        d = c * 0.28
                        Ellipse(pos=(x + c / 2 - d / 2, y + c / 2 - d / 2), size=(d, d))
            elif not self.finished and self.players == 2:
                Color(*DISCS[self.player][:3], 0.8)       # kto teraz wrzuca
                x, y = self.cell_pos(0, COLS // 2)
                d = c * 0.5
                Ellipse(pos=(x + c / 2 - d / 2, y + c / 2 - d / 2), size=(d, d))
