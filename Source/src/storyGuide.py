"""Brief Story Mode guide text and its reusable wrapped panel widget."""
import pygame
import cyberUI

import assets
import settings

GUIDE_LINES = (
    "STORY MODE — VÁN CỜ KHÔNG CHỊU TÀN: hành trình cốt truyện gồm 12 trận "
    "(tutorial Khoa, 8 trận thường/boss, Đặng Kiệt và Trung). Mỗi trận có chỉ "
    "số và item khởi đầu cố định theo kịch bản.",
    "Luật thường: xếp 5 quân liên tiếp (ngang, dọc, chéo) tạo Hàng 5, gây "
    "sát thương = DMG cơ bản + Combo hiện tại rồi xóa hàng đó. Không tạo được "
    "hàng trong lượt thì Combo về 0.",
    "Mỗi bên có 3 ô item, mỗi lượt dùng tối đa 1 món: Cookie (+5), Táo (+7), "
    "Kem (+10), Táo thối (4, 80% +2), Calculus (10 cả hai), MU Jersey (20 ngẫu "
    "nhiên), Shield, Holy water (-2 dmg), Calculator (xóa 1 ô), Lock, Dark lock "
    "(chỉ boss cuối), Chocolate bar (chỉ boss cuối Phase 2 / chế độ tự do).",
    "Ban đầu bạn có đồ hồi máu, Bad apple và Holy water; đối thủ thường chỉ "
    "dùng item bạn đã mở khóa. Cheat sheet bị động cứu chết 1 lần.",
    "Bạn là X (người chơi), đối thủ là O (người chơi thứ hai ngồi cùng máy). "
    "Thắng trận để đi tiếp câu chuyện. Thua có thể Thử lại; riêng Trung Phase "
    "1 có checkpoint và lựa chọn khi Tờ phao rách.",
    "Lựa chọn trong truyện ẩn điểm: Sợi dây và Gắn kết từng nhân vật (Khoa, "
    "Huy, Đức, Quang, Kiệt). Chúng mở khóa lựa chọn C ở câu hỏi cuối, cảnh "
    "Gắn kết trước credits và True Ending; đủ 2 Sợi dây là điều kiện mở khóa C.",
    "False Ending và True Ending mở khóa toàn bộ item cho chế độ tự do. "
    "Story Mode hoàn toàn tách biệt với Save/Continue, PvP và đấu với AI.",
)

SUMMARY_LINES = (
    "Câu chuyện 12 trận: tutorial Khoa, các trận thường/boss, Đặng Kiệt và "
    "Trung (2 phase). Thắng để đi tiếp; tiến độ tự lưu.",
    "Lựa chọn ẩn điểm Sợi dây / Gắn kết. Đủ 2 Sợi dây mở lựa chọn C ở câu hỏi "
    "cuối và True Ending; có nhiều Gắn kết để xem Cảnh Gắn kết.",
    "Luật/items như trận thường: Hàng 5 = DMG + Combo, 3 ô item mỗi bên, mỗi "
    "lượt 1 item. Bấm Hướng dẫn để xem chi tiết.",
)


class GuidePanel(pygame.sprite.Sprite):
    """Wrapped bullet list drawn on a dark panel; usable inline or in a Dialog."""

    def __init__(self, lines=None, width=None, font_size=None,
                 title="HƯỚNG DẪN STORY MODE", height=None):
        super().__init__()
        self.lines = tuple(lines if lines is not None else GUIDE_LINES)
        self.title = title
        self.font = assets.font(
            font_size or settings.STORY_GUIDE_FONT_SIZE, unicode=True
        )
        self.title_font = assets.font(settings.STORY_GUIDE_TITLE_SIZE, unicode=True)
        self.width = int(width or settings.STORY_GUIDE_PANEL_WIDTH)
        self.height = (
            int(height) if height is not None else self.measure_height(self.width)
        )
        self._rendered_size = None
        self._render()
        self._rendered_size = (self.width, self.height)

    @staticmethod
    def wrap(font, text, max_width):
        lines = []
        current = ""
        for word in text.split():
            candidate = word if not current else current + " " + word
            if not current or font.size(candidate)[0] <= max_width:
                current = candidate
                continue
            lines.append(current)
            current = word
        if current:
            lines.append(current)
        return lines or [""]

    def _prefix_width(self):
        return self.font.size("\u2022 ")[0]

    def measure_height(self, width):
        padding = settings.STORY_GUIDE_PADDING
        inner = max(40, int(width) - 2 * padding)
        line_h = self.font.get_linesize() + 2
        total = padding * 2 + self.title_font.get_linesize() + 6
        for paragraph in self.lines:
            wrapped = self.wrap(
                self.font, paragraph, inner - self._prefix_width()
            )
            total += len(wrapped) * line_h + settings.STORY_GUIDE_BULLET_GAP
        total -= settings.STORY_GUIDE_BULLET_GAP
        return max(total, 1)

    def set_width(self, width):
        width = max(120, int(width))
        if width == self.width and self.height == self.measure_height(width):
            return
        self.width = width
        self.height = self.measure_height(width)
        self._render()
        self._rendered_size = (self.width, self.height)

    def arrange_content(self, area):
        width = max(1, area.width)
        height = max(1, area.height)
        if (width, height) != self._rendered_size:
            self.width = width
            self.height = height
            self._render()
            self._rendered_size = (width, height)
        self.rect.topleft = area.topleft

    def _render(self):
        width, height = self.width, self.height
        self.image = pygame.Surface((width, height), pygame.SRCALPHA)
        rect = self.image.get_rect()
        pygame.draw.rect(
            self.image, (*settings.BG_PANEL, 238), rect, border_radius=12
        )
        pygame.draw.rect(
            self.image, settings.NEON_CYAN, rect, width=2, border_radius=12
        )
        cyberUI.frame(self.image, rect, settings.NEON_CYAN, pygame.time.get_ticks() * 0.001)
        padding = settings.STORY_GUIDE_PADDING
        title = self.title_font.render(self.title, True, settings.NEON_CYAN)
        self.image.blit(title, (padding, padding))
        y = padding + self.title_font.get_linesize() + 6
        inner = width - 2 * padding
        prefix = "\u2022 "
        prefix_w = self.font.size(prefix)[0]
        line_h = self.font.get_linesize() + 2
        for paragraph in self.lines:
            wrapped = self.wrap(self.font, paragraph, inner - prefix_w)
            for index, line in enumerate(wrapped):
                if index == 0:
                    bullet = self.font.render(prefix.strip(), True, settings.NEON_CYAN)
                    self.image.blit(bullet, (padding, y))
                text = self.font.render(line, True, settings.TEXT_COLOR)
                self.image.blit(text, (padding + prefix_w, y))
                y += line_h
            y += settings.STORY_GUIDE_BULLET_GAP
        self.rect = self.image.get_rect()
