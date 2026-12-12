"""Część aplikacji wspólna dla tabletów z grami (Kiosk dzieci, HA Intercom).

GamesHost to mieszanka dla klasy App: wybór trybu i strony (koloru, symbolu), gra przez sieć
(GameNet: zgłoszenie do serwera, okno oczekiwania na drugiego gracza, ruchy z drugiego
tabletu) i przyciski tabletu (Wstecz, Menu), które są zablokowane. Aplikacja musi mieć metodę
nav(cel), ScreenManager w self.root.ids.sm i player_name - imię gracza.

Gra przez sieć: oba tablety muszą zgłosić tę samą grę. Pierwszy wybiera stronę i czeka,
"Anuluj" wycofuje zgłoszenie. Bez serwera zgłoszenie czeka na połączenie i idzie po nim samo.
"""
from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.factory import Factory
from kivy.graphics import Color, RoundedRectangle
from kivy.logger import Logger
from kivy.properties import StringProperty
from kivy.uix.anchorlayout import AnchorLayout
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.modalview import ModalView

from dzieci.games import endgame
from dzieci.games.board import GAMES, NETWORK
from dzieci.games.net import GameNet
from dzieci.games.status import Mark

# kolejność gier jak w siatce gier - dla przycisków Poprzednia / Następna
GAME_SCREENS = ("tictactoe", "checkers", "chess", "paint", "dice", "dots", "ships", "pdots",
                "tetris", "snake", "football", "connect4", "reversi", "memory", "sudoku",
                "slide", "mastermind", "maze")
TITLES = {"tictactoe": "Kółko i krzyżyk", "checkers": "Warcaby", "chess": "Szachy",
          "dots": "Kropki", "ships": "Statki", "pdots": "Polskie kropki",
          "football": "Piłkarzyki", "connect4": "Czwórki", "reversi": "Reversi",
          "mastermind": "Zgadnij kolory"}
# Material Design Icons: chevron-left, chevron-right
PREV_GLYPH, NEXT_GLYPH = 0xF0141, 0xF0142
# przyciski tabletu: 27 - Wstecz (Esc na PC), 319 i 1073741942 - Menu (Kivy / SDL)
HARDWARE_KEYS = {27, 319, 1073741942}
WARM = (1.0, 0.84, 0.40, 1)
GREY, GREEN = (0.45, 0.45, 0.50, 1), (0.25, 0.70, 0.25, 1)


class GameBar(BoxLayout):
    """Belka u góry gry (wygląd w gry.kv): Wstecz, tytuł, przyciski gry, a na drugim końcu
    Poprzednia i Następna gra - dokładane po przyciskach z ekranu gry."""
    title = StringProperty("")

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        Clock.schedule_once(self._add_nav)

    def _add_nav(self, _dt):
        for code, step in ((PREV_GLYPH, -1), (NEXT_GLYPH, 1)):
            button = Factory.NavButton(code=code)
            button.bind(on_release=lambda _b, s=step: self.go(s))
            self.add_widget(button)

    @staticmethod
    def go(step: int):
        app = App.get_running_app()
        current = app.root.ids.sm.current
        if current in GAME_SCREENS:
            i = GAME_SCREENS.index(current)
            app.nav(GAME_SCREENS[(i + step) % len(GAME_SCREENS)])


# --- okna ---------------------------------------------------------------------------------------
def round_background(box, color, radius):
    with box.canvas.before:
        tint = Color(*color)
        rect = RoundedRectangle(radius=[radius], pos=box.pos, size=box.size)
    box.bind(pos=lambda _w, v: setattr(rect, "pos", v), size=lambda _w, v: setattr(rect, "size", v))
    return tint


class GamePopup(ModalView):
    """Okno na środku ekranu: napis, miejsce na przyciski (self.box)."""
    def __init__(self, text, size=(680, 320), auto_dismiss=False, **kwargs):
        super().__init__(size_hint=(None, None), size=size, auto_dismiss=auto_dismiss,
                         background_color=(0, 0, 0, 0.6), **kwargs)
        self.box = BoxLayout(orientation="vertical", padding=28, spacing=24)
        round_background(self.box, (0.16, 0.19, 0.29, 1), 28)
        self.info = Label(text=text, font_size="30sp", bold=True, halign="center", valign="middle",
                          color=WARM, text_size=(size[0] - 56, None))
        self.box.add_widget(self.info)
        self.add_widget(self.box)

    def button(self, text, action, color):
        b = Button(text=text, font_size="34sp", bold=True, background_normal="",
                   background_color=color, size_hint_y=None, height=96)
        b.bind(on_release=lambda _b: action())
        self.box.add_widget(b)
        return b


