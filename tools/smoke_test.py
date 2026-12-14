"""Test dymny przed instalacją: uruchamia aplikację (bez HA), przechodzi przez wszystkie
ekrany, stuka w plansze gier, rzuca kostką, rysuje i symuluje grę przez sieć z drugim
tabletem (komunikaty jak z Home Assistant); każdy wyjątek albo zła odpowiedź kończy test
kodem 1.

Uruchomienie (PC, wirtualny ekran): xvfb-run -a python tools/smoke_test.py
"""
import os
import random
import sys
import shutil
import tempfile
from pathlib import Path
import traceback
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(REPO)
sys.path.insert(0, REPO)
os.environ["DZIECI_SCREENSHOT"] = "1"          # bez połączenia z HA
import main  # noqa: E402
from kivy.base import ExceptionHandler, ExceptionManager  # noqa: E402
from kivy.clock import Clock  # noqa: E402

from dzieci.games.board import GAMES, NETWORK  # noqa: E402
from dzieci.games.net import GameNet  # noqa: E402
from dzieci.games.status import SIGN  # noqa: E402
from dzieci.games.ships import N as N_SHIPS  # noqa: E402
from dzieci import camera as camera_mod  # noqa: E402

# aparat: zdjęcia testowe w katalogu tymczasowym (nie w katalogu aplikacji na PC)
PHOTOS = tempfile.mkdtemp(prefix="aparat_")
for _name in ("a", "b"):
    shutil.copy("dzieci/coloring/pages/chomik.png", os.path.join(PHOTOS, f"zdjecie_{_name}.jpg"))
camera_mod.photos_dir = lambda: (Path(PHOTOS), True)

ERRORS = []
PEER = "Tablet 2"


class Fail(ExceptionHandler):
    def handle_exception(self, inst):
        ERRORS.append("".join(traceback.format_exception(inst)))
        return ExceptionManager.PASS


ExceptionManager.add_handler(Fail())


class FakeCenter:
    """Połączenie z serwerem gier bez sieci: wysłane ramki w sent, deliver - ramka z serwera."""
    def __init__(self):
        self.online, self.sent, self.handlers, self.woken = True, [], {}, 0

    def on(self, kind, fn):
        self.handlers.setdefault(kind, []).append(fn)

    def send_game(self, frame):
        if self.online:
            self.sent.append(frame)
        return self.online

    def wake(self):
        self.woken += 1

    def deliver(self, kind, **frame):
        for fn in self.handlers.get(kind, []):
            fn({"type": kind, **frame}, None)


def press_mode(app, game, players):
    """Naciśnięcie prawdziwego przycisku trybu z gry.kv (daje WeakProxy planszy, nie widżet)."""
    screen = app.root.ids.sm.get_screen(game)
    next(w for w in screen.walk() if type(w).__name__ == "ModeButton"
         and w.players == players).dispatch("on_release")


def go_network(app, game, side=0, first=True):
    """Zgłoszenie do gry, wybór strony (pierwszy gracz) i start partii s1 z drugim tabletem."""
    board, center = GAMES[game], app.net.center
    press_mode(app, game, NETWORK)
    center.deliver("game_wait", game=game, first=first)
    if first and board.CHOICES:
        app._popup.select(side)
    center.deliver("game_start", game=game, session="s1", side=side, first=first, peer=PEER,
                   peer_nick="Antek")
    check(board.players == NETWORK and board.net_ready and app._popup is None,
          f"{game}: partia sieciowa się nie zaczęła")


def peer(app, *move):
    app.net.center.deliver("game", msg={"type": "move", "session": "s1", "move": list(move)})


def sent(app):
    return app.net.center.sent[-1].get("msg", {}).get("move")


