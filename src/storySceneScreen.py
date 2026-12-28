"""Story Mode visual-novel screen: script lines, choices, finale and endings."""
import pygame

import assets
import cyberUI
import config
import settings
import storyArt
import storyData
import storyProgress
from Button import Button
from screen import Screen
from storyScript import (
    StoryVM,
    clean_choice_title,
    clean_option_text,
    format_line,
    is_hidden_stage_direction,
)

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
        self._chat_messages = []
        self._reveal_start = 0
        self._reveal_done = True
        self._hud_disp_hp = {}
        self._hud_trail_hp = {}
        self._hud_trail_until = {}
        self._hud_last_ms = 0
        self._last_location = ""
        self._art_cache = {}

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
        self._chat_messages = []
        self._reveal_start = 0
        self._reveal_done = True
        self._hud_disp_hp = {}
        self._hud_trail_hp = {}
        self._hud_trail_until = {}
        self._hud_last_ms = 0
        self._last_location = ""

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
                loc = str(self.vm.vars.get("location", "") or "")
                if loc != self._last_location:
                    self._last_location = loc
                    if loc != "Cảnh 0: Nhóm chat":
                        self._chat_messages = []
                # Skip production/stage-direction/stat-spec narration lines.
                if kind == "n" and is_hidden_stage_direction(op[1]):
                    continue
                self.current = op
                self._clear_dynamic()
                self.line_kind, self.speaker, self.line_text = format_line(
                    op, config.username(), clean=True
                )
                self._reveal_start = pygame.time.get_ticks()
                self._reveal_done = False
                if loc == "Cảnh 0: Nhóm chat":
                    self._chat_messages.append(
                        (self.line_kind, self.speaker, self.line_text)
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
            text = clean_option_text(option["text"])
            if not enabled:
                text += "  [Khóa]"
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
            buttons = [
                Button(
                    info["action"],
                    self.return_to_question,
                    width=360,
                    height=54,
                    color="red",
                    font_size=20,
                    unicode=True,
                ),
                Button(
                    "Về Story Menu",
                    self.flow.open_story,
                    width=260,
                    height=54,
                    color="grey",
                    font_size=20,
                    unicode=True,
                ),
            ]
        elif name == "true":
            buttons = [
                Button(
                    info["action"],
                    self.flow.open_story,
                    width=440,
                    height=54,
                    color="green",
                    font_size=20,
                    unicode=True,
                ),
            ]
        else:
            buttons = [
                Button(
                    info["action"],
                    self._retry_checkpoint,
                    width=440,
                    height=54,
                    color="blue",
                    font_size=20,
                    unicode=True,
                ),
            ]
        self.sprites.add(*buttons)
        self.action_buttons = buttons
        self._dynamic_buttons = list(buttons)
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
        y = height - settings.STORY_SCENE_BOX_MARGIN
        if len(self.action_buttons) == 1:
            self.action_buttons[0].rect.midbottom = (width // 2, y)
            return
        gap = 20
        total_w = sum(b.rect.width for b in self.action_buttons) + gap * (
            len(self.action_buttons) - 1
        )
        x = width // 2 - total_w // 2
        for button in self.action_buttons:
            button.rect.bottomleft = (x, y)
            x += button.rect.width + gap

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
                if not self._reveal_done:
                    self._reveal_done = True
                else:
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
        """Show only the chapter title; hide internal scene/location labels."""
        width, _height = surface.get_size()
        chapter = ""
        if self.vm is not None:
            chapter = str(self.vm.vars.get("chapter", "") or "")
        label = chapter or settings.STORY_TITLE
        title = self._chapter_font.render(label, True, settings.NEON_CYAN)
        surface.blit(title, title.get_rect(midtop=(width // 2, 22)))

    def _story_background(self, surface):
        """Use scene artwork when available, keeping the standard scene otherwise."""
        location = str(self.vm.vars.get("location", "")) if self.vm else ""
        name = next((name for prefix, name in settings.STORY_SCENE_BACKGROUNDS.items()
                     if location.startswith(prefix)), None)
        path = settings.STORY_BACKGROUNDS.get(name)
        if path is None:
            surface.blit(self.background(surface), (0, 0))
            return False
        surface.blit(assets.cover(path, surface.get_size()), (0, 0))
        return True

    def _draw_portrait(self, surface):
        if self.line_kind != "say":
            return
        speaker = self.speaker.upper()
        image = storyArt.portrait(speaker)
        if image is None:
            return
        width, height = surface.get_size()
        bottom = (height - settings.STORY_SCENE_BOX_MARGIN
                  - settings.STORY_SCENE_BOX_HEIGHT + settings.STORY_PORTRAIT_OVERLAP)
        scale = min((bottom - 70) / image.get_height(),
                    (width // 2) / image.get_width())
        if scale <= 0:
            return
        size = (max(1, round(image.get_width() * scale)),
                max(1, round(image.get_height() * scale)))
        key = (speaker, size, "portrait")
        if key not in self._art_cache:
            self._art_cache[key] = pygame.transform.smoothscale(image, size)
        rect = self._art_cache[key].get_rect(
            bottomright=(width - settings.STORY_ART_MARGIN, bottom - 8)
        )
        surface.blit(self._art_cache[key], rect)

    def _animate_hud_hp(self, key, target_hp, now_ms):
        prev_ms = self._hud_last_ms or now_ms
        dt = min(0.1, max(0.0, (now_ms - prev_ms) / 1000.0))
        if key not in self._hud_disp_hp:
            self._hud_disp_hp[key] = float(target_hp)
            self._hud_trail_hp[key] = float(target_hp)
            self._hud_trail_until[key] = now_ms
            return float(target_hp), float(target_hp)
        disp = self._hud_disp_hp[key]
        trail = self._hud_trail_hp[key]
        if target_hp < disp - 0.1:
            self._hud_trail_until[key] = now_ms + 320
        elif target_hp > trail:
            trail = float(target_hp)
        speed = max(35.0, abs(target_hp - disp) * 6.0)
        if disp < target_hp:
            disp = min(float(target_hp), disp + speed * dt)
        elif disp > target_hp:
            disp = max(float(target_hp), disp - speed * dt)
        if now_ms >= self._hud_trail_until.get(key, 0) and trail > disp:
            trail = max(disp, trail - max(25.0, (trail - disp) * 4.5) * dt)
        self._hud_disp_hp[key] = disp
        self._hud_trail_hp[key] = trail
        return disp, trail

    def _draw_hud(self, surface):
        if self.vm is None or not self.vm.vars.get("hud"):
            return
        vars_ = self.vm.vars
        now_ms = pygame.time.get_ticks()
        width, _height = surface.get_size()
        panel_w = min(760, width - 120)
        panel_h = settings.STORY_SCENE_HUD_HEIGHT + 28
        rect = pygame.Rect(0, 0, panel_w, panel_h)
        rect.midtop = (width // 2, 74)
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
        for key, label, hp, max_hp, color in (
            ("enemy", "TRUNG", enemy_hp, enemy_max, settings.NEON_MAGENTA),
            ("player", "BẠN", player_hp, player_max, settings.NEON_EMERALD),
        ):
            disp_hp, trail_hp = self._animate_hud_hp(key, hp, now_ms)
            text = font.render(f"{label}: {hp}/{max_hp} HP", True, settings.TEXT_COLOR)
            panel.blit(text, (16, y))
            bar_rect = pygame.Rect(270, y + 4, panel_w - 290, 16)
            pygame.draw.rect(panel, (24, 30, 50), bar_rect, border_radius=4)
            trail_ratio = max(0.0, min(1.0, trail_hp / max_hp))
            if trail_ratio > 0:
                tfill = bar_rect.copy()
                tfill.width = int(bar_rect.width * trail_ratio)
                pygame.draw.rect(panel, (255, 220, 140), tfill, border_radius=4)
            ratio = max(0.0, min(1.0, disp_hp / max_hp))
            if ratio > 0:
                fill = bar_rect.copy()
                fill.width = int(bar_rect.width * ratio)
                pygame.draw.rect(panel, color, fill, border_radius=4)
            pygame.draw.rect(panel, color, bar_rect, width=1, border_radius=4)
            y += 26
        self._hud_last_ms = now_ms
        tags = []
        if vars_.get("shield"):
            tags.append("Shield")
        if vars_.get("dark_lock"):
            tags.append("Dark lock")
        if tags:
            tag_surf = self._hint_font.render(
                "  |  ".join(tags), True, settings.NEON_AMBER
            )
            panel.blit(tag_surf, (16, panel_h - 22))
        surface.blit(panel, rect.topleft)

    def _speaker_accent(self):
        if self.line_kind == "sys":
            return settings.NEON_AMBER
        if self.line_kind == "n":
            return settings.NEON_VIOLET
        return settings.STORY_SPEAKER_COLORS.get(self.speaker, settings.NEON_CYAN)

    def _visible_line_text(self):
        if self._reveal_done:
            return self.line_text
        elapsed = max(0, pygame.time.get_ticks() - self._reveal_start)
        shown = int(elapsed * 0.065)
        if shown >= len(self.line_text):
            self._reveal_done = True
            return self.line_text
        return self.line_text[:shown]

    def _draw_chat_scene(self, surface):
        width, height = surface.get_size()
        card_w = min(680, width - 120)
        card_top = 80
        card_h = max(260, height - card_top - 42)
        card = pygame.Rect(width // 2 - card_w // 2, card_top, card_w, card_h)
        panel = pygame.Surface(card.size, pygame.SRCALPHA)
        pygame.draw.rect(panel, (12, 16, 30, 244), panel.get_rect(), border_radius=18)
        pygame.draw.rect(panel, settings.NEON_CYAN, panel.get_rect(), width=2, border_radius=18)
        header = pygame.Rect(0, 0, card_w, 54)
        pygame.draw.rect(
            panel, (22, 30, 52, 255), header,
            border_top_left_radius=18, border_top_right_radius=18,
        )
        title = self._speaker_font.render("Hội Bàn Cuối", True, settings.NEON_CYAN)
        panel.blit(title, title.get_rect(midleft=(20, header.centery)))
        sub = self._hint_font.render("7 thành viên", True, settings.CAPTION_COLOR)
        panel.blit(sub, sub.get_rect(midright=(card_w - 20, header.centery)))

        # Build message bubbles from bottom up so latest message is always visible.
        body_top = 64
        body_bottom = card_h - 38
        max_bubble_w = int(card_w * 0.72)
        msg_font = self._body_fonts[20]
        name_font = self._hint_font
        rendered_items = []
        for idx, (m_kind, m_speaker, m_text) in enumerate(self._chat_messages):
            is_last = idx == len(self._chat_messages) - 1
            text = self._visible_line_text() if is_last else m_text
            if m_kind == "say":
                lines = _wrap(msg_font, text, max_bubble_w - 24)
                rendered_items.append(("msg", m_speaker, lines))
            else:
                lines = _wrap(name_font, text, card_w - 60)
                rendered_items.append(("meta", "", lines))

        y = body_bottom
        for item_kind, sender, lines in reversed(rendered_items):
            if item_kind == "meta":
                lh = name_font.get_linesize() + 2
                h = len(lines) * lh + 6
                y -= h + 8
                if y < body_top:
                    break
                cur_y = y + 3
                for line in lines:
                    s = name_font.render(line, True, settings.CAPTION_COLOR)
                    panel.blit(s, s.get_rect(midtop=(card_w // 2, cur_y)))
                    cur_y += lh
            else:
                is_me = sender == "BẠN"
                lh = msg_font.get_linesize() + 2
                bw = min(
                    max_bubble_w,
                    max(msg_font.size(l)[0] for l in lines) + 24,
                )
                bh = len(lines) * lh + 16
                name_h = 0 if is_me else name_font.get_linesize() + 2
                y -= bh + name_h + 10
                if y < body_top:
                    break
                bx = card_w - 18 - bw if is_me else 18
                if not is_me:
                    sc = settings.STORY_SPEAKER_COLORS.get(sender, settings.NEON_CYAN)
                    panel.blit(name_font.render(sender, True, sc), (bx + 4, y))
                brect = pygame.Rect(bx, y + name_h, bw, bh)
                bg = (22, 92, 86, 245) if is_me else (30, 38, 64, 245)
                border = settings.NEON_EMERALD if is_me else (68, 86, 126)
                pygame.draw.rect(panel, bg, brect, border_radius=12)
                pygame.draw.rect(panel, border, brect, width=1, border_radius=12)
                ty = brect.top + 8
                for line in lines:
                    panel.blit(
                        msg_font.render(line, True, settings.TEXT_COLOR),
                        (brect.left + 12, ty),
                    )
                    ty += lh

        hint = self._hint_font.render(
            "Space / Enter / Click để tiếp tục", True, settings.CAPTION_COLOR
        )
        panel.blit(hint, hint.get_rect(midbottom=(card_w // 2, card_h - 10)))
        surface.blit(panel, card.topleft)

    def _draw_dialogue_box(self, surface):
        width, height = surface.get_size()
        margin = settings.STORY_SCENE_BOX_MARGIN
        box_h = settings.STORY_SCENE_BOX_HEIGHT
        rect = pygame.Rect(margin, height - margin - box_h, width - 2 * margin, box_h)
        panel = pygame.Surface(rect.size, pygame.SRCALPHA)
        accent = self._speaker_accent()
        pygame.draw.rect(panel, (*settings.BG_PANEL, 244), panel.get_rect(), border_radius=14)
        pygame.draw.rect(panel, accent, panel.get_rect(), width=2, border_radius=14)
        cyberUI.frame(panel, panel.get_rect(), accent, pygame.time.get_ticks() * 0.001)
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
        shown_text = self._visible_line_text()
        font, lines = self._wrap_box_text(self.line_text, max_w, max_h)
        line_h = font.get_linesize() + 2
        color = settings.TEXT_COLOR if self.line_kind != "sys" else settings.NEON_AMBER
        remaining_chars = len(shown_text)
        for line in lines:
            if remaining_chars <= 0:
                break
            part = line[:remaining_chars]
            remaining_chars -= len(line) + 1
            rendered = font.render(part, True, color)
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
        width, _height = surface.get_size()
        prompt = clean_choice_title(self.line_text)
        title = self._speaker_font.render(prompt, True, settings.NEON_AMBER)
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
        y = 160
        for line in CREDITS_LINES:
            rendered = self._credit_font.render(line, True, settings.TEXT_COLOR)
            surface.blit(rendered, rendered.get_rect(midtop=(width // 2, y)))
            y += settings.STORY_SCENE_CREDITS_LINE_HEIGHT
        y += 30
        threads = self.vm.threads if self.vm is not None else 0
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
        has_art = self._story_background(surface)
        if not has_art:
            self._render_bg_fx(surface)
        else:
            cyberUI.chassis(surface, pygame.time.get_ticks() * 0.001)
        if not (self.vm is not None
                and self.vm.vars.get("location") == "Cảnh 0: Nhóm chat"):
            self._draw_portrait(surface)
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
        if (
            self.vm is not None
            and self.vm.vars.get("location") == "Cảnh 0: Nhóm chat"
            and self._chat_messages
        ):
            self._draw_chat_scene(surface)
            return
        self._draw_dialogue_box(surface)