class NetworkWaitPopup(GamePopup):
    """Oczekiwanie na drugiego gracza; "Anuluj" wycofuje zgłoszenie."""
    def __init__(self, text, on_cancel, **kwargs):
        super().__init__(text, **kwargs)
        self._on_cancel = on_cancel
        self.button("Anuluj", self.cancel, GREY)

    def cancel(self):
        self.dismiss()
        self._on_cancel()


class SideButton(ButtonBehavior, BoxLayout):
    """Strona do wyboru: symbol (kolor pionków, krzyżyk...) i podpis."""
    def __init__(self, mark, text, **kwargs):
        super().__init__(orientation="vertical", padding=14, spacing=6, **kwargs)
        self._tint = round_background(self, (0.30, 0.36, 0.52, 1), 28)
        holder = AnchorLayout()
        holder.add_widget(Mark(mark, size_hint=(None, None), size=(120, 96)))
        self.add_widget(holder)
        self.add_widget(Label(text=text, font_size="28sp", bold=True, size_hint_y=None, height=44))

    def on_state(self, *_):
        self._tint.rgba = (0.42, 0.50, 0.70, 1) if self.state == "down" else (0.30, 0.36, 0.52, 1)


class SidePopup(GamePopup):
    """Wybór strony (koloru, symbolu) przez gracza, który zaczyna."""
    def __init__(self, board, on_select, on_cancel, **kwargs):
        super().__init__(board.CHOICE_TITLE, size=(680, 460), **kwargs)
        self.info.size_hint_y, self.info.height = None, 50
        self._on_select, self._on_cancel = on_select, on_cancel
        row = BoxLayout(spacing=24)
        for side, text in enumerate(board.CHOICES):
            b = SideButton(board.MARKS[side], text)
            b.bind(on_release=lambda _b, s=side: self.select(s))
            row.add_widget(b)
        self.box.add_widget(row)
        self.button("Anuluj", self.cancel, GREY).height = 76

    def select(self, side):
        self.dismiss()
        self._on_select(side)

    def cancel(self):
        self.dismiss()
        self._on_cancel()


class InfoPopup(GamePopup):
    """Krótki komunikat z przyciskiem OK (np. gra nie jest zainstalowana)."""
    def __init__(self, text, **kwargs):
        super().__init__(text, auto_dismiss=True, **kwargs)
        self.button("OK", self.dismiss, GREEN)


def launch_app(package: str) -> bool:
    """Gra zainstalowana jako osobna aplikacja (kafelek z package w siatce gier). Na tabletach
    z kioskiem jako właścicielem urządzenia pakiet musi być w kiosklock.EXTERNAL_APPS, inaczej
    Android nie wpuści go w trybie kiosku. Wyjście z gry wraca do kiosku."""
    from kivy.utils import platform
    if platform != "android":
        Logger.info(f"Gry: {package} uruchamia się tylko na tablecie")
        return False
    try:
        from jnius import autoclass
        activity = autoclass("org.kivy.android.PythonActivity").mActivity
        intent = activity.getPackageManager().getLaunchIntentForPackage(package)
        if intent is None:
            InfoPopup("Ta gra nie jest zainstalowana\nna tym tablecie").open()
            return False
        Intent = autoclass("android.content.Intent")
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        activity.startActivity(intent)
        Logger.info(f"Gry: uruchomiono {package}")
        return True
    except Exception as e:              # noqa: BLE001
        Logger.warning(f"Gry: nie udało się uruchomić {package}: {e}")
        InfoPopup("Nie udało się uruchomić gry").open()
        return False


