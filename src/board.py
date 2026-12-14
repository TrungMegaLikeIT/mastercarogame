import pygame

import assets
import settings
from gameRule import DEFAULT_RULE, rule_by_key


class Board(pygame.sprite.Sprite):
    """Playable caro board: grid state, win detection and sprite rendering."""

    EMPTY = 0
    PLAYER_X = 1
    PLAYER_O = 2

    STATUS_PLAYING = "playing"
    STATUS_X_WINS = "x_wins"
    STATUS_O_WINS = "o_wins"
    STATUS_DRAW = "draw"

    def __init__(self, on_move=None):
        super().__init__()
        self.rows = settings.BOARD_ROWS
        self.cols = settings.BOARD_COLS
        self.cell_size = settings.BOARD_CELL_SIZE
        self.on_move = on_move
        self.rule = DEFAULT_RULE
        self.grid = [[self.EMPTY] * self.cols for _ in range(self.rows)]
        self.moves = []
        self.current_player = self.PLAYER_X
        self.status = self.STATUS_PLAYING
        self.last_move = None
        self.win_cells = []
        self._base_image = self._create_grid()
        self._piece_images = {
            self.PLAYER_X: self._load_image("pieces", settings.PIECE_X_IMAGE),
            self.PLAYER_O: self._load_image("pieces", settings.PIECE_O_IMAGE),
        }
        self._tile_images = {
            "hover": self._load_image("board", "cell_hover.png"),
            "last": self._load_image("board", "cell_last.png"),
            "win": self._load_image("board", "cell_win.png"),
        }
        self._hover = None
        self.image = self._base_image.copy()
        self.rect = self.image.get_rect()

    # -- setup -------------------------------------------------------

    @property
    def size(self):
        return (self.cols * self.cell_size, self.rows * self.cell_size)

    def set_rule(self, rule):
        """Đổi luật thắng thua; luật được giữ nguyên khi bàn cờ được reset."""
        self.rule = rule if rule is not None else DEFAULT_RULE

    def _create_grid(self):
        tile = self._load_image("board", "cell_empty.png")
        image = pygame.Surface(self.size, pygame.SRCALPHA)
        for row in range(self.rows):
            for col in range(self.cols):
                image.blit(tile, self._cell_topleft(row, col))
        return image

    def _load_image(self, *path):
        return pygame.transform.smoothscale(
            assets.load(*path), (self.cell_size, self.cell_size)
        )

    def _cell_topleft(self, row, col):
        return (col * self.cell_size, row * self.cell_size)

    # -- state -------------------------------------------------------

    @property
    def is_over(self):
        return self.status != self.STATUS_PLAYING

    def reset(self):
        self.grid = [[self.EMPTY] * self.cols for _ in range(self.rows)]
        self.moves = []
        self.current_player = self.PLAYER_X
        self.status = self.STATUS_PLAYING
        self.last_move = None
        self.win_cells = []
        self._hover = None
        self._redraw()

    def cell_at(self, pos):
        rect = self.rect
        if not rect.collidepoint(pos):
            return None
        col = (pos[0] - rect.left) // self.cell_size
        row = (pos[1] - rect.top) // self.cell_size
        if 0 <= row < self.rows and 0 <= col < self.cols:
            return (row, col)
        return None

    def place(self, row, col):
        if self.is_over or not self._inside(row, col):
            return False
        if self.grid[row][col] != self.EMPTY:
            return False
        player = self.current_player
        self.grid[row][col] = player
        self.moves.append((row, col, player))
        self.last_move = (row, col)
        self._update_status(row, col, player)
        if not self.is_over:
            self.current_player = self._other(player)
        self._redraw()
        if self.on_move is not None:
            self.on_move(self)
        return True

    def _inside(self, row, col):
        return 0 <= row < self.rows and 0 <= col < self.cols

    @staticmethod
    def _other(player):
        return Board.PLAYER_O if player == Board.PLAYER_X else Board.PLAYER_X

    def _update_status(self, row, col, player):
        run = self._win_run(row, col, player)
        if run:
            self.win_cells = run
            self.status = (
                self.STATUS_X_WINS if player == self.PLAYER_X else self.STATUS_O_WINS
            )
            return
        if all(cell != self.EMPTY for line in self.grid for cell in line):
            self.status = self.STATUS_DRAW

    def _win_run(self, row, col, player):
        for step_row, step_col in ((0, 1), (1, 0), (1, 1), (1, -1)):
            cells = [(row, col)]
            # ends[1] = ô ngay sau dãy, ends[-1] = ô ngay trước dãy.
            ends = {}
            for sign in (1, -1):
                next_row = row + step_row * sign
                next_col = col + step_col * sign
                while (
                    self._inside(next_row, next_col)
                    and self.grid[next_row][next_col] == player
                ):
                    cells.append((next_row, next_col))
                    next_row += step_row * sign
                    next_col += step_col * sign
                ends[sign] = (next_row, next_col)
            if len(cells) < settings.WIN_LENGTH:
                continue
            open_start = self._is_open(*ends[-1])
            open_end = self._is_open(*ends[1])
            if self.rule.accepts(
                len(cells), open_start, open_end, settings.WIN_LENGTH
            ):
                return sorted(cells)
        return []

    def _is_open(self, row, col):
        """Ô ngay ngoài đầu dãy quân còn trống (rìa bàn thì không mở)."""
        return self._inside(row, col) and self.grid[row][col] == self.EMPTY

    def to_state(self):
        return {
            "rows": self.rows,
            "cols": self.cols,
            "win_length": settings.WIN_LENGTH,
            "rule": self.rule.key,
            "moves": [list(move) for move in self.moves],
            "current_player": self.current_player,
            "status": self.status,
        }

    def load_state(self, state):
        self.reset()
        self.set_rule(rule_by_key(state.get("rule", "")))
        for row, col, player in state.get("moves", []):
            if not self._inside(row, col) or self.grid[row][col] != self.EMPTY:
                continue
            self.grid[row][col] = player
            self.moves.append((row, col, player))
        self.current_player = state.get("current_player", self.PLAYER_X)
        self.status = state.get("status", self.STATUS_PLAYING)
        self.last_move = (
            (self.moves[-1][0], self.moves[-1][1]) if self.moves else None
        )
        self.win_cells = []
        if self.status in (self.STATUS_X_WINS, self.STATUS_O_WINS) and self.last_move:
            row, col = self.last_move
            self.win_cells = self._win_run(row, col, self.grid[row][col])
        self._redraw()

    # -- input -------------------------------------------------------

    def handle_event(self, event):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            cell = self.cell_at(event.pos)
            if cell is not None:
                self.place(cell[0], cell[1])

    # -- rendering ---------------------------------------------------

    def update(self):
        hover = None
        if not self.is_over:
            cell = self.cell_at(pygame.mouse.get_pos())
            if cell is not None and self.grid[cell[0]][cell[1]] == self.EMPTY:
                hover = cell
        if hover != self._hover:
            self._hover = hover
            self._redraw()

    def _redraw(self):
        image = self._base_image.copy()
        if self.last_move is not None:
            image.blit(
                self._tile_images["last"], self._cell_topleft(*self.last_move)
            )
        for row, col in self.win_cells:
            image.blit(self._tile_images["win"], self._cell_topleft(row, col))
        for row in range(self.rows):
            for col in range(self.cols):
                player = self.grid[row][col]
                if player != self.EMPTY:
                    image.blit(
                        self._piece_images[player], self._cell_topleft(row, col)
                    )
        if self._hover is not None and not self.is_over:
            row, col = self._hover
            if self.grid[row][col] == self.EMPTY:
                image.blit(self._tile_images["hover"], self._cell_topleft(row, col))
        self.image = image
