import pygame


class InspectPanel:
    TITLE_HEIGHT = 36
    PADDING = 12
    ROW_H = 22

    def __init__(self, cfg, font, game):
        self.cfg = cfg
        self.font = font
        self.game = game
        self.title_font = pygame.font.SysFont("consolas", 16, bold=True)

        self.width = cfg.inspect_panel_width
        self.min_width = cfg.inspect_panel_min_width

        self.rect = pygame.Rect(0, 0, 0, 0)
        self.resizer_rect = pygame.Rect(0, 0, 0, 0)
        self.scroll_offset = 0

        self.dragging_resizer = False
        self._drag_start_x = 0
        self._drag_start_width = 0

        self.current_tile = None
        self.current_entities = []

        # action buttons, filled in draw, used in handle_event
        self._buttons: list[tuple[str, int | None, pygame.Rect]] = []
        # (action_kind, uid_or_None, rect)
        # action_kind: "enter_body" | "attack_target"
        #              "poss_wait" | "poss_attack" | "poss_exit"

    def layout(self, screen_w, screen_h):
        max_w = max(self.min_width, screen_w - 200)
        self.width = max(self.min_width, min(self.width, max_w))
        self.rect = pygame.Rect(screen_w - self.width, 0, self.width, screen_h)
        self.resizer_rect = pygame.Rect(self.rect.left - 3, 0, 6, screen_h)

    def set_current(self, tile, entities):
        self.current_tile = tile
        self.current_entities = entities or []

    def contains_point(self, pos) -> bool:
        return self.rect.collidepoint(pos) or self.resizer_rect.collidepoint(pos)

    def handle_event(self, event) -> bool:
        if event.type == pygame.MOUSEBUTTONDOWN:
            if event.button == 1:
                if self.resizer_rect.collidepoint(event.pos):
                    self.dragging_resizer = True
                    self._drag_start_x = event.pos[0]
                    self._drag_start_width = self.width
                    return True
                # click on any registered button
                for kind, uid, rect in self._buttons:
                    if rect.collidepoint(event.pos):
                        self._on_button(kind, uid)
                        return True
                return self.rect.collidepoint(event.pos)
            if event.button in (4, 5) and self.rect.collidepoint(event.pos):
                delta = 30 if event.button == 4 else -30
                self.scroll_offset = max(0, self.scroll_offset - delta)
                return True
            return self.rect.collidepoint(event.pos)

        if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            if self.dragging_resizer:
                self.dragging_resizer = False
                return True

        if event.type == pygame.MOUSEMOTION:
            if self.dragging_resizer:
                dx = event.pos[0] - self._drag_start_x
                self.width = self._drag_start_width - dx
                return True

        return False

    def _on_button(self, kind: str, uid: int | None):
        g = self.game
        if kind == "enter_body" and uid is not None:
            g._enter_body(uid)
        elif kind == "attack_target" and uid is not None:
            g._player_attack(uid)
        elif kind == "poss_wait":
            g._player_wait()
        elif kind == "poss_attack":
            g._start_attack_mode()
        elif kind == "poss_exit":
            g._exit_body()

    # ---------- drawing ----------

    def _small_button(self, screen, rect, label, bg, fg):
        pygame.draw.rect(screen, bg, rect, border_radius=4)
        surf = self.font.render(label, True, fg)
        screen.blit(surf, (
            rect.centerx - surf.get_width() // 2,
            rect.centery - surf.get_height() // 2,
        ))

    def draw(self, screen):
        self._buttons.clear()

        pygame.draw.rect(screen, self.cfg.panel_bg_color, self.rect)
        pygame.draw.rect(screen, self.cfg.panel_border_color,
                         self.resizer_rect, border_radius=2)

        title = self.title_font.render("ОБЗОРНАЯ ПАНЕЛЬ", True,
                                       self.cfg.panel_title_color)
        screen.blit(title, (self.rect.x + self.PADDING, 10))
        pygame.draw.line(screen, self.cfg.panel_border_color,
                         (self.rect.left, self.TITLE_HEIGHT),
                         (self.rect.right, self.TITLE_HEIGHT), 1)

        clip = pygame.Rect(
            self.rect.left,
            self.TITLE_HEIGHT + 1,
            self.rect.width,
            self.rect.height - self.TITLE_HEIGHT - 1,
        )
        old_clip = screen.get_clip()
        screen.set_clip(clip)

        x = self.rect.left + self.PADDING
        y = self.TITLE_HEIGHT + 10 - self.scroll_offset

        # ---- possessed card ----
        possessed = (self.game.world.find_entity(self.game.possessed_uid)
                     if self.game.possessed_uid is not None else None)
        if possessed is not None:
            screen.blit(self.font.render(
                f"Вы в теле: {possessed.def_id}#{possessed.uid}",
                True, self.cfg.panel_title_color), (x, y))
            y += self.ROW_H

            hp_frac = possessed.hp / max(1, possessed.max_hp)
            screen.blit(self.font.render(
                f"HP: {possessed.hp}/{possessed.max_hp}",
                True, self.cfg.panel_text_color), (x, y))
            y += 16
            bar_w = self.rect.width - self.PADDING * 2
            pygame.draw.rect(screen, (40, 0, 0), (x, y, bar_w, 8))
            pygame.draw.rect(screen, (200, 60, 60),
                             (x, y, int(bar_w * hp_frac), 8))
            y += 14

            if possessed.has("hunger"):
                hunger_frac = possessed.hunger / max(1, possessed.hunger_max)
                screen.blit(self.font.render(
                    f"Голод: {possessed.hunger}/{possessed.hunger_max}",
                    True, self.cfg.panel_text_color), (x, y))
                y += 16
                pygame.draw.rect(screen, (40, 30, 0), (x, y, bar_w, 8))
                pygame.draw.rect(screen, (200, 180, 60),
                                 (x, y, int(bar_w * hunger_frac), 8))
                y += 14

            # buttons row
            by = y + 4
            bw, bh, gap = 78, 22, 6
            bx = x

            wait_rect = pygame.Rect(bx, by, bw, bh)
            self._small_button(screen, wait_rect, "Ждать",
                               self.cfg.slot_color,
                               self.cfg.panel_text_color)
            self._buttons.append(("poss_wait", None, wait_rect))
            bx += bw + gap

            atk_rect = pygame.Rect(bx, by, bw, bh)
            atk_color = ((120, 80, 60) if self.game.attack_mode
                         else self.cfg.slot_color)
            self._small_button(screen, atk_rect, "Атака",
                               atk_color, self.cfg.panel_text_color)
            self._buttons.append(("poss_attack", None, atk_rect))
            bx += bw + gap

            exit_rect = pygame.Rect(bx, by, bw, bh)
            self._small_button(screen, exit_rect, "Выйти",
                               (120, 60, 60), self.cfg.panel_text_color)
            self._buttons.append(("poss_exit", None, exit_rect))
            y += bh + 12

            pygame.draw.line(screen, self.cfg.panel_border_color,
                             (x, y), (self.rect.right - self.PADDING, y), 1)
            y += 8

        # ---- attack mode banner ----
        if self.game.attack_mode:
            screen.blit(self.font.render(
                "Выберите цель: клик «Атаковать» у сущности",
                True, (255, 200, 120)), (x, y))
            y += self.ROW_H

        # ---- world tile section ----
        if self.current_tile is None:
            screen.set_clip(old_clip)
            return

        col, row = self.current_tile
        screen.blit(self.font.render(
            f"Тайл: ({col}, {row})", True,
            self.cfg.panel_text_color), (x, y))
        y += self.ROW_H + 4

        screen.blit(self.font.render(
            f"Объекты ({len(self.current_entities)}):",
            True, self.cfg.panel_text_color), (x, y))
        y += self.ROW_H

        if not self.current_entities:
            screen.blit(self.font.render("—", True,
                                         self.cfg.panel_text_dim_color),
                        (x + 8, y))
            y += self.ROW_H

        for inst in self.current_entities:
            c = self.cfg.category_colors.get(inst.category, (150, 150, 150))
            pygame.draw.rect(screen, c, (x + 4, y + 6, 10, 10), border_radius=2)

            hp_suffix = ""
            if inst.max_hp > 0:
                hp_suffix = f" [{inst.hp}/{inst.max_hp}]"
            screen.blit(self.font.render(
                f"{inst.category}/{inst.def_id}#{inst.uid}{hp_suffix}",
                True, self.cfg.panel_text_color), (x + 20, y))

            # buttons
            bw, bh = 92, 18
            right_edge = self.rect.right - self.PADDING

            # "Вселиться" — если controllable, не possessed, не в attack_mode
            if (inst.has("controllable")
                    and inst.uid != self.game.possessed_uid
                    and not self.game.attack_mode):
                r = pygame.Rect(right_edge - bw, y + 2, bw, bh)
                self._small_button(screen, r, "Вселиться",
                                   (80, 100, 140),
                                   self.cfg.panel_text_color)
                self._buttons.append(("enter_body", inst.uid, r))
                right_edge -= bw + 4

            # "Атаковать" — если attack_mode и это не наш possessed
            if (self.game.attack_mode
                    and inst.uid != self.game.possessed_uid):
                r = pygame.Rect(right_edge - bw, y + 2, bw, bh)
                self._small_button(screen, r, "Атаковать",
                                   (140, 80, 60),
                                   self.cfg.panel_text_color)
                self._buttons.append(("attack_target", inst.uid, r))

            y += 22

        screen.set_clip(old_clip)