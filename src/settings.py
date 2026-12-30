"""All tunables for the game — Dark Cyberpunk Anime theme."""

# Window
WINDOW_TITLE = "CARO // NEON GRID"
WINDOW_WIDTH = 1280
WINDOW_HEIGHT = 720
FPS = 60
FULLSCREEN = False

# Core Cyberpunk Palette
NEON_CYAN = (0, 240, 255)
NEON_MAGENTA = (255, 42, 133)
NEON_VIOLET = (178, 82, 255)
NEON_AMBER = (255, 190, 46)
NEON_EMERALD = (40, 255, 175)
BG_DEEP = (10, 12, 22)
BG_PANEL = (15, 18, 32)
BG_CARD = (20, 24, 42)
BG_CARD_ALT = (16, 20, 36)
BG_CARD_HOVER = (28, 36, 62)

# Buttons
BUTTON_WIDTH = 340
BUTTON_HEIGHT = 88
BUTTON_GAP = 22
BUTTON_MARGIN = 24
SMALL_BUTTON_WIDTH = 160
SMALL_BUTTON_HEIGHT = 48
FONT_SIZE = 30
SMALL_FONT_SIZE = 20
CAPTION_FONT_SIZE = 18
NINE_SLICE_MARGIN = 14
BUTTON_COLOR = "green"
HOVER_BRIGHTNESS = 40
SAVE_GAP = 12

# Colors
BACKGROUND_COLOR = BG_DEEP
TEXT_COLOR = (232, 238, 252)
CAPTION_COLOR = (138, 152, 184)
DISABLED_TEXT_COLOR = (90, 98, 120)
DIALOG_TITLE_COLOR = NEON_CYAN

# Username box
TEXTBOX_WIDTH = 420
TEXTBOX_HEIGHT = 88
TEXTBOX_INSET = 16
TEXTBOX_TEXT_COLOR = (0, 0, 0)
USERNAME_GAP = 40
MAX_USERNAME_LENGTH = 24

# Text editing
TAB_SPACES = 4
REPEAT_DELAY_MS = 350
REPEAT_INTERVAL_MS = 45
UNDO_LIMIT = 50
CARET_BLINK_MS = 500
SELECTION_COLOR = (120, 170, 230, 120)

# Dialog
DIALOG_WIDTH = 640
DIALOG_HEIGHT = 330

# Rule chooser dialog
RULE_DIALOG_HEIGHT = 470
RULE_OPTION_HEIGHT = 112
RULE_OPTION_GAP = 16
RULE_NAME_FONT_SIZE = 26
RULE_DESC_FONT_SIZE = 18
RULE_CARD_COLOR = BG_CARD
RULE_CARD_ALT_COLOR = BG_CARD_ALT
RULE_CARD_HOVER_COLOR = BG_CARD_HOVER
RULE_CARD_BORDER_COLOR = NEON_CYAN
RULE_TEXT_COLOR = TEXT_COLOR
RULE_DESC_COLOR = CAPTION_COLOR

# Board
BOARD_MARGIN = 16
BOARD_CELL_SIZE = 36
BOARD_ROWS = 15
BOARD_COLS = 15

# Gameplay
WIN_LENGTH = 5
PIECE_X_IMAGE = "x_red.png"
PIECE_O_IMAGE = "o_blue.png"

# Bot panel & evaluation dialogue
BOT_PANEL_WIDTH = 340
BOT_PANEL_HEIGHT = 360
EVAL_LINE_INTERVAL = 3
EVAL_SPIKE_THRESHOLD = 0.35

# Gomoku V9.1 Hybrid search (Caro.ipynb)
AI_VCF_DEPTH = 3
AI_VCF_NODES = 180
AI_DEFENSIVE_VCF_DEPTH = 2
AI_DEFENSIVE_VCF_NODES = 40
AI_LOOKAHEAD_WIDTHS = (10, 4)
AI_LOOKAHEAD_POLICY_WEIGHT = 0.08
AI_LOOKAHEAD_VALUE_CLIP = 0.98
AI_AGREEMENT_MARGIN = 0.20
AI_AGREEMENT_POLICY = 0.50
AI_AGREEMENT_VALUE = -0.65
AI_MCTS_WIDTHS = (20, 8)
AI_MCTS_HEURISTIC_MASS = 0.15
AI_MCTS_PUCT = 1.6
AI_MCTS_STAGES = (8, 24, 48)
AI_MCTS_RUNNER_VISITS = 2
AI_MCTS_VISIT_SHARE = 0.55
AI_MCTS_Q_GAP = 0.22
AI_REUSE_TREE = True