def network_steps(app):
    """Zgłoszenie, wybór koloru, Anuluj, imiona, ruchy, wyjście, zerwane połączenie."""
    chess, center = GAMES["chess"], app.net.center
    popup = lambda: type(app._popup).__name__       # noqa: E731
    kind = lambda: center.sent[-1]["type"]          # noqa: E731
    return [
        # tryb lokalny: wybór koloru, figury gracza na dole, czarne - zaczyna komputer
        lambda: app.nav("chess"),
        lambda: press_mode(app, "chess", 1),
        lambda: check(popup() == "SidePopup", "szachy: brak wyboru koloru w grze z komputerem"),
        lambda: app._popup.select(1),
        lambda: check(chess.players == 1 and chess.my_side == 1 and not chess.human_turn()
                      and chess.cell_pos(0, 0)[1] < chess.cell_pos(7, 0)[1]
                      and chess.cell_at(*chess.cell_center(1, 3)) == (1, 3)
                      and chess.status == f"Ruch: Komputer ({SIGN[0]})",
                      f"szachy: czarne nie są na dole ({chess.status!r})"),
        *[None] * 25,
        lambda: check(chess.human_turn() and chess.status == f"Ruch: Mateusz ({SIGN[1]})",
                      f"szachy: komputer nie zaczął białymi ({chess.status!r})"),
        lambda: chess.set_mode(2, 0),
        lambda: check(chess.status == f"Ruch: {SIGN[0]}", f"szachy we dwóch: {chess.status!r}"),
        # zgłoszenie i Anuluj
        lambda: press_mode(app, "chess", NETWORK),
        lambda: check(popup() == "NetworkWaitPopup" and center.sent[-1] == {
            "type": "game_request", "game": "chess", "nick": "Mateusz"}, f"zgłoszenie: {center.sent[-1:]}"),
        lambda: app._popup.cancel(),
        lambda: check(kind() == "game_cancel" and app._popup is None and app._request is None
                      and chess.players == 2, "Anuluj nie wycofało zgłoszenia"),
        lambda: center.deliver("game_start", game="chess", session="x", side=0, first=True, peer=PEER),
        lambda: check(chess.players == 2 and app.net.session is None, "start po wycofaniu zgłoszenia"),
        # pierwszy gracz wybiera czarne i czeka
        lambda: press_mode(app, "chess", NETWORK),
        lambda: center.deliver("game_wait", game="chess", first=True),
        lambda: check(popup() == "SidePopup", "pierwszy gracz nie wybiera koloru"),
        lambda: app._popup.select(1),
        lambda: check(popup() == "NetworkWaitPopup" and "oczekiwanie" in app._popup.info.text
                      and center.sent[-1] == {"type": "game_side", "game": "chess", "side": 1},
                      f"po wyborze koloru: {popup()} {center.sent[-1]}"),
        # zerwane połączenie w czasie oczekiwania: zgłoszenie wraca samo razem z kolorem
        lambda: [setattr(center, "online", False), center.deliver("disconnected")],
        lambda: check("Łączę" in app._popup.info.text and center.woken == 1, "brak napisu o łączeniu"),
        lambda: [setattr(center, "online", True), app._send_request()],
        lambda: check(kind() == "game_request", "zgłoszenie nie wróciło po połączeniu"),
        lambda: center.deliver("game_wait", game="chess", first=True),
        lambda: check(center.sent[-1] == {"type": "game_side", "game": "chess", "side": 1}
                      and popup() == "NetworkWaitPopup", "wybrany kolor nie został powtórzony"),
        lambda: center.deliver("game_start", game="chess", session="s1", side=1, first=True, peer=PEER,
                               peer_nick="Antek"),
        lambda: check(app._popup is None and chess.my_side == 1 and not chess.human_turn()
                      and chess.status == f"Ruch: Antek ({SIGN[0]})", f"start: {chess.status!r}"),
        lambda: peer(app, 6, 4, 4, 4),
        lambda: check(chess.human_turn(), "ruch białych z sieci nie został wykonany"),
        lambda: [chess.tap(1, 4), chess.tap(3, 4)],
        lambda: check(sent(app) == [1, 4, 3, 4], f"ruch nie poszedł do sieci: {center.sent[-1]}"),
        lambda: center.deliver("game", msg={"type": "leave", "session": "s1"}),
        lambda: check(chess.status == "Antek zakończył grę" and chess.players == 1
                      and app.net.session is None, f"wyjście drugiego gracza: {chess.status!r}"),
        # drugi gracz: bez wyboru koloru; wyjście z ekranu kończy partię
        lambda: press_mode(app, "chess", NETWORK),
        lambda: center.deliver("game_wait", game="chess", first=False),
        lambda: check(popup() == "NetworkWaitPopup" and "wybiera kolor" in app._popup.info.text,
                      "drugi gracz nie widzi, że pierwszy wybiera"),
        lambda: app.nav("checkers"),
        lambda: check(kind() == "game_cancel" and app._popup is None, "wyjście nie wycofało zgłoszenia"),
        lambda: go_network(app, "checkers", side=1, first=False),
        lambda: peer(app, 5, 0, 4, 1),
        lambda: [GAMES["checkers"].tap(2, 1), GAMES["checkers"].tap(3, 0)],
        lambda: check(sent(app) == [2, 1, 3, 0], f"warcaby: ruch nie poszedł {center.sent[-1]}"),
        lambda: app.nav("tictactoe"),
        lambda: check(center.sent[-1].get("msg", {}).get("type") == "leave"
                      and GAMES["checkers"].players == 1, "wyjście z warcabów bez leave"),
        # kółko i krzyżyk: zaczyna wybierający, tu kółkiem; wynik zostaje po wyjściu rywala
        lambda: go_network(app, "tictactoe", side=1),
        lambda: GAMES["tictactoe"].tap(1, 1),
        lambda: check(sent(app) == [4] and GAMES["tictactoe"].cells[4] == 1, "ruch kółka nie poszedł"),
        lambda: [peer(app, 0), GAMES["tictactoe"].tap(0, 1), peer(app, 2), GAMES["tictactoe"].tap(2, 1)],
        lambda: check(GAMES["tictactoe"].finished and GAMES["tictactoe"].status
                      == f"Brawo! Wygrywa Mateusz ({SIGN[1]})", f"wynik: {GAMES['tictactoe'].status!r}"),
        lambda: center.deliver("game", msg={"type": "leave", "session": "s1"}),
        lambda: check(GAMES["tictactoe"].players == NETWORK and "Brawo" in GAMES["tictactoe"].status,
                      "wyjście rywala po końcu skasowało wynik"),
        lambda: GAMES["tictactoe"].restart(),
        lambda: check(kind() == "game_request", "Nowa gra w sieci bez nowego zgłoszenia"),
        lambda: app._popup.cancel(),
        lambda: check(GAMES["tictactoe"].players == 1, "Anuluj nie wróciło do gry lokalnej"),
        # zerwane połączenie w trakcie partii
        lambda: go_network(app, "tictactoe"),
        lambda: center.deliver("disconnected"),
        lambda: check("Zerwane" in GAMES["tictactoe"].status and GAMES["tictactoe"].players == 1,
                      f"zerwane połączenie: {GAMES['tictactoe'].status!r}"),
    ]


def dots(canvas):
    """Liczba kropek (Ellipse) celu ruchu: rozmiar mniejszy niż pół pola."""
    from kivy.graphics import Ellipse
    return sum(1 for i in canvas.children if isinstance(i, Ellipse) and i.size[0] < 40)


def lines(canvas):
    from kivy.graphics import Line
    return sum(1 for i in canvas.children if isinstance(i, Line) and i.width == 2)


def check(cond, text):
    if not cond:
        ERRORS.append("SPRAWDZENIE: " + text)


def test_clock_readout(app):
    class Capture:
        samples = []

        def play(self, paths):
            self.samples.append([Path(path).name for path in paths])

    original_now = main.clocks.now
    original_monotonic = main.time.monotonic
    original_speech, original_last = app.clock_speech, app._last_clock_read
    speaker = Capture()
    ticks = iter((100, 114, 115))
    try:
        main.clocks.now = lambda: datetime(2026, 1, 2, 3, 4, 5)
        main.time.monotonic = lambda: next(ticks)
        app.clock_speech = main.ClockSpeech(speaker)
        app.read_clock()
        app.read_date()
        app.read_date()
    finally:
        main.clocks.now = original_now
        main.time.monotonic = original_monotonic
        app.clock_speech, app._last_clock_read = original_speech, original_last
    check(speaker.samples == [
        ["hour_03.mp3", "minute_04.mp3"],       # „trzecia godzina cztery minuty”, bez sekund
        ["today.mp3", "day_02.mp3", "month_01.mp3", "season_intro.mp3",
         "season_zima.mp3"],
    ], f"nieprawidłowy odczyt zegara albo limit 15 s: {speaker.samples!r}")


def test_music_volume(app):
    original_volume = main.device.volume
    original_set_volume = main.device.set_volume
    original_value = app.volume_value
    current = [50]

    def set_volume(value):
        current[0] = max(0, min(100, round(value)))

    try:
        main.device.volume = lambda: current[0]
        main.device.set_volume = set_volume
        app.volume_value = 5
        app.adjust_music_volume(-10)
        lower = app.volume_value
        app.volume_value = 95
        app.adjust_music_volume(10)
        upper = app.volume_value
    finally:
        main.device.volume = original_volume
        main.device.set_volume = original_set_volume
        app.volume_value = original_value
    check(lower == 0 and upper == 100,
          f"przyciski głośności nie ograniczają poziomu do 0-100: {lower}, {upper}")


def test_music_controls_layout(app):
    screen = app.root.ids.sm.get_screen("start")
    controls = app.root.ids.music_controls
    analog = app.root.ids.analog
    symbols = {getattr(child, "symbol", "") for child in controls.children}
    check(symbols >= {"−", "+"} and controls.y < analog.y
          and abs(controls.center_x - screen.center_x) < 40,
          "sterowanie muzyką nie jest wyśrodkowane pod zegarem albo brakuje przycisków głośności")


def battery_label(app):
    return next(w for w in app.root.ids.rail.walk() if getattr(w, "text", "").endswith("%"))


class FakeTouch:
    """Dotyk do testu rysowania (pozycja, słownik ud, grab jak w Kivy)."""
    def __init__(self, x, y):
        self.x, self.y, self.ud, self.grab_current = x, y, {}, None

    @property
    def pos(self):
        return self.x, self.y

    def grab(self, widget):
        self.grab_current = widget

    def ungrab(self, widget):
        self.grab_current = None


