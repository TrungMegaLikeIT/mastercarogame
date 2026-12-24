"""Story Mode visual-novel screen: script lines, choices, finale and endings."""
import pygame

import assets
import config
import settings
import storyData
import storyProgress
from Button import Button
from screen import Screen
from storyScript import StoryVM, format_line

CREDITS_LINES = (
    "VÁN CỜ KHÔNG CHỊU TÀN",
    "Story Mode — Cờ Caro (Omok)",
    "Kịch bản: kich_ban_storymode_day_du.docx",
    "Nhóm Bàn Cuối: Trung, Khoa, Huy, Quang, Đức, Kiệt và bạn",
    "Cảm ơn bạn đã chơi.",
    "Mở khóa: PvP / Endless với đầy đủ item (Lock, Chocolate bar).",
)


def _wrap(font, text, max_width):
    lines = []
    for paragraph in text.split("\n"):
        current = ""
        for word in paragraph.split():
            candidate = word if not current else current + " " + word
            if not current or font.size(candidate)[0] <= max_width:
                current = candidate
            else:
                lines.append(current)
                current = word
        lines.append(current)
    return lines or [""]


class StorySceneScreen(Screen):
    """Visual-novel renderer and interpreter driver for the campaign script."""

    def __init__(self, flow):
        super().__init__()
        self.flow = flow
        self.vm = None
        self.current = None
        self.line_kind = "n"
        self.speaker = ""
        self.line_text = ""
        self.choice_buttons = []
        self.choice_options = []
        self.action_buttons = []
        self._dynamic_buttons = []
        self.ending_name = None
        self.final_cells = []
        self.final_empty_rect = None
        self.final_empty_index = 4
        self.final_done = False
        self._size = (settings.WINDOW_WIDTH, settings.WINDOW_HEIGHT)
        self._body_fonts = {
            size: assets.font(size, unicode=True)
            for size in (settings.STORY_SCENE_TEXT_FONT_SIZE, 22, 20, 18)
        }
        self._speaker_font = assets.font(
            settings.STORY_SCENE_SPEAKER_FONT_SIZE, unicode=True
        )
        self._sys_font = assets.font(20, unicode=True)
        self._chapter_font = assets.font(
            settings.STORY_SCENE_CHAPTER_FONT_SIZE, unicode=True
        )
        self._location_font = assets.font(
            settings.STORY_SCENE_LOCATION_FONT_SIZE, unicode=True
        )
        self._title_font = assets.font(
            settings.STORY_SCENE_TITLE_FONT_SIZE, unicode=True
        )
        self._ending_font = assets.font(
            settings.STORY_SCENE_ENDING_FONT_SIZE, unicode=True
        )
        self._credit_font = assets.font(19, unicode=True)
        self._hud_font = assets.font(
            settings.STORY_SCENE_HUD_FONT_SIZE, unicode=True
        )
        self._hint_font = assets.font(15, unicode=True)

    # -- lifecycle -------------------------------------------------------
    def start_new(self):
        self._reset_view()
        self.vm = StoryVM(storyProgress.load())
        self._advance()

    def resume(self):
        data = storyProgress.load()
        self._reset_view()
        self.vm = StoryVM(data)
        self._advance()

    def _reset_view(self):
        self._clear_dynamic()
        self.current = None
        self.ending_name = None
        self.line_kind = "n"
        self.speaker = ""
        self.line_text = ""
        self.choice_options = []
        self.final_cells = []
        self.final_empty_rect = None
        self.final_done = False

    def _clear_dynamic(self):
        for button in list(self._dynamic_buttons):
            button.kill()
        self._dynamic_buttons = []
        self.choice_buttons = []
        self.action_buttons = []

    def _save(self, pc=None):
        if self.vm is not None:
            data = self.vm.save(pc=pc)
            self.vm.endings = list(data["endings"])
            self.vm.unlocked_items = list(data["unlocked_items"])
            self.vm.free_items_unlocked = data["free_items_unlocked"]
            self.vm.finished = data["finished"]

    # -- interpreter driver ---------------------------------------------
    def _advance(self):
        if self.vm is None:
            return
        while True:
            op = self.vm.next_op()
            if op is None:
                self._clear_dynamic()
                self.current = None
                self._save()
                self.flow.open_story()
                return
            kind = op[0]
            if kind == "__checkpoint__":
                self._save()
                continue
            if kind in ("say", "n", "sys"):
                self.current = op
                self._clear_dynamic()
                self.line_kind, self.speaker, self.line_text = format_line(
                    op, config.username()
                )
                self._save(self.vm.pc - 1)
                return
            if kind == "choice":
                self._show_choice(op)
                self._save(self.vm.pc - 1)
                return
            if kind == "battle":
                self._clear_dynamic()
                self._save()
                self.flow.enter_story_battle(op[1])
                return
            if kind == "final_move":
                self._show_final_move()
                self._save(self.vm.pc - 1)
                return
            if kind == "ending":
                self._show_ending(op[1])
                return

    def _show_choice(self, op):
        self.current = op
        entry = op[1]
        self.line_kind = "choice"
        self.speaker = ""
        self.line_text = entry["title"]
        self._clear_dynamic()
        self.choice_options = entry["options"]
        width = self._choice_width()
        buttons = []
        for index, option in enumerate(self.choice_options):
            enabled = self.vm.option_enabled(option)
            text = option["text"]
            if not enabled:
                text += "  [Khóa: cần 2 Sợi dây]"
            button = Button(
                text,
                lambda i=index, opts=self.choice_options: self._choose(i, opts),
                width=width,
                height=settings.STORY_SCENE_CHOICE_HEIGHT,
                color="green" if enabled else "grey",
                font_size=settings.STORY_SCENE_CHOICE_FONT_SIZE,
                unicode=True,
            )
            if not enabled:
                button.set_enabled(False)
            buttons.append(button)
        self.sprites.add(*buttons)
        self.choice_buttons = buttons
        self._dynamic_buttons = list(buttons)
        self._layout_choice()

    def _choose(self, index, options):
        if self.vm is None:
            return False
        if not self.vm.apply_choice(options, index):
            return False
        self._clear_dynamic()
        self.current = None
        self.line_kind = "n"
        self.speaker = ""
        self.line_text = ""
        self._advance()
        return True

    def _show_final_move(self):
        self.current = ("final_move",)
        self.line_kind = "final"
        self.speaker = ""
        self.line_text = "Đặt quân thứ năm."
        self._clear_dynamic()
        self.final_done = False
        self.final_empty_index = 4
        self._layout_final()

    def _complete_final_move(self):
        if self.final_done or self.current is None or self.current[0] != "final_move":
            return False
        self.final_done = True
        self.current = None
        self.line_kind = "n"
        self.line_text = ""
        self._advance()
        return True

    def _show_ending(self, name):
        self.current = ("ending", name)
        self.ending_name = name
        self.line_kind = "ending"
        self.speaker = ""
        self.line_text = ""
        self._clear_dynamic()
        data = self.flow.finish_story_ending(name)
        self.vm.endings = list(data["endings"])
        self.vm.unlocked_items = list(data["unlocked_items"])
        self.vm.free_items_unlocked = data["free_items_unlocked"]
        self.vm.finished = data["finished"]
        self._save(self.vm.pc - 1)
        info = storyData.STORY_ENDING_INFO[name]
        if name == "false":
            callback = self.return_to_question
            color = "red"
        elif name == "true":
            callback = self.flow.open_story
            color = "green"
        else:
            callback = self._retry_checkpoint
            color = "blue"
        button = Button(
            info["action"],
            callback,
            width=440,
            height=54,
            color=color,
            font_size=20,
            unicode=True,
        )
        self.sprites.add(button)
        self.action_buttons = [button]
        self._dynamic_buttons = [button]
        self._layout_ending_button()

    def return_to_question(self):
        if self.vm is None:
            return False
        self.vm.restart_at_question()
        self.ending_name = None
        self.current = None
        self._clear_dynamic()
        self._save()
        self._advance()
        return True

    def _retry_checkpoint(self):
        if not self.flow.retry_story_checkpoint():
            self.flow.open_story()

    # -- layout helpers --------------------------------------------------
    def _choice_width(self):
        return min(settings.STORY_SCENE_CHOICE_WIDTH, self._size[0] - 60)

    def _layout_choice(self):
        if not self.choice_buttons:
            return
        width, height = self._size
        step = (
            settings.STORY_SCENE_CHOICE_HEIGHT + settings.STORY_SCENE_CHOICE_GAP
        )
        total = len(self.choice_buttons) * step - settings.STORY_SCENE_CHOICE_GAP
        top = height // 2 - total // 2 - 30
        for index, button in enumerate(self.choice_buttons):
            button.rect.midtop = (width // 2, top + index * step)

    def _layout_final(self):
        width, height = self._size
        cell = settings.STORY_SCENE_FINAL_CELL
        gap = 14
        total = 5 * cell + 4 * gap
        left = width // 2 - total // 2
        top = height // 2 - cell // 2 - 40
        self.final_cells = [
            pygame.Rect(left + index * (cell + gap), top, cell, cell)
            for index in range(5)
        ]
        self.final_empty_rect = self.final_cells[self.final_empty_index]

    def _layout_ending_button(self):
        if not self.action_buttons:
            return
        width, height = self._size
        self.action_buttons[0].rect.midbottom = (
            width // 2,
            height - settings.STORY_SCENE_BOX_MARGIN,
        )

    def arrange(self, surface):
        self._size = surface.get_size()
        self._layout_choice()
        self._layout_ending_button()
        if self.line_kind == "final":
            self._layout_final()

    # -- input -----------------------------------------------------------
    def handle_event(self, event):
        kind = self.current[0] if self.current else None
        if kind == "choice":
            for button in list(self.choice_buttons):
                button.handle_event(event)
            if event.type == pygame.KEYDOWN and event.key in (
                pygame.K_1,
                pygame.K_2,
                pygame.K_3,
            ):
                index = event.key - pygame.K_1
                if index < len(self.choice_options):
                    self._choose(index, self.choice_options)
            return
        if kind == "ending":
            for button in list(self.action_buttons):
                button.handle_event(event)
            return
        if kind == "final_move":
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                if (
                    self.final_empty_rect is not None
                    and self.final_empty_rect.collidepoint(event.pos)
                ):
                    self._complete_final_move()
            elif event.type == pygame.KEYDOWN and event.key in (
                pygame.K_SPACE,
                pygame.K_RETURN,
                pygame.K_KP_ENTER,
            ):
                self._complete_final_move()
            return
        if kind in ("say", "n", "sys"):
            advance = False
            if event.type == pygame.KEYDOWN and event.key in (
                pygame.K_SPACE,
                pygame.K_RETURN,
                pygame.K_KP_ENTER,
            ):
                advance = True
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                advance = True
            if advance:
                self._advance()

    # -- rendering -------------------------------------------------------
    def _wrap_box_text(self, text, max_width, max_height):
        for size in (settings.STORY_SCENE_TEXT_FONT_SIZE, 22, 20, 18):
            font = self._body_fonts[size]
            lines = _wrap(font, text, max_width)
            if len(lines) * (font.get_linesize() + 2) <= max_height:
                return font, lines
        font = self._body_fonts[18]
        return font, _wrap(font, text, max_width)

    def _draw_top(self, surface):
        width, height = surface.get_size()
        chapter = ""
        location = ""
        if self.vm is not None:
            chapter = str(self.vm.vars.get("chapter", "") or "")
            location = str(self.vm.vars.get("location", "") or "")
        if chapter:
            title = self._chapter_font.render(
                chapter, True, settings.NEON_CYAN
            )
            surface.blit(title, title.get_rect(midtop=(width // 2, 18)))
        else:
            title = self._title_font.render(
                settings.STORY_TITLE, True, settings.NEON_CYAN
            )
            surface.blit(title, title.get_rect(midtop=(width // 2, 18)))
        if location:
            loc = self._location_font.render(
                location, True, settings.NEON_AMBER
            )
            surface.blit(loc, loc.get_rect(midtop=(width // 2, 48)))

    def _draw_hud(self, surface):
        if self.vm is None or not self.vm.vars.get("hud"):
            return
        vars_ = self.vm.vars
        width, height = surface.get_size()
        panel_w = min(760, width - 120)
        panel_h = settings.STORY_SCENE_HUD_HEIGHT + 26
        rect = pygame.Rect(0, 0, panel_w, panel_h)
        rect.midtop = (width // 2, 86)
        panel = pygame.Surface(rect.size, pygame.SRCALPHA)
        pygame.draw.rect(
            panel, (*settings.BG_PANEL, 240), panel.get_rect(), border_radius=10
        )
        pygame.draw.rect(
            panel, settings.NEON_MAGENTA, panel.get_rect(), width=2, border_radius=10
        )
        enemy_hp = int(vars_.get("enemy_hp", 0))
        enemy_max = max(1, int(vars_.get("enemy_max", settings.STORY_FINALE_ENEMY_MAX)))
        player_hp = int(vars_.get("player_hp", 0))
        player_max = max(
            1, int(vars_.get("player_max", settings.STORY_FINALE_PLAYER_MAX))
        )
        font = self._hud_font
        y = 10
        for label, hp, max_hp, color in (
            ("TRUNG", enemy_hp, enemy_max, settings.NEON_MAGENTA),
            ("BẠN", player_hp, player_max, settings.NEON_EMERALD),
        ):
            text = font.render(f"{label}: {hp}/{max_hp} HP", True, settings.TEXT_COLOR)
            panel.blit(text, (16, y))
            bar_rect = pygame.Rect(270, y + 4, panel_w - 290, 16)
            pygame.draw.rect(panel, (24, 30, 50), bar_rect, border_radius=4)
            ratio = max(0.0, min(1.0, hp / max_hp))
            fill = bar_rect.copy()
            fill.width = int(bar_rect.width * ratio)
            if fill.width > 0:
                pygame.draw.rect(panel, color, fill, border_radius=4)
            pygame.draw.rect(panel, color, bar_rect, width=1, border_radius=4)
            y += 24
        tags = []
        if vars_.get("shield"):
            tags.append("Shield vĩnh viễn")
        if vars_.get("dark_lock"):
            tags.append("Dark lock")
        note = vars_.get("note")
        if note:
            tags.append(str(note))
        if tags:
            tag_surf = self._hint_font.render(
                "  |  ".join(tags), True, settings.NEON_AMBER
            )
            panel.blit(tag_surf, (14, panel_h - 22))
        surface.blit(panel, rect.topleft)

    def _draw_dialogue_box(self, surface):
        width, height = surface.get_size()
        margin = settings.STORY_SCENE_BOX_MARGIN
        box_h = settings.STORY_SCENE_BOX_HEIGHT
        rect = pygame.Rect(margin, height - margin - box_h, width - 2 * margin, box_h)
        panel = pygame.Surface(rect.size, pygame.SRCALPHA)
        accent = settings.NEON_AMBER if self.line_kind == "sys" else settings.NEON_CYAN
        if self.line_kind == "n":
            accent = settings.NEON_VIOLET
        pygame.draw.rect(panel, (*settings.BG_PANEL, 244), panel.get_rect(), border_radius=14)
        pygame.draw.rect(panel, accent, panel.get_rect(), width=2, border_radius=14)
        padding = settings.STORY_SCENE_PADDING
        y = padding - 6
        if self.line_kind == "say" and self.speaker:
            speaker = self._speaker_font.render(self.speaker, True, accent)
            panel.blit(speaker, (padding, y))
            y += speaker.get_height() + 6
        elif self.line_kind == "sys":
            speaker = self._speaker_font.render("HỆ THỐNG", True, accent)
            panel.blit(speaker, (padding, y))
            y += speaker.get_height() + 6
        max_w = rect.width - 2 * padding
        max_h = rect.bottom - padding - 24 - (rect.top + y)
        font, lines = self._wrap_box_text(self.line_text, max_w, max_h)
        line_h = font.get_linesize() + 2
        color = settings.TEXT_COLOR if self.line_kind != "sys" else settings.NEON_AMBER
        for line in lines:
            rendered = font.render(line, True, color)
            panel.blit(rendered, (padding, y))
            y += line_h
        hint = self._hint_font.render(
            "Space / Enter / Click để tiếp tục", True, settings.CAPTION_COLOR
        )
        panel.blit(
            hint,
            hint.get_rect(bottomright=(rect.width - padding, rect.height - 12)),
        )
        surface.blit(panel, rect.topleft)

    def _draw_choice(self, surface):
        width, height = surface.get_size()
        title = self._speaker_font.render(self.line_text, True, settings.NEON_AMBER)
        surface.blit(title, title.get_rect(midtop=(width // 2, 120)))
        self.sprites.draw(surface)

    def _draw_final(self, surface):
        width, height = surface.get_size()
        if not self.final_cells:
            self._layout_final()
        cell = settings.STORY_SCENE_FINAL_CELL
        for index, rect in enumerate(self.final_cells):
            pygame.draw.rect(surface, (16, 22, 42), rect, border_radius=8)
            if index == self.final_empty_index:
                border = settings.NEON_AMBER
                thick = 3
            else:
                border = settings.NEON_CYAN
                thick = 2
            pygame.draw.rect(surface, border, rect, width=thick, border_radius=8)
            if index != self.final_empty_index:
                cx, cy = rect.center
                size = cell // 3
                pygame.draw.line(
                    surface, settings.NEON_CYAN,
                    (cx - size, cy - size), (cx + size, cy + size), 6,
                )
                pygame.draw.line(
                    surface, settings.NEON_CYAN,
                    (cx - size, cy + size), (cx + size, cy - size), 6,
                )
        prompt = self._speaker_font.render(
            "Đặt quân thứ năm — chạm vào ô trống", True, settings.NEON_AMBER
        )
        top = self.final_cells[0].top if self.final_cells else height // 2
        surface.blit(prompt, prompt.get_rect(midbottom=(width // 2, top - 18)))
        self._draw_dialogue_box(surface)

    def _draw_ending(self, surface):
        width, height = surface.get_size()
        info = storyData.STORY_ENDING_INFO[self.ending_name]
        if self.ending_name == "bad":
            tint = (30, 6, 40)
        elif self.ending_name == "true":
            tint = (6, 26, 34)
        else:
            tint = (16, 18, 36)
        surface.fill(tint)
        self._render_bg_fx(surface)
        title = self._ending_font.render(info["title"], True, settings.NEON_CYAN)
        surface.blit(title, title.get_rect(midtop=(width // 2, 40)))
        subtitle = self._speaker_font.render(
            info["subtitle"], True, settings.NEON_AMBER
        )
        surface.blit(subtitle, subtitle.get_rect(midtop=(width // 2, 92)))
        y = 150
        for line in CREDITS_LINES:
            rendered = self._credit_font.render(line, True, settings.TEXT_COLOR)
            surface.blit(rendered, rendered.get_rect(midtop=(width // 2, y)))
            y += settings.STORY_SCENE_CREDITS_LINE_HEIGHT
        threads = self.vm.threads if self.vm is not None else 0
        bonds = self.vm.bonds if self.vm is not None else {}
        stats = f"Sợi dây: {threads}"
        bond_parts = [
            f"{settings.STORY_BOND_NAMES[key]}: {bonds.get(key, 0)}"
            for key in settings.STORY_BOND_ORDER
            if bonds.get(key, 0) > 0
        ]
        if bond_parts:
            stats += "   |   Gắn kết: " + ", ".join(bond_parts)
        stats_surf = self._credit_font.render(stats, True, settings.NEON_EMERALD)
        surface.blit(stats_surf, stats_surf.get_rect(midtop=(width // 2, y + 10)))
        y += 60
        if self.ending_name == "false" and threads < settings.STORY_TRUE_ENDING_THREADS:
            hint = self._speaker_font.render(
                info.get("hint", ""), True, settings.NEON_AMBER
            )
            surface.blit(hint, hint.get_rect(midtop=(width // 2, y + 16)))
        elif self.ending_name in ("false", "true"):
            unlock = self._credit_font.render(
                "Đã mở khóa toàn bộ item cho chế độ tự do.", True, settings.NEON_EMERALD
            )
            surface.blit(
                unlock, unlock.get_rect(midtop=(width // 2, y + 20))
            )
        if self.ending_name == "bad":
            note = self._credit_font.render(
                "Tờ phao đã rách — trở lại checkpoint trước Phase 1 để thử lại.",
                True,
                settings.NEON_AMBER,
            )
            surface.blit(note, note.get_rect(midtop=(width // 2, y + 20)))
        self.sprites.draw(surface)

    def render(self, surface):
        if self.ending_name is not None:
            self._draw_ending(surface)
            return
        surface.blit(self.background(surface), (0, 0))
        self._render_bg_fx(surface)
        if self.vm is not None and self.vm.vars.get("dark_lock"):
            overlay = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
            overlay.fill((40, 0, 70, 70))
            surface.blit(overlay, (0, 0))
        self._draw_top(surface)
        self._draw_hud(surface)
        if self.line_kind == "choice":
            self._draw_choice(surface)
            return
        if self.line_kind == "final":
            self._draw_final(surface)
            return
        self._draw_dialogue_box(surface)
