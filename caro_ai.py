from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
import random
from typing import Any

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

ITEM_NAMES: dict[int, str] = {
    1: "Cookie",         # Hồi 5 HP
    2: "Apple",          # Hồi 7 HP
    3: "Ice cream",      # Hồi 10 HP
    4: "Bad apple",      # Gây 4 dmg (+2 dmg nếu xác suất 80%) cho đối thủ
    5: "Calculus test",  # Gây 10 dmg xuyên giảm sát thương cho cả 2 bên
    6: "Cheat sheet",    # Bị động: cứu mạng về 1 HP lần đầu nhận sát thương chí mạng
    7: "MU Jersey",      # 50/50 gây 20 dmg cho đối thủ hoặc cho chính mình
    8: "Shield",         # Chặn 1 đòn tấn công tiếp theo
    9: "Holy water",     # Giảm 2 sát thương nhận vào trong 2 lượt
    10: "Calculator",    # Xóa ngẫu nhiên 1 ô trên bàn cờ
    11: "Lock",          # Khóa nước đi của đối thủ ở lượt kế tiếp
    13: "Chocolate bar", # Xóa hiệu ứng hiện tại và chặn hồi máu/item thường trong 2 lượt
}

HEAL_ITEMS = {1, 2, 3}
DEF_ITEMS = {8, 9, 11}
EPIC_ITEMS = {6, 7, 13}
PASSIVE_ITEMS = {6}

VALID_ITEM_IDS = sorted(ITEM_NAMES.keys())
ITEM_TO_IDX = {item_id: i for i, item_id in enumerate(VALID_ITEM_IDS)}
NUM_ITEM_ACTIONS = len(VALID_ITEM_IDS) + 1
EXTRA_CHANNELS = 16


@dataclass
class PlayerState:
  hp: int = 100
  max_hp: int = 100
  base_dmg: int = 10
  combo: int = 0
  inventory: list[int] = field(default_factory=list)
  item_turn_counter: int = 0
  used_item: bool = False
  shield: bool = False
  holy_water_turns: int = 0
  locked_move: bool = False
  choco_block_turns: int = 0
  cheat_sheet_used: bool = False


