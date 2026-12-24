"""AICiv — точка входа.

Запуск:  python main.py
Без монитора (для проверки симуляции):  HEADLESS=1 python main.py --ticks 50
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from game.game_config import load_config          # noqa: E402
from game.world import World                      # noqa: E402
from game.entities.instance import EntityInstance # noqa: E402
from game.entities.registry import scan_entities  # noqa: E402
from game.llm_profiles import ProfileCollection   # noqa: E402
from game.intents.basic import AttackIntent, IdleIntent, MoveIntent  # noqa: E402


class Game:
    """Главный класс: окно, камера, ввод,Possession-режим, вызов UI."""

    def __init__(self, cfg=None, entities_dir: Path | None = None,
                 profiles_dir: Path | None = None):
        self.cfg = cfg or load_config()
        data_dir = entities_dir or ROOT / "entities_data"
        self.registry: dict = scan_entities(data_dir)
        # профили ИИ для людей (LLM_profiles/ в корне проекта)
        self.llm_profiles = ProfileCollection(
            profiles_dir or ROOT / "LLM_profiles")

        self.world = World(self.cfg)
        self.camera_col = 0.0
        self.camera_row = 0.0

        # зум: масштаб клетки относительно базового tile_size из конфига
        self.base_tile_size = max(8, int(self.cfg.tile_size))
        self.zoom = 1.0
        self._pressed_keys: set[int] = set()
        self._pygame_mod = None   # ссылка на pygame для опроса зажатых клавиш

        # выбор и possession
        self.selected_tile: tuple[int, int] | None = None
        # цель спавна из меню (по умолчанию — выделенный тайл)
        self._spawn_target_tile: tuple[int, int] | None = None
        # перетаскивание камеры средней кнопкой мыши
        self._drag_active = False
        self._drag_last_px: tuple[int, int] | None = None
        self.possessed_uid: int | None = None
        self.attack_mode = False          # режим выбора цели для одержимого
        self._pending_move: MoveIntent | None = None
        self.last_events: list[str] = []

        self.clock = None
        self.font = None
        self.title_font = None
        self.top_bar = None
        self.spawn_menu = None
        self.inspect_panel = None

    # ------------------------------------------------------------------ utils
    @property
    def tile_size(self) -> int:
        """Текущий размер клетки на экране с учётом зума."""
        return max(8, int(round(self.base_tile_size * self.zoom)))

    ZOOM_MIN = 0.25
    ZOOM_MAX = 3.0

    def _clamp_camera(self) -> None:
        max_col = max(0.0, float(self.cfg.map_cols) - 1)
        max_row = max(0.0, float(self.cfg.map_rows) - 1)
        self.camera_col = max(0.0, min(max_col, self.camera_col))
        self.camera_row = max(0.0, min(max_row, self.camera_row))

    def _zoom_at(self, px: float, py: float, factor: float,
                 screen_w: int, screen_h: int) -> None:
        """Масштабирует карту так, чтобы точка под курсором осталась на месте."""
        ts_old = self.tile_size
        new_zoom = max(self.ZOOM_MIN, min(self.ZOOM_MAX, self.zoom * factor))
        if abs(new_zoom - self.zoom) < 1e-6:
            return
        wx, wy = self._world_rect(screen_w, screen_h)[:2]
        # мировые координаты (в клетках) под курсором до зума
        anchor_col = (px - wx) / ts_old + self.camera_col
        anchor_row = (py - wy) / ts_old + self.camera_row
        self.zoom = new_zoom
        ts_new = self.tile_size
        # сохраняем якорь на том же пикселе экрана
        self.camera_col = anchor_col - (px - wx) / ts_new
        self.camera_row = anchor_row - (py - wy) / ts_new
        self._clamp_camera()

    def _pan_camera(self, dt: float,
                    screen_w: int, screen_h: int) -> None:
        """Плавное движение камеры: удержание WASD/стрелок + край экрана.

        Опирается на self._pressed_keys (из событий KEYDOWN/KEYUP), а не на
        pygame.key.get_pressed(): в SDL2 зажатые клавиши не попадают в очередь
        событий без активации окна (SDL_PumpEvents), поэтому get_pressed()
        может возвращать ложь, даже когда клавиша реально удерживается.
        """
        pygame = self._pygame_mod
        if pygame is None:
            return
        pressed = self._pressed_keys
        # клеток в секунду: экранный темп постоянный, при зуме быстрее
        speed_tiles = 12.0 / max(0.25, self.zoom)
        dx = dy = 0.0
        if pygame.K_LEFT in pressed or pygame.K_a in pressed:
            dx -= 1
        if pygame.K_RIGHT in pressed or pygame.K_d in pressed:
            dx += 1
        if pygame.K_UP in pressed or pygame.K_w in pressed:
            dy -= 1
        if pygame.K_DOWN in pressed or pygame.K_s in pressed:
            dy += 1
        # панорамирование краем области карты (только мышью)
        mx, my = pygame.mouse.get_pos()
        wx, wy, ww, wh = self._world_rect(screen_w, screen_h)
        edge = 14
        in_x = wx <= mx < wx + ww
        in_y = wy <= my < wy + wh
        if dx == 0.0 and in_y:
            # левый край толкаем только если есть куда (иначе камера «залипает»)
            if wx + ww - edge <= mx < wx + ww:
                dx += 1
            elif wx <= mx < wx + edge and self.camera_col > 0:
                dx -= 1
        if dy == 0.0 and in_x:
            if wy + wh - edge <= my < wy + wh:
                dy += 1
            elif wy <= my < wy + edge and self.camera_row > 0:
                dy -= 1
        if dx or dy:
            norm = (dx * dx + dy * dy) ** 0.5
            self.camera_col += dx / norm * speed_tiles * dt
            self.camera_row += dy / norm * speed_tiles * dt
            self._clamp_camera()

    def _drag_camera(self, rel: tuple[int, int]) -> None:
        """Смещение камеры перетаскиванием (зажатое колёсико мыши).

        Двигаем карту за курсором: смещение в пикселях переводится в клетки.
        """
        ts = self.tile_size
        self.camera_col -= rel[0] / ts
        self.camera_row -= rel[1] / ts
        self._clamp_camera()

    def _def_by_id(self, category: str, def_id: str):
        for edef in self.registry.get(category, []):
            if edef.id == def_id:
                return edef
        return None

    def spawn_def(self, edef, col: int, row: int) -> EntityInstance | None:
        if not self.world.is_in_bounds(col, row):
            return None
        inst = EntityInstance.from_def(edef, col, row)
        # люди получают профиль ИИ, выбранный в меню спавна перед созданием
        if "has_llm" in inst.components or getattr(edef, "id", "") == "human":
            prof = self.llm_profiles.selected
            if prof is not None:
                inst.stats["llm"] = prof.as_dict()
                inst.state["llm_profile"] = prof.name
            else:
                print("[llm_profiles] профиль не выбран — human заспавнен "
                      "без LLM-настроек")
        self.world.spawn(inst)
        return inst

    # -------------------------------------------------------- possession API
    # (используется ui.inspect_panel.InspectPanel._on_button)

    def _enter_body(self, uid: int) -> None:
        ent = self.world.find_entity(uid)
        if ent is None or not ent.alive or not ent.has("controllable"):
            return
        self.possessed_uid = uid
        self.attack_mode = False
        self._pending_move = None

    def _exit_body(self) -> None:
        self.possessed_uid = None
        self.attack_mode = False
        self._pending_move = None

    def _start_attack_mode(self) -> None:
        self.attack_mode = not self.attack_mode

    def _player_wait(self) -> None:
        """Одержимый ждёт: немедленный тик с override IdleIntent."""
        if self.possessed_uid is None:
            return
        ent = self.world.find_entity(self.possessed_uid)
        if ent is None:
            self._exit_body()
            return
        intent = IdleIntent(ent.uid, ent.initiative + 10_000)
        self._tick(override_intent=intent, override_uid=ent.uid)

    def _player_attack(self, target_uid: int) -> None:
        """Клик «Атаковать» в панельке: немедленный тик с AttackIntent."""
        if self.possessed_uid is None:
            return
        actor = self.world.find_entity(self.possessed_uid)
        if actor is None:
            self._exit_body()
            return
        intent = AttackIntent(actor.uid, actor.initiative + 10_000, target_uid)
        self.attack_mode = False
        self._tick(override_intent=intent, override_uid=actor.uid)

    def _player_move(self, to_col: int, to_row: int) -> None:
        actor = self.world.find_entity(self.possessed_uid) \
            if self.possessed_uid is not None else None
        if actor is None:
            return
        intent = MoveIntent(actor.uid, actor.initiative + 10_000, to_col, to_row)
        self._tick(override_intent=intent, override_uid=actor.uid)

    # ------------------------------------------------------------------- tick
    def _tick(self, override_intent=None, override_uid=None) -> None:
        self.last_events = self.world.tick(
            override_intent=override_intent, override_uid=override_uid)
        for line in self.last_events:
            print(line)
        if self.possessed_uid is not None:
            ent = self.world.find_entity(self.possessed_uid)
            if ent is None or not ent.alive:
                self._exit_body()

    # ---------------------------------------------------------------- render
    def _world_rect(self, screen_w: int, screen_h: int):
        """Область карты: минус правая панель и нижнее меню спавна."""
        from game.ui.spawn_menu import PANEL_HEIGHT
        panel_w = self.inspect_panel.width if self.inspect_panel else \
            self.cfg.inspect_panel_width
        return 0, 0, max(1, screen_w - panel_w), \
            max(1, screen_h - PANEL_HEIGHT)

    def _screen_to_tile(self, pos, screen_w, screen_h):
        wx, wy, ww, wh = self._world_rect(screen_w, screen_h)
        if not (wx <= pos[0] < wx + ww and wy <= pos[1] < wy + wh):
            return None
        col = int((pos[0] - wx) / self.tile_size + self.camera_col)
        row = int((pos[1] - wy) / self.tile_size + self.camera_row)
        if self.world.is_in_bounds(col, row):
            return col, row
        return None

    def _draw_map(self, screen, pygame) -> None:
        wx, wy, ww, wh = self._world_rect(*screen.get_size())
        ts = self.tile_size
        visible_cols = ww // ts + 2
        visible_rows = wh // ts + 2
        c0 = int(self.camera_col)
        r0 = int(self.camera_row)

        for dc in range(visible_cols):
            for dr in range(visible_rows):
                col, row = c0 + dc, r0 + dr
                if not self.world.is_in_bounds(col, row):
                    continue
                x = wx + int((col - self.camera_col) * ts)
                y = wy + int((row - self.camera_row) * ts)
                color = (self.cfg.tile_color_a if (col + row) % 2
                         else self.cfg.tile_color_b)
                pygame.draw.rect(screen, color, (x, y, ts, ts))
                pygame.draw.rect(screen, self.cfg.grid_color,
                                 (x, y, ts, ts), 1)

                if self.selected_tile == (col, row):
                    pygame.draw.rect(screen, self.cfg.selected_outline_color,
                                     (x, y, ts, ts),
                                     self.cfg.selected_outline_width)

                for ent in self.world.entities_at(col, row):
                    cat_color = self.cfg.category_colors.get(
                        ent.category, (150, 150, 150))
                    pad = 8
                    body = pygame.Rect(x + pad, y + pad,
                                       ts - pad * 2, ts - pad * 2)
                    pygame.draw.rect(screen, cat_color, body,
                                     border_radius=6)
                    if ent.uid == self.possessed_uid:
                        pygame.draw.rect(screen, (255, 255, 255), body, 2,
                                         border_radius=6)
                    # hp-bar над существом
                    if ent.max_hp > 0 and ent.hp < ent.max_hp:
                        frac = ent.hp / ent.max_hp
                        bar = pygame.Rect(body.left, y + 3, body.width, 4)
                        pygame.draw.rect(screen, (40, 0, 0), bar)
                        pygame.draw.rect(screen, (200, 60, 60),
                                         (bar.x, bar.y,
                                          int(bar.width * frac), bar.height))
                    label = self.font.render(ent.def_id[:3], True,
                                             (15, 15, 15))
                    screen.blit(label, (body.centerx - label.get_width() // 2,
                                        body.centery - label.get_height() // 2))

    def _draw_log(self, screen, pygame) -> None:
        """Мини-лог последних событий тика поверх карты слева сверху."""
        wx, wy = self._world_rect(*screen.get_size())[:2]
        y = wy + 70
        # индикатор масштаба камеры
        if abs(self.zoom - 1.0) > 1e-3:
            zoom_txt = self.font.render(f"zoom x{self.zoom:.2f}", True,
                                        (180, 200, 220))
            screen.blit(zoom_txt, (wx + 6, wy + 46))
        for line in self.last_events[-8:]:
            surf = self.font.render(line.strip(), True, (230, 230, 200))
            bg = pygame.Rect(surf.get_rect(topleft=(wx + 6, y)))
            bg.inflate_ip(8, 4)
            s = pygame.Surface(bg.size, pygame.SRCALPHA)
            s.fill((0, 0, 0, 140))
            screen.blit(s, bg.topleft)
            screen.blit(surf, (bg.x + 4, bg.y + 2))
            y += surf.get_height() + 2

    # ------------------------------------------------------------ pygame run
    def run_pygame(self) -> None:
        from game.ui import pygame_shim as pygame
        if not pygame.HAS_PYGAME:
            print("pygame не установлен: pip install -r requirements.txt")
            sys.exit(1)

        pygame.init()
        self._pygame_mod = pygame
        screen = pygame.display.set_mode(
            (self.cfg.window_width, self.cfg.window_height))
        pygame.display.set_caption("AICiv MVP")
        self.clock = pygame.time.Clock()
        self.font = pygame.font.SysFont("consolas", 14)
        self.title_font = pygame.font.SysFont("consolas", 18, bold=True)

        from game.ui.top_bar import TopBar
        from game.ui.spawn_menu import SpawnMenu
        from game.ui.inspect_panel import InspectPanel
        self.top_bar = TopBar(self.font)
        self.spawn_menu = SpawnMenu(self.registry, self.font, self.cfg,
                                    on_spawn=self._spawn_from_menu,
                                    profiles=self.llm_profiles)
        self.inspect_panel = InspectPanel(self.cfg, self.font, self.game_ref())

        acc = 0.0
        running = True
        while running:
            dt = self.clock.tick(self.cfg.fps) / 1000.0
            sw, sh = screen.get_size()
            self.top_bar.layout(sw, sh)
            self.inspect_panel.layout(sw, sh)
            self.spawn_menu.layout(sw, sh, right_inset=self.inspect_panel.width)

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                    continue

                if self.top_bar.handle_event(event):
                    continue
                if self.inspect_panel.handle_event(event):
                    self._refresh_panel()
                    continue

                # перетаскивание камеры зажатой средней кнопкой (колёсико)
                if event.type == pygame.MOUSEBUTTONDOWN and event.button == 2:
                    self._drag_active = True
                    self._drag_last_px = event.pos
                    continue
                if event.type == pygame.MOUSEBUTTONUP and event.button == 2:
                    self._drag_active = False
                    self._drag_last_px = None
                    continue
                if self._drag_active:
                    if event.type == pygame.MOUSEMOTION:
                        # смещение в пикселях (учитывает «телепорт» курсора
                        # при упоре в границу окна)
                        last = self._drag_last_px or event.pos
                        self._drag_camera((event.pos[0] - last[0],
                                           event.pos[1] - last[1]))
                        self._drag_last_px = event.pos
                        continue
                    if event.type == pygame.MOUSEBUTTONDOWN and \
                            event.button in (4, 5):
                        pass  # зум во время перетаскивания всё равно полезен
                    elif event.type not in (pygame.KEYDOWN, pygame.KEYUP):
                        continue  # во время драга игнорируем клики по карте

                # колесо мыши: приближение/отдаление к точке под курсором.
                # Обрабатываем до spawn-меню, чтобы зум работал и над картой,
                # и над панелью сундуков (скролл списка слотов сохранён).
                if event.type == pygame.MOUSEBUTTONDOWN and \
                        event.button in (4, 5):
                    sw_now, sh_now = screen.get_size()
                    factor = 1.12 if event.button == 4 else 1 / 1.12
                    self._zoom_at(event.pos[0], event.pos[1], factor,
                                  sw_now, sh_now)
                    if self.spawn_menu.contains_point(event.pos):
                        self.spawn_menu.handle_event(event)
                    continue

                if event.type in (pygame.MOUSEBUTTONDOWN,
                                  pygame.MOUSEMOTION) \
                        and self.spawn_menu.contains_point(event.pos):
                    self.spawn_menu.handle_event(event)
                    continue

                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        if self.possessed_uid is not None:
                            self._exit_body()
                        else:
                            running = False
                    elif event.key in (pygame.K_LEFT, pygame.K_a,
                                       pygame.K_RIGHT, pygame.K_d,
                                       pygame.K_UP, pygame.K_w,
                                       pygame.K_DOWN, pygame.K_s):
                        self._pressed_keys.add(event.key)
                    elif event.key == pygame.K_SPACE:
                        self._tick()
                    elif event.key in (pygame.K_EQUALS, pygame.K_PLUS):
                        self._zoom_at(sw // 2, sh // 2, 1.15, sw, sh)
                    elif event.key == pygame.K_MINUS:
                        self._zoom_at(sw // 2, sh // 2, 1 / 1.15, sw, sh)
                    elif event.key == pygame.K_0:
                        self.zoom = 1.0
                        self._clamp_camera()

                elif event.type == pygame.KEYUP:
                    self._pressed_keys.discard(event.key)

                elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    tile = self._screen_to_tile(event.pos, sw, sh)
                    if tile is not None:
                        self._on_map_click(tile)
                        # клик по карте обновляет цель спавна из меню
                        self._spawn_target_tile = tile

            # плавное движение камеры (удержание WASD/стрелок, край экрана)
            if self._pressed_keys:
                self._pan_camera(dt, sw, sh)
            # авто-режим
            if self.top_bar.mode == "auto":
                acc += dt
                if acc >= self.top_bar.interval:
                    acc = 0.0
                    self._tick()

            screen.fill(self.cfg.bg_color)
            self._draw_map(screen, pygame)
            self._draw_log(screen, pygame)
            self.top_bar.draw(screen, self.cfg)
            self.spawn_menu.draw(screen)
            self.inspect_panel.draw(screen)
            pygame.display.flip()

            self._refresh_panel()

        pygame.quit()

    def _spawn_from_menu(self, edef) -> None:
        """Спавн выбранной сущности в выделенный тайл.

        Приоритет: явно заданная цель спавна -> выделенный мышью тайл;
        если ничего не выделено — клетка одержимого, иначе центр камеры.
        """
        col = row = None
        target = self._spawn_target_tile or self.selected_tile
        if target is not None and self.world.is_in_bounds(*target):
            col, row = target
        elif self.possessed_uid is not None:
            ent = self.world.find_entity(self.possessed_uid)
            if ent is not None:
                col, row = ent.col, ent.row
        if col is None:
            # резервный вариант: видимый центр области карты
            sw, sh = (self.cfg.window_width, self.cfg.window_height)
            wx, wy, ww, wh = self._world_rect(sw, sh)
            col = int((wx + ww // 2) / self.tile_size + self.camera_col)
            row = int((wy + wh // 2) / self.tile_size + self.camera_row)
            col = max(0, min(self.cfg.map_cols - 1, col))
            row = max(0, min(self.cfg.map_rows - 1, row))
        self.spawn_def(edef, col, row)

    def game_ref(self):
        """inspect_panel ожидает объект с миром и possession-методами."""
        return self

    def _on_map_click(self, tile: tuple[int, int]) -> None:
        self.selected_tile = tile
        ents = self.world.entities_at(*tile)
        self.inspect_panel.set_current(tile, list(ents))

        # вселённый игрок двигается кликом по карте
        if self.possessed_uid is not None and not self.attack_mode:
            possessed = self.world.find_entity(self.possessed_uid)
            if possessed is not None and tile != (possessed.col, possessed.row):
                dx = abs(tile[0] - possessed.col)
                dy = abs(tile[1] - possessed.row)
                if max(dx, dy) == 1:
                    self._player_move(*tile)

    def _refresh_panel(self) -> None:
        if self.inspect_panel is None:
            return
        if self.selected_tile is not None:
            ents = self.world.entities_at(*self.selected_tile)
            self.inspect_panel.set_current(self.selected_tile, list(ents))
        else:
            self.inspect_panel.set_current(None, [])

    # ------------------------------------------------------------- headless
    def run_headless(self, ticks: int = 20) -> None:
        print(f"[headless] {len(self.registry)} категорий, "
              f"{sum(len(v) for v in self.registry.values())} определений")
        mobs = self.registry.get("mobs", [])
        objs = self.registry.get("objects", [])
        center = self.cfg.map_cols // 2, self.cfg.map_rows // 2
        # в headless нет UI-выбора: берём первый профиль для людей
        if self.llm_profiles.selected is None and len(self.llm_profiles):
            self.llm_profiles.select(0)
        spawned = 0
        if mobs:
            self.spawn_def(mobs[0], center[0] - 1, center[1])
            spawned += 1
        if len(mobs) > 1:
            self.spawn_def(mobs[1], center[0] + 1, center[1])
            spawned += 1
        if objs:
            self.spawn_def(objs[0], center[0], center[1] + 2)
            spawned += 1
        print(f"[headless] spawned {spawned} entities at {center}")
        for _ in range(ticks):
            if not self.world.uid_to_entity:
                print("[headless] world empty, stop early")
                break
            self._tick()
        print(f"[headless] done after {self.world.tick_num - 1} ticks, "
              f"{len(self.world.uid_to_entity)} entities alive")


def main() -> None:
    import argparse
    import os
    parser = argparse.ArgumentParser(description="AICiv MVP")
    parser.add_argument("--ticks", type=int, default=0,
                        help="headless-прогон N тиков без окна")
    args = parser.parse_args()

    cfg = load_config(ROOT / "config.txt")
    game = Game(cfg)

    if args.ticks > 0 or os.environ.get("HEADLESS") == "1":
        game.run_headless(max(1, args.ticks or 20))
    else:
        game.run_pygame()


if __name__ == "__main__":
    main()
