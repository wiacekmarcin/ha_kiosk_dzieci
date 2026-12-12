"""Napis stanu gry z symbolami stron zamiast słów: "Ruch: Mateusz (●)".

W zwykłym napisie (board.status) miejsce symbolu to znak SIGN[strona]; StatusLine rysuje tam
symbol z MARKS gry: ("disc" | "x" | "o" | "line", kolor)."""
import re

from kivy.graphics import Color, Ellipse, Line
from kivy.properties import NumericProperty, ObjectProperty, StringProperty
from kivy.uix.anchorlayout import AnchorLayout
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.widget import Widget

SIGN = ("", "")             # znaki prywatne Unicode - miejsce na symbol strony 0 i 1
TEXT = (0.95, 0.95, 0.98, 1)


class Mark(Widget):
    """Symbol strony: krążek (z jasną obwódką), krzyżyk, kółko albo kreska."""
    def __init__(self, mark, **kwargs):
        self.mark = mark
        super().__init__(**kwargs)
        self.bind(pos=self._draw, size=self._draw)
        self._draw()

    def _draw(self, *_):
        kind, color = self.mark
        r = min(self.width, self.height) * 0.42
        # środek liczony wprost: self.center bywa jeszcze nieodświeżone w czasie zmiany rozmiaru
        cx, cy = self.x + self.width / 2, self.y + self.height / 2
        self.canvas.clear()
        with self.canvas:
            if kind == "disc":
                Color(1, 1, 1, 0.9)
                Ellipse(pos=(cx - r, cy - r), size=(2 * r, 2 * r))
                r *= 0.84
                Color(*color)
                Ellipse(pos=(cx - r, cy - r), size=(2 * r, 2 * r))
                return
            Color(*color)
            w = max(2, r * 0.22)
            if kind == "x":
                d = r * 0.75
                Line(points=[cx - d, cy - d, cx + d, cy + d], width=w, cap="round")
                Line(points=[cx - d, cy + d, cx + d, cy - d], width=w, cap="round")
            elif kind == "o":
                Line(circle=(cx, cy, r * 0.8), width=w)
            else:                       # kreska na całą szerokość
                Line(points=[self.x + 6, cy, self.right - 6, cy], width=max(3, r * 0.3), cap="round")


class StatusLine(AnchorLayout):
    board = ObjectProperty(None, allownone=True)
    marks = ObjectProperty(None, allownone=True)
    text = StringProperty("")
    font_px = NumericProperty("32sp")

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.row = BoxLayout(size_hint=(None, 1))
        self.add_widget(self.row)
        self.bind(text=self._build, marks=self._build, font_px=self._build, width=self._build)
        self._build()

    def on_board(self, *_):
        if self.board:
            self.marks = self.board.MARKS
            self.board.bind(status=lambda _b, value: setattr(self, "text", value))
            self.text = self.board.status

    def _build(self, *_):
        width = self._fill(self.font_px)
        if width > self.width > 150:            # długi napis - mniejszą czcionką
            self._fill(self.font_px * self.width / width * 0.98)

    def _fill(self, font_px):
        self.row.clear_widgets()
        width = 0
        for part in re.split("([" + "".join(SIGN) + "])", self.text):
            if not part:
                continue
            if part in SIGN:
                if not self.marks:
                    continue
                mark = self.marks[SIGN.index(part)]
                size = font_px * (2.6 if mark[0] == "line" else 1.2)
                w = Mark(mark, size_hint=(None, 1), width=size)
            else:
                w = Label(text=part, font_size=font_px, bold=True, color=TEXT,
                          size_hint=(None, 1))
                w.texture_update()
                w.width = w.texture_size[0]
            width += w.width
            self.row.add_widget(w)
        self.row.width = width
        return width
