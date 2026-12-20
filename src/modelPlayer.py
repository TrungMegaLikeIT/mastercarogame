from pathlib import Path

import torch
from torch import nn
from torch.nn import functional as F

from board import Board


class ResidualBlock(nn.Module):
    def __init__(self, channels):
        super().__init__()
        self.conv1 = nn.Conv2d(channels, channels, 3, padding=1)
        self.bn1 = nn.BatchNorm2d(channels)
        self.conv2 = nn.Conv2d(channels, channels, 3, padding=1)
        self.bn2 = nn.BatchNorm2d(channels)

    def forward(self, x):
        features = F.relu(self.bn1(self.conv1(x)))
        return F.relu(x + self.bn2(self.conv2(features)))


class MovePolicy(nn.Module):
    def __init__(self, channels, blocks):
        super().__init__()
        self.conv_init = nn.Conv2d(3, channels, 3, padding=1)
        self.bn_init = nn.BatchNorm2d(channels)
        self.res_blocks = nn.Sequential(
            *(ResidualBlock(channels) for _ in range(blocks))
        )
        self.policy_conv1 = nn.Conv2d(channels, 16, 3, padding=1)
        self.policy_bn1 = nn.BatchNorm2d(16)
        self.policy_conv2 = nn.Conv2d(16, 1, 3, padding=1)

    def forward(self, x):
        features = self.res_blocks(F.relu(self.bn_init(self.conv_init(x))))
        return self.policy_conv2(F.relu(self.policy_bn1(self.policy_conv1(features))))


class ModelPlayer:
    def __init__(self, checkpoint_path=Path(__file__).with_name("caro_model.pth")):
        checkpoint = torch.load(checkpoint_path, map_location="cpu", weights_only=True)
        if checkpoint["encoding"] != "own,enemy,empty" or checkpoint.get(
            "directional_adapters", 0
        ) != 0:
            raise ValueError("Unsupported Caro model checkpoint")
        if checkpoint["rule"] not in ("freestyle", "caro-vn-overline-always-edge-blocked"):
            raise ValueError("Unsupported Caro model rule: %r" % (checkpoint["rule"],))

        self.board_size = checkpoint["board_size"]
        self.rule = checkpoint["rule"]
        self.policy = MovePolicy(checkpoint["channels"], checkpoint["blocks"])
        # The value head estimates the position. Only the policy scores moves.
        weights = {
            name: value for name, value in checkpoint["model_state_dict"].items()
            if not name.startswith("value_")
        }
        self.policy.load_state_dict(weights)
        self.policy.eval()

    @torch.inference_mode()
    def choose_move(self, board):
        if board.rows != self.board_size or board.cols != self.board_size:
            raise ValueError("The Caro board size must match the model checkpoint")

        grid = torch.tensor(board.grid)
        empty = grid == Board.EMPTY
        if board.is_over or not empty.any():
            return None

        player = board.current_player
        inputs = torch.stack((grid == player, (grid != player) & ~empty, empty))
        scores = self.policy(inputs.unsqueeze(0).float())[0, 0]
        index = scores.masked_fill(~empty, -torch.inf).argmax().item()
        return divmod(index, board.cols)
