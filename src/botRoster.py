"""Bot roster: built-in anime cyberpunk bots, custom bots JSON store, and dialogue lines."""
from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import random

SRC_DIR = Path(__file__).resolve().parent
ROOT_DIR = SRC_DIR.parent
DEFAULT_BOTS_FILE = ROOT_DIR / "user_data" / "bots.json"

PERSONALITIES = ("playful", "analytical", "calm", "intense")

DIALOGUE_BANK = {
    "playful": {
        "start": [
            "Ready to dance on the neon grid? Don't blink!",
            "Ooh, a challenger! Let's see how fast you read the board~",
        ],
        "even": [
            "Neck and neck! This is actually super fun.",
            "Hmm, balanced so far. Who's gonna break the tie first?",
        ],
        "bot_ahead": [
            "Hehe, I'm starting to like my chances here~",
            "Oops, did you mean to leave that lane open?",
        ],
        "bot_big_lead": [
            "Signal locked! Try stopping this sequence now!",
            "Oh yeah, total board takeover in progress!",
        ],
        "player_ahead": [
            "Whoa, nice move! You're making me actually try!",
            "Hmph, not bad... give me a second to recalibrate.",
        ],
        "player_big_lead": [
            "Wait wait wait—how did you sneak that in?!",
            "My visor's flashing red! Okay, panic mode engaged!",
        ],
        "spike_for_bot": [
            "Jackpot! Huge swing my way!",
            "Aha! Caught a glitch in your defense!",
        ],
        "spike_for_player": [
            "Eek! Where did that threat come from?!",
            "Okay, ouch—that flipped the whole eval!",
        ],
        "bot_win": [
            "GG! Better luck next run, netrunner~",
            "Five in a row, clean finish! Rematch?",
        ],
        "player_win": [
            "No way, you actually got me! GG!",
            "Respect! Next time I'm bringing the full patch.",
        ],
        "draw": [
            "A dead heat? Nobody loses in the neon rain!",
        ],
    },
    "analytical": {
        "start": [
            "Initializing board telemetry. Show me your opening.",
            "Parameters set. Let's keep the error rate low.",
        ],
        "even": [
            "Evaluation hovering near zero. Clean play.",
            "No decisive tactical edge detected yet.",
        ],
        "bot_ahead": [
            "My threat density is climbing. Careful on the flanks.",
            "Position favors O. You'll need precise blocks.",
        ],
        "bot_big_lead": [
            "Win probability exceeding threshold. Conversion phase.",
            "Multiple forks converging. Defense is nearly exhausted.",
        ],
        "player_ahead": [
            "Interesting shape. You gained real initiative there.",
            "I underestimated that diagonal. Re-evaluating.",
        ],
        "player_big_lead": [
            "Critical warning: your attack vector is winning.",
            "My evaluation dropped sharply. Looking for any counter.",
        ],
        "spike_for_bot": [
            "Eval spike confirmed. That last move cost you control.",
            "Tactical swing detected—shifting to offense.",
        ],
        "spike_for_player": [
            "Anomalous jump in your favor. Sharp find.",
            "Recalculating tree... that flipped the balance.",
        ],
        "bot_win": [
            "Sequence verified. Check and mate.",
            "Match complete. Solid game.",
        ],
        "player_win": [
            "Data logged. You outread my search window.",
            "Impressive execution. I'll train harder for round two.",
        ],
        "draw": [
            "Grid saturated. Optimal equilibrium reached.",
        ],
    },
    "calm": {
        "start": [
            "The board is quiet before the first stone. Begin.",
            "Let the lines speak for themselves.",
        ],
        "even": [
            "Still water. Neither side has broken through.",
            "Balanced and patient. A good contest.",
        ],
        "bot_ahead": [
            "A subtle advantage. I will press it gently.",
            "Your center is thinning. Mind the corners.",
        ],
        "bot_big_lead": [
            "The pattern is already complete in my mind.",
            "The flow of the board has settled in my favor.",
        ],
        "player_ahead": [
            "You hold the tempo now. Well placed.",
            "A graceful counter. I must tread carefully.",
        ],
        "player_big_lead": [
            "Your pressure is undeniable. I am on the defensive.",
            "Remarkable clarity. Victory leans toward you.",
        ],
        "spike_for_bot": [
            "A sudden fracture in your line.",
            "The tide shifts sharply—I take the opening.",
        ],
        "spike_for_player": [
            "Ah. A cold wind just crossed the board.",
            "That stone turned the entire position on its head.",
        ],
        "bot_win": [
            "Five aligned. A quiet conclusion.",
            "Thank you for the match.",
        ],
        "player_win": [
            "You saw further than the frost tonight. Well played.",
            "A worthy victory. Until our next game.",
        ],
        "draw": [
            "Every cell filled, neither side bowed. A fair draw.",
        ],
    },
    "intense": {
        "start": [
            "No holding back. Lock in and fight for the center!",
            "Vietnamese rules or freestyle—step up and prove it.",
        ],
        "even": [
            "Dead even. Keep the pressure up!",
            "Good defense. Now let's see your counterattack.",
        ],
        "bot_ahead": [
            "I've got the initiative. Don't crack now!",
            "Feel that clamp closing on your lines?",
        ],
        "bot_big_lead": [
            "It's over if you miss even one block!",
            "Zero mercy. Finishing sequence armed!",
        ],
        "player_ahead": [
            "Tch—sharp move. You pushed me back.",
            "Alright, now you've got my full attention!",
        ],
        "player_big_lead": [
            "You're tearing straight through my guard!",
            "Back against the wall... time for a miracle defense.",
        ],
        "spike_for_bot": [
            "BOOM! Massive blunder—I'm taking the board!",
            "That's the opening I waited for!",
        ],
        "spike_for_player": [
            "What a strike! That completely flipped the eval!",
            "Dammit, I left that line wide open!",
        ],
        "bot_win": [
            "Five clean stones. Game over.",
            "That's how you close a match. Ready for round two?",
        ],
        "player_win": [
            "Heh... you actually beat me. Respect.",
            "Clean kill. Next time I won't slip.",
        ],
        "draw": [
            "No winner on a full board? Brutal fight. GG.",
        ],
    },
}