def draw(pc):
    """Trzy długie kreski, w tym palec stojący w miejscu (powtarzane te same punkty)."""
    for tool, brush in (("pen", 22), ("pen", 4), ("eraser", 10)):
        pc.tool, pc.brush = tool, brush
        t = FakeTouch(pc.x + 20, pc.y + 20)
        pc.on_touch_down(t)
        for i in range(1500):
            if i % 3:
                t.x = pc.x + 20 + (i * 7) % (pc.width - 40)
                t.y = pc.y + 20 + (i * 3) % (pc.height - 40)
            t.grab_current = pc
            pc.on_touch_move(t)
        pc.on_touch_up(t)


def logic_game_steps(app, sm):
    """Kroki testu gier logicznych: Czwórki, Reversi, Memory, Sudoku, Przesuwanka,
    Zgadnij kolory, Labirynt (zasady, komputer, tryb sieciowy, koniec gry)."""
    from collections import deque
    from dzieci.games import connect4, mastermind, maze, reversi, sudoku

    def valid_sudoku(grid, n):
        br, bc, _ = sudoku.LEVELS[n]
        want = set(range(1, n + 1))
        rows = all(set(row) == want for row in grid)
        cols = all({grid[r][c] for r in range(n)} == want for c in range(n))
        boxes = all({grid[r][c] for r in range(R, R + br) for c in range(C, C + bc)} == want
                    for R in range(0, n, br) for C in range(0, n, bc))
        return rows and cols and boxes

    def sudoku_ok():
        for n in (4, 6, 9):
            puzzle, sol = sudoku.make_puzzle(n)
            br, bc, _ = sudoku.LEVELS[n]
            check(valid_sudoku(sol, n), f"sudoku {n}x{n}: rozwiązanie łamie zasady")
            check(sudoku.count_solutions(puzzle, n, br, bc) == 1,
                  f"sudoku {n}x{n}: zagadka bez jednoznacznego rozwiązania")
            check(sum(1 for row in puzzle for v in row if not v) >= {4: 6, 6: 12, 9: 35}[n],
                  f"sudoku {n}x{n}: za mało pustych pól")

    def sudoku_play():
        s = GAMES["sudoku"]
        s.n = 6
        check(s.SIZE == 6 and len(s.pad.children) == 7, "sudoku: panel cyfr 6x6")
        empties = [(r, c) for r in range(6) for c in range(6) if not s.puzzle[r][c]]
        r, c = empties[0]
        s.tap(r, c)
        s.enter(s.solution[r][c] % 6 + 1)          # zła cyfra - czerwona, licznik błędów
        check("Błędne: 1" in s.status, f"sudoku: brak błędu ({s.status})")
        for r, c in empties:
            s.tap(r, c)
            s.enter(s.solution[r][c])
        check(s.finished and "Brawo" in s.status, f"sudoku: koniec ({s.status})")
        s.n = 4
        check(len(s.pad.children) == 5, "sudoku: panel owoców 4x4")

    def memory_play():
        m = GAMES["memory"]
        m.players = 1
        m.new_game()
        a = 0
        b = next(i for i in range(1, 16) if m.cards[i] == m.cards[0])
        x = next(i for i in range(1, 16) if m.cards[i] != m.cards[0])
        m.tap(*divmod(a, 4))
        m.tap(*divmod(b, 4))
        check(len(m.found) == 2 and m.moves == 1, "memory: para nie znaleziona")
        y = next(i for i in range(16) if i not in m.found and i != x and m.cards[i] != m.cards[x])
        m.tap(*divmod(x, 4))
        m.tap(*divmod(y, 4))
        check(len(m.open) == 2 and m._hide is not None, "memory: różne karty nie czekają")
        m._hide.cancel()
        m._cover(x, y)
        check(not m.open, "memory: karty się nie zakryły")
        for card in set(m.cards):                   # reszta par po kolei
            idx = [i for i, v in enumerate(m.cards) if v == card and i not in m.found]
            if len(idx) == 2:
                m.tap(*divmod(idx[0], 4))
                m.tap(*divmod(idx[1], 4))
        check(m.finished and "Brawo" in m.status, f"memory: koniec ({m.status})")
        m.toggle_size()
        check(m.SIZE == 6 and len(m.cards) == 36, "memory: plansza 6x6")
        m.toggle_size()

    def slide_play():
        p = GAMES["slide"]
        p.big = False
        p.tiles = [1, 2, 3, 4, 5, 6, 7, 0, 8]
        p.finished = False
        p.tap(0, 2)                                 # nie w rzędzie ani kolumnie pustego pola
        check(p.tiles[7] == 0, "przesuwanka: ruch spoza rzędu i kolumny")
        p.tap(2, 2)
        check(p.finished and p.moves == 1, "przesuwanka: ułożenie nie rozpoznane")
        p.big = True
        check(p.SIZE == 4 and sorted(p.tiles) == list(range(16)) and not p.solved(),
              "przesuwanka 4x4: złe mieszanie")
        p.tiles = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 0, 13, 14, 15]
        p.tap(3, 3)                                 # trzy klocki naraz
        check(p.solved(), "przesuwanka: przesunięcie kilku klocków")
        p.big = False

    def maze_ok():
        n = 9
        opened = maze.generate(n)
        edges = sum(len(opened[r][c]) for r in range(n) for c in range(n)) // 2
        check(edges == n * n - 1, f"labirynt: {edges} przejść zamiast {n * n - 1}")
        m = GAMES_MAZE()
        start = (0, 0)
        prev = {start: None}
        q = deque([start])
        while q:
            r, c = q.popleft()
            for name in m.opened[r][c]:
                dr, dc = maze.DIRS[name]
                nxt = (r + dr, c + dc)
                if nxt not in prev:
                    prev[nxt] = ((r, c), name)
                    q.append(nxt)
        check(len(prev) == m.n * m.n, "labirynt: nie wszystkie pola osiągalne")
        path, node = [], (m.n - 1, m.n - 1)
        while prev[node]:
            node, name = prev[node]
            path.append(name)
        check(not m.move("up"), "labirynt: wyjście poza planszę")
        for name in reversed(path):
            m.move(name)
        check(m.done and "Brawo" in m.status, f"labirynt: meta ({m.status})")
        level = m.level
        m._next.cancel()
        m._next_level(0)
        check(m.level == level + 1 and m.n == 7, f"labirynt: poziom 2 ma {m.n}")
        m.restart()

    def GAMES_MAZE():
        return sm.get_screen("maze").ids.maze

    c4 = lambda: GAMES["connect4"]          # noqa: E731
    rev = lambda: GAMES["reversi"]          # noqa: E731
    mm = lambda: GAMES["mastermind"]        # noqa: E731
    blocked = [[None] * 7 for _ in range(6)]
    blocked[5][:3] = [0, 0, 0]
    return [
        # Czwórki: pionowa czwórka, komputer blokuje, sieć
        lambda: app.nav("connect4"),
        lambda: setattr(c4(), "players", 2),
        *[lambda col=col: c4().tap(3, col) for col in (0, 1, 0, 1, 0, 1, 0)],
        lambda: check(c4().finished and len(c4().win_line) == 4
                      and SIGN[0] in c4().status, f"czwórki: brak wygranej ({c4().status})"),
        lambda: check(connect4.choose_column(blocked, 1) == 3, "czwórki: komputer nie blokuje"),
        lambda: setattr(c4(), "players", 1),
        *[lambda: c4().tap(3, random.randrange(7)) for _ in range(12)],
        None, None, None, None, None, None, None, None, None, None, None, None, None, None,
        lambda: go_network(app, "connect4"),
        lambda: c4().tap(2, 3),
        lambda: check(sent(app) == [3], f"czwórki: {sent(app)}"),
        lambda: peer(app, 4),
        lambda: check(c4().grid[5][4] == 1 and c4().current_side() == 0,
                      "czwórki: ruch z sieci"),
        lambda: c4().set_mode(2),
        # Reversi: odwracanie, utrata kolejki liczy się sama, komputer
        lambda: app.nav("reversi"),
        lambda: setattr(rev(), "players", 2),
        lambda: check(len(reversi.legal_moves(rev().grid, 0)) == 4, "reversi: 4 ruchy na start"),
        lambda: rev().tap(2, 3),
        lambda: check(reversi.count(rev().grid) == (4, 1) and rev().current_side() == 1,
                      f"reversi: odwracanie {reversi.count(rev().grid)}"),
        lambda: rev().tap(0, 0),                    # ruch niedozwolony
        lambda: check(rev().grid[0][0] is None, "reversi: ruch bez odwracania"),
        lambda: setattr(rev(), "players", 1),
        *[lambda: (lambda m: rev().tap(*random.choice(list(m))) if m else None)(
            reversi.legal_moves(rev().grid, 0)) for _ in range(10)],
        *[None] * 25,                               # komputer myśli 0,8 s
        lambda: check(sum(reversi.count(rev().grid)) >= 6 and rev().current_side() == 0,
                      f"reversi: komputer nie gra {reversi.count(rev().grid)}"),
        # Memory, Sudoku, Przesuwanka
        lambda: app.nav("memory"),
        memory_play,
        lambda: app.nav("sudoku"),
        sudoku_ok,
        sudoku_play,
        lambda: app.nav("slide"),
        slide_play,
        # Zgadnij kolory: ocena, gra z komputerem, dwóch graczy, sieć
        lambda: check(mastermind.score([0, 1, 2, 3], [0, 2, 1, 5]) == (1, 2), "mastermind: ocena"),
        lambda: app.nav("mastermind"),
        lambda: setattr(mm(), "players", 1),
        lambda: [mm().pick(v) for v in [5, 4, 3, 2] if v not in mm().secret[:0]],
        lambda: mm().back(),
        lambda: check(mm().current == [5, 4, 3, None], "mastermind: Cofnij"),
        lambda: [setattr(mm(), "current", [None] * 4), [mm().pick(v) for v in mm().secret], mm().submit()],
        lambda: check(mm().finished and "Brawo" in mm().status,
                      f"mastermind: odgadnięcie ({mm().status})"),
        lambda: setattr(mm(), "players", 2),
        lambda: check(mm().phase == "set" and mm().secret is None, "mastermind 2: faza kodu"),
        lambda: [[mm().pick(v) for v in (0, 1, 2, 3)], mm().submit()],
        lambda: check(mm().phase == "guess" and mm().secret == [0, 1, 2, 3]
                      and mm().current_side() == 1, "mastermind 2: kod nie ustawiony"),
        *[lambda: [[mm().pick(v) for v in (5, 4, 1, 0)], mm().submit()] for _ in range(10)],
        lambda: check(mm().finished and "Gracz 1" in mm().status,
                      f"mastermind 2: 10 prób ({mm().status})"),
        lambda: go_network(app, "mastermind"),
        lambda: [[mm().pick(v) for v in (2, 3, 4, 5)], mm().submit()],
        lambda: check(sent(app) == [0, 2, 3, 4, 5], f"mastermind: kod do sieci {sent(app)}"),
        lambda: peer(app, 1, 2, 3, 4, 5),
        lambda: mm().set_mode(1),
        # tryb łatwy: odgadnięte kolory same w następnym rzędzie
        lambda: [setattr(mm(), "easy", True), setattr(mm(), "secret", [0, 1, 2, 3]),
                 [mm().pick(v) for v in (0, 4, 2, 5)], mm().submit()],
        lambda: check(mm().current == [0, None, 2, None], f"mastermind łatwy: {mm().current}"),
        lambda: [mm().pick(1), mm().back(), mm().back()],
        lambda: check(mm().current == [0, None, 2, None], f"mastermind łatwy, Cofnij: {mm().current}"),
        lambda: [mm().pick(1), mm().pick(3), mm().submit()],
        lambda: check(mm().finished and "Brawo" in mm().status, "mastermind łatwy: koniec"),
        lambda: [setattr(mm(), "easy", False), mm().new_game()],
        # Labirynt
        lambda: app.nav("maze"),
        maze_ok,
        # Wyścigi (osobne APK): na PC tylko brak awarii, kafelek z pakietem w siatce gier
        lambda: check(__import__("dzieci.games.host", fromlist=["launch_app"]).launch_app(
            "com.agateau.tinywheels.android") is False, "wyścigi: uruchomienie na PC"),
        lambda: check(any(getattr(w, "package", "") == "com.agateau.tinywheels.android"
                          for w in sm.get_screen("games").walk()), "wyścigi: brak kafelka"),
        lambda: check("com.agateau.tinywheels.android"
                      in __import__("dzieci.kiosklock", fromlist=["EXTERNAL_APPS"]).EXTERNAL_APPS,
                      "wyścigi: gra spoza listy kiosku"),
        # każda gra z osobnego APK: kafelek w siatce i pakiet na liście kiosku muszą się zgadzać
        lambda: check({w.package for w in sm.get_screen("games").walk() if getattr(w, "package", "")}
                      == set(__import__("dzieci.kiosklock", fromlist=["EXTERNAL_APPS"]).EXTERNAL_APPS),
                      "gry z APK: kafelki nie zgadzają się z EXTERNAL_APPS"),
        # przycisk domu: krótko - ekran startowy, przytrzymanie 10 s - okno wyjścia
        *hold_home_steps(app),
        *display_steps(app),
    ]