class CaroItemEnv:

  def __init__(
      self,
      size: int = 15,
      win_len: int = 5,
      base_dmg: int = 10,
      hand_size: int = 3,
      item_interval: int = 3,
      normal_weight: float = 1.0,
      heal_def_weight: float = 0.4,
      epic_weight: float = 0.2,
      seed: int | None = None,
  ) -> None:
    self.size = size
    self.win_len = win_len
    self.base_dmg = base_dmg
    self.hand_size = hand_size
    self.item_interval = max(1, item_interval)
    self.normal_weight = normal_weight
    self.heal_def_weight = heal_def_weight
    self.epic_weight = epic_weight
    self.rng = random.Random(seed)

    self._item_ids = VALID_ITEM_IDS
    self._item_weights = self._build_item_weights()

    self.board: list[list[int]] = []
    self.current_player: int = 1
    self.players: dict[int, PlayerState] = {}
    self.done: bool = False
    self.winner: int = 0
    self.reset()

  def _build_item_weights(self) -> list[float]:
    weights: list[float] = []
    for item_id in self._item_ids:
      if item_id in EPIC_ITEMS:
        weights.append(self.epic_weight)
      elif item_id in HEAL_ITEMS or item_id in DEF_ITEMS:
        weights.append(self.heal_def_weight)
      else:
        weights.append(self.normal_weight)
    return weights

  def _draw_item(self) -> int:
    return self.rng.choices(self._item_ids, weights=self._item_weights, k=1)[0]

  def _init_starting_hand(self, st: PlayerState) -> None:
    st.inventory = [self._draw_item() for _ in range(self.hand_size)]
    st.item_turn_counter = 0

  def _tick_item_income(self, st: PlayerState) -> None:
    st.item_turn_counter += 1
    if st.item_turn_counter >= self.item_interval:
      st.item_turn_counter = 0
      if len(st.inventory) < self.hand_size:
        st.inventory.append(self._draw_item())

  def _clear_board(self) -> None:
    self.board = [[0 for _ in range(self.size)] for _ in range(self.size)]

  def reset(self) -> dict[str, Any]:
    self._clear_board()
    self.current_player = 1
    self.players = {
        1: PlayerState(hp=100, max_hp=100, base_dmg=self.base_dmg),
        -1: PlayerState(hp=100, max_hp=100, base_dmg=self.base_dmg),
    }
    self._init_starting_hand(self.players[1])
    self._init_starting_hand(self.players[-1])
    self.done = False
    self.winner = 0
    return self.get_state()

  def get_state(self) -> dict[str, Any]:
    return {
        "board": [row[:] for row in self.board],
        "current_player": self.current_player,
        "hp_p1": self.players[1].hp,
        "hp_p2": self.players[-1].hp,
        "combo_p1": self.players[1].combo,
        "combo_p2": self.players[-1].combo,
        "done": self.done,
        "winner": self.winner,
    }

  def has_valid_move(self) -> bool:
    return any(cell == 0 for row in self.board for cell in row)

  def _clear_all_effects(self) -> None:
    for st in self.players.values():
      st.shield = False
      st.holy_water_turns = 0
      st.locked_move = False

  def _damage(
      self, target_id: int, amount: int, ignore_mitigation: bool = False
  ) -> None:
    if amount <= 0 or self.done:
      return
    target = self.players[target_id]
    dmg = amount

    if not ignore_mitigation:
      if target.shield:
        target.shield = False
        return
      if target.holy_water_turns > 0:
        dmg = max(0, dmg - 2)

    target.hp -= dmg
    if target.hp <= 0:
      if not target.cheat_sheet_used:
        target.cheat_sheet_used = True
        target.hp = 1
      else:
        target.hp = 0
        self.done = True
        self.winner = -target_id

  def _heal(self, target_id: int, amount: int) -> None:
    target = self.players[target_id]
    if target.choco_block_turns > 0:
      return
    target.hp = min(target.max_hp, target.hp + amount)

  def _erase_random_cell(self) -> None:
    cells = [(r, c) for r in range(self.size) for c in range(self.size)]
    r, c = self.rng.choice(cells)
    self.board[r][c] = 0

  def use_item(self, item_id: int) -> bool:
    if self.done or item_id not in ITEM_NAMES or item_id in PASSIVE_ITEMS:
      return False
    p = self.current_player
    opp = -p
    st = self.players[p]

    if st.used_item or item_id not in st.inventory:
      return False

    st.inventory.remove(item_id)
    st.used_item = True

    if st.choco_block_turns > 0 and item_id != 13:
      return True

    if item_id == 1:
      self._heal(p, 5)
    elif item_id == 2:
      self._heal(p, 7)
    elif item_id == 3:
      self._heal(p, 10)
    elif item_id == 4:
      extra = 2 if self.rng.random() < 0.80 else 0
      self._damage(opp, 4 + extra)
    elif item_id == 5:
      self._damage(p, 10, ignore_mitigation=True)
      self._damage(opp, 10, ignore_mitigation=True)
    elif item_id == 7:
      victim = opp if self.rng.random() < 0.5 else p
      self._damage(victim, 20)
    elif item_id == 8:
      st.shield = True
    elif item_id == 9:
      st.holy_water_turns = 2
    elif item_id == 10:
      self._erase_random_cell()
    elif item_id == 11:
      self.players[opp].locked_move = True
    elif item_id == 13:
      self._clear_all_effects()
      st.choco_block_turns = 2

    return True

  def _find_and_erase_lines(self, player: int) -> int:
    dirs = ((0, 1), (1, 0), (1, 1), (1, -1))
    lines = 0
    to_erase: set[tuple[int, int]] = set()

    for r in range(self.size):
      for c in range(self.size):
        if self.board[r][c] != player:
          continue
        for dr, dc in dirs:
          pr, pc = r - dr, c - dc
          if (
              0 <= pr < self.size
              and 0 <= pc < self.size
              and self.board[pr][pc] == player
          ):
            continue

          line: list[tuple[int, int]] = []
          nr, nc = r, c
          while (
              0 <= nr < self.size
              and 0 <= nc < self.size
              and self.board[nr][nc] == player
          ):
            line.append((nr, nc))
            nr += dr
            nc += dc

          if len(line) >= self.win_len:
            lines += 1
            to_erase.update(line)

    for r, c in to_erase:
      self.board[r][c] = 0
    return lines

  def _tick_end_turn(self, player_id: int) -> None:
    st = self.players[player_id]
    if st.holy_water_turns > 0:
      st.holy_water_turns -= 1
    if st.choco_block_turns > 0:
      st.choco_block_turns -= 1
    self._tick_item_income(st)

  def step_move(self, row: int | None, col: int | None) -> dict[str, Any]:
    if self.done:
      return self.get_state()

    p = self.current_player
    opp = -p
    st = self.players[p]
    opp_st = self.players[opp]

    if st.locked_move:
      st.locked_move = False
      st.combo = 0
    elif not self.has_valid_move():
      st.combo = 0
      self._damage(p, opp_st.base_dmg * 2)
      if not self.done:
        self._clear_board()
    else:
      if (
          row is None
          or col is None
          or not (0 <= row < self.size and 0 <= col < self.size)
          or self.board[row][col] != 0
      ):
        raise ValueError(f"Nước đi không hợp lệ: ({row}, {col})")

      self.board[row][col] = p
      lines = self._find_and_erase_lines(p)
      if lines > 0:
        dmg = lines * st.base_dmg + st.combo
        st.combo += lines
        self._damage(opp, dmg)
      else:
        st.combo = 0

    st.used_item = False
    self._tick_end_turn(p)
    if not self.done:
      self.current_player = opp
    return self.get_state()