# AI upgrade (v2) & shared position-evaluation contract
AI_EVAL_CONTRACT_VERSION = 1
AI_EVAL_USE_MODEL = False          # default: deterministic heuristic, no torch
AI_V2_ENABLED = False              # opt-in search/time-budget upgrade
AI_V2_TIME_BUDGET_MS = 400
AI_V2_MAX_SIMULATIONS = 64
AI_V2_CANDIDATE_LIMIT = 12
STORY_AI_ADVISOR_ENABLED = True

# Post-game Game Evaluation
GAME_EVAL_ENABLED = True
GAME_EVAL_ASYNC = True
GAME_EVAL_CACHE_ENABLED = True
GAME_EVAL_CACHE_CAPACITY = 64
GAME_EVAL_RESULT_WEIGHT = 0.65
GAME_EVAL_QUALITY_WEIGHT = 0.35
GAME_EVAL_AUTOPLAY_MS = 700

# Deterministic fallback position evaluator (pure Python, no torch)
GAME_EVAL_FALLBACK_CLAMP = 0.99
GAME_EVAL_FALLBACK_SCALE = 45.0
GAME_EVAL_FALLBACK_STONE_WEIGHT = 1.0
GAME_EVAL_FALLBACK_CENTER_WEIGHT = 0.4
GAME_EVAL_FALLBACK_THREAT_WEIGHTS = {
    1: 1.0,
    2: 8.0,
    3: 36.0,
    4: 240.0,
    5: 1600.0,
    6: 3200.0,
}
GAME_EVAL_FALLBACK_OPEN_BONUS = 1.35
GAME_EVAL_FALLBACK_BLOCKED_FACTOR = 0.4
GAME_EVAL_FALLBACK_NEAR_COMPLETE_BONUS = 2.0

# Resign
RESIGN_ENABLED = True

# Evaluation screen layout (1280x720 reference)
GAME_EVAL_MARGIN = 40
GAME_EVAL_BOARD_TOP = 104
GAME_EVAL_BOARD_SIZE = 540
GAME_EVAL_COLUMN_GAP = 32
GAME_EVAL_SIDE_MARGIN = 28
GAME_EVAL_HEADER_TOP = 20
GAME_EVAL_HEADER_HEIGHT = 68
GAME_EVAL_TITLE_SIZE = 32
GAME_EVAL_META_SIZE = 16
GAME_EVAL_BACK_WIDTH = 180
GAME_EVAL_BACK_HEIGHT = 48
GAME_EVAL_BACK_FONT_SIZE = 18
GAME_EVAL_PANEL_RADIUS = 10
GAME_EVAL_PANEL_BORDER = 2
GAME_EVAL_SUMMARY_TOP = 104
GAME_EVAL_SUMMARY_HEIGHT = 116
GAME_EVAL_CURRENT_TOP = 232
GAME_EVAL_CURRENT_HEIGHT = 116
GAME_EVAL_TIMELINE_TOP = 360
GAME_EVAL_TIMELINE_HEIGHT = 200
GAME_EVAL_LEGEND_TOP = 572
GAME_EVAL_LEGEND_HEIGHT = 128
GAME_EVAL_CONTROL_Y = 660
GAME_EVAL_CONTROL_WIDTH = 100
GAME_EVAL_CONTROL_HEIGHT = 40
GAME_EVAL_CONTROL_GAP = 8
GAME_EVAL_CONTROL_FONT_SIZE = 16
GAME_EVAL_HEADING_SIZE = 22
GAME_EVAL_TEXT_SIZE = 18
GAME_EVAL_SMALL_TEXT_SIZE = 15
GAME_EVAL_SCORE_FONT_SIZE = 34
GAME_EVAL_TIMELINE_TRACK_PAD = 24
GAME_EVAL_TIMELINE_TRACK_Y = 430
GAME_EVAL_TIMELINE_HEIGHT_PX = 64

