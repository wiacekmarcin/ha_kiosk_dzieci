"""Wspólna podstawa gier planszowych: kwadratowa plansza wyśrodkowana w widżecie,
stukanie w pola, tryb gry, strony graczy i napisy o kolejce.

Ruch zawsze dwoma stuknięciami: stuknięcie pionka pokazuje zielone kropki na dozwolonych
polach, stuknięcie w pole z kropką przesuwa pionek (bez przeciągania palcem).

Tryby (players): 2 - dwóch graczy na jednym tablecie, 1 - gra z komputerem (poziom łatwy),
0 - gra przez sieć z innym tabletem (Kiosk Center w HA albo zastępczy serwer w telefonie;
moduły net i host). Każdy tablet stuka tylko w swojej kolejce.

Strony: my_side to strona wybrana przez gracza (w trybie 2 - przez pierwszego gracza); w grach
z FLIP jego pionki są na dole planszy. Zaczyna strona FIRST, a gdy gra jej nie narzuca -
ten, kto wybierał. Napisy: imię gracza z tabletu, "Komputer" albo imię z drugiego tabletu
i symbol strony (status.SIGN); dwóch graczy na jednym tablecie - sam symbol.
"""
from kivy.app import App
from kivy.clock import Clock
from kivy.properties import BooleanProperty, NumericProperty, StringProperty
from kivy.uix.widget import Widget

from dzieci.games.status import SIGN

AI_DELAY = 0.8          # s - komputer "myśli", żeby dziecko zobaczyło swój ruch
END_DELAY = 0.7         # s - okno końca gry po chwili, żeby było widać ostatni ruch
GAMES = {}              # nazwa gry -> widżet planszy (dla komunikatów z sieci)
NETWORK = 0


