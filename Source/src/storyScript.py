"""Compiles the Story Mode script (storyData.STORY_BODY) into a flat program.

Instructions are tuples ``(kind, ...)``. Jumps store resolved indices; the VM
executes non-blocking instructions in a loop and returns blocking ones to the
visual-novel screen. State lives in the Story Mode progress data so the
campaign can be continued or restored from a checkpoint.
"""
import copy
import re

import storyData

BLOCKING_KINDS = {"say", "n", "sys", "choice", "battle", "final_move", "ending"}

# Stage directions / script notes that should not be shown to the player.
_HIDDEN_NARRATION_PREFIXES = (
    "Nền:",
    "Nền đen.",
    "Nhạc:",
    "Màn hình tắt.",
    "Màn hình tối",
    "Toàn cảnh.",
    "Hết hồi tưởng.",
    "Hồi tưởng theo lời",
    "Cận cảnh:",
    "Cận cảnh ",
    "Chen cảnh:",
    "HP về 0. Màn hình tối hẳn. Game kiểm tra",
    "Khoa: 50 HP,",
    "Tín đồ Trà sữa: 55 HP",
    "Cú đêm KTX: 65 HP",
    "Huy: 115 HP",
    "Người giữ chỗ: 70 HP",
    "Thợ cày deadline: 80 HP",
    "Quang: 140 HP",
    "Đức: 160 HP",
    "Thủ thư: 85 HP",
    "Kẻ săn học bổng: 95 HP",
    "Kiệt: 190 HP",
    "Trung: 250 HP",
    "Người chơi: 100 HP",
)

_STRIP_PREFIXES = (
    "Chữ trên nền đen: ",
    "Loa thư viện: ",
    "Cận cảnh: ",
)

_REWARD_SUFFIX_RE = re.compile(r"\s*\(\s*\+\d+[^)]*\)\s*$")
_INLINE_PAREN_RE = re.compile(r"\s*\([^)]*\)")


def clean_speaker(speaker):
    """Strip parenthetical stage/expression directions from a speaker label."""
    if not speaker:
        return ""
    return speaker.split(" (", 1)[0].strip()


def clean_dialogue_text(text):
    """Strip inline parenthetical acting cues from dialogue text."""
    if not text:
        return ""
    cleaned = _INLINE_PAREN_RE.sub("", text)
    return re.sub(r"\s{2,}", " ", cleaned).strip()


def clean_option_text(text):
    """Hide hidden stat rewards like '(+1 Sợi dây)' or '(+1 Gắn kết Huy)'."""
    return _REWARD_SUFFIX_RE.sub("", text).strip()


def clean_choice_title(title):
    """Strip the script prefix 'Lựa chọn — ' from choice prompts."""
    if title.startswith("Lựa chọn — "):
        return title[len("Lựa chọn — "):].strip()
    return title


def is_hidden_stage_direction(text):
    """True when a narration line is a production/script note rather than story."""
    stripped = text.strip()
    if not stripped:
        return True
    # Keep quote-bearing prefixes like 'Chữ trên nền đen: “Hai năm sau...”'
    # and 'Loa thư viện: “Thư viện sẽ đóng cửa...”'.
    if stripped.startswith(("Chữ trên nền đen: ", "Loa thư viện: ")):
        return False
    return stripped.startswith(_HIDDEN_NARRATION_PREFIXES)


def clean_narration_text(text):
    """Strip production labels from narration while keeping literary text."""
    stripped = text.strip()
    for prefix in _STRIP_PREFIXES:
        if stripped.startswith(prefix):
            return stripped[len(prefix):].strip()
    return stripped


def _compile_block(ops, out, labels, patches):
    for op in ops:
        kind = op[0]
        if kind == "label":
            labels[op[1]] = len(out)
        elif kind == "goto":
            index = len(out)
            out.append(["goto", None])
            patches.append((index, 1, op[1]))
        elif kind == "if":
            pred, body = op[1], op[2]
            index = len(out)
            out.append(["if", pred, None])  # jump to end when false
            _compile_block(body, out, labels, patches)
            out[index][2] = len(out)
        elif kind == "choice":
            title, options = op[1], op[2]
            choice_index = len(out)
            entry = {
                "title": title,
                "options": [],
            }
            out.append(["choice", entry])
            end_patches = []
            for option in options:
                target = len(out)
                entry["options"].append({
                    "text": option["text"],
                    "threads": int(option.get("threads", 0)),
                    "bonds": dict(option.get("bonds", {})),
                    "require": option.get("require"),
                    "target": target,
                })
                _compile_block(option.get("lines", ()), out, labels, patches)
                jump_index = len(out)
                out.append(["goto", None])
                end_patches.append(jump_index)
            after = len(out)
            for jump_index in end_patches:
                out[jump_index][1] = after
        else:
            out.append(list(op))
    return out