# Evaluation screen colors
GAME_EVAL_BACKGROUND_COLOR = BG_DEEP
GAME_EVAL_PANEL_COLOR = BG_PANEL
GAME_EVAL_PANEL_ALT_COLOR = BG_CARD
GAME_EVAL_PANEL_BORDER_COLOR = (48, 70, 108)
GAME_EVAL_TEXT_COLOR = TEXT_COLOR
GAME_EVAL_MUTED_COLOR = CAPTION_COLOR
GAME_EVAL_ACCENT_COLOR = NEON_CYAN
GAME_EVAL_X_COLOR = NEON_CYAN
GAME_EVAL_O_COLOR = NEON_MAGENTA
GAME_EVAL_POSITIVE_COLOR = NEON_CYAN
GAME_EVAL_NEGATIVE_COLOR = NEON_MAGENTA
GAME_EVAL_NEUTRAL_COLOR = TEXT_COLOR
GAME_EVAL_LAST_MOVE_COLOR = NEON_AMBER
GAME_EVAL_WIN_COLOR = NEON_EMERALD
GAME_EVAL_SUGGESTION_COLOR = NEON_VIOLET
GAME_EVAL_REPLY_COLOR = (255, 138, 76)
GAME_EVAL_TIMELINE_TRACK_COLOR = (52, 64, 94)
GAME_EVAL_TIMELINE_MARKER_COLOR = NEON_AMBER

# Autosave
AUTOSAVE_MS = 45000

# Status label
STATUS_FONT_SIZE = 34
STATUS_GAP = 36
STATUS_COLOR = TEXT_COLOR

# Rule label on the game screen
RULE_FONT_SIZE = 19
RULE_LABEL_GAP = 16

# Dialogs
DIALOG_PADDING = 40
DIALOG_TITLE_HEIGHT = 110
DIALOG_LIST_HEIGHT = 560
MAX_FILE_NAME_LENGTH = 40

# Saved-games list
FILE_ROW_HEIGHT = 64
FILE_NAME_FONT_SIZE = 24
FILE_DATE_FONT_SIZE = 16
FILE_RULE_FONT_SIZE = 16
SCROLLBAR_WIDTH = 10
LIST_TEXT_COLOR = TEXT_COLOR
LIST_DATE_COLOR = CAPTION_COLOR
LIST_RULE_COLOR = NEON_CYAN
LIST_ROW_COLOR = BG_CARD
LIST_ROW_ALT_COLOR = BG_CARD_ALT
LIST_ROW_HOVER_COLOR = BG_CARD_HOVER
ACTION_BUTTON_COLOR = (30, 38, 62)
ACTION_FONT_SIZE = 18
ACTION_RENAME_COLOR = NEON_CYAN
ACTION_DELETE_COLOR = NEON_MAGENTA

