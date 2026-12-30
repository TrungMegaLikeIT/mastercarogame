"""Animated HUD decoration shared by screens, controls and panels."""
import math

import pygame

import settings


def outline(rect, cut):
    x, y, r, b = rect.left, rect.top, rect.right - 1, rect.bottom - 1
    c = max(0, min(cut, rect.width // 3, rect.height // 3))
    return [(x+c, y), (r-c, y), (r, y+c), (r, b-c),
            (r-c, b), (x+c, b), (x, b-c), (x, y+c)]


def frame(surface, rect, accent, t, cut=14):
    """Layered rails, moving charge packets and illuminated corner nodes."""
    if rect.width < 12 or rect.height < 12:
        return
    layer = pygame.Surface(rect.size, pygame.SRCALPHA)
    bounds = layer.get_rect()
    outer = outline(bounds.inflate(-4, -4), cut)
    inner = outline(bounds.inflate(-12, -12), max(2, cut - 4))
    pulse = 0.5 + 0.5 * math.sin(t * 3.5)
    pygame.draw.lines(layer, (*accent, int(55 + 45 * pulse)), True, outer, 4)
    pygame.draw.lines(layer, (*accent, 220), True, outer, 1)
    pygame.draw.lines(layer, (*accent, 85), True, inner, 1)
    w, h = rect.size
    # Segmented rails along the vertical sides.
    for y in range(cut + 10, h - cut - 8, 13):
        level = int(50 + 95 * (0.5 + 0.5 * math.sin(y * 0.06 - t * 3)))
        pygame.draw.line(layer, (*accent, level), (5, y), (9, y - 3), 2)
        pygame.draw.line(layer, (*accent, level), (w-6, y), (w-10, y-3), 2)
    for x, y in ((cut+3, 3), (w-cut-4, 3), (cut+3, h-4), (w-cut-4, h-4)):
        pygame.draw.circle(layer, (*accent, int(85 + 90*pulse)), (x, y), 4)
        pygame.draw.circle(layer, (222, 252, 255, 230), (x, y), 2)
    span = max(1, w - 2*cut - 12)
    charge = cut + 6 + int((t * 0.42 % 1) * span)
    pygame.draw.line(layer, (230, 253, 255, 235), (charge, 3), (min(w-4, charge+9), 3), 2)
    pygame.draw.line(layer, (*accent, 210), (w-charge, h-4), (max(4, w-charge-9), h-4), 2)
    surface.blit(layer, rect.topleft)


def atmosphere(surface, t):
    """Animated perspective grid, rotating HUD rings and data particles."""
    w, h = surface.get_size()
    if not w or not h:
        return
    layer = pygame.Surface((w, h), pygame.SRCALPHA)
    horizon = int(h * 0.53)
    for i in range(-12, 13):
        x = w // 2 + i * max(1, w // 12)
        pygame.draw.line(layer, (0, 220, 255, 24), (w//2 + i*9, horizon), (x, h), 1)
    for i in range(11):
        p = ((i / 11) + t * 0.035) % 1
        y = horizon + int((h - horizon) * p*p)
        pygame.draw.line(layer, (90, 90, 255, int(12 + 30*p)), (0, y), (w, y), 1)
    for cx, cy, radius, color in (
        (int(w*.09), int(h*.24), 72, settings.NEON_CYAN),
        (int(w*.91), int(h*.72), 92, settings.NEON_MAGENTA),
    ):
        for n in range(3):
            r = radius + n * 9
            rect = pygame.Rect(cx-r, cy-r, r*2, r*2)
            start = t * (0.35 if n % 2 else -0.28) + n * 1.8
            pygame.draw.arc(layer, (*color, 50 + n*12), rect, start, start + 1.25, 2)
    for i in range(44):
        x = int((i*137.51 + math.sin(t*.6+i)*16) % w)
        y = int((i*73.2 - t*(16+i%5*5)) % h)
        color = settings.NEON_CYAN if i % 3 else settings.NEON_MAGENTA
        pygame.draw.line(layer, (*color, 85), (x, y), (x, y+3+i%4), 1)
    band = int((t * 42) % (h + 70)) - 35
    pygame.draw.rect(layer, (0, 220, 255, 12), (0, band, w, 30))
    pygame.draw.line(layer, (0, 240, 255, 60), (0, band+15), (w, band+15))
    surface.blit(layer, (0, 0))


def chassis(surface, t):
    w, h = surface.get_size()
    frame(surface, pygame.Rect(1, 1, max(1, w-2), max(1, h-2)),
          settings.NEON_CYAN, t, cut=24)


def board_glass(surface, rect, t):
    """A faint moving scanner and edge signals over the playing field."""
    if rect.width < 1 or rect.height < 1:
        return
    layer = pygame.Surface(rect.size, pygame.SRCALPHA)
    w, h = rect.size
    # Projected targeting rings stay faint enough to preserve stone contrast.
    center = (w // 2, h // 2)
    for radius in (int(w * 0.19), int(w * 0.31), int(w * 0.43)):
        ring = pygame.Rect(center[0]-radius, center[1]-radius, radius*2, radius*2)
        angle = t * 0.22 + radius * 0.01
        for i in range(4):
            start = angle + i * math.pi / 2
            pygame.draw.arc(layer, (0, 240, 255, 38), ring, start, start + 0.62, 2)
    for i in range(16):
        angle = i * math.tau / 16 + t * 0.08
        r = w * 0.43
        a = (center[0] + int(math.cos(angle)*r), center[1] + int(math.sin(angle)*r))
        b = (center[0] + int(math.cos(angle)*(r+5)),
             center[1] + int(math.sin(angle)*(r+5)))
        pygame.draw.line(layer, (255, 42, 133, 70), a, b, 2)
    y = int((t * 54) % (h + 24)) - 12
    pygame.draw.rect(layer, (0, 240, 255, 10), (0, y, w, 14))
    pygame.draw.line(layer, (0, 240, 255, 40), (0, y+7), (w, y+7), 1)
    for i in range(4):
        x = int((t * 0.18 + i / 4) % 1 * (w-8))
        pygame.draw.line(layer, (255, 42, 133, 145), (x, 1), (x+7, 1), 2)
        pygame.draw.line(layer, (0, 240, 255, 145), (w-x-1, h-2), (w-x-8, h-2), 2)
    surface.blit(layer, rect.topleft)


def discharge(surface, rect, accent, t):
    """Crackling energy running around the board's outer rails."""
    layer = pygame.Surface(rect.size, pygame.SRCALPHA)
    w, h = rect.size
    corners = [(4, 4), (w-5, 4), (w-5, h-5), (4, h-5)]
    for edge in range(4):
        ax, ay = corners[edge]
        bx, by = corners[(edge+1) % 4]
        dx, dy = bx-ax, by-ay
        length = max(1, math.hypot(dx, dy))
        nx, ny = -dy/length, dx/length
        points = []
        for i in range(33):
            p = i/32
            jitter = math.sin(math.pi*p) * (
                math.sin(t*13 + i*2.7 + edge) * 2.5
                + math.cos(t*19 + i*4.1) * 1.5
            )
            points.append((int(ax + dx*p + nx*jitter), int(ay + dy*p + ny*jitter)))
        color = accent if edge % 2 else settings.NEON_CYAN
        pygame.draw.lines(layer, (*color, 95), False, points, 4)
        pygame.draw.lines(layer, (*color, 230), False, points, 2)
        pygame.draw.lines(layer, (225, 250, 255, 210), False, points, 1)
    pulse = 0.5 + 0.5 * math.sin(t*6)
    for x, y in corners:
        pygame.draw.circle(layer, (*accent, 100), (x, y), int(5 + 3*pulse))
        pygame.draw.circle(layer, (230, 250, 255, 230), (x, y), 2)
    surface.blit(layer, rect.topleft)


def telemetry(surface, rect, accent, t, active):
    """Rotating sensor rings and a live waveform for spare panel space."""
    if rect.width < 110 or rect.height < 58:
        return
    layer = pygame.Surface(rect.size, pygame.SRCALPHA)
    w, h = rect.size
    radius = min(47, h // 2 - 5, w // 5)
    cx, cy = radius + 12, h // 2
    for ring in (radius, max(4, radius-7), max(3, radius//2)):
        pygame.draw.circle(layer, (*accent, 55), (cx, cy), ring, 1)
    for i in range(24):
        a = i * math.tau / 24 + t * 0.35
        r1, r2 = radius-3, radius
        p1 = (cx + int(math.cos(a)*r1), cy + int(math.sin(a)*r1))
        p2 = (cx + int(math.cos(a)*r2), cy + int(math.sin(a)*r2))
        pygame.draw.line(layer, (*accent, 130), p1, p2)
    for i in range(3):
        a = t * (1 if i % 2 else -1) + i * 2
        r = max(4, radius - i*7)
        pygame.draw.arc(layer, (*accent, 200), (cx-r, cy-r, r*2, r*2), a, a+1.1, 2)
    pygame.draw.circle(layer, (220, 250, 255, 220), (cx, cy), 3)
    left = cx + radius + 16
    right = w - 8
    for y in range(8, h-4, 10):
        pygame.draw.line(layer, (*accent, 32), (left, y), (right, y))
    points = []
    for x in range(left, right, 3):
        wave = math.sin(x*.13 + t*4) * math.cos(x*.037 - t*2)
        points.append((x, cy + int(wave * h * (0.30 if active else 0.17))))
    if len(points) > 1:
        pygame.draw.lines(layer, (*accent, 190), False, points, 2)
    surface.blit(layer, rect.topleft)
