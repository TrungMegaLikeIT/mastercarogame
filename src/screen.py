import pygame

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
        """Slow ambient cyberpunk background animation: drifting particles & scanlines."""
        import math
        w, h = surface.get_size()
        t = pygame.time.get_ticks() * 0.001
        fx = pygame.Surface((w, h), pygame.SRCALPHA)

        # Slowly pulsing corner aura glows
        p1 = 0.5 + 0.5 * math.sin(t * 0.9)
        p2 = 0.5 + 0.5 * math.cos(t * 0.7)
        pygame.draw.circle(fx, (0, 240, 255, int(10 + 16 * p1)), (int(w * 0.14), int(h * 0.22)), int(220 + 40 * p1))
        pygame.draw.circle(fx, (255, 42, 133, int(10 + 16 * p2)), (int(w * 0.86), int(h * 0.78)), int(240 + 40 * p2))

        # Slow drifting neon data motes rising upward
        for i in range(18):
            seed = i * 37.3
            px = int((seed * 73.1 + math.sin(t * 0.4 + i) * 28) % w)
            py = int((h - (t * (14 + (i % 5) * 6) + seed * 19.7) % (h + 40)) + 20)
            col = (0, 240, 255, 70) if i % 3 == 0 else ((255, 42, 133, 60) if i % 3 == 1 else (178, 82, 255, 65))
            r = 2 if i % 2 == 0 else 1
            pygame.draw.circle(fx, col, (px, py), r)

        # Slow moving horizontal holographic scanline band
        band_y = int(((t * 36) % (h + 120)) - 60)
        pygame.draw.rect(fx, (0, 240, 255, 14), (0, band_y, w, 46))
        pygame.draw.line(fx, (0, 240, 255, 45), (0, band_y + 23), (w, band_y + 23), 1)
        surface.blit(fx, (0, 0))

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
