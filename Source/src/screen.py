import pygame

import cyberUI
import settings as settings


class Screen:
    """Base class for every screen: owns sprites, events, update and render."""

    def __init__(self):
        self.sprites = pygame.sprite.LayeredUpdates()
        self._laid_out_size = None
        self._background = None
        self._background_size = None

    def layout(self, surface):
        """(Re)position sprites whenever the surface size changes."""
        size = surface.get_size()
        if size != self._laid_out_size:
            self._laid_out_size = size
            self.arrange(surface)

    def arrange(self, surface):
        """Position this screen's sprites for the given surface."""

    def handle_event(self, event):
        for sprite in self.sprites:
            handler = getattr(sprite, "handle_event", None)
            if handler is not None:
                handler(event)

    def update(self):
        self.sprites.update()

    def render(self, surface):
        surface.blit(self.background(surface), (0, 0))
        self._render_bg_fx(surface)
        self.sprites.draw(surface)

    def _render_bg_fx(self, surface):
        """Animate the shared holographic environment and display chassis."""
        t = pygame.time.get_ticks() * 0.001
        cyberUI.atmosphere(surface, t)
        cyberUI.chassis(surface, t)

    def _draw_board_frame(self, surface, rect, accent):
        t = pygame.time.get_ticks() * 0.001
        cyberUI.frame(surface, rect.inflate(22, 22), accent, t, cut=18)
        cyberUI.discharge(surface, rect.inflate(16, 16), accent, t)

    def _draw_board_glass(self, surface, rect):
        cyberUI.board_glass(surface, rect, pygame.time.get_ticks() * 0.001)

    def background(self, surface):
        """Dark cyberpunk anime background: deep obsidian gradient + subtle neon grid."""
        size = surface.get_size()
        if size != self._background_size:
            width, height = size
            bg = pygame.Surface(size)
            # Vertical gradient from deep indigo-black to obsidian-purple
            for y in range(0, height, 2):
                t = y / max(1, height)
                r = int(8 + 14 * t)
                g = int(10 + 6 * (1 - abs(2 * t - 1)))
                b = int(20 + 22 * t)
                pygame.draw.line(bg, (r, g, b), (0, y), (width, y), 2)

            # Subtle ambient neon glows in opposite corners (low alpha, not spammy)
            glow = pygame.Surface(size, pygame.SRCALPHA)
            pygame.draw.circle(glow, (0, 240, 255, 18), (int(width * 0.14), int(height * 0.22)), 260)
            pygame.draw.circle(glow, (255, 42, 133, 18), (int(width * 0.86), int(height * 0.78)), 280)
            bg.blit(glow, (0, 0))

            # Clean subtle cyber grid
            grid = pygame.Surface(size, pygame.SRCALPHA)
            step = 48
            for x in range(0, width, step):
                pygame.draw.line(grid, (0, 240, 255, 14), (x, 0), (x, height), 1)
            for y in range(0, height, step):
                pygame.draw.line(grid, (178, 82, 255, 12), (0, y), (width, y), 1)
            bg.blit(grid, (0, 0))

            # Thin top and bottom HUD accent lines
            pygame.draw.line(bg, (0, 240, 255, 90), (0, 0), (width, 0), 2)
            pygame.draw.line(bg, (255, 42, 133, 70), (0, height - 2), (width, height - 2), 2)

            self._background = bg
            self._background_size = size
        return self._background
