"""Тонкая обёртка над pygame.

Позволяет модулям UI импортироваться даже без установленного pygame
(например, для headless-тестов симуляции). Реальный pygame подключается,
если он доступен; иначе бросается понятная ошибка при запуске игры.
"""

try:
    import pygame as _real_pygame  # noqa: F401
    from pygame import *  # noqa: F401,F403
    from pygame import (  # noqa: F401
        Rect, Surface, Color, event, font, mouse, image, display,
        KEYDOWN, KEYUP, QUIT, MOUSEBUTTONDOWN, MOUSEBUTTONUP, MOUSEMOTION,
        K_ESCAPE, K_SPACE, K_RETURN, K_LEFT, K_RIGHT, K_UP, K_DOWN,
        K_w, K_a, K_s, K_d, K_TAB,
    )

    init = _real_pygame.init
    quit = _real_pygame.quit
    get_error = _real_pygame.get_error
    time = _real_pygame.time
    draw = _real_pygame.draw
    mixer = _real_pygame.mixer
    HAS_PYGAME = True
except ImportError:  # pragma: no cover - окружение без pygame
    HAS_PYGAME = False

    def _missing(*args, **kwargs):
        raise RuntimeError(
            "pygame is not installed. Run `pip install -r requirements.txt` "
            "to launch the game."
        )

    class _Stub:
        """Заглушка: позволяет классам UI объявить атрибуты/аннотации."""

        def __getattr__(self, name):
            return _missing

    Rect = _Stub()
    Surface = _Stub()
    Color = _Stub()
    event = _Stub()
    font = _Stub()
    mouse = _Stub()
    display = _Stub()
    draw = _Stub()
    time = _Stub()
    init = quit = get_error = _missing
    KEYDOWN = KEYUP = QUIT = -1
    MOUSEBUTTONDOWN = MOUSEBUTTONUP = MOUSEMOTION = -2
    K_ESCAPE = K_SPACE = K_RETURN = -3
    K_LEFT = K_RIGHT = K_UP = K_DOWN = -4
    K_w = K_a = K_s = K_d = K_TAB = -5