# Story Mode campaign battles (spec: kich_ban_storymode_day_du.docx)
STORY_BATTLES = {
    "tutorial_khoa": {
        "name": "Khoa",
        "hp": 50,
        "damage": 5,
        "accent": NEON_CYAN,
        "player_hp": 80,
        "player_damage": 15,
        "cannot_lose": True,
        "player_items": ("cookie", "apple", "ice_cream"),
        "enemy_items": ("apple", "cookie", "apple"),
    },
    "tra_sua": {
        "name": "Tín đồ Trà sữa",
        "hp": 55,
        "damage": 5,
        "accent": NEON_AMBER,
        "enemy_items": ("cookie", "apple", "lock"),
    },
    "cu_dem": {
        "name": "Cú đêm KTX",
        "hp": 65,
        "damage": 6,
        "accent": NEON_VIOLET,
        "enemy_items": ("ice_cream", "holy_water", "calculator"),
    },
    "huy": {
        "name": 'Huy "Quỷ Đỏ"',
        "hp": 115,
        "damage": 10,
        "accent": NEON_MAGENTA,
        "enemy_items": ("mu_jersey", "cookie", "shield"),
    },
    "giu_cho": {
        "name": "Người giữ chỗ",
        "hp": 70,
        "damage": 6,
        "accent": NEON_CYAN,
        "enemy_items": ("cookie", "lock", "holy_water"),
    },
    "deadline": {
        "name": "Thợ cày deadline",
        "hp": 80,
        "damage": 7,
        "accent": NEON_AMBER,
        "enemy_items": ("apple", "calculator", "shield"),
    },
    "quang": {
        "name": "Quang",
        "hp": 140,
        "damage": 11,
        "accent": NEON_VIOLET,
        "enemy_items": ("shield", "holy_water", "lock"),
    },
    "duc": {
        "name": "Đức",
        "hp": 160,
        "damage": 13,
        "accent": NEON_CYAN,
        "enemy_items": ("bad_apple", "calculator", "calculus_test"),
    },
    "thu_thu": {
        "name": "Thủ thư",
        "hp": 85,
        "damage": 6,
        "accent": NEON_CYAN,
        "enemy_items": ("holy_water", "cookie", "lock"),
    },
    "hoc_bong": {
        "name": "Kẻ săn học bổng",
        "hp": 95,
        "damage": 7,
        "accent": NEON_AMBER,
        "enemy_items": ("ice_cream", "calculator", "shield"),
    },
    "kiet": {
        "name": "Đặng Kiệt",
        "hp": 190,
        "damage": 15,
        "accent": NEON_MAGENTA,
        "enemy_items": ("chocolate_bar", "cheat_sheet", "ice_cream"),
        "revive_hp": 30,
    },
    "trung_phase1": {
        "name": "Trung - Phase 1",
        "hp": 250,
        "damage": 25,
        "accent": NEON_MAGENTA,
        "player_hp": 100,
        "player_damage": 30,
        "enemy_items": ("calculator", "shield", "bad_apple"),
        "player_items": ("cheat_sheet", "ice_cream", "apple"),
        "cheat_sheet_hp": 30,
        "cheat_sheet_tear": True,
        "auto_enemy_item": True,
        "enemy_item_cycle": (
            "calculator", "shield", "bad_apple", "holy_water",
            "calculus_test", "mu_jersey", "dark_lock",
        ),
        "player_item_cycle": (
            "bad_apple", "ice_cream", "calculus_test", "apple",
            "cookie", "mu_jersey", "shield", "holy_water",
        ),
        "interludes": (
            {"hp_lte": 200},
            {"hp_lte": 125},
            {"hp_lte": 60},
        ),
    },
}
STORY_NORMAL_BATTLES = (
    "tra_sua", "cu_dem", "giu_cho", "deadline", "thu_thu", "hoc_bong",
)
STORY_SPEAKER_COLORS = {
    "TRUNG": NEON_MAGENTA,
    "KHOA": NEON_AMBER,
    "HUY": (255, 108, 74),
    "QUANG": NEON_VIOLET,
    "ĐỨC": NEON_CYAN,
    "KIỆT": (140, 200, 255),
    "BẠN": NEON_EMERALD,
    "HỆ THỐNG": NEON_AMBER,
}
STORY_BATTLE_ORDER = tuple(STORY_BATTLES.keys())
STORY_LOW_HP_RATIO = 0.3
STORY_BOARD_FULL_RATIO = 0.8
STORY_PLAYER_HP = 100
STORY_PLAYER_DAMAGE = 10
STORY_INITIAL_ITEMS = (
    "cookie", "apple", "ice_cream", "bad_apple", "holy_water",
)
STORY_ITEM_SLOTS = 3
STORY_ITEM_USES_PER_TURN = 1
STORY_DROP_INTERVAL_TURNS = 3
STORY_DROP_ENABLED = False
STORY_AI_DELAY_MS = 420
STORY_PENALTY_MULTIPLIER = 2
STORY_HOLY_WATER_REDUCTION = 2
STORY_CHEAT_SHEET_HP = 1
STORY_HEAL_COOKIE = 5
STORY_HEAL_APPLE = 7
STORY_HEAL_ICE_CREAM = 10
STORY_BAD_APPLE_DAMAGE = 4
STORY_BAD_APPLE_BONUS = 2
STORY_BAD_APPLE_CHANCE = 0.8
STORY_CALCULUS_DAMAGE = 10
STORY_MU_JERSEY_DAMAGE = 20
STORY_MU_JERSEY_SELF_CHANCE = 0.5
STORY_AI_ENABLED = True
STORY_AI_CHECKPOINT = "models/caro-ai-item-v1.pt"
STORY_DROP_WEIGHTS = {"epic": 0.2, "heal": 0.4, "other": 1.0}