def _resolve_labels(out, labels, patches):
    for index, slot, name in patches:
        if name not in labels:
            raise ValueError(f"Unknown story label: {name}")
        out[index][slot] = labels[name]


def compile_story(ops=None):
    source = storyData.STORY_BODY if ops is None else ops
    out = []
    labels = {}
    patches = []
    _compile_block(source, out, labels, patches)
    _resolve_labels(out, labels, patches)
    return tuple(tuple(item) for item in out)


def _build_program_with_labels():
    out = []
    labels = {}
    patches = []
    _compile_block(storyData.STORY_BODY, out, labels, patches)
    _resolve_labels(out, labels, patches)
    return tuple(tuple(item) for item in out), labels


PROGRAM, _LABELS = _build_program_with_labels()


def label_index(name, program=None):
    if program is None or program is PROGRAM:
        return _LABELS[name]
    raise ValueError("Use compile_story_with_labels for custom programs")


def eval_predicate(pred, state):
    """Evaluate a script predicate against VM state."""
    kind = pred[0]
    if kind == "bond_ge":
        return state.bonds.get(pred[1], 0) >= int(pred[2])
    if kind == "flag":
        return bool(state.flags.get(pred[1], False))
    if kind == "flag_not":
        return not bool(state.flags.get(pred[1], False))
    if kind == "threads_ge":
        return state.threads >= int(pred[1])
    if kind == "threads_lt":
        return state.threads < int(pred[1])
    if kind == "enemy_hp_lte":
        ok = int(state.vars.get("enemy_hp", 0)) <= int(pred[1])
        if len(pred) >= 4 and pred[2] == "flag_not":
            ok = ok and not bool(state.flags.get(pred[3], False))
        return ok
    raise ValueError(f"Unknown story predicate: {kind}")


def substitute(text, username):
    name = username.strip() or "Bạn"
    return text.replace("{Tên}", name)


def format_line(op, username, clean=True):
    """Return (kind, speaker, text) with {Tên} substituted.

    When ``clean`` is True (default for display), strip speaker acting notes,
    inline parenthetical stage cues, and production prefixes.
    """
    kind = op[0]
    if kind == "say":
        speaker = clean_speaker(op[1]) if clean else op[1]
        text = substitute(op[2], username)
        if clean:
            text = clean_dialogue_text(text)
        return "say", speaker, text
    if kind == "sys":
        return "sys", "HỆ THỐNG", substitute(op[1], username)
    text = substitute(op[1], username)
    if clean:
        text = clean_narration_text(text)
    return "n", "", text


def op_to_string(op, username, clean=True):
    kind, speaker, text = format_line(op, username, clean=clean)
    if kind == "say" and speaker:
        return f"{speaker}: {text}"
    if kind == "sys":
        return f"HỆ THỐNG: {text}"
    return text


