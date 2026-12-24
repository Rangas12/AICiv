from . import pygame_shim as pygame


PANEL_HEIGHT = 170
TAB_HEIGHT = 34
SLOT_SIZE = 110
SLOT_GAP = 8
SLOT_PADDING = 12

# выпадающий список профилей ИИ (для мобов типа human / has_llm)
HUMAN_DEF_IDS = {"human"}          # id определений-людей
PROFILE_BTN_W = 190
PROFILE_ITEM_H = 26


def _is_human_def(edef) -> bool:
    return (getattr(edef, "id", "") in HUMAN_DEF_IDS
            or "has_llm" in getattr(edef, "components", ()))


class SpawnMenu:
    def __init__(self, registry: dict, font: pygame.font.Font, cfg,
                 on_spawn=None, profiles=None):
        self.registry = registry
        self.font = font
        self.cfg = cfg
        self.on_spawn = on_spawn  # callable(edef) -> None
        # game.llm_profiles.ProfileCollection | None
        self.profiles = profiles
        self.categories = list(registry.keys())
        self.active_category = self.categories[0] if self.categories else None
        self.selected_def = None
        self.scroll_offset = 0

        self.panel_rect = pygame.Rect(0, 0, 0, 0)
        self.tab_rects: list[tuple[str, pygame.Rect]] = []
        self.slot_rects: list[tuple[object, pygame.Rect]] = []

        # кнопка «Заспавнить» в правом верхнем углу панели
        self.spawn_rect = pygame.Rect(0, 0, 0, 0)

        # --- выпадающее меню LLM-профилей ---
        self.profile_open = False
        self.profile_btn_rect = pygame.Rect(0, 0, 0, 0)
        self.profile_item_rects: list[tuple[int, pygame.Rect]] = []

    def layout(self, screen_w: int, screen_h: int, right_inset: int = 0) -> None:
        w = max(200, screen_w - right_inset)
        self.panel_rect = pygame.Rect(0, screen_h - PANEL_HEIGHT, w, PANEL_HEIGHT)
        self.spawn_rect = pygame.Rect(
            self.panel_rect.right - SLOT_SIZE, self.panel_rect.top + 6,
            SLOT_SIZE - 8, TAB_HEIGHT - 6)

        # кнопка выбора LLM-профиля — слева от кнопки «Спаун»
        self.profile_btn_rect = pygame.Rect(
            self.spawn_rect.left - PROFILE_BTN_W - 8, self.panel_rect.top + 6,
            PROFILE_BTN_W, TAB_HEIGHT - 6)

        self.tab_rects = []
        x = 8
        y = self.panel_rect.top + 6
        for cat in self.categories:
            label_w = self.font.size(cat)[0] + 24
            rect = pygame.Rect(x, y, label_w, TAB_HEIGHT - 6)
            self.tab_rects.append((cat, rect))
            x += label_w + 6

        self.slot_rects = []
        if self.active_category:
            entities = self.registry[self.active_category]
            slot_y = self.panel_rect.top + TAB_HEIGHT + 10
            x = SLOT_PADDING - self.scroll_offset
            for edef in entities:
                self.slot_rects.append(
                    (edef, pygame.Rect(x, slot_y, SLOT_SIZE, SLOT_SIZE))
                )
                x += SLOT_SIZE + SLOT_GAP

        # список профилей пересобираем каждый кадр (он рисуется над панелью)
        self._layout_profile_items()

    def contains_point(self, pos) -> bool:
        if self.panel_rect.collidepoint(pos):
            return True
        # раскрытый выпадающий список выходит над панелью
        return (self.profile_open
                and self._profile_dropdown_rect().collidepoint(pos))

    def _profile_dropdown_rect(self) -> pygame.Rect:
        n = len(self.profiles) if self.profiles else 0
        h = max(1, n) * PROFILE_ITEM_H + 8
        btn = self.profile_btn_rect
        return pygame.Rect(btn.left, btn.top - h, btn.width, h)

    def _layout_profile_items(self) -> None:
        self.profile_item_rects = []
        if not self.profile_open or not self.profiles:
            return
        dd = self._profile_dropdown_rect()
        y = dd.top + 4
        for i in range(len(self.profiles)):
            self.profile_item_rects.append(
                (i, pygame.Rect(dd.left + 4, y, dd.width - 8,
                                PROFILE_ITEM_H - 2)))
            y += PROFILE_ITEM_H

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            # 1) клик по раскрытому списку профилей
            if self.profile_open:
                self._layout_profile_items()
                for idx, rect in self.profile_item_rects:
                    if rect.collidepoint(event.pos):
                        if self.profiles is not None:
                            self.profiles.select(idx)
                        self.profile_open = False
                        return
                # клик мимо списка — закрываем (и не пробиваем дальше,
                # если попали в саму область дропдауна)
                outside = not self._profile_dropdown_rect().collidepoint(
                    event.pos)
                self.profile_open = False
                if not outside:
                    return
            # 2) кнопка выбора профиля
            if self.profile_btn_rect.collidepoint(event.pos):
                if self.profiles is not None and len(self.profiles):
                    self.profile_open = True
                return
        if event.type != pygame.MOUSEBUTTONDOWN:
            return
        if event.button == 1:
            if (self.spawn_rect.collidepoint(event.pos)
                    and self.selected_def is not None
                    and self.on_spawn is not None):
                self.on_spawn(self.selected_def)
                return
            for cat, rect in self.tab_rects:
                if rect.collidepoint(event.pos):
                    if cat != self.active_category:
                        self.active_category = cat
                        self.scroll_offset = 0
                        self.selected_def = None
                    return
            for edef, rect in self.slot_rects:
                if rect.collidepoint(event.pos):
                    if (self.selected_def is not None
                            and self.selected_def.id == edef.id
                            and self.selected_def.category == edef.category):
                        self.selected_def = None
                    else:
                        self.selected_def = edef
                    return
        elif event.button in (4, 5):
            max_scroll = self._max_scroll()
            delta = 40
            self.scroll_offset -= delta if event.button == 4 else -delta
            self.scroll_offset = max(0, min(self.scroll_offset, max_scroll))

    def _max_scroll(self) -> int:
        if not self.active_category:
            return 0
        n = len(self.registry[self.active_category])
        total_w = n * (SLOT_SIZE + SLOT_GAP) - SLOT_GAP + SLOT_PADDING * 2
        return max(0, total_w - self.panel_rect.width)

    def draw(self, screen: pygame.Surface) -> None:
        pygame.draw.rect(screen, self.cfg.panel_bg_color, self.panel_rect)
        pygame.draw.line(screen, self.cfg.panel_border_color,
                         (self.panel_rect.left, self.panel_rect.top),
                         (self.panel_rect.right, self.panel_rect.top), 1)

        for cat, rect in self.tab_rects:
            active = cat == self.active_category
            pygame.draw.rect(
                screen,
                self.cfg.tab_active_color if active else self.cfg.tab_color,
                rect, border_radius=4,
            )
            screen.blit(self.font.render(cat, True, self.cfg.panel_text_color),
                        (rect.x + 12, rect.y + 6))

        old_clip = screen.get_clip()
        screen.set_clip(pygame.Rect(
            self.panel_rect.left,
            self.panel_rect.top + TAB_HEIGHT,
            self.panel_rect.width,
            self.panel_rect.height - TAB_HEIGHT,
        ))
        mouse = pygame.mouse.get_pos()
        for edef, rect in self.slot_rects:
            selected = (self.selected_def is not None
                        and self.selected_def.id == edef.id
                        and self.selected_def.category == edef.category)
            hover = rect.collidepoint(mouse)
            color = (self.cfg.slot_selected_color if selected
                     else self.cfg.slot_hover_color if hover
                     else self.cfg.slot_color)
            pygame.draw.rect(screen, color, rect, border_radius=6)
            border = self.cfg.category_colors.get(edef.category, (100, 100, 100))
            pygame.draw.rect(screen, border, rect, 2, border_radius=6)

            screen.blit(self.font.render(edef.display_name, True,
                                         self.cfg.panel_text_color),
                        (rect.x + 6, rect.y + 6))

            comp_surf = self.font.render(", ".join(edef.components), True,
                                         self.cfg.panel_text_dim_color)
            if comp_surf.get_width() > rect.width - 8:
                comp_surf = comp_surf.subsurface(
                    (0, 0, rect.width - 8, comp_surf.get_height()))
            screen.blit(comp_surf, (rect.x + 6,
                                    rect.bottom - comp_surf.get_height() - 6))
        screen.set_clip(old_clip)

        # кнопка «Заспавнить»
        enabled = self.selected_def is not None
        bg = (self.cfg.slot_selected_color if enabled
              else self.cfg.tab_color)
        pygame.draw.rect(screen, bg, self.spawn_rect, border_radius=4)
        label = "Спаун" if enabled else "Выберите"
        surf = self.font.render(label, True, self.cfg.panel_text_color)
        screen.blit(surf, (
            self.spawn_rect.centerx - surf.get_width() // 2,
            self.spawn_rect.centery - surf.get_height() // 2,
        ))

        self._draw_profile_button(screen)
        if self.profile_open:
            self._draw_profile_dropdown(screen)

    # ------------------------------------------------------ LLM-профили UI
    def _draw_profile_button(self, screen: pygame.Surface) -> None:
        rect = self.profile_btn_rect
        selected = self.profiles.selected if self.profiles else None
        hover = rect.collidepoint(pygame.mouse.get_pos())
        base = getattr(self.cfg, "slot_color", (55, 60, 72))
        pygame.draw.rect(
            screen,
            getattr(self.cfg, "slot_hover_color", base) if hover else base,
            rect, border_radius=4)
        accent = getattr(self.cfg, "panel_border_color", (60, 65, 75))
        pygame.draw.rect(screen, accent, rect, 1, border_radius=4)

        text_color = getattr(self.cfg, "panel_text_color", (220, 225, 230))
        dim_color = getattr(self.cfg, "panel_text_dim_color", (150, 160, 170))
        if selected is not None:
            label = f"AI: {selected.name}"
        elif self.profiles is not None and len(self.profiles):
            label = "AI профиль: не выбран"
        else:
            label = "AI профили: нет"
        surf = self.font.render(label, True,
                                text_color if selected else dim_color)
        max_w = rect.width - 30
        if surf.get_width() > max_w:
            surf = surf.subsurface((0, 0, max_w, surf.get_height()))
        screen.blit(surf, (rect.x + 8, rect.centery - surf.get_height() // 2))
        arrow = self.font.render("v" if not self.profile_open else "^",
                                 True, dim_color)
        screen.blit(arrow, (rect.right - arrow.get_width() - 8,
                            rect.centery - arrow.get_height() // 2))

    def _draw_profile_dropdown(self, screen: pygame.Surface) -> None:
        self._layout_profile_items()
        dd = self._profile_dropdown_rect()
        panel_bg = getattr(self.cfg, "panel_bg_color", (28, 30, 36))
        border = getattr(self.cfg, "panel_border_color", (60, 65, 75))
        s = pygame.Surface(dd.size, pygame.SRCALPHA)
        s.fill((panel_bg[0], panel_bg[1], panel_bg[2], 245))
        screen.blit(s, dd.topleft)
        pygame.draw.rect(screen, border, dd, 1, border_radius=4)

        mouse = pygame.mouse.get_pos()
        sel_idx = self.profiles.selected_index if self.profiles else None
        for idx, rect in self.profile_item_rects:
            prof = self.profiles.get(idx)
            if prof is None:
                continue
            if rect.collidepoint(mouse):
                hover_c = getattr(self.cfg, "tab_active_color", (80, 120, 160))
                pygame.draw.rect(screen, hover_c, rect, border_radius=3)
            elif idx == sel_idx:
                sel_c = getattr(self.cfg, "slot_selected_color",
                                (110, 160, 90))
                pygame.draw.rect(screen, sel_c, rect, border_radius=3)
            name_surf = self.font.render(prof.name, True,
                                         getattr(self.cfg, "panel_text_color",
                                                 (220, 225, 230)))
            if name_surf.get_width() > rect.width - 8:
                name_surf = name_surf.subsurface(
                    (0, 0, rect.width - 8, name_surf.get_height()))
            screen.blit(name_surf, (rect.x + 4,
                                    rect.centery - name_surf.get_height() // 2))