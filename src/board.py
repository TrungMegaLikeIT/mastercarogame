import pygame

import assets as assets
import settings as settings


class Board(pygame.sprite.Sprite):
    """Visual caro board: a rows x cols grid tiled from the cell texture."""

    def __init__(self):
        super().__init__()
        self.rows = settings.BOARD_ROWS
        self.cols = settings.BOARD_COLS
        self.cell_size = settings.BOARD_CELL_SIZE
        self.image = self._create_grid()
        self.rect = self.image.get_rect()

    def _create_grid(self):
        tile = pygame.transform.scale(
            assets.load("board", "cell_empty.png"),
            (self.cell_size, self.cell_size),
        )
        image = pygame.Surface(
            (self.cols * self.cell_size, self.rows * self.cell_size),
            pygame.SRCALPHA,
        )
        for row in range(self.rows):
            for col in range(self.cols):
                image.blit(tile, (col * self.cell_size, row * self.cell_size))
        return image