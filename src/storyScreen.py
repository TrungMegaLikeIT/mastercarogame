"""Story Mode hub screen: brief guide, start/continue, restart and progress."""
import assets
import settings
import storyProgress
from Button import Button
from dialog import Dialog
from screen import Screen
from storyGuide import GUIDE_LINES, SUMMARY_LINES, GuidePanel


class StoryScreen(Screen):
    """Entry hub for the scripted Story Mode campaign."""

    def __init__(self, flow):
        super().__init__()
        self.flow = flow
        self.guide_panel = GuidePanel(
            lines=SUMMARY_LINES,
            width=settings.STORY_GUIDE_PANEL_WIDTH,
            title="STORY MODE — SƠ LƯỢC",
        )
        self.start_button = Button(
            "Bắt đầu câu chuyện",
            flow.new_story,
            width=380,
            height=54,
            color="green",
            font_size=20,
            unicode=True,
        )
        self.continue_button = Button(
            "Tiếp tục",
            flow.continue_story,
            width=380,
            height=54,
            color="blue",
            font_size=20,
            unicode=True,
        )
        self.restart_button = Button(
            "Chơi lại từ đầu",
            self.confirm_restart,
            width=380,
            height=54,
            color="red",
            font_size=20,
            unicode=True,
        )
        self.guide_button = Button(
            "Hướng dẫn",
            self.open_guide,
            width=380,
            height=54,
            color="blue",
            font_size=20,
            unicode=True,
        )
        self.back_button = Button(
            "Quay lại",
            flow.back_to_start,
            width=380,
            height=54,
            color="grey",
            font_size=20,
            unicode=True,
        )
        self.buttons = [
            self.start_button,
            self.continue_button,
            self.restart_button,
            self.guide_button,
            self.back_button,
        ]
        self.sprites.add(self.guide_panel, *self.buttons)
        self.title_font = assets.font(settings.STORY_TITLE_FONT_SIZE, unicode=True)
        self.subtitle_font = assets.font(
            settings.STORY_SUBTITLE_FONT_SIZE, unicode=True
        )
        self.refresh()

    def refresh(self):
        """Sync buttons and progress summary with saved progress."""
        progress = storyProgress.load()
        started = progress["started"]
        finished = progress["finished"]
        self.continue_button.set_enabled(started and not finished)
        self.restart_button.set_enabled(started)
        self.start_button.set_text(
            "Câu chuyện mới" if started else "Bắt đầu câu chuyện"
        )
        completed = len(progress["completed"])
        total = len(settings.STORY_BATTLES)
        endings = ", ".join(progress["endings"]) or "chưa có"
        unlocked = len(progress["unlocked_items"])
        status = (
            f"Tiến độ: đã thắng {completed}/{total} trận  |  "
            f"Sợi dây: {progress['threads']}  |  Ending: {endings}  |  "
            f"Item đã mở khóa: {unlocked}"
        )
        lines = SUMMARY_LINES + (status,)
        if self.guide_panel.lines != lines:
            self.guide_panel.lines = lines
            self.guide_panel.height = self.guide_panel.measure_height(
                self.guide_panel.width
            )
            self.guide_panel._render()
            self.guide_panel._rendered_size = (
                self.guide_panel.width,
                self.guide_panel.height,
            )
        self._laid_out_size = None

    def confirm_restart(self):
        self.flow.open_dialog(
            Dialog(
                "Chơi lại từ đầu?",
                [
                    ("Có", self._confirmed_restart),
                    ("Không", self.flow.close_dialog),
                ],
                unicode=True,
                height=settings.DIALOG_HEIGHT,
            )
        )

    def _confirmed_restart(self):
        self.flow.close_dialog()
        self.flow.new_story()

    def open_guide(self):
        dialog_width = min(
            settings.STORY_GUIDE_DIALOG_WIDTH, settings.WINDOW_WIDTH - 80
        )
        width = dialog_width - 2 * settings.DIALOG_PADDING
        panel = GuidePanel(
            lines=GUIDE_LINES, width=width, title="HƯỚNG DẪN STORY MODE"
        )
        needed = panel.measure_height(width)
        height = min(
            settings.WINDOW_HEIGHT - 40,
            max(settings.DIALOG_HEIGHT, needed + 225),
        )
        self.flow.open_dialog(
            Dialog(
                "Hướng dẫn Story Mode",
                [("Đóng", self.flow.close_dialog)],
                widgets=[panel],
                unicode=True,
                height=height,
                width=dialog_width,
            )
        )

    def arrange(self, surface):
        width, height = surface.get_size()
        center_x = width // 2
        panel_width = max(320, min(settings.STORY_GUIDE_PANEL_WIDTH, width - 80))
        self.guide_panel.set_width(panel_width)
        self.guide_panel.rect.midtop = (center_x, 108)
        start_y = self.guide_panel.rect.bottom + 22
        gap = 12
        step_x = 380 + gap
        step_y = 54 + gap
        half = step_x // 2
        self.start_button.rect.midtop = (center_x - half, start_y)
        self.continue_button.rect.midtop = (center_x + half, start_y)
        self.restart_button.rect.midtop = (center_x - half, start_y + step_y)
        self.guide_button.rect.midtop = (center_x + half, start_y + step_y)
        self.back_button.rect.midtop = (center_x, start_y + 2 * step_y)

    def render(self, surface):
        surface.blit(self.background(surface), (0, 0))
        self._render_bg_fx(surface)
        width = surface.get_width()
        title = self.title_font.render(
            settings.STORY_TITLE, True, settings.NEON_CYAN
        )
        surface.blit(title, title.get_rect(midtop=(width // 2, 18)))
        subtitle = self.subtitle_font.render(
            "STORY MODE — Hành trình qua những ván cờ",
            True,
            settings.CAPTION_COLOR,
        )
        surface.blit(subtitle, subtitle.get_rect(midtop=(width // 2, 70)))
        self.sprites.draw(surface)
