import pygame


class TopBar:
    def __init__(self, font):
        self.font = font
        self.mode = "paused"   # "paused" | "auto"
        self.interval = 3.0
        self.mode_rect = pygame.Rect(0, 0, 0, 0)
        self.minus_rect = pygame.Rect(0, 0, 0, 0)
        self.interval_rect = pygame.Rect(0, 0, 0, 0)
        self.plus_rect = pygame.Rect(0, 0, 0, 0)

    def layout(self, screen_w, screen_h):
        x, y = 10, 35
        self.mode_rect = pygame.Rect(x, y, 96, 24)
        self.minus_rect = pygame.Rect(x + 106, y, 24, 24)
        self.interval_rect = pygame.Rect(x + 134, y, 56, 24)
        self.plus_rect = pygame.Rect(x + 194, y, 24, 24)

    def handle_event(self, event) -> bool:
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.mode_rect.collidepoint(event.pos):
                self.mode = "auto" if self.mode == "paused" else "paused"
                return True
            if self.mode == "auto":
                if self.minus_rect.collidepoint(event.pos):
                    self.interval = max(0.5, self.interval - 0.5)
                    return True
                if self.plus_rect.collidepoint(event.pos):
                    self.interval = min(60.0, self.interval + 0.5)
                    return True
        return False

    def draw(self, screen, cfg):
        active = self.mode == "auto"
        mode_color = (80, 120, 160) if active else (45, 50, 60)
        pygame.draw.rect(screen, mode_color, self.mode_rect, border_radius=4)
        label = "Авто" if active else "Пауза"
        screen.blit(self.font.render(label, True, cfg.panel_text_color),
                    (self.mode_rect.x + 10, self.mode_rect.y + 4))

        if active:
            pygame.draw.rect(screen, (45, 50, 60),
                             self.minus_rect, border_radius=4)
            screen.blit(self.font.render("-", True, cfg.panel_text_color),
                        (self.minus_rect.x + 8, self.minus_rect.y + 2))

            pygame.draw.rect(screen, (60, 65, 75),
                             self.interval_rect, border_radius=4)
            txt = f"{self.interval:.1f}s"
            screen.blit(self.font.render(txt, True, cfg.panel_text_color),
                        (self.interval_rect.x + 8, self.interval_rect.y + 4))

            pygame.draw.rect(screen, (45, 50, 60),
                             self.plus_rect, border_radius=4)
            screen.blit(self.font.render("+", True, cfg.panel_text_color),
                        (self.plus_rect.x + 6, self.plus_rect.y + 2))