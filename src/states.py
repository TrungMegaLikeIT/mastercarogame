from enum import Enum, StrEnum, auto


class ScreenState(Enum):
    """Game scenes. Used instead of boolean flags to switch screens."""

    START = auto()
    SINGLE_MODE = auto()
    MULTI_MODE = auto()
    HVS_AI = auto()
    OFFLINE = auto()
    ONLINE = auto()
    SETTINGS = auto()
    GAME = auto()


class PlayMode(StrEnum):
    HVS_AI = "hvs_ai"
    OFFLINE = "offline"
    ONLINE = "online"

    @classmethod
    def from_save(cls, data):
        mode = data.get("mode")
        if mode in ("single_player", cls.HVS_AI):
            return cls.HVS_AI
        if mode in (None, "multiplayer", cls.OFFLINE):
            return cls.OFFLINE
        if mode == cls.ONLINE:
            return cls.ONLINE
        raise ValueError(f"Unknown saved game mode: {mode!r}")
