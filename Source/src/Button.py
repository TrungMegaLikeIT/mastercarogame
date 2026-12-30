import math
from functools import lru_cache
import pygame

import assets
import settings

_ACCENT_MAP = {
    "green": settings.NEON_CYAN,
    "blue": settings.NEON_VIOLET,
    "grey": (132, 146, 178),
    "red": settings.NEON_MAGENTA,
}


@lru_cache(maxsize=128)
def _button_skin(color, style, width, height):
    palette = color if color in ("blue", "green", "grey", "red", "yellow") else "blue"
    variant = style if style in ("flat", "line") else "flat"
    source = assets.load("ui", "buttons", f"{palette}_{variant}.png")
    skin = assets.nine_slice(source, (width, height), settings.NINE_SLICE_MARGIN)
    skin.fill((70, 80, 105), special_flags=pygame.BLEND_RGB_MULT)
    mask = pygame.Surface((width, height), pygame.SRCALPHA)
    pygame.draw.polygon(mask, (255, 255, 255, 255),
                        _chamfer_points(width, height, min(18, height // 3), 2))
    skin.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    skin.set_alpha(60)
    return skin


def _chamfer_points(w, h, cut=16, pad=0):
    c = max(4, cut)
    return [
        (pad + c, pad),
        (w - pad - c, pad),
        (w - pad, pad + c),
        (w - pad, h - pad - c),
        (w - pad - c, h - pad),
        (pad + c, h - pad),
        (pad, h - pad - c),
        (pad, pad + c),
    ]


class Button(pygame.sprite.Sprite):
    """Max-animated chamfered cyber-HUD button with circuit traces, spark & sheen."""

    def __init__(self, text, on_click, width=None, height=None,
                 color=None, style="flat", font_size=None, unicode=False):
        super().__init__()
        self.text = text
        self.on_click = on_click
        self.width = width or settings.BUTTON_WIDTH
        self.height = height or settings.BUTTON_HEIGHT
        self.color = color or settings.BUTTON_COLOR
        self.style = style
        self.font_size = font_size or settings.FONT_SIZE
        self.unicode = unicode
        self.enabled = True
        self._hover_t = 0.0
        self._phase = hash(text) % 100 * 0.0628
        self._font = assets.font(self.font_size, self.unicode)
        self._base_circuits = self._make_circuits()
        self._skin = _button_skin(self.color, self.style, self.width, self.height)
        self.image = self._render_frame(0.0, 0.0)
        self.rect = self.image.get_rect()

    def _make_circuits(self):
        """Static faint circuit-board trace lines baked once per button."""
        w, h = self.width, self.height
        surf = pygame.Surface((w, h), pygame.SRCALPHA)
        accent = _ACCENT_MAP.get(self.color, settings.NEON_CYAN)
        col = (*accent, 55)
        # Left traces
        pygame.draw.lines(surf, col, False, [(16, h // 2), (42, h // 2), (56, h // 2 - 14), (78, h // 2 - 14)], 1)
        pygame.draw.circle(surf, col, (78, h // 2 - 14), 2)
        pygame.draw.lines(surf, col, False, [(26, h - 14), (58, h - 14), (68, h - 24)], 1)
        # Right traces
        pygame.draw.lines(surf, col, False, [(w - 16, h // 2), (w - 42, h // 2), (w - 56, h // 2 + 14), (w - 78, h // 2 + 14)], 1)
        pygame.draw.circle(surf, col, (w - 78, h // 2 + 14), 2)
        pygame.draw.lines(surf, col, False, [(w - 26, 14), (w - 58, 14), (w - 68, 24)], 1)
        return surf

    def _render_frame(self, hover_t, t):
        w, h = self.width, self.height
        accent = _ACCENT_MAP.get(self.color, settings.NEON_CYAN)
        cut = min(18, h // 3)
        frame = pygame.Surface((w, h), pygame.SRCALPHA)

        # Ambient breathing pulse
        pulse = 0.5 + 0.5 * math.sin(t * 3.2 + self._phase)
        pts = _chamfer_points(w, h, cut=cut, pad=2)
        inner_pts = _chamfer_points(w, h, cut=max(4, cut - 3), pad=6)

        # Glass background with hover brightening
        bg_alpha = int(218 + 30 * hover_t)
        bg = (
            int(14 + 26 * hover_t + 6 * pulse),
            int(18 + 26 * hover_t + 8 * pulse),
            int(34 + 36 * hover_t + 10 * pulse),
            bg_alpha,
        )
        pygame.draw.polygon(frame, bg, pts)
        frame.blit(self._skin, (0, 0))

        # Subtle circuit traces that brighten on hover
        frame.blit(self._base_circuits, (0, 0))
        if hover_t > 0.05:
            glow_fill = pygame.Surface((w, h), pygame.SRCALPHA)
            pygame.draw.polygon(glow_fill, (*accent, int(38 * hover_t + 14 * pulse * hover_t)), pts)
            frame.blit(glow_fill, (0, 0))

        # Diagonal animated sheen sweep on hover
        if hover_t > 0.05:
            sheen_x = int(((t * 1.4 + self._phase) % 1.4 - 0.2) * (w + 80)) - 40
            sheen = pygame.Surface((w, h), pygame.SRCALPHA)
            poly = [(sheen_x, 0), (sheen_x + 36, 0), (sheen_x - 10, h), (sheen_x - 46, h)]
            pygame.draw.polygon(sheen, (255, 255, 255, int(48 * hover_t)), poly)
            # Clip sheen roughly inside inner border
            mask = pygame.Surface((w, h), pygame.SRCALPHA)
            pygame.draw.polygon(mask, (255, 255, 255, 255), pts)
            sheen.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
            frame.blit(sheen, (0, 0))

        # Outer glowing chamfered border + inner hairline
        glow_col = (*accent, int(90 + 120 * hover_t + 40 * pulse))
        pygame.draw.polygon(frame, glow_col, pts, width=4 if hover_t > 0.3 else 3)
        pygame.draw.polygon(frame, accent, pts, width=2)
        pygame.draw.polygon(frame, (*accent, int(65 + 90 * hover_t)), inner_pts, width=1)

        # Traveling energy spark around top & bottom edges
        spark_p = (t * (0.45 + 0.55 * hover_t) + self._phase) % 1.0
        sx = int(cut + spark_p * max(1, w - 2 * cut))
        pygame.draw.circle(frame, (240, 252, 255), (sx, 2), 3 + int(hover_t))
        pygame.draw.circle(frame, accent, (w - sx, h - 3), 2 + int(hover_t))

        # Corner accent notches
        pygame.draw.line(frame, accent, (2, cut), (cut, 2), 3)
        pygame.draw.line(frame, accent, (w - cut, h - 2), (w - 2, h - cut), 3)
        # Animated status chevrons and inset telemetry strips.
        for i in range(3):
            level = int(65 + 125 * (0.5 + 0.5 * math.sin(t * 5 + i * 1.5 + self._phase)))
            x = 12 + i * 6
            y = h // 2
            pygame.draw.lines(frame, (*accent, level), False,
                              [(x, y-4), (x+3, y), (x, y+4)], 1)
            pygame.draw.lines(frame, (*accent, level), False,
                              [(w-x, y-4), (w-x-3, y), (w-x, y+4)], 1)
        for i in range(5):
            x = cut + 5 + i * 5
            pygame.draw.line(frame, (*accent, 105 + int(55 * pulse)),
                             (x, h-7), (x+2, h-7), 1)

        # Crisp centered label with subtle glow shadow
        text_str = self._fit_text(self._font)
        center = (w // 2, h // 2 - int(2 * hover_t))
        if hover_t > 0.1:
            shadow = self._font.render(text_str, True, (*accent, int(140 * hover_t)))
            frame.blit(shadow, shadow.get_rect(center=(center[0], center[1] + 2)))
        t_col = (
            int(settings.TEXT_COLOR[0] + (255 - settings.TEXT_COLOR[0]) * hover_t),
            int(settings.TEXT_COLOR[1] + (255 - settings.TEXT_COLOR[1]) * hover_t),
            int(settings.TEXT_COLOR[2] + (255 - settings.TEXT_COLOR[2]) * hover_t),
        )
        label = self._font.render(text_str, True, t_col)
        frame.blit(label, label.get_rect(center=center))
        return frame

    def _fit_text(self, font):
        max_width = self.width - 2 * settings.NINE_SLICE_MARGIN
        if font.size(self.text)[0] <= max_width:
            return self.text
        text = self.text
        while text and font.size(text + "\u2026")[0] > max_width:
            text = text[:-1]
        return text + "\u2026"

    def _dim(self, image):
        result = image.copy()
        result.fill((120, 125, 140, 200), special_flags=pygame.BLEND_RGBA_MULT)
        return result

    def set_text(self, text):
        self.text = text
        self.image = self._render_frame(self._hover_t, pygame.time.get_ticks() * 0.001)

    def set_enabled(self, enabled):
        self.enabled = enabled
        if not enabled:
            self.image = self._dim(self._render_frame(0.0, 0.0))
        else:
            self.image = self._render_frame(self._hover_t, pygame.time.get_ticks() * 0.001)

    def handle_event(self, event):
        if (
            self.enabled
            and event.type == pygame.MOUSEBUTTONDOWN
            and event.button == 1
            and self.rect.collidepoint(event.pos)
        ):
            self.on_click()

    def update(self):
        if not self.enabled:
            return
        target = 1.0 if self.rect.collidepoint(pygame.mouse.get_pos()) else 0.0
        self._hover_t += (target - self._hover_t) * 0.25
        if abs(self._hover_t - target) < 0.01:
            self._hover_t = target
        self.image = self._render_frame(self._hover_t, pygame.time.get_ticks() * 0.001)
