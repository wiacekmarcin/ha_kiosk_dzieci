"""Przesuwanka (piętnastka): klocki z numerami trzeba ułożyć po kolei, od 1 w lewym górnym
rogu, z pustym polem na końcu. Stuknięcie w klocek w tym samym rzędzie albo kolumnie co
puste pole przesuwa go (razem z klockami po drodze) w stronę pustego pola.
Rozmiary: 3x3 (osiem klocków) dla młodszych i 4x4 (piętnaście). Mieszanie to losowe
przesunięcia z ułożonej planszy, więc każda partia da się rozwiązać.
"""
import random

from kivy.graphics import Color, RoundedRectangle
from kivy.properties import BooleanProperty

from dzieci.games.board import BoardWidget
from dzieci.games.textures import draw_text

FRAME = (0.20, 0.24, 0.36, 1)
TILE_COLORS = [(0.93, 0.42, 0.36, 1), (0.98, 0.70, 0.25, 1), (0.40, 0.75, 0.40, 1),
               (0.30, 0.62, 0.90, 1)]
DONE = (0.40, 0.80, 0.45, 1)
SHUFFLE_MOVES = {3: 60, 4: 160}


class SlidePuzzle(BoardWidget):
    SIZE = 3
    GAME = "slide"
    SINGLE_PLAYER_MODE = 1
    big = BooleanProperty(False)        # 4x4 zamiast 3x3

    def __init__(self, **kwargs):
        self.tiles = []
        self.moves = 0
        self.finished = False
        super().__init__(**kwargs)
        self.new_game()

    def computer_turn(self):
        return False

    def toggle_size(self):
        self.big = not self.big

    def on_big(self, *_):
        self.new_game()

    def solved(self):
        n = self.SIZE * self.SIZE
        return self.tiles == list(range(1, n)) + [0]

    def new_game(self, *_):
        self.SIZE = 4 if self.big else 3
        n = self.SIZE
        self.tiles = list(range(1, n * n)) + [0]
        last = None
        for _ in range(SHUFFLE_MOVES[n]):       # losowe przesunięcia - zawsze rozwiązywalne
            e = self.tiles.index(0)
            er, ec = divmod(e, n)
            options = [(er + dr, ec + dc) for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1))
                       if 0 <= er + dr < n and 0 <= ec + dc < n and (er + dr, ec + dc) != last]
            r, c = random.choice(options)
            self.tiles[e], self.tiles[r * n + c] = self.tiles[r * n + c], 0
            last = (er, ec)
        if self.solved():
            self.new_game()
            return
        self.moves = 0
        self.finished = False
        self.refresh_status()
        self.redraw()

    def refresh_status(self):
        if not self.finished:
            self.status = f"Ruchy: {self.moves}"

    def tap(self, row, col):
        if self.finished:
            return
        n = self.SIZE
        e = self.tiles.index(0)
        er, ec = divmod(e, n)
        if (row, col) == (er, ec) or (row != er and col != ec):
            return
        dr = (row > er) - (row < er)
        dc = (col > ec) - (col < ec)
        r, c = er, ec
        while (r, c) != (row, col):                 # klocki po kolei w stronę pustego pola
            nr, nc = r + dr, c + dc
            self.tiles[r * n + c], self.tiles[nr * n + nc] = self.tiles[nr * n + nc], 0
            r, c = nr, nc
        self.moves += 1
        if self.solved():
            self.finished = True
            self.status = f"Brawo! Ułożone w {self.moves} ruchach"
            self.game_over(0)
        else:
            self.refresh_status()
        self.redraw()

    def redraw(self):
        n = self.SIZE
        if len(self.tiles) != n * n:
            return
        c = self.cell
        x0, y0 = self.origin
        pad = c * 0.05
        self.canvas.clear()
        with self.canvas:
            Color(*FRAME)
            RoundedRectangle(pos=(x0, y0), size=(self.side, self.side), radius=[c * 0.12])
            for i, v in enumerate(self.tiles):
                if not v:
                    continue
                r, col = divmod(i, n)
                x, y = self.cell_pos(r, col)
                home = v - 1 == i
                if self.finished or home:
                    Color(*DONE)
                else:
                    Color(*TILE_COLORS[(v - 1) // n % len(TILE_COLORS)])
                RoundedRectangle(pos=(x + pad, y + pad), size=(c - 2 * pad, c - 2 * pad),
                                 radius=[c * 0.14])
                draw_text(str(v), x + c / 2, y + c / 2, c * 0.45, (1, 1, 1, 1))