# Story Mode UI
STORY_TITLE_FONT_SIZE = 42
STORY_SUBTITLE_FONT_SIZE = 18
STORY_GUIDE_FONT_SIZE = 16
STORY_GUIDE_TITLE_SIZE = 20
STORY_GUIDE_PADDING = 18
STORY_GUIDE_BULLET_GAP = 8
STORY_GUIDE_PANEL_WIDTH = 800
STORY_GUIDE_DIALOG_HEIGHT = 560
STORY_GUIDE_DIALOG_WIDTH = 1040
STORY_STAGE_BUTTON_WIDTH = 680
STORY_STAGE_BUTTON_HEIGHT = 64
STORY_STAGE_GAP = 14
STORY_STAGE_FONT_SIZE = 20
STORY_SIDE_BUTTON_WIDTH = 180
STORY_SIDE_BUTTON_HEIGHT = 46
STORY_SIDE_FONT_SIZE = 18
STORY_BOARD_TOP = 88
STORY_PANEL_WIDTH = 330
STORY_PANEL_PADDING = 14
STORY_PANEL_GAP = 16
STORY_ITEM_BUTTON_WIDTH = STORY_PANEL_WIDTH - 2 * STORY_PANEL_PADDING
STORY_ITEM_BUTTON_HEIGHT = 46
STORY_ITEM_BUTTON_GAP = 8
STORY_ITEM_FONT_SIZE = 14
STORY_ITEM_LABEL_OFFSET = 190
STORY_ITEM_TOP = 218
STORY_EFFECTS_TOP = 386
STORY_HEADER_FONT_SIZE = 19
STORY_HP_FONT_SIZE = 22
STORY_INFO_FONT_SIZE = 16
STORY_EFFECT_FONT_SIZE = 13
STORY_EFFECT_GAP = 4
STORY_BAR_HEIGHT = 16
STORY_BAR_GAP = 6
STORY_TOP_BUTTON_WIDTH = 190
STORY_TOP_BUTTON_HEIGHT = 44
STORY_TOP_FONT_SIZE = 17
STORY_END_TURN_WIDTH = 160
STORY_END_TURN_HEIGHT = 44
STORY_END_TURN_FONT_SIZE = 17
STORY_LOG_FONT_SIZE = 15
STORY_LOG_LIMIT = 80
STORY_LOG_VISIBLE = 2
STORY_RESULT_FONT_SIZE = 44
STORY_RESULT_SUB_FONT_SIZE = 18

# Story Mode scripted campaign (kich_ban_storymode_day_du.docx)
STORY_TITLE = "VÁN CỜ KHÔNG CHỊU TÀN"
STORY_TRUE_ENDING_THREADS = 2
STORY_FINALE_ENEMY_MAX = 250
STORY_FINALE_PLAYER_MAX = 100
STORY_FINALE_BRANCH_PLAYER_HP = 30
STORY_FINALE_PHASE2_DAMAGE = (25, 26, 27, 28)
STORY_FINALE_BUFF_CALCULUS = 10
STORY_FINALE_BUFF_MU_JERSEY = 20
STORY_FINALE_BUFF_BAD_APPLE = 10
STORY_FINALE_BAD_APPLE_HEAL = 1
STORY_FINALE_FINISHER_HP = 50
STORY_QUIP_MS = 5200
STORY_BOND_NAMES = {
    "khoa": "Khoa",
    "huy": "Huy",
    "duc": "Đức",
    "quang": "Quang",
    "kiet": "Kiệt",
}
STORY_BOND_ORDER = ("khoa", "huy", "duc", "quang", "kiet")
STORY_UNLOCKABLE_ITEMS = (
    "mu_jersey", "shield", "calculator", "calculus_test", "lock", "chocolate_bar",
)
STORY_INTERLUDE_LINES = 4

# Story Mode visual-novel scene screen
STORY_SCENE_TITLE_FONT_SIZE = 38
STORY_SCENE_CHAPTER_FONT_SIZE = 22
STORY_SCENE_LOCATION_FONT_SIZE = 18
STORY_SCENE_TEXT_FONT_SIZE = 24
STORY_SCENE_SPEAKER_FONT_SIZE = 22
STORY_SCENE_BOX_HEIGHT = 220
STORY_SCENE_BOX_MARGIN = 36
STORY_SCENE_PADDING = 24
STORY_SCENE_CHOICE_WIDTH = 1160
STORY_SCENE_CHOICE_HEIGHT = 62
STORY_SCENE_CHOICE_GAP = 12
STORY_SCENE_CHOICE_FONT_SIZE = 18
STORY_SCENE_HUD_FONT_SIZE = 20
STORY_SCENE_HUD_HEIGHT = 64
STORY_SCENE_ENDING_FONT_SIZE = 32
STORY_SCENE_CREDITS_LINE_HEIGHT = 34
STORY_SCENE_FINAL_CELL = 74
STORY_SCENE_QUIP_WIDTH = 880
STORY_SCENE_QUIP_HEIGHT = 76
STORY_SCENE_QUIP_FONT_SIZE = 17
STORY_SCENE_INTERLUDE_WIDTH = 900
STORY_SCENE_INTERLUDE_FONT_SIZE = 21