class ResBlock32(nn.Module):

  def __init__(self, channels: int = 32) -> None:
    super().__init__()
    self.conv1 = nn.Conv2d(channels, channels, kernel_size=3, padding=1)
    self.bn1 = nn.BatchNorm2d(channels)
    self.conv2 = nn.Conv2d(channels, channels, kernel_size=3, padding=1)
    self.bn2 = nn.BatchNorm2d(channels)

  def forward(self, x: torch.Tensor) -> torch.Tensor:
    out = F.relu(self.bn1(self.conv1(x)))
    out = self.bn2(self.conv2(out))
    return F.relu(out + x)


class CaroItemNet32x5(nn.Module):

  def __init__(
      self,
      board_size: int = 15,
      channels: int = 32,
      num_blocks: int = 5,
      extra_channels: int = EXTRA_CHANNELS,
  ) -> None:
    super().__init__()
    self.conv_init = nn.Conv2d(
        3 + extra_channels, channels, kernel_size=3, padding=1
    )
    self.bn_init = nn.BatchNorm2d(channels)
    self.res_blocks = nn.ModuleList(
        [ResBlock32(channels) for _ in range(num_blocks)]
    )

    self.policy_conv1 = nn.Conv2d(channels, 16, kernel_size=1)
    self.policy_bn1 = nn.BatchNorm2d(16)
    self.policy_conv2 = nn.Conv2d(16, 1, kernel_size=1)

    self.item_head = nn.Sequential(
        nn.Linear(channels + extra_channels, 64),
        nn.ReLU(),
        nn.Linear(64, NUM_ITEM_ACTIONS),
    )

    self.value_conv = nn.Conv2d(channels, 4, kernel_size=1)
    self.value_bn = nn.BatchNorm2d(4)
    self.value_fc1 = nn.Linear(4 * board_size * board_size, 64)
    self.value_fc2 = nn.Linear(64, 1)

  def forward(
      self, x: torch.Tensor
  ) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
    extra_vec = x[:, 3:, 0, 0]
    h = F.relu(self.bn_init(self.conv_init(x)))
    for block in self.res_blocks:
      h = block(h)

    p = F.relu(self.policy_bn1(self.policy_conv1(h)))
    board_logits = self.policy_conv2(p).flatten(1)

    item_logits = self.item_head(torch.cat([h.mean(dim=(2, 3)), extra_vec], dim=1))

    v = F.relu(self.value_bn(self.value_conv(h))).flatten(1)
    v = F.relu(self.value_fc1(v))
    value = torch.tanh(self.value_fc2(v)).squeeze(-1)
    return board_logits, item_logits, value