def display_steps(app):
    """Klapka tylko przy nagłej ciemności; podgląd z telefonu: stała jasność, dotyk nic,
    Wstecz wychodzi."""
    import time as _time
    from dzieci.display import Display
    from kiosk import device, screencast
    from kivy.core.window import Window

    class Saver:
        blanked = inhibit = False

        def idle_seconds(self):
            return 999

        def blank(self):
            self.blanked = True

        def wake(self, _why):
            self.blanked = False

        def activity(self):
            pass

    def lid(levels):
        """Kolejne sekundy światła (lx) -> czy ekran zgasł."""
        d, saver, now = app.display, Saver(), [1000.0]
        real = _time.monotonic
        d._dark_since, d._bright_at, d._sudden, d._cover_blank = None, float("-inf"), False, False
        try:
            _time.monotonic = lambda: now[0]
            for lux in levels:
                now[0] += 1
                Display._cover(d, saver, lux)
        finally:
            _time.monotonic = real
            d._dark_since, d._cover_blank = None, False
        return saver.blanked

    cast = lambda: app.root.ids.sm.get_screen("cast")       # noqa: E731
    saver = Saver()

    def touch():
        t = FakeTouch(*cast().center)
        return cast().on_touch_down(t)
    return [
        lambda: check(not lid([0.3] * 60), "klapka: ciemny pokój gasi ekran"),
        lambda: check(not lid([30, 3, 3, 3, 3] + [0.5] * 60), "klapka: powolne ściemnianie gasi ekran"),
        lambda: check(not lid([30] + [0.2] * 10), "klapka: gaśnie po 10 s"),
        lambda: check(lid([30] + [0.2] * 30), "klapka: nagła ciemność nie gasi ekranu"),
        lambda: [setattr(app, "screensaver", saver), app.nav("cast")],
        None, None,
        lambda: app.display._apply(20),
        lambda: setattr(cast(), "receiving", True),
        lambda: [app.display._apply(10), check(device.window_brightness() == 0.5 and saver.inhibit,
                                               f"podgląd: jasność {device.window_brightness()}")],
        touch,
        lambda: check(app.root.ids.sm.current == "cast", "podgląd: dotyk zamknął obraz"),
        lambda: setattr(cast(), "receiving", False),
        lambda: check(device.window_brightness() == 0.1 and not saver.inhibit,
                      f"podgląd: jasność po końcu {device.window_brightness()}"),
        touch,
        lambda: check(app.root.ids.sm.current == "cast", "podgląd: dotyk zaraz po końcu obrazu"),
        lambda: setattr(cast(), "receiving", True),
        lambda: Window.dispatch("on_key_down", screencast.KEY_BACK, 0, None, []),
        None, None,
        lambda: check(app.root.ids.sm.current == "start" and not cast().receiving,
                      "podgląd: Wstecz nie wychodzi"),
        lambda: app.nav("games"),
        lambda: Window.dispatch("on_key_down", screencast.KEY_BACK, 0, None, []),
        lambda: check(app.root.ids.sm.current == "games", "Wstecz działa poza podglądem"),
        lambda: delattr(app, "screensaver"),
    ]


