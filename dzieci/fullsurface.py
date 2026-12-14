"""Stały rozmiar powierzchni rysowania: cały ekran tabletu.

Po powrocie z gry z osobnego APK (np. Open Surge) Android na chwilę układa okno kiosku pod
paskiem stanu (1280x776). Sterownik grafiki Galaxy Tab 3 zostawia bufor w tym rozmiarze także
wtedy, gdy okno wraca do 1280x800 - obraz jest wtedy przesunięty o 24 px w górę, a na dole
widać czarny pasek. Stały rozmiar (SurfaceHolder.setFixedSize) sprawia, że bufor ma zawsze
wymiary ekranu, niezależnie od chwilowego układu okna.
"""
from kivy.logger import Logger

CONTENT_ID = 0x01020002         # android.R.id.content


def fix_size():
    """Wołać raz po starcie aplikacji na Androidzie."""
    from android.runnable import run_on_ui_thread
    from jnius import autoclass, cast

    @run_on_ui_thread
    def work():
        try:
            activity = autoclass("org.kivy.android.PythonActivity").mActivity
            size = autoclass("android.graphics.Point")()
            activity.getWindowManager().getDefaultDisplay().getRealSize(size)
            # układ SDL: content -> RelativeLayout -> SDLSurface
            content = cast("android.view.ViewGroup", activity.findViewById(CONTENT_ID))
            layout = cast("android.view.ViewGroup", content.getChildAt(0))
            surface = cast("android.view.SurfaceView", layout.getChildAt(0))
            surface.getHolder().setFixedSize(size.x, size.y)
            Logger.info(f"Ekran: stały rozmiar powierzchni {size.x}x{size.y}")
        except Exception as e:          # noqa: BLE001 - bez tego kiosk działa, tylko z usterką obrazu
            Logger.warning(f"Ekran: stały rozmiar powierzchni: {e}")
    work()
