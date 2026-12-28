"""Story portraits, including the shared titled NPC artwork."""
import pygame

import assets
import settings

_portraits = {}


def portrait(speaker):
    """Return a cached portrait, or None for speakers without artwork."""
    speaker = speaker.upper()
    if speaker in _portraits:
        return _portraits[speaker]
    path = settings.STORY_PORTRAITS.get(speaker)
    if path is not None:
        return assets.load(*path)
    lines = settings.STORY_NPC_TITLES.get(speaker)
    if lines is None:
        return None
    image = assets.load(*settings.STORY_NPC_BASE).copy()
    rect = pygame.Rect(settings.STORY_NPC_FACE_RECT)
    badge = pygame.Surface(rect.size, pygame.SRCALPHA)
    w, h = rect.size
    points = [(8, 0), (w-8, 0), (w-1, 8), (w-1, h-8),
              (w-8, h-1), (8, h-1), (0, h-8), (0, 8)]
    pygame.draw.polygon(badge, (13, 22, 39, 245), points)
    pygame.draw.polygon(badge, settings.NEON_CYAN, points, width=2)
    font_size = 27 if len(lines) > 1 else 30
    font = assets.font(font_size, unicode=True)
    while max(font.size(line)[0] for line in lines) > w - 18 and font_size > 14:
        font_size -= 1
        font = assets.font(font_size, unicode=True)
    line_height = font.get_linesize()
    top = (h - line_height * len(lines)) // 2
    for index, line in enumerate(lines):
        text = font.render(line, True, (226, 252, 255))
        badge.blit(text, text.get_rect(midtop=(w // 2, top + index * line_height)))
    image.blit(badge, rect.topleft)
    _portraits[speaker] = image
    return image