# Story artwork. Paths are relative to assets/ and loaded through assets.load().
STORY_PORTRAITS = {
    "TRUNG": ("story", "characters", "trung_idle.png"),
    "HUY": ("story", "characters", "huy_crest.png"),
    "KHOA": ("story", "characters", "khoa_idle.png"),
    "ĐỨC": ("story", "characters", "duc_idle.png"),
    "QUANG": ("story", "characters", "quang_idle.png"),
    "KIỆT": ("story", "characters", "kiet_idle.png"),
}
STORY_NPC_BASE = ("story", "characters", "npc_base.png")
STORY_NPC_TITLES = {
    "TRÀ SỮA": ("TÍN ĐỒ", "TRÀ SỮA"),
    "CÚ ĐÊM": ("CÚ ĐÊM", "KTX"),
    "GIỮ CHỖ": ("NGƯỜI", "GIỮ CHỖ"),
    "DEADLINE": ("THỢ CÀY", "DEADLINE"),
    "THỦ THƯ": ("THỦ THƯ",),
    "HỌC BỔNG": ("KẺ SĂN", "HỌC BỔNG"),
    "ĐÁM ĐÔNG": ("ĐÁM ĐÔNG",),
}
STORY_NPC_FACE_RECT = (320, 238, 224, 80)
STORY_BACKGROUNDS = {
    name: ("story", "backgrounds", name + ".png")
    for name in ("canteen", "hallway", "library", "final_room", "restaurant")
}
STORY_SCENE_BACKGROUNDS = {
    "Cảnh 1: Canteen": "canteen",
    "Tutorial:": "canteen",
    "Cảnh 2: Sau tutorial": "canteen",
    "Cảnh 1: Sân trường": "courtyard",
    "Trận 1.1:": "courtyard",
    "Cảnh chuyển: Đường ra ký túc xá": "courtyard",
    "Trận 1.2:": "courtyard",
    "Giữa hồi: GG": "courtyard",
    "Trận 1.3": "courtyard",
    "Cảnh 1: Hành lang giảng đường": "hallway",
    "Trận 2.1:": "hallway",
    "Trận 2.2:": "hallway",
    "Giữa hồi: Cửa cầu thang": "hallway",
    "Trận 2.3": "hallway",
    "Chen cảnh: Dãy bàn cuối lớp": "hallway",
    "Trận 2.4": "hallway",
    "Cảnh 1: Cửa thư viện": "library",
    "Trận 3.": "library",
    "Giữa hồi: Ban công": "library",
    "Sau trận: Tờ phao": "library",
    "Cảnh 1: Cuối hành lang thư viện": "final_room",
    "Phase 1:": "final_room",
    "Chuyển pha": "final_room",
    "Phase 2:": "final_room",
    "Lượt ": "final_room",
    "Vòng tự động:": "final_room",
    "Trung còn 50 HP": "final_room",
    "Sau trận: 21:00": "final_room",
    "Cảnh Gắn kết": "restaurant",
}
STORY_PORTRAIT_OVERLAP = 80
STORY_ART_MARGIN = 28

# Background and optional portrait for each Story battle.
STORY_BATTLE_ART = {
    "tutorial_khoa": ("canteen", "KHOA"),
    "tra_sua": (None, "TRÀ SỮA"),
    "cu_dem": (None, "CÚ ĐÊM"),
    "huy": (None, "HUY"),
    "giu_cho": ("hallway", "GIỮ CHỖ"),
    "deadline": ("hallway", "DEADLINE"),
    "quang": ("hallway", "QUANG"),
    "duc": ("hallway", "ĐỨC"),
    "thu_thu": ("library", "THỦ THƯ"),
    "hoc_bong": ("library", "HỌC BỔNG"),
    "kiet": ("library", "KIỆT"),
    "trung_phase1": ("final_room", "TRUNG"),
}
STORY_BATTLE_AVATAR_SIZE = (86, 130)
STORY_BATTLE_BACKGROUND_DIM = 145