@dataclass(frozen=True)
class BotConfig:
    bot_id: str
    name: str
    title: str
    elo: int
    rule_key: str
    mode: str
    model_path: str
    portrait_path: str
    personality: str = "analytical"
    accent_color: tuple = (0, 240, 255)
    custom: bool = False
    bg_path: str = ""
    fullbody_idle: str = ""
    fullbody_happy: str = ""
    fullbody_tense: str = ""

    def resolved_model_path(self):
        p = Path(self.model_path)
        if p.is_absolute():
            return p
        return SRC_DIR / p

    def resolved_portrait_path(self):
        if not self.portrait_path:
            return None
        p = Path(self.portrait_path)
        if p.is_absolute():
            return p
        return ROOT_DIR / p

    def resolved_bg_path(self):
        if not self.bg_path:
            return None
        p = Path(self.bg_path)
        return p if p.is_absolute() else ROOT_DIR / p

    def resolved_fullbody_path(self, expression="idle"):
        raw = {
            "idle": self.fullbody_idle,
            "happy": self.fullbody_happy,
            "tense": self.fullbody_tense,
        }.get(expression) or self.fullbody_idle
        if not raw:
            return self.resolved_portrait_path()
        p = Path(raw)
        return p if p.is_absolute() else ROOT_DIR / p


def builtin_bots():
    """Original anime cyberpunk bot roster using the bundled checkpoints."""
    return [
        BotConfig(
            bot_id="aiko",
            name="Aiko Kurosawa",
            title="Neon Novice",
            elo=1150,
            rule_key="normal",
            mode="cnn",
            model_path="caro_model.pth",
            portrait_path="assets/portraits/aiko.png",
            personality="playful",
            accent_color=(255, 42, 133),
            bg_path="assets/backgrounds/aiko_bg.png",
            fullbody_idle="assets/characters/aiko_idle.png",
            fullbody_happy="assets/characters/aiko_happy.png",
            fullbody_tense="assets/characters/aiko_tense.png",
        ),
        BotConfig(
            bot_id="ren",
            name="Ren Takahashi",
            title="Cyber Tactician",
            elo=1420,
            rule_key="normal",
            mode="cnn",
            model_path="caro_model.pth",
            portrait_path="assets/portraits/ren.png",
            personality="analytical",
            accent_color=(0, 240, 255),
            bg_path="assets/backgrounds/ren_bg.png",
            fullbody_idle="assets/characters/ren_idle.png",
            fullbody_happy="assets/characters/ren_happy.png",
            fullbody_tense="assets/characters/ren_tense.png",
        ),
        BotConfig(
            bot_id="yuki",
            name="Yuki Shirogane",
            title="Ice Strategist",
            elo=1680,
            rule_key="normal",
            mode="hybrid",
            model_path="caro_model.pth",
            portrait_path="assets/portraits/yuki.png",
            personality="calm",
            accent_color=(110, 195, 255),
            bg_path="assets/backgrounds/yuki_bg.png",
            fullbody_idle="assets/characters/yuki_idle.png",
            fullbody_happy="assets/characters/yuki_happy.png",
            fullbody_tense="assets/characters/yuki_tense.png",
        ),
        BotConfig(
            bot_id="kaito",
            name="Kaito Nakamura",
            title="VN Master",
            elo=1720,
            rule_key="vietnam",
            mode="hybrid",
            model_path="vncaromodel.pth",
            portrait_path="assets/portraits/kaito.png",
            personality="intense",
            accent_color=(178, 82, 255),
            bg_path="assets/backgrounds/kaito_bg.png",
            fullbody_idle="assets/characters/kaito_idle.png",
            fullbody_happy="assets/characters/kaito_happy.png",
            fullbody_tense="assets/characters/kaito_tense.png",
        ),
    ]


