"""Statki: z komputerem albo przez sieć z drugim tabletem. Po lewej moja flota, po prawej morze przeciwnika, w które się
strzela. Flota jak w klasycznych statkach: jeden czteromasztowiec, dwa trójmasztowce, trzy
dwumasztowce i cztery jednomasztowce, statki nie stykają się nawet rogami. Ustawienie jest
losowe; przycisk "Losuj flotę" zmienia je do pierwszego strzału. Trafienie - strzelasz dalej,
pudło - kolej przeciwnika. Wygrywa ten, kto pierwszy zatopi całą flotę.

Z komputerem: komputer ma własną losową flotę; strzela losowo, a po trafieniu (poziom łatwy)
zwykle szuka dalej wokół trafionego pola.

Pod planszą tego, kto teraz strzela, miga kropka. Po zatopieniu statku puste pola wokół
niego dostają czerwone kropki (nic tam nie może stać) i nie da się już w nie strzelić.

Przez sieć zaczyna tablet, który zgłosił się pierwszy. Komunikaty (ruch w sieci):
    [0, r, c]                 - strzał w pole (r, c)
    [1, r, c, wynik, *pola]   - odpowiedź: 0 pudło, 1 trafiony, 2 zatopiony, 3 zatopiona
                                cała flota; przy zatopieniu pola statku (r1, c1, r2, c2...)
Strzał i odpowiedź zawsze na zmianę między tabletami, więc żaden komunikat nie ginie.
"""
import random

from kivy.clock import Clock
from kivy.graphics import Color, Ellipse, Line, Rectangle, RoundedRectangle
from kivy.properties import BooleanProperty

from dzieci.games.board import NETWORK, BoardWidget

N = 10
FLEET = (4, 3, 3, 2, 2, 2, 1, 1, 1, 1)
SHOT, REPLY = 0, 1
MISS, HIT, SUNK, ALL_SUNK = 0, 1, 2, 3
HUNT_CHANCE = 0.75                      # komputer szuka wokół trafienia z takim prawd.
GAP = 0.06                              # odstęp między planszami (ułamek szerokości)
WATER = (0.80, 0.90, 0.98, 1)
GRID = (0.45, 0.60, 0.78, 1)
SHIP = (0.38, 0.42, 0.50, 1)
HIT_COLOR = (0.88, 0.25, 0.20, 1)
SUNK_COLOR = (0.45, 0.10, 0.10, 1)
MISS_COLOR = (0.20, 0.30, 0.50, 1)
EMPTY_COLOR = (0.90, 0.15, 0.12, 1)     # puste pole przy zatopionym statku
TURN_COLOR = (0.35, 0.95, 0.40)
BLINK_SECONDS = 0.5
LABEL = (0.95, 0.95, 0.98, 1)


def random_fleet():
    """Lista statków (każdy to lista pól) - losowo, bez stykania się."""
    while True:
        taken, ships = set(), []
        for size in FLEET:
            for _ in range(300):
                horizontal = random.random() < 0.5
                r = random.randrange(N if horizontal else N - size + 1)
                c = random.randrange(N - size + 1 if horizontal else N)
                cells = [(r, c + k) if horizontal else (r + k, c) for k in range(size)]
                ring = {(a + dr, b + dc) for a, b in cells for dr in (-1, 0, 1) for dc in (-1, 0, 1)}
                if not ring & taken:
                    ships.append(cells)
                    taken |= set(cells)
                    break
            else:
                break                   # nie zmieścił się - losuj od nowa
        if len(ships) == len(FLEET):
            return ships


def ring(cells):
    """Pola planszy stykające się z podanymi polami (także rogami), bez nich samych."""
    cells = set(cells)
    return {(a + dr, b + dc) for a, b in cells for dr in (-1, 0, 1) for dc in (-1, 0, 1)
            if 0 <= a + dr < N and 0 <= b + dc < N} - cells


def judge(ships, hits, r, c):
    """Strzał w flotę ships (hits - ostrzelane pola): (wynik, pola zatopionego statku)."""
    ship = next((s for s in ships if (r, c) in s), None)
    hits[(r, c)] = ship is not None
    if ship is None:
        return MISS, []
    if all(hits.get(p) for p in ship):
        if all(hits.get(p) for s in ships for p in s):
            return ALL_SUNK, ship
        return SUNK, ship
    return HIT, []


