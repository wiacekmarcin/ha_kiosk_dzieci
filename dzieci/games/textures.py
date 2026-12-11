"""Napisy rysowane na kanwie gier (cyfry w Sudoku i Przesuwance, znak zapytania w Memory).
Tekstura napisu liczona raz i trzymana w pamięci podręcznej (po zmianie rozmiaru planszy
powstają nowe - pamięć czyszczona po MAX_CACHE wpisach)."""
from kivy.core.text import Label as CoreLabel
from kivy.graphics import Color, Rectangle

MAX_CACHE = 400
_cache = {}


def texture(text: str, size: float, color=(0.10, 0.10, 0.12, 1), bold: bool = True):
    key = (text, int(size), tuple(color), bold)
    tex = _cache.get(key)
    if tex is None:
        if len(_cache) > MAX_CACHE:
            _cache.clear()
        label = CoreLabel(text=text, font_size=max(int(size), 6), bold=bold, color=color)
        label.refresh()
        tex = label.texture
        _cache[key] = tex
    return tex


def draw_text(text: str, cx: float, cy: float, size: float, color=(0.10, 0.10, 0.12, 1),
              bold: bool = True):
    """Napis wyśrodkowany w punkcie (cx, cy); wołać wewnątrz `with canvas:`."""
    tex = texture(text, size, color, bold)
    Color(1, 1, 1, 1)
    Rectangle(texture=tex, pos=(cx - tex.width / 2, cy - tex.height / 2), size=tex.size)