def hold_home_steps(app):
    import time as _time
    from kivy.core.window import Window
    from dzieci import kiosklock

    def button():
        return next(w for w in app.root.walk() if isinstance(w, kiosklock.HoldHomeButton))

    def hold(seconds):
        b = button()
        b.on_press()
        b._started = _time.monotonic() - seconds
        b._tick(0)

    def popups():
        return [w for w in Window.children if isinstance(w, kiosklock.ExitPopup)]

    return [
        lambda: app.nav("games"),
        lambda: [button().on_press(), button().on_release()],
        lambda: check(app.root.ids.sm.current == "start", "dom: krótkie dotknięcie"),
        lambda: hold(1),
        lambda: check(button().progress == 0 and not popups(), "dom: pierścień przed 2 s"),
        lambda: hold(5),
        lambda: check(0.4 < button().progress < 0.6, f"dom: pierścień {button().progress}"),
        lambda: button().on_release(),
        lambda: check(button().progress == 0 and not popups(), "dom: puszczenie przed 10 s"),
        lambda: hold(10.5),
        None, None,
        lambda: check(len(popups()) == 1 and button().progress == 0, "dom: 10 s - okno wyjścia"),
        lambda: [button().on_release(), [p.dismiss() for p in popups()]],
        lambda: check(not any(type(w).__name__ == "RailButton" and getattr(w, "target", "") == "exit"
                              for w in app.root.walk()), "dom: stary przycisk wyjścia"),
    ]