class StoryVM:
    """Interpreter state for one Story Mode run."""

    def __init__(self, data, program=None, labels=None):
        self.program = PROGRAM if program is None else program
        self.labels = _LABELS if labels is None else labels
        self.pc = max(0, int(data.get("pc", 0)))
        self.threads = max(0, int(data.get("threads", 0)))
        self.bonds = {k: int(v) for k, v in data.get("bonds", {}).items()}
        self.flags = dict(data.get("flags", {}))
        self.unlocked_items = list(data.get("unlocked_items", []))
        self.vars = dict(data.get("scene_vars", {}))
        self.completed = list(data.get("completed", []))
        self.endings = list(data.get("endings", []))
        self.finished = bool(data.get("finished", False))
        self.free_items_unlocked = bool(data.get("free_items_unlocked", False))
        self.checkpoint = copy.deepcopy(data.get("checkpoint"))
        if self.pc > len(self.program):
            self.pc = len(self.program)

    # -- persistence -----------------------------------------------------
    def to_data(self):
        return {
            "pc": self.pc,
            "threads": self.threads,
            "bonds": dict(self.bonds),
            "flags": dict(self.flags),
            "unlocked_items": sorted(set(self.unlocked_items)),
            "scene_vars": dict(self.vars),
            "completed": sorted(set(self.completed)),
            "endings": sorted(set(self.endings)),
            "finished": self.finished,
            "free_items_unlocked": self.free_items_unlocked,
            "checkpoint": copy.deepcopy(self.checkpoint),
        }

    def save(self, pc=None):
        import storyProgress
        data = storyProgress.load()
        data["started"] = True
        data["pc"] = self.pc if pc is None else max(0, int(pc))
        data["threads"] = self.threads
        data["bonds"] = dict(self.bonds)
        data["flags"] = dict(self.flags)
        data["scene_vars"] = dict(self.vars)
        data["checkpoint"] = copy.deepcopy(self.checkpoint)
        data["unlocked_items"] = sorted(
            set(data.get("unlocked_items", ())) | set(self.unlocked_items)
        )
        data["completed"] = sorted(
            set(data.get("completed", ())) | set(self.completed)
        )
        data["endings"] = sorted(
            set(data.get("endings", ())) | set(self.endings)
        )
        data["finished"] = bool(data.get("finished", False) or self.finished)
        data["free_items_unlocked"] = bool(
            data.get("free_items_unlocked", False) or self.free_items_unlocked
        )
        storyProgress.save(data)
        return data

    # -- navigation ------------------------------------------------------
    def jump_to_label(self, name):
        self.pc = self.labels[name]

    def restart_at_question(self):
        self.jump_to_label("final_question")

    def apply_choice(self, options, index):
        if not 0 <= index < len(options):
            return False
        option = options[index]
        require = option.get("require")
        if require is not None and not eval_predicate(require, self):
            return False
        self.threads += int(option.get("threads", 0))
        for name, amount in (option.get("bonds") or {}).items():
            self.bonds[name] = self.bonds.get(name, 0) + int(amount)
        self.pc = int(option["target"])
        return True

    def option_enabled(self, option):
        require = option.get("require")
        return require is None or eval_predicate(require, self)

    # -- execution -------------------------------------------------------
    def _apply_nonblocking(self, op):
        kind = op[0]
        if kind == "goto":
            self.pc = op[1]
        elif kind == "set":
            self.vars.update(op[1])
        elif kind == "flag":
            self.flags[op[1]] = True
        elif kind == "unlock":
            for item in op[1:]:
                if item not in self.unlocked_items:
                    self.unlocked_items.append(item)
        elif kind == "gain":
            self.flags[op[1]] = True
        elif kind == "add_enemy_hp":
            self.vars["enemy_hp"] = max(0, int(self.vars.get("enemy_hp", 0)) + int(op[1]))
        elif kind == "add_player_hp":
            cap = int(self.vars.get("player_max", 100))
            self.vars["player_hp"] = max(
                0, min(cap, int(self.vars.get("player_hp", 0)) + int(op[1]))
            )
        elif kind == "chapter":
            self.vars["chapter"] = op[1]
            self.vars["hud"] = False
        elif kind == "scene":
            self.vars["location"] = op[1]
        elif kind == "checkpoint":
            data = self.to_data()
            self.checkpoint = {
                "pc": self.pc,
                "threads": self.threads,
                "bonds": dict(self.bonds),
                "flags": dict(self.flags),
                "unlocked_items": list(self.unlocked_items),
                "scene_vars": dict(self.vars),
            }
            return "checkpoint", data
        return None

    def next_op(self):
        """Run until a blocking instruction; return it (or None at the end)."""
        while self.pc < len(self.program):
            op = self.program[self.pc]
            self.pc += 1
            kind = op[0]
            if kind == "if":
                if not eval_predicate(op[1], self):
                    self.pc = op[2]
                continue
            if kind == "choice":
                return op
            if kind == "battle":
                return op
            if kind == "final_move":
                return op
            if kind == "ending":
                return op
            if kind == "say" or kind == "n" or kind == "sys":
                return op
            outcome = self._apply_nonblocking(op)
            if outcome and outcome[0] == "checkpoint":
                return ("__checkpoint__", outcome[1])
        return None
