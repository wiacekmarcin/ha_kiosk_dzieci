"""Reversi (Othello) na planszy 8x8. Zaczynają czarne. Pionek kładzie się tak, żeby
zamknąć w linii (poziomo, pionowo albo po skosie) pionki przeciwnika między nowym a swoim
- zamknięte pionki zmieniają kolor. Można stawiać tylko tam, gdzie coś się odwraca (zielone
kropki w swojej kolejce). Kto nie ma ruchu, traci kolejkę; gdy żaden gracz nie ma ruchu,
wygrywa ten, kto ma więcej pionków.

Tryby: z komputerem, dwóch graczy na jednym tablecie, przez sieć (kolor wybiera
pierwszy gracz). Ruch w sieci: [numer pola 0-63]; utrata kolejki liczy się sama na obu tabletach.

Komputer: rogi są najcenniejsze, pola obok rogów najgorsze; z ruchów o tej samej wartości
wybiera ten, który odwraca więcej pionków, z odrobiną losowości.
"""
import random

from kivy.graphics import Color, Ellipse, Line, RoundedRectangle

from dzieci.games.board import BoardWidget
from dzieci.games.status import SIGN

N = 8
DIRS = [(dr, dc) for dr in (-1, 0, 1) for dc in (-1, 0, 1) if dr or dc]
FIELD = (0.16, 0.55, 0.32, 1)
GRID = (0.10, 0.38, 0.21, 1)
PIECES = ((0.10, 0.10, 0.12, 1), (0.97, 0.96, 0.92, 1))
HINT = (0.55, 0.95, 0.55, 1)
LAST = (0.95, 0.30, 0.25, 1)
WEIGHTS = [
    [100, -20, 10, 5, 5, 10, -20, 100],
    [-20, -50, -2, -2, -2, -2, -50, -20],
    [10, -2, 5, 1, 1, 5, -2, 10],
    [5, -2, 1, 0, 0, 1, -2, 5],
    [5, -2, 1, 0, 0, 1, -2, 5],
    [10, -2, 5, 1, 1, 5, -2, 10],
    [-20, -50, -2, -2, -2, -2, -50, -20],
    [100, -20, 10, 5, 5, 10, -20, 100],
]


def start_grid():
    grid = [[None] * N for _ in range(N)]
    grid[3][3] = grid[4][4] = 1
    grid[3][4] = grid[4][3] = 0
    return grid


def flips(grid, r, c, side):
    """Pionki odwrócone przez postawienie strony side na (r, c); [] - ruch niedozwolony."""
    if grid[r][c] is not None:
        return []
    out = []
    for dr, dc in DIRS:
        line = []
        rr, cc = r + dr, c + dc
        while 0 <= rr < N and 0 <= cc < N and grid[rr][cc] == 1 - side:
            line.append((rr, cc))
            rr, cc = rr + dr, cc + dc
        if line and 0 <= rr < N and 0 <= cc < N and grid[rr][cc] == side:
            out += line
    return out


def legal_moves(grid, side) -> dict:
    """{(r, c): lista odwracanych pionków} dla strony side."""
    moves = {}
    for r in range(N):
        for c in range(N):
            f = flips(grid, r, c, side)
            if f:
                moves[(r, c)] = f
    return moves


def count(grid):
    flat = [v for row in grid for v in row]
    return flat.count(0), flat.count(1)


class Reversi(BoardWidget):
    SIZE = N
    GAME = "reversi"
    MARKS = (("disc", PIECES[0]), ("disc", PIECES[1]))
    CHOICES = ("Czarne", "Białe")
    FIRST = 0

    def __init__(self, **kwargs):
        self.grid = start_grid()
        self.player = 0
        self.finished = False
        self.last = None
        self.note = ""                  # np. "Komputer nie ma ruchu"
        super().__init__(**kwargs)
        self.new_game()

    def new_game(self, *_):
        self.grid = start_grid()
        self.player = 0
        self.finished = False
        self.last = None
        self.note = ""
        self.refresh_status()
        self.redraw()
        self.schedule_ai()

    def current_side(self):
        return self.player

    def refresh_status(self):
        if self.finished:
            return
        text = self.turn_text(self.player)
        if self.note:
            text = f"{self.note}. {text}"
        self.status = f"{text}     {self.score_text()}"

    def score_text(self):
        black, white = count(self.grid)
        return f"{SIGN[0]} {black} : {white} {SIGN[1]}"

    def tap(self, row, col):
        if self.finished or not flips(self.grid, row, col, self.player):
            return
        self.send([row * N + col])
        self.play(row, col)

    def remote_move(self, move):
        if self.finished or self.human_turn() or not move or not isinstance(move[0], int):
            return
        r, c = divmod(move[0], N)
        if 0 <= r < N and flips(self.grid, r, c, self.player):
            self.play(r, c)

    def ai_move(self):
        if self.finished or not self.computer_turn():
            return
        moves = legal_moves(self.grid, self.player)
        if moves:
            r, c = max(moves, key=lambda p: WEIGHTS[p[0]][p[1]] + len(moves[p]) * 0.8
                       + random.random() * 3)
            self.play(r, c)

    def play(self, r, c):
        for rr, cc in flips(self.grid, r, c, self.player):
            self.grid[rr][cc] = self.player
        self.grid[r][c] = self.player
        self.last = (r, c)
        self.note = ""
        nxt = 1 - self.player
        if legal_moves(self.grid, nxt):
            self.player = nxt
        elif legal_moves(self.grid, self.player):
            self.note = f"{self.who(nxt)} nie ma ruchu"
        else:
            self.finish()
            self.redraw()
            return
        self.refresh_status()
        self.redraw()
        self.schedule_ai()

    def finish(self):
        self.finished = True
        black, white = count(self.grid)
        score = self.score_text()
        if black == white:
            self.status = f"Remis! {score}"
            self.game_over(None)
        else:
            winner = 0 if black > white else 1
            self.status = f"{self.winner_text(winner)}     {score}"
            self.game_over(winner)

    def redraw(self):
        c = self.cell
        x0, y0 = self.origin
        side = self.side
        self.canvas.clear()
        with self.canvas:
            Color(*FIELD)
            RoundedRectangle(pos=(x0, y0), size=(side, side), radius=[c * 0.15])
            Color(*GRID)
            w = max(1.5, c * 0.03)
            for k in range(1, N):
                Line(points=[x0 + k * c, y0, x0 + k * c, y0 + side], width=w)
                Line(points=[x0, y0 + k * c, x0 + side, y0 + k * c], width=w)
            for r in range(N):
                for col in range(N):
                    v = self.grid[r][col]
                    if v is None:
                        continue
                    x, y = self.cell_pos(r, col)
                    Color(0, 0, 0, 0.25)            # cień
                    Ellipse(pos=(x + c * 0.12, y + c * 0.06), size=(c * 0.8, c * 0.8))
                    Color(*PIECES[v])
                    Ellipse(pos=(x + c * 0.1, y + c * 0.1), size=(c * 0.8, c * 0.8))
            if self.last:
                x, y = self.cell_pos(*self.last)
                Color(*LAST)
                d = c * 0.18
                Ellipse(pos=(x + c / 2 - d / 2, y + c / 2 - d / 2), size=(d, d))
            if not self.finished and (self.show_hints or self.players == 2):
                Color(*HINT)
                d = c * 0.22
                for r, col in legal_moves(self.grid, self.player):
                    x, y = self.cell_pos(r, col)
                    Ellipse(pos=(x + c / 2 - d / 2, y + c / 2 - d / 2), size=(d, d))