class CaroAI:

  def __init__(
      self,
      size: int = 15,
      win_len: int = 5,
      base_dmg: int = 10,
      channels: int = 32,
      num_blocks: int = 5,
      lr: float = 3e-5,
      max_buffer: int = 300_000,
      max_turns: int = 300,
      item_interval: int = 3,
      normal_weight: float = 1.0,
      heal_def_weight: float = 0.4,
      epic_weight: float = 0.2,
      item_eps: float = 0.15,
      force_cpu: bool = False,
  ) -> None:
    self.size = size
    self.win_len = win_len
    self.base_dmg = base_dmg
    self.max_turns = max_turns
    self.item_interval = item_interval
    self.normal_weight = normal_weight
    self.heal_def_weight = heal_def_weight
    self.epic_weight = epic_weight
    self.item_eps = max(0.0, min(0.9, item_eps))

    self.device = torch.device(
        "cpu" if force_cpu or not torch.cuda.is_available() else "cuda"
    )
    self.model = CaroItemNet32x5(
        board_size=size,
        channels=channels,
        num_blocks=num_blocks,
        extra_channels=EXTRA_CHANNELS,
    ).to(self.device)
    self.optimizer = torch.optim.AdamW(
        self.model.parameters(), lr=lr, weight_decay=1e-4
    )
    self.replay_buffer: deque[
        tuple[np.ndarray, np.ndarray, np.ndarray, float]
    ] = deque(maxlen=max_buffer)

    self.reset_item_stats()

  def reset_item_stats(self) -> None:
    self.item_use_counts: dict[int, int] = {i: 0 for i in VALID_ITEM_IDS}
    self.item_skip_count: int = 0
    self.item_avail_turns: int = 0

  def get_item_summary(self) -> str:
    total_used = sum(self.item_use_counts.values())
    if self.item_avail_turns == 0:
      return "ItemStats: chưa có dữ liệu"
    use_rate = 100.0 * total_used / self.item_avail_turns
    top_items = sorted(
        ((iid, cnt) for iid, cnt in self.item_use_counts.items() if cnt > 0),
        key=lambda x: x[1],
        reverse=True,
    )[:4]
    top_str = (
        ", ".join(f"#{iid} {ITEM_NAMES[iid]}:{cnt}" for iid, cnt in top_items)
        if top_items
        else "none"
    )
    return (
        f"ItemStats | Dùng: {total_used}/{self.item_avail_turns} lượt có đồ "
        f"({use_rate:.1f}%) | Top: [{top_str}]"
    )

  def set_backbone_frozen(self, frozen: bool, new_lr: float | None = None) -> None:
    for p in self.model.res_blocks.parameters():
      p.requires_grad = not frozen
    lr = new_lr if new_lr is not None else self.optimizer.param_groups[0]["lr"]
    self.optimizer = torch.optim.AdamW(
        filter(lambda p: p.requires_grad, self.model.parameters()),
        lr=lr,
        weight_decay=1e-4,
    )

  def load_pretrained_bin(self, bin_path: str) -> tuple[int, int]:
    raw = torch.load(bin_path, map_location=self.device, weights_only=False)
    state_dict = raw.get("model_state_dict", raw)
    own_sd = self.model.state_dict()
    loaded = 0

    for k, v in state_dict.items():
      if k == "conv_init.weight" and k in own_sd:
        with torch.no_grad():
          own_sd[k].zero_()
          own_sd[k][:, :3, :, :].copy_(v)
        loaded += 1
      elif k in own_sd and own_sd[k].shape == v.shape:
        own_sd[k].copy_(v)
        loaded += 1

    self.model.load_state_dict(own_sd)
    return loaded, len(state_dict)

  def save(self, path: str) -> None:
    torch.save(
        {
            "model_state_dict": self.model.state_dict(),
            "optimizer_state_dict": self.optimizer.state_dict(),
            "size": self.size,
            "win_len": self.win_len,
            "base_dmg": self.base_dmg,
        },
        path,
    )

  def load(self, path: str) -> None:
    ckpt = torch.load(path, map_location=self.device, weights_only=False)
    self.model.load_state_dict(ckpt.get("model_state_dict", ckpt))
    if "optimizer_state_dict" in ckpt:
      try:
        self.optimizer.load_state_dict(ckpt["optimizer_state_dict"])
      except ValueError:
        pass

  def encode_state(self, env: CaroItemEnv, player_id: int) -> np.ndarray:
    board = np.asarray(env.board, dtype=np.float32)
    me = env.players[player_id]
    opp = env.players[-player_id]

    planes = np.zeros(
        (3 + EXTRA_CHANNELS, self.size, self.size), dtype=np.float32
    )
    planes[0] = (board == player_id).astype(np.float32)
    planes[1] = (board == -player_id).astype(np.float32)
    planes[2] = (board == 0).astype(np.float32)

    scalars = [
        me.hp / max(1.0, float(me.max_hp)),
        opp.hp / max(1.0, float(opp.max_hp)),
        min(1.0, me.combo / 10.0),
        min(1.0, opp.combo / 10.0),
        1.0 if me.shield else 0.0,
        1.0 if opp.shield else 0.0,
        me.holy_water_turns / 2.0,
        opp.holy_water_turns / 2.0,
        1.0 if me.locked_move else 0.0,
        1.0 if opp.locked_move else 0.0,
        me.choco_block_turns / 2.0,
        opp.choco_block_turns / 2.0,
        0.0 if me.cheat_sheet_used else 1.0,
        0.0 if opp.cheat_sheet_used else 1.0,
        min(1.0, me.base_dmg / 30.0),
        min(1.0, opp.base_dmg / 30.0),
    ]
    for idx, val in enumerate(scalars):
      planes[3 + idx].fill(val)
    return planes

  @staticmethod
  def _masked_probs(
      logits: np.ndarray, mask: np.ndarray, temp: float
  ) -> np.ndarray:
    t = max(1e-3, temp)
    if np.any(mask):
      scaled = np.where(mask, logits / t, -1e9)
    else:
      scaled = logits / t
    probs = np.exp(scaled - np.max(scaled))
    return probs / np.sum(probs)

  @torch.no_grad()
  def select_turn_action(
      self,
      env: CaroItemEnv,
      player_id: int,
      temp: float = 1.0,
      item_eps: float | None = None,
  ) -> tuple[int, int, np.ndarray, np.ndarray, np.ndarray]:
    self.model.eval()
    obs = self.encode_state(env, player_id)
    x = torch.from_numpy(obs).unsqueeze(0).to(self.device)
    board_logits, item_logits, _ = self.model(x)

    valid_board = np.asarray(env.board, dtype=np.int32).reshape(-1) == 0
    b_probs = self._masked_probs(board_logits[0].cpu().numpy(), valid_board, temp)
    board_act = int(np.random.choice(len(b_probs), p=b_probs))

    me = env.players[player_id]
    valid_item = np.zeros(NUM_ITEM_ACTIONS, dtype=bool)
    valid_item[0] = True
    if not me.used_item:
      for item_id in me.inventory:
        if item_id in ITEM_TO_IDX and item_id not in PASSIVE_ITEMS:
          valid_item[ITEM_TO_IDX[item_id] + 1] = True

    i_probs = self._masked_probs(
        item_logits[0].cpu().numpy(), valid_item, max(temp, 1.5)
    )
    eps = self.item_eps if item_eps is None else item_eps
    usable_mask = valid_item.copy()
    usable_mask[0] = False
    if eps > 0.0 and np.any(usable_mask):
      uniform_usable = usable_mask.astype(np.float64) / np.sum(usable_mask)
      i_probs = (1.0 - eps) * i_probs + eps * uniform_usable
      i_probs = i_probs / np.sum(i_probs)

    item_act = int(np.random.choice(len(i_probs), p=i_probs))
    return board_act, item_act, obs, b_probs, i_probs

  def self_play_episode(self, temp_moves: int = 16) -> tuple[int, int, int]:
    env = CaroItemEnv(
        size=self.size,
        win_len=self.win_len,
        base_dmg=self.base_dmg,
        item_interval=self.item_interval,
        normal_weight=self.normal_weight,
        heal_def_weight=self.heal_def_weight,
        epic_weight=self.epic_weight,
    )
    trajectory: list[tuple[np.ndarray, np.ndarray, np.ndarray, int]] = []
    turns = 0
    ep_items_used = 0

    while not env.done and turns < self.max_turns:
      p_id = env.current_player
      me = env.players[p_id]
      has_usable_item = any(i not in PASSIVE_ITEMS for i in me.inventory)
      if has_usable_item:
        self.item_avail_turns += 1

      temp = 1.0 if turns < temp_moves else 0.25
      board_act, item_act, obs, b_probs, i_probs = self.select_turn_action(
          env, p_id, temp=temp, item_eps=self.item_eps
      )

      if item_act > 0:
        chosen_id = VALID_ITEM_IDS[item_act - 1]
        if env.use_item(chosen_id):
          ep_items_used += 1
          self.item_use_counts[chosen_id] += 1
      elif has_usable_item:
        self.item_skip_count += 1

      if env.has_valid_move():
        r, c = divmod(board_act, self.size)
        if env.board[r][c] != 0:
          empties = [
              (rr, cc)
              for rr in range(self.size)
              for cc in range(self.size)
              if env.board[rr][cc] == 0
          ]
          r, c = random.choice(empties)
        env.step_move(r, c)
      else:
        env.step_move(None, None)

      trajectory.append((obs, b_probs, i_probs, p_id))
      turns += 1

    winner = env.winner
    if not env.done:
      hp1, hp2 = env.players[1].hp, env.players[-1].hp
      winner = 1 if hp1 > hp2 else (-1 if hp2 > hp1 else 0)

    for obs, b_probs, i_probs, p_id in trajectory:
      z = 0.0 if winner == 0 else (1.0 if winner == p_id else -1.0)
      self.replay_buffer.append((obs, b_probs, i_probs, z))

    return winner, turns, ep_items_used

  def train_batch(self, batch_size: int = 256, steps: int = 4) -> float | None:
    if len(self.replay_buffer) < batch_size:
      return None

    self.model.train()
    total_loss = 0.0
    for _ in range(steps):
      batch = random.sample(self.replay_buffer, batch_size)
      obs_b = torch.from_numpy(np.stack([b[0] for b in batch])).to(self.device)
      bp_b = torch.from_numpy(np.stack([b[1] for b in batch])).to(self.device)
      ip_b = torch.from_numpy(np.stack([b[2] for b in batch])).to(self.device)
      z_b = torch.tensor(
          [b[3] for b in batch], dtype=torch.float32, device=self.device
      )

      b_logits, i_logits, val = self.model(obs_b)
      loss_board = -(bp_b * F.log_softmax(b_logits, dim=-1)).sum(dim=-1).mean()
      loss_item = -(ip_b * F.log_softmax(i_logits, dim=-1)).sum(dim=-1).mean()
      loss_val = F.mse_loss(val, z_b)
      loss = loss_board + 0.5 * loss_item + loss_val

      self.optimizer.zero_grad()
      loss.backward()
      torch.nn.utils.clip_grad_norm_(self.model.parameters(), 1.0)
      self.optimizer.step()
      total_loss += float(loss.item())

    return total_loss / steps