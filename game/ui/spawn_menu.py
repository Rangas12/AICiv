from . import pygame_shim as pygame


PANEL_HEIGHT = 170
TAB_HEIGHT = 34
SLOT_SIZE = 110
SLOT_GAP = 8
SLOT_PADDING = 12


class SpawnMenu:
    def __init__(self, registry: dict, font: pygame.font.Font, cfg,
                 on_spawn=None):
        self.registry = registry
        self.font = font
        self.cfg = cfg
        self.on_spawn = on_spawn  # callable(edef) -> None
        self.categories = list(registry.keys())
        self.active_category = self.categories[0] if self.categories else None
        self.selected_def = None
        self.scroll_offset = 0

        self.panel_rect = pygame.Rect(0, 0, 0, 0)
        self.tab_rects: list[tuple[str, pygame.Rect]] = []
        self.slot_rects: list[tuple[object, pygame.Rect]] = []

        # кнопка «Заспавнить» в правом верхнем углу панели
        self.spawn_rect = pygame.Rect(0, 0, 0, 0)

    def layout(self, screen_w: int, screen_h: int, right_inset: int = 0) -> None:
        w = max(200, screen_w - right_inset)
        self.panel_rect = pygame.Rect(0, screen_h - PANEL_HEIGHT, w, PANEL_HEIGHT)
        self.spawn_rect = pygame.Rect(
            self.panel_rect.right - SLOT_SIZE, self.panel_rect.top + 6,
            SLOT_SIZE - 8, TAB_HEIGHT - 6)

        self.tab_rects = []
        x = 8
        y = self.panel_rect.top + 6
        for cat in self.categories:
            label_w = self.font.size(cat)[0] + 24
            rect = pygame.Rect(x, y, label_w, TAB_HEIGHT - 6)
            self.tab_rects.append((cat, rect))
            x += label_w + 6

        self.slot_rects = []
        if not self.active_category:
            return
        entities = self.registry[self.active_category]
        slot_y = self.panel_rect.top + TAB_HEIGHT + 10
        x = SLOT_PADDING - self.scroll_offset
        for edef in entities:
            self.slot_rects.append(
                (edef, pygame.Rect(x, slot_y, SLOT_SIZE, SLOT_SIZE))
            )
            x += SLOT_SIZE + SLOT_GAP

    def contains_point(self, pos) -> bool:
        return self.panel_rect.collidepoint(pos)

    def handle_event(self, event: pygame.event.Event) -> None:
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