_bots_file = DEFAULT_BOTS_FILE


def use_bots_file(path):
    global _bots_file
    _bots_file = Path(path)


def load_custom_bots():
    if not _bots_file.is_file():
        return []
    try:
        raw = json.loads(_bots_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    bots = []
    for item in raw if isinstance(raw, list) else []:
        try:
            accent = tuple(item.get("accent_color", (0, 240, 255)))[:3]
            bots.append(
                BotConfig(
                    bot_id=str(item["bot_id"]),
                    name=str(item["name"]),
                    title=str(item.get("title", "Custom Bot")),
                    elo=int(item.get("elo", 1400)),
                    rule_key=str(item.get("rule_key", "normal")),
                    mode=str(item.get("mode", "hybrid")),
                    model_path=str(item["model_path"]),
                    portrait_path=str(item.get("portrait_path", "")),
                    personality=str(item.get("personality", "analytical")),
                    accent_color=accent,
                    custom=True,
                )
            )
        except (KeyError, TypeError, ValueError):
            continue
    return bots


def save_custom_bots(bots):
    _bots_file.parent.mkdir(parents=True, exist_ok=True)
    payload = [asdict(bot) for bot in bots if bot.custom]
    _bots_file.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def list_bots():
    return builtin_bots() + load_custom_bots()


def bots_for_rule(rule_key):
    return [bot for bot in list_bots() if bot.rule_key == rule_key]


def default_bot_for_rule(rule_key):
    candidates = bots_for_rule(rule_key)
    if not candidates:
        return builtin_bots()[0]
    return max(candidates, key=lambda b: b.elo)


def bot_by_id(bot_id, rule_key=None):
    for bot in list_bots():
        if bot.bot_id == bot_id:
            return bot
    if rule_key is not None:
        return default_bot_for_rule(rule_key)
    return builtin_bots()[0]


def add_custom_bot(name, model_path, rule_key="normal", mode="hybrid",
                   elo=1400, portrait_path="", personality="analytical", title="Custom Bot"):
    name = (name or "").strip()
    if not name:
        raise ValueError("Bot name is required")
    if not (model_path or "").strip():
        raise ValueError("Model file path is required")
    if rule_key not in ("normal", "vietnam"):
        rule_key = "normal"
    if mode not in ("hybrid", "cnn"):
        mode = "hybrid"
    if personality not in PERSONALITIES:
        personality = "analytical"
    existing = load_custom_bots()
    slug = "".join(ch.lower() if ch.isalnum() else "_" for ch in name).strip("_") or "bot"
    bot_id = f"custom_{slug}"
    used = {b.bot_id for b in list_bots()}
    suffix = 1
    while bot_id in used:
        suffix += 1
        bot_id = f"custom_{slug}_{suffix}"
    bot = BotConfig(
        bot_id=bot_id,
        name=name,
        title=title.strip() or "Custom Bot",
        elo=int(elo),
        rule_key=rule_key,
        mode=mode,
        model_path=model_path.strip(),
        portrait_path=portrait_path.strip(),
        personality=personality,
        accent_color=(0, 240, 255),
        custom=True,
    )
    existing.append(bot)
    save_custom_bots(existing)
    return bot


def delete_custom_bot(bot_id):
    existing = [bot for bot in load_custom_bots() if bot.bot_id != bot_id]
    save_custom_bots(existing)


def pick_line(personality, key):
    bank = DIALOGUE_BANK.get(personality) or DIALOGUE_BANK["analytical"]
    lines = bank.get(key) or bank.get("even") or [""]
    return random.choice(lines)