# --- gry w aplikacji ------------------------------------------------------------------------------
class GamesHost:
    net = None                          # gra przez sieć (GameNet)
    player_name = ""                    # imię gracza w napisach, np. "Mateusz"
    _popup = None                       # okno wyboru strony albo oczekiwania
    _request = None                     # plansza, której gra została zgłoszona
    _side = None                        # strona wybrana przez pierwszego gracza

    def setup_games(self, center, nick: str):
        """Wołać w build(); center - połączenie z Kiosk Center (kiosk/center.py) albo None."""
        self.player_name = nick
        if center is not None:
            self.net = GameNet(center, nick, self.on_game_event)
            center.on("welcome", lambda *_: self._send_request())
        # Wstecz i Menu przechwycone już przy naciśnięciu (on_key_down), zanim Kivy wyśle
        # on_keyboard - jego domyślna obsługa Wstecz na Androidzie chowa aplikację
        Window.bind(on_key_down=self._games_key, on_keyboard=self._games_key)

    def _show_popup(self, popup):
        self._close_popup()
        self._popup = popup
        if popup is not None:
            popup.open()

    def _close_popup(self):
        popup, self._popup = self._popup, None
        if popup is not None:
            popup.dismiss()

    # --- wybór trybu (przyciski na belce gry) ---------------------------------------------------
    def activate_game_mode(self, board, players: int):
        # przycisk z gry.kv daje WeakProxy planszy (id w kv), a zdarzenia z sieci porównują
        # planszę operatorem "is" - potrzebny prawdziwy widżet
        board = GAMES.get(board.GAME, board)
        if players == NETWORK:
            self.request_game(board)
        elif board.CHOICES:
            self._show_popup(SidePopup(board, lambda side: board.set_mode(players, side),
                                       lambda: None))
        else:
            board.set_mode(players)

    # --- zgłoszenie do gry przez sieć -------------------------------------------------------------
    def request_game(self, board):
        board = GAMES.get(board.GAME, board)
        if self.net is None:
            InfoPopup("Gra przez sieć wymaga połączenia\nz Home Assistant").open()
            return
        self.leave_network_games(keep=board.GAME)
        board.leave_network()
        self._request, self._side = board, None
        self._send_request()

    def _send_request(self):
        """Nowe zgłoszenie albo ponowne po powrocie połączenia z serwerem."""
        if self._request is None or self.net is None:
            return
        if self.net.request(self._request.GAME):
            self._wait("Trwa oczekiwanie na drugiego gracza")
        else:
            self._wait("Łączę z serwerem gier...")
            self.net.wake()

    def _wait(self, text):
        text = f"{TITLES.get(self._request.GAME, '')}\n{text}"
        if isinstance(self._popup, NetworkWaitPopup):
            self._popup.info.text = text
        else:
            self._show_popup(NetworkWaitPopup(text, self.cancel_request))

    def cancel_request(self):
        board, self._request, self._side = self._request, None, None
        self._close_popup()
        if self.net is not None:
            self.net.cancel()
        if board is not None and board.players == NETWORK:
            board.return_to_local_mode()

    def _choose_side(self, side):
        if self._request is None:
            return
        self._side = side
        self.net.choose_side(self._request.GAME, side)
        self._wait("Trwa oczekiwanie na drugiego gracza")

    # --- nawigacja ------------------------------------------------------------------------
    def leave_network_games(self, keep=None):
        """Wyjście z ekranu gry wycofuje jej zgłoszenie i kończy partię sieciową (drugi tablet
        dostaje komunikat)."""
        endgame.close_all()             # okno końca gry nie zostaje na innym ekranie
        if self._request is not None and self._request.GAME != keep:
            self.cancel_request()
        elif self._request is None:
            self._close_popup()         # wybór strony w grze lokalnej
        for key, board in GAMES.items():
            if key != keep and board.players == NETWORK:
                board.return_to_local_mode("Gra przez sieć zakończona")

    def _games_key(self, _window, key, *_args):
        """Przyciski tabletu (Wstecz, Menu) są zablokowane wszędzie, także na ekranie
        startowym - aplikacji nie da się nimi opuścić (tryb kiosku). Do cofania jest
        przycisk Wstecz u góry ekranu, a do wyjścia przytrzymanie przycisku domu."""
        return key in HARDWARE_KEYS

    # --- zdarzenia z sieci (GameNet) ----------------------------------------------------------------
    def on_game_event(self, event: dict):
        kind = event["type"]
        board = GAMES.get(event.get("game") or "")
        if kind == "offline":
            if self._request is not None:
                self._send_request()    # okno "Łączę z serwerem"; po połączeniu zgłosi ponownie
            elif board is not None:
                self._lost(board, "Zerwane połączenie - gra zakończona")
        elif board is None:
            return
        elif kind == "wait" and self._request is board:
            if not event["first"]:
                self._side = None
                self._wait("Drugi gracz wybiera kolor" if board.CHOICES else
                           "Trwa oczekiwanie na drugiego gracza")
            elif not board.CHOICES:
                self.net.choose_side(board.GAME, 0)
            elif self._side is not None:        # wybrana przed zerwaniem połączenia
                self._choose_side(self._side)
            else:
                self._show_popup(SidePopup(board, self._choose_side, self.cancel_request))
        elif kind == "start" and self._request is board:
            self._request = self._side = None
            self._close_popup()
            board.start_network(event["side"], event["first"], event["nick"])
        elif kind == "move" and board.players == NETWORK:
            board.remote_move(event["move"])
        elif kind == "leave":
            self._lost(board, f"{board.peer or 'Drugi gracz'} zakończył grę")

    @staticmethod
    def _lost(board, status):
        if board.players != NETWORK:
            return
        if board.finished:              # wynik zostaje na ekranie; dalej tylko "Nowa gra"
            board.net_ready = False
        else:
            board.return_to_local_mode(status)
