"""Story Mode hub screen: brief guide, stage select and progress unlocking."""
import assets
import settings
import storyProgress
from Button import Button
from dialog import Dialog
from screen import Screen
from storyGuide import GUIDE_LINES, SUMMARY_LINES, GuidePanel


class StoryScreen(Screen):
    """Stage select for Story Mode (3 stages, sequential unlock)."""

    def __init__(self, flow):
        super().__init__()
        self.flow = flow
        self.guide_panel = GuidePanel(
            lines=SUMMARY_LINES,
            width=settings.STORY_GUIDE_PANEL_WIDTH,
            title="STORY MODE BRIEFING",
        )
        colors = ("green", "blue", "red")
        self.stage_buttons = []
        for index, stage in enumerate(settings.STORY_STAGES):
            button = Button(
                f"Stage {index + 1}: {stage['name']}",
                lambda i=index: self.flow.start_story_stage(i),
                width=settings.STORY_STAGE_BUTTON_WIDTH,
                height=settings.STORY_STAGE_BUTTON_HEIGHT,
                color=colors[index % len(colors)],
                font_size=settings.STORY_STAGE_FONT_SIZE,
                unicode=True,
            )
            self.stage_buttons.append(button)
        self.guide_button = Button(
            "Guide",
            self.open_guide,
            width=settings.STORY_SIDE_BUTTON_WIDTH,
            height=settings.STORY_SIDE_BUTTON_HEIGHT,
            color="blue",
            font_size=settings.STORY_SIDE_FONT_SIZE,
        )
        self.back_button = Button(
            "Back",
            flow.back_to_start,
            width=settings.STORY_SIDE_BUTTON_WIDTH,
            height=settings.STORY_SIDE_BUTTON_HEIGHT,
            color="grey",
            font_size=settings.STORY_SIDE_FONT_SIZE,
        )
        self.sprites.add(
            self.guide_panel,
            *self.stage_buttons,
            self.guide_button,
            self.back_button,
        )
        self.title_font = assets.font(settings.STORY_TITLE_FONT_SIZE, unicode=True)
        self.subtitle_font = assets.font(
            settings.STORY_SUBTITLE_FONT_SIZE, unicode=True
        )
        self.refresh()

    def refresh(self):
        """Sync stage buttons with saved progress (unlocked / cleared)."""
        progress = storyProgress.load()
        for index, (stage, button) in enumerate(
            zip(settings.STORY_STAGES, self.stage_buttons)
        ):
            bars = int(stage.get("bars", 1))
            hp_text = f"{stage['hp']} x{bars}" if bars > 1 else str(stage["hp"])
            text = (
                f"Stage {index + 1}: {stage['name']} | "
                f"HP {hp_text} | DMG {stage['damage']}"
            )
            if index in progress["completed"]:
                text += "  [CLEARED]"
            elif index >= progress["unlocked"]:
                text += "  [LOCKED]"
            button.set_text(text)
            button.set_enabled(index < progress["unlocked"])
        self._laid_out_size = None

    def open_guide(self):
        width = settings.DIALOG_WIDTH - 2 * settings.DIALOG_PADDING
        panel = GuidePanel(
            lines=GUIDE_LINES, width=width, title="STORY MODE GUIDE"
        )
        needed = panel.measure_height(width)
        height = min(700, max(settings.DIALOG_HEIGHT, needed + 225))
        self.flow.open_dialog(
            Dialog(
                "Story Mode Guide",
                [("Close", self.flow.close_dialog)],
                widgets=[panel],
                unicode=True,
                height=height,
            )
        )

    def arrange(self, surface):
        width, height = surface.get_size()
        center_x = width // 2
        panel_width = max(320, min(settings.STORY_GUIDE_PANEL_WIDTH, width - 80))
        self.guide_panel.set_width(panel_width)
        self.guide_panel.rect.midtop = (center_x, 108)
        stage_width = max(320, min(settings.STORY_STAGE_BUTTON_WIDTH, width - 80))
        for button in self.stage_buttons:
            if button.width != stage_width:
                button.width = stage_width
                button.set_text(button.text)
                button.rect = button.image.get_rect()
        bottom_y = (
            height - settings.BUTTON_MARGIN - settings.STORY_SIDE_BUTTON_HEIGHT // 2
        )
        offset = (
            settings.STORY_SIDE_BUTTON_WIDTH + settings.BUTTON_GAP
        ) // 2
        self.guide_button.rect.center = (center_x - offset, bottom_y)
        self.back_button.rect.center = (center_x + offset, bottom_y)
        top = self.guide_panel.rect.bottom + 20
        bottom_limit = (
            bottom_y - settings.STORY_SIDE_BUTTON_HEIGHT // 2 - 18
        )
        step = settings.STORY_STAGE_BUTTON_HEIGHT + settings.STORY_STAGE_GAP
        stage_total = len(self.stage_buttons) * step - settings.STORY_STAGE_GAP
        start = top + max(0, (bottom_limit - top - stage_total) // 2)
        for index, button in enumerate(self.stage_buttons):
            button.rect.midtop = (center_x, start + index * step)

    def render(self, surface):
        surface.blit(self.background(surface), (0, 0))
        self._render_bg_fx(surface)
        width = surface.get_width()
        title = self.title_font.render("STORY MODE", True, settings.NEON_CYAN)
        surface.blit(title, title.get_rect(midtop=(width // 2, 22)))
        subtitle = self.subtitle_font.render(
            "Choose a stage - winning unlocks the next stage and saves progress.",
            True,
            settings.CAPTION_COLOR,
        )
        surface.blit(subtitle, subtitle.get_rect(midtop=(width // 2, 74)))
        self.sprites.draw(surface)
