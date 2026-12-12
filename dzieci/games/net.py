"""Gra przez sieć między tabletami przez serwer gier: Kiosk Center (dodatek HA), a gdy jest
niedostępny - zastępczy serwer w telefonie (aplikacja "Ekran na tablety").

Gra zaczyna się dopiero, gdy oba tablety zgłoszą tę samą grę (opis ramek:
ha_kiosk_center/kiosk_center/center/games.py). Połączenie z serwerem: kiosk/center.py.

on_event(zdarzenie) w wątku interfejsu:
    {"type": "wait", "game", "first"}                     zgłoszenie przyjęte
    {"type": "start", "game", "side", "first", "nick"}    partia się zaczyna
    {"type": "move", "game", "move"}, {"type": "leave", "game"}  z drugiego tabletu
    {"type": "offline"}                                   zerwane połączenie z serwerem
"""


class GameNet:
    def __init__(self, center, nick: str, on_event):
        self.center, self.nick, self.on_event = center, nick, on_event
        self.session = self.peer = self.game = None     # bieżąca partia
        self.requested = None                            # gra, na którą czeka zgłoszenie
        center.game_busy = lambda: bool(self.session or self.requested)
        center.on("game_wait", self._wait)
        center.on("game_start", self._start)
        center.on("game", self._message)
        center.on("disconnected", self._offline)

    @property
    def online(self) -> bool:
        return self.center.online

    def wake(self):
        """Brak połączenia: szukaj serwera od razu, bez czekania na kolejną próbę."""
        self.center.wake()

    # --- zgłoszenia ------------------------------------------------------------------------
    def request(self, game: str) -> bool:
        if self._send({"type": "game_request", "game": game, "nick": self.nick}):
            self.requested = game
            return True
        return False

    def choose_side(self, game: str, side: int):
        self._send({"type": "game_side", "game": game, "side": side})

    def cancel(self):
        if self.requested:
            self._send({"type": "game_cancel", "game": self.requested})
        self.requested = None

    # --- partia ------------------------------------------------------------------------------
    def send_move(self, game: str, move):
        if self.session and game == self.game:
            self._post({"type": "move", "game": game, "session": self.session, "move": list(move)})

    def leave(self):
        if self.session:
            self._post({"type": "leave", "game": self.game, "session": self.session})
        self.session = self.peer = self.game = None

    def _post(self, msg: dict):
        self._send({"type": "game", "to": self.peer, "msg": msg})

    def _send(self, frame: dict) -> bool:
        return self.center.send_game(frame)

    # --- ramki z serwera ----------------------------------------------------------------------
    def _wait(self, header: dict, _data=None):
        if header.get("game") == self.requested:
            self.on_event({"type": "wait", "game": self.requested, "first": bool(header.get("first"))})

    def _start(self, header: dict, _data=None):
        if header.get("game") != self.requested:
            return                      # zgłoszenie wycofane w ostatniej chwili
        self.requested = None
        self.session, self.peer = header.get("session"), header.get("peer")
        self.game = header["game"]
        self.on_event({"type": "start", "game": self.game, "side": int(header.get("side", 0)),
                       "first": bool(header.get("first")),
                       "nick": header.get("peer_nick") or self.peer or "Przeciwnik"})

    def _message(self, header: dict, _data=None):
        msg = header.get("msg") or {}
        if not self.session or msg.get("session") != self.session:
            return
        game = self.game
        if msg.get("type") == "leave":
            self.session = self.peer = self.game = None
            self.on_event({"type": "leave", "game": game})
        elif msg.get("type") == "move":
            self.on_event({"type": "move", "game": game, "move": msg.get("move") or []})

    def _offline(self, _header=None, _data=None):
        game = self.game
        self.session = self.peer = self.game = self.requested = None
        self.on_event({"type": "offline", "game": game})