class BoardWidget(Widget):
    """Plansza SIZE x SIZE pól; status - napis pod planszą (czyj ruch, kto wygrał)."""
    SIZE = 8
    GAME = ""                           # nazwa gry w komunikatach sieciowych
    SINGLE_PLAYER_MODE = 1              # tryb po zakończeniu gry sieciowej
    MARKS = None                        # symbole stron w napisie, patrz status.py
    CHOICES = None                      # podpisy stron do wyboru, np. ("Białe", "Czarne")
    CHOICE_TITLE = "Wybierz kolor"
    FIRST = None                        # strona, która zawsze zaczyna (None - wybierający)
    FLIP = False                        # strona gracza na dole planszy
    status = StringProperty("")
    players = NumericProperty(2)        # 1 - z komputerem, 2 - dwóch graczy, 0 - przez sieć
    my_side = NumericProperty(0)        # strona gracza tego tabletu
    net_ready = BooleanProperty(False)  # gra sieciowa: partia trwa
    peer = StringProperty("")           # gra sieciowa: imię przeciwnika

    def __init__(self, **kwargs):
        self._ai_event = None
        self._joining = False
        self.first_side = 0             # strona wybierającego (zaczyna, gdy FIRST to None)
        super().__init__(**kwargs)
        if self.GAME:
            GAMES[self.GAME] = self
        self.bind(pos=self._redraw, size=self._redraw)

    # --- geometria ----------------------------------------------------------------------
    @property
    def side(self) -> float:
        return min(self.width, self.height) * 0.98

    @property
    def origin(self):
        return (self.center_x - self.side / 2, self.center_y - self.side / 2)

    @property
    def cell(self) -> float:
        return self.side / self.SIZE

    @property
    def flipped(self) -> bool:
        return self.FLIP and self.my_side == 1

    def cell_pos(self, row: int, col: int):
        """Lewy dolny róg pola; wiersz 0 jest na górze planszy (odwróconej - na dole)."""
        if self.flipped:
            row, col = self.SIZE - 1 - row, self.SIZE - 1 - col
        x0, y0 = self.origin
        return x0 + col * self.cell, y0 + (self.SIZE - 1 - row) * self.cell

    def cell_center(self, row: int, col: int):
        x, y = self.cell_pos(row, col)
        return x + self.cell / 2, y + self.cell / 2

    def cell_at(self, x: float, y: float):
        """(wiersz, kolumna) pola pod palcem albo None poza planszą."""
        x0, y0 = self.origin
        if x < x0 or y < y0:
            return None
        col = int((x - x0) // self.cell)
        row = self.SIZE - 1 - int((y - y0) // self.cell)
        if 0 <= row < self.SIZE and 0 <= col < self.SIZE:
            return (self.SIZE - 1 - row, self.SIZE - 1 - col) if self.flipped else (row, col)
        return None

    # --- dotyk: tylko stuknięcia ------------------------------------------------------------
    def on_touch_down(self, touch):
        if not self.collide_point(*touch.pos):
            return super().on_touch_down(touch)
        pos = self.cell_at(*touch.pos)
        if pos is not None and self.human_turn():
            self.tap(*pos)
        return True

    # --- tryby gry ----------------------------------------------------------------------
    def on_players(self, *_):
        if self._joining:
            return
        self.leave_network()
        self.my_side = self.first_side = 0
        self.new_game()

    def _set_players(self, players):
        self._joining = True
        self.players = players
        self._joining = False

    def set_mode(self, players: int, side: int = 0):
        """Gra na tym tablecie: z komputerem (1) albo dwóch graczy (2); side - wybrana strona."""
        self.leave_network()
        self._set_players(players)
        self.my_side = self.first_side = side
        self.new_game()

    def start_network(self, side: int, first: bool, peer: str):
        """Serwer połączył dwóch graczy: side - strona tego tabletu, first - ten tablet
        zgłosił się pierwszy (wybierał stronę), peer - imię przeciwnika."""
        self._set_players(NETWORK)
        self.my_side = side
        self.first_side = side if first else 1 - side
        self.peer, self.net_ready = peer, True
        self.new_game()

    def restart(self):
        """Przycisk "Nowa gra": w grze sieciowej nowe zgłoszenie do serwera."""
        app = App.get_running_app()
        if self.players == NETWORK and hasattr(app, "request_game"):
            app.request_game(self)
        else:
            self.new_game()

    @property
    def starter(self) -> int:
        return self.first_side if self.FIRST is None else self.FIRST

    def human_turn(self) -> bool:
        if self.players == NETWORK:
            return self.net_ready and self.current_side() == self.my_side
        return self.players == 2 or not self.computer_turn()

    def computer_turn(self) -> bool:
        return self.players == 1 and self.current_side() != self.my_side

    @property
    def show_hints(self) -> bool:
        return self.players != 2 and self.human_turn()

    def schedule_ai(self):
        """Wołane na początku każdej tury: w grze z komputerem jego ruch po AI_DELAY s."""
        if self._ai_event is not None:
            self._ai_event.cancel()
            self._ai_event = None
        if self.computer_turn() and not self.finished:
            self._ai_event = Clock.schedule_once(lambda _dt: self.ai_move(), AI_DELAY)

    # --- napisy -----------------------------------------------------------------------------
    @staticmethod
    def user_name() -> str:
        return getattr(App.get_running_app(), "player_name", "") or "Gracz"

    def side_name(self, side: int) -> str:
        """Imię gracza danej strony (gra z komputerem i przez sieć)."""
        if side == self.my_side:
            return self.user_name()
        return "Komputer" if self.players == 1 else (self.peer or "Przeciwnik")

    def who(self, side: int) -> str:
        """Gracz w napisie: imię i symbol w nawiasie, a we dwóch na tablecie sam symbol."""
        sign = SIGN[side] if self.MARKS else ""
        if self.players == 2:
            return sign or f"Gracz {side + 1}"
        name = self.side_name(side)
        return f"{name} ({sign})" if sign else name

    def turn_text(self, side: int) -> str:
        return f"Ruch: {self.who(side)}"

    def winner_text(self, side: int) -> str:
        bravo = "Brawo! " if self.players != 2 and side == self.my_side else ""
        return f"{bravo}Wygrywa {self.who(side)}"

    def game_over(self, winner):
        """Koniec partii: po chwili okno z wynikiem (moduł endgame); winner - strona
        zwycięzcy albo None przy remisie."""
        from dzieci.games import endgame
        Clock.schedule_once(lambda _dt: endgame.show(self, winner), END_DELAY)

    # --- gra przez sieć -------------------------------------------------------------------
    @staticmethod
    def net():
        return getattr(App.get_running_app(), "net", None)

    def leave_network(self):
        net = self.net()
        if net is not None and net.session and net.game == self.GAME:
            net.leave()
        self.net_ready, self.peer = False, ""

    def return_to_local_mode(self, status: str = ""):
        self.set_mode(self.SINGLE_PLAYER_MODE, self.my_side if self.CHOICES else 0)
        if status:
            self.status = status

    def send(self, move):
        """Ruch tego tabletu w grze sieciowej idzie do drugiego tabletu."""
        net = self.net()
        if self.players == NETWORK and net is not None:
            net.send_move(self.GAME, move)

    # --- do nadpisania ----------------------------------------------------------------
    finished = False

    def new_game(self, *_):
        raise NotImplementedError

    def tap(self, row: int, col: int):
        raise NotImplementedError

    def current_side(self) -> int:
        return 0

    def refresh_status(self):
        pass

    def remote_move(self, move):
        pass

    def ai_move(self):
        pass

    def _redraw(self, *_):
        self.redraw()

    def redraw(self):
        raise NotImplementedError
