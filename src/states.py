from enum import Enum, StrEnum, auto


class ScreenState(Enum):
    """Game scenes. Used instead of boolean flags to switch screens."""

    START = auto()
    MODE = auto()
    BOTS = auto()
    SETTINGS = auto()
    GAME = auto()
    STORY = auto()
    STORY_SCENE = auto()
    STORY_GAME = auto()
    EVALUATION = auto()


class PlayMode(StrEnum):
    """How a game is played: against the computer or two players."""

    COMPUTER = "computer"
    SELF_PLAY = "self_play"

    @classmethod
    def from_save(cls, data):
        """Read the mode stored in a save; old/unknown saves are self-play."""
        if data.get("mode") in ("computer", "hvs_ai", "single_player"):
            return cls.COMPUTER
        return cls.SELF_PLAY