class Smoke(main.DzieciApp):
    def on_start(self):
        sm = self.root.ids.sm
        self.player_name = "Mateusz"
        self.net = GameNet(FakeCenter(), "Mateusz", self.on_game_event)
        self.original_battery = main.device.battery
        steps = [
            lambda: setattr(main.device, "battery", lambda: {"level": 74}),
            lambda: self._update_battery(0),
            lambda: check(self.battery_text == "74%" and not self.battery_charging
                          and battery_label(self).text == "74%", "poziom baterii nie został pokazany"),
            lambda: setattr(main.device, "battery", lambda: {"level": 75, "charging": True}),
            lambda: self._update_battery(0),
            lambda: check(battery_label(self).text.endswith("[/font] 75%"),
                          f"brak błyskawicy przy ładowaniu: {battery_label(self).text!r}"),
            lambda: setattr(main.device, "battery", self.original_battery),
            lambda: check(sm.current == "start" and self.root.ids.rail.opacity == 1
                          and self.root.ids.rail.width == 128,
                          "pasek boczny nie jest widoczny na ekranie głównym"),
            lambda: check(len(self.clock_time_text) == 8
                          and self.clock_time_text[2] == ":"
                          and self.clock_time_text[5] == ":"
                          and " • " in self.clock_date_text,
                          "na ekranie głównym brakuje czasu 24-godzinnego albo daty i pory roku"),
            lambda: check(any(getattr(w, "text", "") == "Sprawdź"
                              for w in sm.get_screen("start").walk()),
                          "brak przycisku Sprawdź na ekranie głównym"),
            lambda: test_clock_readout(self),
            lambda: test_music_volume(self),
            lambda: test_music_controls_layout(self),
            lambda: self.nav("gallery"),
            None,
            lambda: check(sm.current == "gallery" and self.root.ids.rail.width == 0
                          and len(sm.get_screen("gallery").ids.gallery_grid.children) == 2,
                          f"galeria: ekran={sm.current}, rail={self.root.ids.rail.width}, "
                          f"miniatur={len(sm.get_screen('gallery').ids.gallery_grid.children)}, "
                          f"zdjęć={len(sm.get_screen('gallery').photos)}"),
            lambda: [setattr(sm.get_screen("gallery"), "photos",
                             [sm.get_screen("gallery").photos[0]] * 25),
                     setattr(sm.get_screen("gallery"), "position", 0),
                     sm.get_screen("gallery").step(10)],
            lambda: check(sm.get_screen("gallery").position == 10,
                          "galeria: skok o 10 zdjęć nie działa"),
            lambda: sm.get_screen("gallery").step(-10),
            lambda: check(sm.get_screen("gallery").position == 0,
                          "galeria: cofnięcie o 10 zdjęć nie działa"),
            lambda: sm.get_screen("gallery").step(50),
            lambda: check(sm.get_screen("gallery").position == 15,
                          "galeria: skok o 50 zdjęć nie ograniczył się do końca listy"),
            lambda: sm.get_screen("gallery").step(-50),
            lambda: check(sm.get_screen("gallery").position == 0,
                          "galeria: cofnięcie o 50 zdjęć nie ograniczyło się do początku"),
            lambda: next(w for w in sm.get_screen("gallery").ids.gallery_grid.children
                         if w.position == 0).on_release(),
            lambda: check(sm.current == "photos" and sm.get_screen("photos").position == 0,
                          "wybór miniatury nie otworzył odpowiedniego zdjęcia"),
            lambda: self.nav("home"),
            lambda: self.nav("games"),
            lambda: check(self.root.ids.rail.opacity == 0 and self.root.ids.rail.width == 0
                          and self.root.ids.rail.disabled,
                          "pasek boczny nadal jest widoczny poza ekranem głównym"),
        ]
        for game in ("tictactoe", "checkers", "chess"):
            steps.append(lambda g=game: self.nav(g))
            for players in (2, 1):
                steps.append(lambda g=game, p=players: setattr(GAMES[g], "players", p))
                for _ in range(40):           # losowe stuknięcia, w tym w piony i pola z kropkami
                    steps.append(lambda g=game: GAMES[g].tap(random.randrange(GAMES[g].SIZE),
                                                             random.randrange(GAMES[g].SIZE)))
                steps.append(None)            # czas na ruch komputera
            steps.append(lambda g=game: GAMES[g].restart())
        steps += [
            # zielone kropki: pion e2 ma 2 pola (e3, e4), pionek warcabów z (5, 0) - 1 pole
            lambda: GAMES["chess"].set_mode(1),
            lambda: [GAMES["chess"].new_game(), GAMES["chess"].tap(6, 4)],
            lambda: check(dots(GAMES["chess"].canvas.after) == 2,
                          f"szachy: podpowiedzi dla jednego gracza {dots(GAMES['chess'].canvas.after)}"),
            lambda: go_network(self, "chess"),
            lambda: [GAMES["chess"].new_game(), GAMES["chess"].tap(6, 4)],
            lambda: check(dots(GAMES["chess"].canvas.after) == 2,
                          "szachy nie pokazują podpowiedzi w Twojej turze sieciowej"),
            lambda: GAMES["chess"].tap(4, 4),
            lambda: check(dots(GAMES["chess"].canvas.after) == 0,
                          "szachy pokazują podpowiedzi w turze przeciwnika"),
            lambda: GAMES["chess"].set_mode(1),
            lambda: GAMES["chess"].set_mode(2),
            lambda: check(GAMES["chess"].show_hints
                          and lines(GAMES["chess"].canvas.before)
                          == len({(m[0], m[1]) for m in GAMES["chess"].moves}),
                          "szachy: brak podświetlenia figur z legalnymi ruchami"),
            lambda: [GAMES["chess"].new_game(), GAMES["chess"].tap(6, 4)],
            lambda: check(GAMES["chess"].show_hints
                          and dots(GAMES["chess"].canvas.after) == 2,
                          "szachy: brak podpowiedzi w trybie dwóch graczy"),
            lambda: GAMES["chess"].set_mode(1),
            lambda: GAMES["checkers"].set_mode(1),
            lambda: [GAMES["checkers"].new_game(), GAMES["checkers"].tap(5, 0)],
            lambda: check(dots(GAMES["checkers"].canvas) >= 1,
                          "warcaby: brak podpowiedzi dla jednego gracza"),
            lambda: go_network(self, "checkers"),
            lambda: [GAMES["checkers"].new_game(), GAMES["checkers"].tap(5, 0)],
            lambda: check(dots(GAMES["checkers"].canvas) >= 1,
                          "warcaby nie pokazują podpowiedzi w Twojej turze sieciowej"),
            lambda: GAMES["checkers"].tap(4, 1),
            lambda: check(dots(GAMES["checkers"].canvas) == 0,
                          "warcaby pokazują podpowiedzi w turze przeciwnika"),
            lambda: GAMES["checkers"].set_mode(2),
            lambda: check(GAMES["checkers"].show_hints
                          and lines(GAMES["checkers"].canvas)
                          == len({m["path"][0] for m in GAMES["checkers"].moves}),
                          "warcaby: brak podświetlenia pionków z legalnymi ruchami"),
            lambda: [GAMES["checkers"].new_game(), GAMES["checkers"].tap(5, 0)],
            lambda: check(GAMES["checkers"].show_hints
                          and dots(GAMES["checkers"].canvas) >= 1,
                          "warcaby: brak podpowiedzi w trybie dwóch graczy"),
            lambda: GAMES["checkers"].set_mode(1),
            *network_steps(self),
            # przyciski tabletu: w grze nic nie robią, na ekranie startowym systemowo
            lambda: check(self._games_key(None, 27) is True and sm.current == "tictactoe",
                          "Wstecz w grze nie powinno nic robić"),
            lambda: check(self._games_key(None, 319) is True, "Menu w grze nie powinno nic robić"),
            lambda: self.nav("home"),
            lambda: check(self.root.ids.rail.opacity == 1 and self.root.ids.rail.width == 128
                          and not self.root.ids.rail.disabled,
                          "pasek boczny nie wrócił na ekran główny"),
            lambda: check(self._games_key(None, 27) is True,
                          "Wstecz na ekranie startowym też ma być zablokowane (kiosk)"),
            # wyjście: okno potwierdzenia, po 2 razy "Tak" jeszcze otwarte (trzeba 3 razy)
            lambda: setattr(self, "exit_popup", __import__("dzieci.kiosklock", fromlist=["x"]).ExitPopup()),
            lambda: [self.exit_popup.open(), self.exit_popup.yes(), self.exit_popup.yes()],
            lambda: check(self.exit_popup.presses == 2 and "1 raz" in self.exit_popup.info.text
                          and self.exit_popup in main.Window.children,
                          f"wyjście: okno po 2 razy Tak ({self.exit_popup.info.text})"),
            lambda: self.exit_popup.dismiss(),
            # kropki: z komputerem i we dwóch, potem przez sieć (ruch to cała lista kresek)
            lambda: self.nav("dots"),
            lambda: setattr(GAMES["dots"], "players", 2),
            lambda: [GAMES["dots"].play(i) for i in random.sample(range(60), 60)],
            lambda: check(len(GAMES["dots"].history) == 60 and GAMES["dots"].finished,
                          f"kropki: {len(GAMES['dots'].history)} kresek, koniec={GAMES['dots'].finished}"),
            lambda: setattr(GAMES["dots"], "players", 1),
            *[lambda: GAMES["dots"].tap(random.randrange(6), random.randrange(6)) for _ in range(30)],
            None, None, None, None, None, None, None, None, None, None, None, None, None, None, None,
            lambda: go_network(self, "dots"),
            lambda: GAMES["dots"].play(0),
            lambda: check(sent(self) == [0], f"kropki: {sent(self)}"),
            lambda: peer(self, 0, 1, 2),
            lambda: check(GAMES["dots"].history == [0, 1] and GAMES["dots"].current_side() == 0,
                          f"kropki: kreski z sieci {GAMES['dots'].history}"),
            # statki: wejście na ekran zaprasza, drugi tablet przyjmuje, strzały i odpowiedzi
            lambda: self.nav("ships"),
            lambda: go_network(self, "ships"),
            lambda: check(self.net.center.sent[-1] == {"type": "game_side", "game": "ships", "side": 0},
                          "statki: strona bez wyboru nie poszła sama"),
            lambda: check(GAMES["ships"].status.startswith("Strzela Mateusz"),
                          f"statki: {GAMES['ships'].status}"),
            lambda: GAMES["ships"].shuffle(),
            lambda: GAMES["ships"].tap(0, 0),
            lambda: check(sent(self) == [0, 0, 0] and GAMES["ships"].waiting,
                          f"statki: strzał nie poszedł {sent(self)}"),
            lambda: GAMES["ships"].tap(5, 5),         # czekam na wynik - drugi strzał nic nie robi
            lambda: check(sent(self) == [0, 0, 0], "statki: dwa strzały naraz"),
            lambda: peer(self, 1, 0, 0, 2, 0, 0),     # zatopiony jednomasztowiec w rogu
            lambda: check(GAMES["ships"].known_empty() == {(0, 1), (1, 0), (1, 1)},
                          f"statki: puste pola przy zatopionym {GAMES['ships'].known_empty()}"),
            lambda: GAMES["ships"].tap(1, 1),         # puste na pewno - strzał nie idzie
            lambda: check(not GAMES["ships"].waiting, "statki: strzał w puste pole"),
            lambda: GAMES["ships"].tap(5, 5),
            lambda: peer(self, 1, 5, 5, 0),
            lambda: check(GAMES["ships"].current_side() == 1 and GAMES["ships"].started
                          and GAMES["ships"].status == "Strzela Antek", "statki: po pudle kolej nie przeszła"),
            lambda: peer(self, 0, *GAMES["ships"].ships[-1][0]),
            lambda: check(sent(self)[0] == 1 and sent(self)[3] == 2,
                          f"statki: brak odpowiedzi o zatopieniu {sent(self)}"),
            lambda: check(GAMES["ships"].current_side() == 1, "statki: po trafieniu strzela dalej rywal"),
            # statki z komputerem: mój strzał, potem strzały komputera
            lambda: GAMES["ships"].set_mode(1),
            lambda: check(GAMES["ships"].players == 1 and not GAMES["ships"].finished,
                          "statki: brak trybu z komputerem"),
            lambda: [GAMES["ships"].tap(r, c) for r in range(N_SHIPS) for c in range(N_SHIPS)
                     if GAMES["ships"].human_turn()],
            lambda: check(GAMES["ships"].current_side() == 1 or GAMES["ships"].finished,
                          "statki: po pudle kolej nie przeszła na komputer"),
            None, None, None, None, None, None, None, None, None, None, None, None, None, None, None,
            None, None, None, None, None, None, None, None, None, None, None, None, None, None, None,
            lambda: check(len(GAMES["ships"].incoming) >= 1, "statki: komputer nie strzelał"),
            # polskie kropki: otoczenie niebieskiej kropki czerwonymi, komputer, sieć
            lambda: self.nav("pdots"),
            lambda: setattr(GAMES["pdots"], "players", 2),
            lambda: [GAMES["pdots"].tap(r, c) for r, c in
                     ((4, 5), (5, 5), (5, 4), (0, 0), (6, 5), (0, 1), (5, 6))],
            lambda: check(GAMES["pdots"].score == [1, 0] and GAMES["pdots"].captured[5 * 13 + 5],
                          f"polskie kropki: brak zdobycia {GAMES['pdots'].score}"),
            lambda: GAMES["pdots"].tap(5, 5),         # pole w zdobytym obszarze - nic
            lambda: check(GAMES["pdots"].player == 1, "polskie kropki: ruch w zdobyty obszar"),
            lambda: setattr(GAMES["pdots"], "players", 1),
            *[lambda: GAMES["pdots"].tap(random.randrange(13), random.randrange(13)) for _ in range(25)],
            None, None, None, None, None, None, None, None, None, None, None, None, None, None, None,
            lambda: GAMES["pdots"].finish_button(),
            lambda: check(GAMES["pdots"].finished, "polskie kropki: Zakończ nie kończy gry"),
            lambda: go_network(self, "pdots"),
            lambda: GAMES["pdots"].tap(2, 2),
            lambda: check(sent(self) == [28], f"polskie kropki: {sent(self)}"),
            lambda: peer(self, 29),
            lambda: check(GAMES["pdots"].owner[29] == 1, "polskie kropki: ruch z sieci"),
            # tetris i wąż: przyciski i kroki gry aż do końca
            lambda: self.nav("tetris"),
            lambda: sm.get_screen("tetris").ids.tetris.toggle_pause(),
            *[lambda: sm.get_screen("tetris").ids.tetris.action(
                random.choice(("left", "right", "rotate", "down", "drop", "rotate"))) for _ in range(250)],
            lambda: check(sm.get_screen("tetris").ids.tetris.over, "tetris: gra nie doszła do końca"),
            lambda: sm.get_screen("tetris").ids.tetris.toggle_pause(),
            lambda: check(not sm.get_screen("tetris").ids.tetris.over, "tetris: brak nowej gry"),
            lambda: self.nav("snake"),
            None, None,                       # on_leave ekranu przychodzi w kolejnej klatce
            lambda: check(sm.get_screen("tetris").ids.tetris.paused, "tetris: wyjście bez pauzy"),
            lambda: sm.get_screen("snake").ids.snake.toggle_pause(),
            *[lambda: [sm.get_screen("snake").ids.snake.turn(random.choice(("up", "down", "left", "right"))),
                       sm.get_screen("snake").ids.snake.step()] for _ in range(150)],
            lambda: [setattr(sm.get_screen("snake").ids.snake, "apple",
                             (sm.get_screen("snake").ids.snake.body[0][0],
                              (sm.get_screen("snake").ids.snake.body[0][1] + 1) % 22)),
                     sm.get_screen("snake").ids.snake.new_game()],
            lambda: [setattr(sm.get_screen("snake").ids.snake, "apple", (7, 7)),
                     sm.get_screen("snake").ids.snake.step()],
            lambda: check(sm.get_screen("snake").ids.snake.score == 1, "wąż: jabłko nie zjedzone"),
            # piłkarzyki: odbicie (ten sam gracz dalej), komputer, sieć
            lambda: self.nav("football"),
            lambda: setattr(GAMES["football"], "players", 2),
            lambda: GAMES["football"].tap(4, 4),       # w górę - zwykły ruch, kolej niebieskich
            lambda: check(GAMES["football"].current_side() == 1, "piłkarzyki: kolej nie przeszła"),
            lambda: GAMES["football"].tap(5, 4),       # z powrotem po tej samej kresce - zakaz
            lambda: check(len(GAMES["football"].moves) == 1, "piłkarzyki: ruch po użytej kresce"),
            lambda: GAMES["football"].tap(4, 5),       # niebiescy w prawo - kolej czerwonych
            lambda: GAMES["football"].tap(5, 4),       # do punktu startu (jest kreska) - odbicie
            lambda: check(GAMES["football"].current_side() == 0 and len(GAMES["football"].moves) == 3,
                          "piłkarzyki: brak odbicia"),
            lambda: setattr(GAMES["football"], "players", 1),
            lambda: check(dots(GAMES["football"].canvas) > 1,
                          "piłkarzyki: brak podpowiedzi dla jednego gracza"),
            *[lambda: GAMES["football"].play(random.choice(GAMES["football"].legal() or [(0, 0)]))
              for _ in range(30)],
            None, None, None, None, None, None, None, None, None, None, None, None, None, None, None,
            lambda: go_network(self, "football"),
            lambda: [GAMES["football"].redraw(),
                     check(dots(GAMES["football"].canvas) > 2,
                           "piłkarzyki nie pokazują podpowiedzi w Twojej turze sieciowej")],
            lambda: GAMES["football"].tap(4, 4),
            lambda: check(sent(self) == [5 * 9 + 4], f"piłkarzyki: {sent(self)}"),
            lambda: peer(self, 5 * 9 + 4, 4 * 9 + 3),
            lambda: check(GAMES["football"].ball == (3, 3) and GAMES["football"].current_side() == 0,
                          f"piłkarzyki: ruch z sieci {GAMES['football'].ball}"),
            # niebiescy z komputerem: zaczynają, ich bramka do zdobycia też jest na górze
            lambda: GAMES["football"].set_mode(1, 1),
            lambda: check(GAMES["football"].human_turn()
                          and GAMES["football"].pos_of((11, 4))[1] > GAMES["football"].pos_of((-1, 4))[1],
                          "piłkarzyki: niebiescy nie atakują górnej bramki"),
            *logic_game_steps(self, sm),
            # przyciski Poprzednia / Następna gra i piosenka
            lambda: self.nav("maze"),
            lambda: __import__("dzieci.games.host", fromlist=["GameBar"]).GameBar.go(1),
            lambda: check(sm.current == "tictactoe", f"następna gra po ostatniej: {sm.current}"),
            lambda: __import__("dzieci.games.host", fromlist=["GameBar"]).GameBar.go(-1),
            lambda: check(sm.current == "maze", f"poprzednia gra: {sm.current}"),
            lambda: check(self._games_key(None, 27) is True and self._games_key(None, 27, 0, None, [])
                          is True and sm.current == "maze",
                          "przycisk Wstecz tabletu nie jest zablokowany"),
            lambda: check(sum(1 for w in sm.get_screen("chess").walk()
                              if type(w).__name__ == "NavButton") == 2,
                          "brak przycisków Poprzednia / Następna na belce"),
            # sprawdzenie w tym samym kroku - na PC bez dźwięku utwór od razu się "kończy"
            lambda: [setattr(self.music, "songs", [{"path": f"/x/{i}.mp3", "title": str(i),
                                                     "icon": "", "album": "A"} for i in range(3)]),
                     self.music.step(-1),
                     check(self.music._index == 2, "poprzednia piosenka bez wyboru"),
                     self.music.step(1),
                     check(self.music._index == 0, "następna piosenka po ostatniej"),
                     self.music.stop()],
            # kolorowanki: lista motywu, wypełnienie obszaru, Cofnij, następna, Wyczyść
            lambda: self.nav("coloring"),
            None, None,
            lambda: check(len(sm.get_screen("coloring").ids.page_list.children) == 4,
                          "kolorowanki: lista Pokemon bez 4 obrazków"),
            lambda: __import__("dzieci.coloring", fromlist=["open_page"]).open_page(0),
            lambda: check(sm.current == "colorpage" and sm.get_screen("colorpage").ids.kol.w == 600,
                          "kolorowanki: obrazek się nie otworzył"),
            lambda: [setattr(sm.get_screen("colorpage").ids.kol, "color", [0.9, 0.16, 0.16, 1]),
                     sm.get_screen("colorpage").ids.kol.paint(300, 150)],
            lambda: check(sm.get_screen("colorpage").ids.kol.rgba[(150 * 600 + 300) * 4] == 229
                          and len(sm.get_screen("colorpage").ids.kol.history) == 1,
                          "kolorowanki: obszar nie wypełniony"),
            lambda: check(sm.get_screen("colorpage").ids.kol.rgba[(450 * 600 + 300) * 4] == 255,
                          "kolorowanki: kolor wylał się za kontur"),
            lambda: sm.get_screen("colorpage").ids.kol.undo(),
            lambda: check(sm.get_screen("colorpage").ids.kol.rgba[(150 * 600 + 300) * 4] == 255,
                          "kolorowanki: Cofnij nie działa"),
            lambda: sm.get_screen("colorpage").ids.kol.step(1),
            lambda: check(sm.get_screen("colorpage").ids.kol.title == "Elektryczny chomik",
                          f"kolorowanki: następna {sm.get_screen('colorpage').ids.kol.title}"),
            lambda: [sm.get_screen("colorpage").ids.kol.paint(300, 450),
                     sm.get_screen("colorpage").ids.kol.clear()],
            # aparat: rozmiary (kadr podglądu = kadr zdjęcia), ekran bez kamery na PC,
            # przeglądanie zdjęć z katalogu testowego
            lambda: check(camera_mod.choose_sizes(
                [(1920, 1080), (1280, 720), (1024, 768), (640, 480)],
                [(2048, 1536), (1920, 1080)]) == ((1024, 768), (2048, 1536)),
                "aparat: zły wybór rozmiaru podglądu"),
            lambda: self.nav("camera"),
            None, None, None, None,
            lambda: check(sm.current == "camera" and sm.get_screen("camera").message
                          in ("", "Aparat niedostępny"),
                          f"aparat: {sm.get_screen('camera').message}"),
            lambda: sm.get_screen("camera").shoot(),
            lambda: self.nav("photos"),
            lambda: check(sm.get_screen("photos").title == "Zdjęcie 2 z 2",
                          f"aparat: przeglądanie {sm.get_screen('photos').title}"),
            lambda: sm.get_screen("photos").step(1),
            lambda: check(sm.get_screen("photos").title == "Zdjęcie 1 z 2"
                          and sm.get_screen("photos").source.endswith("a.jpg"),
                          "aparat: następne zdjęcie"),
            lambda: self.nav("camera"),
            lambda: check(sm.get_screen("camera").count == 2
                          and sm.get_screen("camera").last_photo.endswith("b.jpg"),
                          "aparat: miniatura ostatniego zdjęcia"),
            lambda: self.nav("home"),
            lambda: check(sm.get_screen("camera")._core is None, "aparat: kamera nie zamknięta"),
            lambda: self.nav("dice"), lambda: sm.get_screen("dice").ids.dice.roll(),
            None, None, None,
            lambda: self.nav("paint"),
            lambda: draw(sm.get_screen("paint").ids.canvas_paint),
            lambda: sm.get_screen("paint").ids.canvas_paint.clear(),
            lambda: self.nav("home"), lambda: self.announcer.say(), self.stop,
        ]
        self._steps = steps
        Clock.schedule_interval(self._step, 0.05)

    def _step(self, _dt):
        if self._steps:
            step = self._steps.pop(0)
            try:
                if step:
                    step()
            except Exception:                 # noqa: BLE001
                ERRORS.append(traceback.format_exc())


Smoke().run()
shutil.rmtree(PHOTOS, ignore_errors=True)
if ERRORS:
    print("SMOKE_FAIL")
    print("\n".join(ERRORS[:5]))
    sys.exit(1)
print("SMOKE_OK")