class Battleship(BoardWidget):
    SIZE = N
    GAME = "ships"
    started = BooleanProperty(False)    # padł pierwszy strzał - flota ustalona

    def __init__(self, **kwargs):
        self.ships = random_fleet()
        self.incoming = {}              # moje pola ostrzelane: (r, c) -> trafiony?
        self.outgoing = {}              # pola przeciwnika: (r, c) -> MISS / HIT / SUNK
        self.enemy_ships, self.enemy_hits = [], {}  # flota komputera
        self.turn = 0
        self.waiting = False            # czekam na odpowiedź na swój strzał
        self.finished = False
        self._dot = None                # migająca kropka (kolor na płótnie)
        super().__init__(**kwargs)
        self.players = 1                # domyślnie z komputerem
        self.new_game()
        Clock.schedule_interval(self._blink, BLINK_SECONDS)

    # --- partia ---------------------------------------------------------------------
    def new_game(self, *_):
        self.ships = random_fleet()
        self.enemy_ships, self.enemy_hits = random_fleet(), {}
        self.incoming, self.outgoing = {}, {}
        self.turn, self.waiting, self.finished, self.started = self.starter, False, False, False
        self.refresh_status()
        self.redraw()

    def shuffle(self):
        """Przycisk "Losuj flotę" - tylko przed pierwszym strzałem."""
        if not self.started:
            self.ships = random_fleet()
            self.redraw()

    def current_side(self):
        return self.turn

    def human_turn(self):
        return super().human_turn() and not self.waiting and not self.finished

    def computer_turn(self):
        return super().computer_turn() and not self.finished

    def refresh_status(self):
        if self.finished:
            return
        if self.turn != self.my_side:
            self.status = f"Strzela {self.side_name(self.turn)}"
        elif self.waiting:
            self.status = "Czekam na wynik strzału"
        else:
            self.status = f"Strzela {self.user_name()} - stuknij w pole po prawej"

    def known_empty(self):
        """Pola przy zatopionych statkach przeciwnika."""
        return ring(p for p, result in self.outgoing.items() if result == SUNK)

    # --- strzał tego tabletu ----------------------------------------------------------
    def tap(self, row, col):
        if (row, col) in self.outgoing or self.finished or self.waiting \
                or (row, col) in self.known_empty():
            return
        self.started = True
        if self.players == 1:           # z komputerem - wynik od razu
            result, ship = judge(self.enemy_ships, self.enemy_hits, row, col)
            self.waiting = True
            self._reply_received(row, col, result, [v for p in ship for v in p])
            self.schedule_ai()
            return
        self.waiting = True
        self.send([SHOT, row, col])
        self.refresh_status()

    def remote_move(self, move):
        if not move:
            return
        if move[0] == SHOT and self.turn != self.my_side:
            self._shot_received(move[1], move[2])
        elif move[0] == REPLY and self.waiting:
            self._reply_received(move[1], move[2], move[3], move[4:])

    def _reply_received(self, r, c, result, cells):
        self.waiting = False
        if result == MISS:
            self.outgoing[(r, c)] = MISS
            self.turn = 1 - self.turn
        else:
            self.outgoing[(r, c)] = HIT
            if result >= SUNK:
                for k in range(0, len(cells) - 1, 2):
                    self.outgoing[(cells[k], cells[k + 1])] = SUNK
        if result == ALL_SUNK:
            self.finished = True
            self.status = f"{self.winner_text(self.my_side)} - cała flota zatopiona"
            self.game_over(self.my_side)
        self.refresh_status()
        self.redraw()

    # --- strzał przeciwnika (drugi tablet albo komputer) ---------------------------------
    def _shot_received(self, r, c):
        self.started = True
        result, ship = judge(self.ships, self.incoming, r, c)
        if result == MISS:
            self.turn = 1 - self.turn
        elif result == ALL_SUNK:
            self.finished = True
            self.status = f"{self.winner_text(1 - self.my_side)} - zatopił całą flotę"
            self.game_over(1 - self.my_side)
        self.send([REPLY, r, c, result] + [v for p in ship for v in p])
        self.refresh_status()
        self.redraw()

    def ai_move(self):
        """Strzał komputera: wokół trafionego (jeszcze nie zatopionego) statku albo losowo,
        omijając pola przy zatopionych statkach."""
        self._ai_event = None
        if not self.computer_turn():
            return
        sunk = {p for s in self.ships if all(self.incoming.get(q) for q in s) for p in s}
        near_sunk = {(a + dr, b + dc) for a, b in sunk for dr in (-1, 0, 1) for dc in (-1, 0, 1)}
        free = [(r, c) for r in range(N) for c in range(N) if (r, c) not in self.incoming]
        hits = [p for p, hit in self.incoming.items() if hit and p not in sunk]
        targets = [(a + dr, b + dc) for a, b in hits for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1))
                   if 0 <= a + dr < N and 0 <= b + dc < N and (a + dr, b + dc) not in self.incoming]
        if targets and random.random() < HUNT_CHANCE:
            shot = random.choice(targets)
        else:
            shot = random.choice([p for p in free if p not in near_sunk] or free)
        self._shot_received(*shot)
        self.schedule_ai()              # trafienie - komputer strzela dalej

    # --- geometria: dwie plansze obok siebie ---------------------------------------------
    @property
    def side(self):
        return min(self.width * (1 - GAP) / 2, self.height - 80) * 0.98

    def board_origin(self, enemy: bool):
        gap = self.width * GAP / 2
        y = self.center_y - self.side / 2       # nad planszą podpis, pod nią kropka
        return (self.center_x + gap, y) if enemy else (self.center_x - gap - self.side, y)

    @property
    def origin(self):                    # pola do stukania - morze przeciwnika
        return self.board_origin(True)

    def cell_rect(self, r, c, enemy):
        x0, y0 = self.board_origin(enemy)
        k = self.side / N
        return x0 + c * k, y0 + (N - 1 - r) * k, k

    # --- rysowanie -------------------------------------------------------------------
    def _blink(self, _dt):
        if self._dot is not None:
            self._dot.a = 0.0 if self._dot.a else 1.0

    def redraw(self):
        if not hasattr(self, "outgoing"):
            return
        from kivy.core.text import Label as CoreLabel
        k = self.side / N
        self.canvas.clear()
        with self.canvas:
            for enemy in (False, True):
                x0, y0 = self.board_origin(enemy)
                Color(*WATER)
                RoundedRectangle(pos=(x0, y0), size=(self.side, self.side), radius=[k * 0.2])
                Color(*GRID)
                for i in range(1, N):
                    Line(points=[x0 + i * k, y0, x0 + i * k, y0 + self.side], width=1)
                    Line(points=[x0, y0 + i * k, x0 + self.side, y0 + i * k], width=1)
                title = f"Morze: {self.side_name(1 - self.my_side)}" if enemy else "Moja flota"
                tex = CoreLabel(text=title, font_size=26, bold=True)
                tex.refresh()
                Color(*LABEL)
                Rectangle(texture=tex.texture, size=tex.texture.size,
                          pos=(x0 + (self.side - tex.texture.size[0]) / 2, y0 + self.side + 6))
            # moja flota i strzały przeciwnika
            for ship in self.ships:
                sunk = all(self.incoming.get(p) for p in ship)
                Color(*(SUNK_COLOR if sunk else SHIP))
                for r, c in ship:
                    x, y, _ = self.cell_rect(r, c, False)
                    RoundedRectangle(pos=(x + k * 0.08, y + k * 0.08), size=(k * 0.84, k * 0.84),
                                     radius=[k * 0.2])
            for (r, c), hit in self.incoming.items():
                self._mark(r, c, False, HIT if hit else MISS)
            # moje strzały
            for (r, c), result in self.outgoing.items():
                if result == SUNK:
                    Color(*SUNK_COLOR)
                    x, y, _ = self.cell_rect(r, c, True)
                    RoundedRectangle(pos=(x + k * 0.08, y + k * 0.08), size=(k * 0.84, k * 0.84),
                                     radius=[k * 0.2])
                self._mark(r, c, True, result)
            # puste pola wokół zatopionych statków (na obu planszach)
            sunk = [p for s in self.ships if all(self.incoming.get(q) for q in s) for p in s]
            Color(*EMPTY_COLOR)
            d = k * 0.26
            for enemy, cells in ((False, ring(sunk)), (True, self.known_empty())):
                for r, c in cells:
                    x, y, _ = self.cell_rect(r, c, enemy)
                    Ellipse(pos=(x + (k - d) / 2, y + (k - d) / 2), size=(d, d))
            # migająca kropka pod planszą strzelającego (moja flota po lewej)
            self._dot = None
            if not self.finished:
                x0, y0 = self.board_origin(self.turn != self.my_side)
                self._dot = Color(*TURN_COLOR, 1)
                Ellipse(pos=(x0 + self.side / 2 - 13, y0 - 34), size=(26, 26))

    def _mark(self, r, c, enemy, result):
        x, y, k = self.cell_rect(r, c, enemy)
        cx, cy = x + k / 2, y + k / 2
        if result == MISS:
            Color(*MISS_COLOR)
            d = k * 0.24
            Ellipse(pos=(cx - d / 2, cy - d / 2), size=(d, d))
        else:
            Color(*HIT_COLOR)
            a = k * 0.30
            Line(points=[cx - a, cy - a, cx + a, cy + a], width=max(k * 0.07, 2), cap="round")
            Line(points=[cx - a, cy + a, cx + a, cy - a], width=max(k * 0.07, 2), cap="round")
