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
        self.clear_lines = False
        self.last_line = []
        self.grid = [[self.EMPTY] * self.cols for _ in range(self.rows)]
        self.moves = []
        self.current_player = self.PLAYER_X
        self.status = self.STATUS_PLAYING
        self.last_move = None
        self.win_cells = []
        self._base_image = self._create_grid()
        self._piece_images = {
            self.PLAYER_X: self._make_piece_x(),
            self.PLAYER_O: self._make_piece_o(),
        }
        self._tile_images = {
            "hover": self._make_tile(settings.NEON_CYAN, 40, border=True),
            "last": self._make_tile(settings.NEON_AMBER, 55, border=True),
            "win": self._make_tile(settings.NEON_EMERALD, 85, border=True),
        }
        self._hover = None
        self._hover_glow = [[0.0] * self.cols for _ in range(self.rows)]
        self._place_anim = 0.0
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
        w, h = self.size
        s = self.cell_size
        image = pygame.Surface((w, h), pygame.SRCALPHA)
        image.fill((9, 12, 22, 245))
        for row in range(self.rows):
            for col in range(self.cols):
                x, y = col * s, row * s
                # Subtle beveled dimensionality per tile
                base = (18, 24, 42, 240) if (row + col) % 2 == 0 else (14, 19, 34, 240)
                pygame.draw.rect(image, base, (x, y, s, s))
                # Inner top-left highlight (gives raised/recessed depth)
                pygame.draw.line(image, (80, 120, 170, 36), (x + 1, y + 1), (x + s - 2, y + 1), 1)
                pygame.draw.line(image, (80, 120, 170, 36), (x + 1, y + 1), (x + 1, y + s - 2), 1)
                # Inner bottom-right shadow
                pygame.draw.line(image, (4, 6, 12, 130), (x + 1, y + s - 1), (x + s - 1, y + s - 1), 1)
                pygame.draw.line(image, (4, 6, 12, 130), (x + s - 1, y + 1), (x + s - 1, y + s - 1), 1)
                pygame.draw.rect(image, (0, 240, 255, 28), (x, y, s, s), 1)
        # Hoshi (star points) with glowing cyan energy halos at classic 15x15 intersections
        for r, c in ((3, 3), (3, 11), (7, 7), (11, 3), (11, 11)):
            if r < self.rows and c < self.cols:
                cx, cy = c * s + s // 2, r * s + s // 2
                pygame.draw.circle(image, (0, 240, 255, 32), (cx, cy), 10)
                pygame.draw.circle(image, (0, 240, 255, 70), (cx, cy), 6)
                pygame.draw.circle(image, (180, 250, 255, 220), (cx, cy), 3)
        pygame.draw.rect(image, settings.NEON_CYAN, (0, 0, w, h), 2)
        return image

    def _make_tile(self, color, alpha, border=False):
        s = self.cell_size
        tile = pygame.Surface((s, s), pygame.SRCALPHA)
        tile.fill((*color, alpha))
        if border:
            pygame.draw.rect(tile, color, (1, 1, s - 2, s - 2), 2)
        return tile

    def _make_piece_x(self):
        s = self.cell_size
        surf = pygame.Surface((s, s), pygame.SRCALPHA)
        m = max(6, s // 5)
        # Soft outer glow
        pygame.draw.line(surf, (*settings.NEON_CYAN, 75), (m, m), (s - m, s - m), 7)
        pygame.draw.line(surf, (*settings.NEON_CYAN, 75), (s - m, m), (m, s - m), 7)
        # Crisp core stroke
        pygame.draw.line(surf, settings.NEON_CYAN, (m, m), (s - m, s - m), 3)
        pygame.draw.line(surf, settings.NEON_CYAN, (s - m, m), (m, s - m), 3)
        return surf

    def _make_piece_o(self):
        s = self.cell_size
        surf = pygame.Surface((s, s), pygame.SRCALPHA)
        center = (s // 2, s // 2)
        radius = s // 2 - max(5, s // 6)
        pygame.draw.circle(surf, (*settings.NEON_MAGENTA, 75), center, radius, 6)
        pygame.draw.circle(surf, settings.NEON_MAGENTA, center, radius, 3)
        return surf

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
        self.last_line = []
        self._hover = None
        self._redraw()

    def clear_stones(self, cells):
        """Erase the given stones, keeping moves/last-move bookkeeping in sync."""
        removed = 0
        for row, col in cells:
            if self._inside(row, col) and self.grid[row][col] != self.EMPTY:
                self.grid[row][col] = self.EMPTY
                removed += 1
        if removed:
            self.moves = [
                move for move in self.moves
                if self.grid[move[0]][move[1]] != self.EMPTY
            ]
            self.last_move = (
                (self.moves[-1][0], self.moves[-1][1]) if self.moves else None
            )
            self.win_cells = []
            self.last_line = []
            self._place_anim = 0.0
            self._redraw()
        return removed

    def undo(self):
        """Lùi nước gần nhất, trả lượt cho người vừa đi và xóa trạng thái thắng/hòa."""
        if not self.moves:
            return None
        row, col, player = self.moves.pop()
        self.grid[row][col] = self.EMPTY
        self.current_player = player
        self.last_move = (
            (self.moves[-1][0], self.moves[-1][1]) if self.moves else None
        )
        self.status = self.STATUS_PLAYING
        self.win_cells = []
        self._place_anim = 0.0
        self._redraw()
        return (row, col, player)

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
        self._place_anim = 1.0
        if self.clear_lines:
            # Story Mode: report the completed run instead of ending the game.
            self.last_line = self._win_run(row, col, player)
            self.win_cells = []
            self.status = self.STATUS_PLAYING
            self.current_player = self._other(player)
        else:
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
        dirty = hover != self._hover
        self._hover = hover
        if hover is not None:
            self._hover_glow[hover[0]][hover[1]] = 1.0
            dirty = True
        # Decay hover glow trail across all squares
        for row in range(self.rows):
            glow_row = self._hover_glow[row]
            for col in range(self.cols):
                if glow_row[col] > 0.0:
                    glow_row[col] = max(0.0, glow_row[col] - 0.045)
                    dirty = True
        if self._place_anim > 0.0:
            self._place_anim = max(0.0, self._place_anim - 0.07)
            dirty = True
        if self.win_cells:
            dirty = True
        if dirty:
            self._redraw()

    def _redraw(self):
        image = self._base_image.copy()
        s = self.cell_size
        # Faint decaying hover trail glow
        for row in range(self.rows):
            glow_row = self._hover_glow[row]
            for col in range(self.cols):
                g = glow_row[col]
                if g > 0.01 and self.grid[row][col] == self.EMPTY:
                    tile = pygame.Surface((s, s), pygame.SRCALPHA)
                    tile.fill((*settings.NEON_CYAN, int(38 * g)))
                    pygame.draw.rect(tile, (*settings.NEON_CYAN, int(110 * g)), (1, 1, s - 2, s - 2), 1)
                    image.blit(tile, self._cell_topleft(row, col))
        if self.last_move is not None:
            image.blit(
                self._tile_images["last"], self._cell_topleft(*self.last_move)
            )
        if self.win_cells:
            pulse = 0.5 + 0.5 * (pygame.time.get_ticks() % 900) / 900.0
            alpha = int(55 + 65 * pulse)
            win_tile = self._make_tile(settings.NEON_EMERALD, alpha, border=True)
            for row, col in self.win_cells:
                image.blit(win_tile, self._cell_topleft(row, col))
        for row in range(self.rows):
            for col in range(self.cols):
                player = self.grid[row][col]
                if player != self.EMPTY:
                    image.blit(
                        self._piece_images[player], self._cell_topleft(row, col)
                    )
        # Expanding neon ring animation on the just-placed stone
        if self.last_move is not None and self._place_anim > 0.01:
            r, c = self.last_move
            cx, cy = c * s + s // 2, r * s + s // 2
            p = 1.0 - self._place_anim
            radius = int(s * (0.28 + 0.42 * p))
            color = (
                settings.NEON_CYAN
                if self.grid[r][c] == self.PLAYER_X
                else settings.NEON_MAGENTA
            )
            ring = pygame.Surface((s * 2, s * 2), pygame.SRCALPHA)
            pygame.draw.circle(ring, (*color, int(180 * self._place_anim)), (s, s), radius, 2)
            image.blit(ring, (cx - s, cy - s))
        if self._hover is not None and not self.is_over:
            row, col = self._hover
            if self.grid[row][col] == self.EMPTY:
                image.blit(self._tile_images["hover"], self._cell_topleft(row, col))
        self.image = image
