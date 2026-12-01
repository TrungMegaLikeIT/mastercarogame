from __future__ import annotations

from collections import deque
from collections.abc import Mapping
import math
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F


class CaroEnv:
  def __init__(
      self,
      size: int = 15,
      win_len: int = 5,
      block_two_ends: bool = False,
  ) -> None:
    self.size = size
    self.win_len = win_len
    self.block_two_ends = block_two_ends
    self.board = np.zeros((size, size), dtype=np.int8)
    self.current_player = 1
    self.last_move: tuple[int, int] | None = None
    self.move_count = 0

  def reset(self) -> np.ndarray:
    self.board.fill(0)
    self.current_player = 1
    self.last_move = None
    self.move_count = 0
    return self.get_state()

  def clone(self) -> "CaroEnv":
    copy_env = CaroEnv(self.size, self.win_len, self.block_two_ends)
    copy_env.board = self.board.copy()
    copy_env.current_player = self.current_player
    copy_env.last_move = self.last_move
    copy_env.move_count = self.move_count
    return copy_env

  def legal_moves(self, radius: int = 2) -> np.ndarray:
    if self.move_count == 0:
      center = self.size // 2
      return np.array([center * self.size + center], dtype=np.int64)

    rows, cols = np.where(self.board != 0)
    mask = np.zeros((self.size, self.size), dtype=bool)
    for r, c in zip(rows, cols):
      r0, r1 = max(0, int(r) - radius), min(self.size, int(r) + radius + 1)
      c0, c1 = max(0, int(c) - radius), min(self.size, int(c) + radius + 1)
      mask[r0:r1, c0:c1] = True

    near = np.flatnonzero((mask & (self.board == 0)).ravel())
    if near.size > 0:
      return near
    return np.flatnonzero((self.board == 0).ravel())

  def would_win(self, action: int, player: int) -> bool:
    r, c = divmod(int(action), self.size)
    if self.board[r, c] != 0:
      return False
    self.board[r, c] = player
    won = self._check_win(r, c, player)
    self.board[r, c] = 0
    return won

  def find_immediate_tactical_move(self, player: int) -> int | None:
    """Ưu tiên: 1) Nước thắng ngay của mình, 2) Nước chặn đòn thắng ngay của đối thủ."""
    candidates = self.legal_moves(radius=2)
    for act in candidates:
      if self.would_win(int(act), player):
        return int(act)
    for act in candidates:
      if self.would_win(int(act), -player):
        return int(act)
    return None

  def step(self, action: int) -> tuple[np.ndarray, int, bool]:
    r, c = divmod(int(action), self.size)
    if self.board[r, c] != 0:
      raise ValueError(f"Ô ({r}, {c}) đã có quân!")

    player = self.current_player
    self.board[r, c] = player
    self.last_move = (r, c)
    self.move_count += 1

    if self._check_win(r, c, player):
      return self.get_state(), player, True
    if self.move_count >= self.size * self.size:
      return self.get_state(), 0, True

    self.current_player = -player
    return self.get_state(), 0, False

  def _check_win(self, r: int, c: int, player: int) -> bool:
    for dr, dc in ((0, 1), (1, 0), (1, 1), (1, -1)):
      count = 1
      nr, nc = r + dr, c + dc
      while 0 <= nr < self.size and 0 <= nc < self.size and self.board[nr, nc] == player:
        count += 1
        nr += dr
        nc += dc
      end1 = (nr, nc)

      pr, pc = r - dr, c - dc
      while 0 <= pr < self.size and 0 <= pc < self.size and self.board[pr, pc] == player:
        count += 1
        pr -= dr
        pc -= dc
      end2 = (pr, pc)

      if count >= self.win_len:
        if not self.block_two_ends:
          return True
        b1 = (
            not (0 <= end1[0] < self.size and 0 <= end1[1] < self.size)
            or self.board[end1] == -player
        )
        b2 = (
            not (0 <= end2[0] < self.size and 0 <= end2[1] < self.size)
            or self.board[end2] == -player
        )
        if not (b1 and b2):
          return True
    return False

  def get_state(self) -> np.ndarray:
    cur = (self.board == self.current_player).astype(np.float32)
    opp = (self.board == -self.current_player).astype(np.float32)
    turn = np.full(
        (self.size, self.size),
        1.0 if self.current_player == 1 else 0.0,
        dtype=np.float32,
    )
    return np.stack([cur, opp, turn], axis=0)


class SEBlock(nn.Module):
  def __init__(self, channels: int, reduction: int = 4) -> None:
    super().__init__()
    hidden = max(8, channels // reduction)
    self.fc1 = nn.Linear(channels, hidden)
    self.fc2 = nn.Linear(hidden, channels)

  def forward(self, x: torch.Tensor) -> torch.Tensor:
    b, c, _, _ = x.shape
    w = x.mean(dim=(-2, -1))
    w = F.relu(self.fc1(w), inplace=True)
    w = torch.sigmoid(self.fc2(w)).view(b, c, 1, 1)
    return x * w


class ResBlock(nn.Module):
  def __init__(self, channels: int, use_se: bool = True) -> None:
    super().__init__()
    self.conv1 = nn.Conv2d(channels, channels, kernel_size=3, padding=1, bias=False)
    self.bn1 = nn.BatchNorm2d(channels)
    self.conv2 = nn.Conv2d(channels, channels, kernel_size=3, padding=1, bias=False)
    self.bn2 = nn.BatchNorm2d(channels)
    self.se = SEBlock(channels) if use_se else nn.Identity()

  def forward(self, x: torch.Tensor) -> torch.Tensor:
    out = F.relu(self.bn1(self.conv1(x)), inplace=True)
    out = self.bn2(self.conv2(out))
    out = self.se(out)
    return F.relu(out + x, inplace=True)


class CaroNet(nn.Module):
  def __init__(
      self,
      board_size: int = 15,
      channels: int = 96,
      num_blocks: int = 6,
      use_se: bool = True,
  ) -> None:
    super().__init__()
    action_size = board_size * board_size
    self.stem = nn.Sequential(
        nn.Conv2d(3, channels, kernel_size=3, padding=1, bias=False),
        nn.BatchNorm2d(channels),
        nn.ReLU(inplace=True),
    )
    self.blocks = nn.Sequential(
        *[ResBlock(channels, use_se=use_se) for _ in range(num_blocks)]
    )
    self.policy_head = nn.Sequential(
        nn.Conv2d(channels, 16, kernel_size=1, bias=False),
        nn.BatchNorm2d(16),
        nn.ReLU(inplace=True),
        nn.Flatten(),
        nn.Linear(16 * action_size, action_size),
    )
    self.value_head = nn.Sequential(
        nn.Conv2d(channels, 8, kernel_size=1, bias=False),
        nn.BatchNorm2d(8),
        nn.ReLU(inplace=True),
        nn.Flatten(),
        nn.Linear(8 * action_size, 128),
        nn.ReLU(inplace=True),
        nn.Linear(128, 1),
        nn.Tanh(),
    )

  def forward(self, x: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
    h = self.blocks(self.stem(x))
    return self.policy_head(h), self.value_head(h).squeeze(-1)


class LegacyResBlock(nn.Module):
  def __init__(self, channels: int) -> None:
    super().__init__()
    self.conv1 = nn.Conv2d(channels, channels, kernel_size=3, padding=1)
    self.bn1 = nn.BatchNorm2d(channels)
    self.conv2 = nn.Conv2d(channels, channels, kernel_size=3, padding=1)
    self.bn2 = nn.BatchNorm2d(channels)

  def forward(self, x: torch.Tensor) -> torch.Tensor:
    out = F.relu(self.bn1(self.conv1(x)), inplace=True)
    out = self.bn2(self.conv2(out))
    return F.relu(out + x, inplace=True)


class LegacyCaroNet(nn.Module):
  def __init__(
      self,
      board_size: int = 15,
      channels: int = 64,
      num_blocks: int = 5,
      value_channels: int = 1,
  ) -> None:
    super().__init__()
    self.board_size = board_size
    action_size = board_size * board_size
    self.conv_init = nn.Conv2d(3, channels, kernel_size=3, padding=1)
    self.bn_init = nn.BatchNorm2d(channels)
    self.res_blocks = nn.ModuleList(
        [LegacyResBlock(channels) for _ in range(num_blocks)]
    )

    self.policy_conv1 = nn.Conv2d(channels, 16, kernel_size=3, padding=1)
    self.policy_bn1 = nn.BatchNorm2d(16)
    self.policy_conv2 = nn.Conv2d(16, 1, kernel_size=3, padding=1)

    self.value_conv = nn.Conv2d(channels, value_channels, kernel_size=1)
    self.value_bn = nn.BatchNorm2d(value_channels)
    self.value_fc1 = nn.Linear(value_channels * action_size, 128)
    self.value_fc2 = nn.Linear(128, 1)

  def forward(self, x: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
    h = F.relu(self.bn_init(self.conv_init(x)), inplace=True)
    for blk in self.res_blocks:
      h = blk(h)

    p = F.relu(self.policy_bn1(self.policy_conv1(h)), inplace=True)
    policy_logits = self.policy_conv2(p).flatten(1)

    v = F.relu(self.value_bn(self.value_conv(h)), inplace=True).flatten(1)
    v = F.relu(self.value_fc1(v), inplace=True)
    value = torch.tanh(self.value_fc2(v)).squeeze(-1)
    return policy_logits, value


def infer_legacy_config(
    ckpt_obj: object,
    sd: Mapping[str, torch.Tensor | np.ndarray],
    default_size: int = 15,
) -> tuple[int, int, int, int]:
  board_size = default_size
  channels = 64
  num_blocks = 0
  value_channels = 1

  if isinstance(ckpt_obj, dict):
    if isinstance(ckpt_obj.get("board_size"), int):
      board_size = int(ckpt_obj["board_size"])
    if isinstance(ckpt_obj.get("channels"), int):
      channels = int(ckpt_obj["channels"])
    if isinstance(ckpt_obj.get("blocks"), int):
      num_blocks = int(ckpt_obj["blocks"])

  if "conv_init.weight" in sd:
    channels = int(sd["conv_init.weight"].shape[0])
  elif "policy_conv1.weight" in sd:
    channels = int(sd["policy_conv1.weight"].shape[1])

  if "value_conv.weight" in sd:
    value_channels = int(sd["value_conv.weight"].shape[0])

  if num_blocks <= 0:
    block_indices: set[int] = set()
    for k in sd:
      if str(k).startswith("res_blocks."):
        parts = str(k).split(".")
        if len(parts) > 1 and parts[1].isdigit():
          block_indices.add(int(parts[1]))
    num_blocks = max(block_indices) + 1 if block_indices else 5

  return board_size, channels, num_blocks, value_channels


class MCTSNode:
  def __init__(self, prior: float, parent: "MCTSNode | None" = None) -> None:
    self.prior = prior
    self.parent = parent
    self.children: dict[int, "MCTSNode"] = {}
    self.visit_count = 0
    self.value_sum = 0.0

  @property
  def value(self) -> float:
    return 0.0 if self.visit_count == 0 else self.value_sum / self.visit_count


class MCTS:
  def __init__(
      self,
      model: nn.Module,
      device: torch.device,
      num_sims: int = 150,
      c_puct: float = 1.5,
      use_amp: bool = False,
  ) -> None:
    self.model = model
    self.device = device
    self.num_sims = num_sims
    self.c_puct = c_puct
    self.use_amp = use_amp and (device.type == "cuda")

  @torch.no_grad()
  def _predict(self, env: CaroEnv, legal: np.ndarray) -> tuple[np.ndarray, float]:
    state_t = torch.from_numpy(env.get_state()).unsqueeze(0).to(self.device)
    if self.use_amp:
      with torch.amp.autocast("cuda", dtype=torch.float16):
        logits, val = self.model(state_t)
    else:
      logits, val = self.model(state_t)

    probs = F.softmax(logits[0].float(), dim=-1).cpu().numpy()
    mask = np.zeros_like(probs)
    valid_legal = legal[legal < probs.shape[0]]
    if valid_legal.size == 0:
      valid_legal = np.arange(probs.shape[0], dtype=np.int64)
    mask[valid_legal] = probs[valid_legal]
    s = float(mask.sum())
    if s > 0.0:
      mask /= s
    else:
      mask[valid_legal] = 1.0 / len(valid_legal)
    return mask, float(val.float().item())

  def search(self, root_env: CaroEnv, add_noise: bool = False) -> np.ndarray:
    action_size = root_env.size * root_env.size
    tactical = root_env.find_immediate_tactical_move(root_env.current_player)
    if tactical is not None and not add_noise:
      pi = np.zeros(action_size, dtype=np.float32)
      pi[tactical] = 1.0
      return pi

    root = MCTSNode(prior=1.0)
    legal = root_env.legal_moves()
    priors, _ = self._predict(root_env, legal)

    if add_noise and len(legal) > 0:
      noise = np.random.dirichlet([0.3] * len(legal))
      for idx, act in enumerate(legal):
        p = 0.75 * float(priors[act]) + 0.25 * float(noise[idx])
        root.children[int(act)] = MCTSNode(prior=p, parent=root)
    else:
      for act in legal:
        root.children[int(act)] = MCTSNode(prior=float(priors[act]), parent=root)

    for _ in range(self.num_sims):
      node: MCTSNode | None = root
      sim_env = root_env.clone()
      path: list[MCTSNode] = [root]
      done = False
      winner = 0
      last_mover = sim_env.current_player

      while node is not None and node.children:
        total_visits = sum(ch.visit_count for ch in node.children.values())
        sqrt_visits = math.sqrt(total_visits + 1e-8)
        best_act: int | None = None
        best_child: MCTSNode | None = None
        best_score = -1e9

        for act, ch in node.children.items():
          u = self.c_puct * ch.prior * sqrt_visits / (1 + ch.visit_count)
          score = (-ch.value if ch.visit_count > 0 else 0.0) + u
          if score > best_score:
            best_score = score
            best_act = act
            best_child = ch

        assert best_act is not None and best_child is not None
        last_mover = sim_env.current_player
        _, winner, done = sim_env.step(best_act)
        node = best_child
        path.append(node)
        if done:
          break

      assert node is not None
      if done:
        if winner == 0:
          leaf_val = 0.0
        else:
          leaf_val = 1.0 if winner == -last_mover else -1.0
      else:
        legal_leaf = sim_env.legal_moves()
        leaf_priors, leaf_val = self._predict(sim_env, legal_leaf)
        for act in legal_leaf:
          node.children[int(act)] = MCTSNode(
              prior=float(leaf_priors[act]), parent=node
          )

      val = leaf_val
      for n in reversed(path):
        n.visit_count += 1
        n.value_sum += val
        val = -val

    pi = np.zeros(action_size, dtype=np.float32)
    for act, ch in root.children.items():
      pi[act] = float(ch.visit_count)
    total = float(pi.sum())
    if total > 0.0:
      pi /= total
    elif len(legal) > 0:
      pi[legal] = 1.0 / len(legal)
    return pi


class LegacyOpponentAI:
  def __init__(
      self,
      ckpt_path: str,
      win_len: int = 5,
      block_two_ends: bool = False,
      num_sims: int = 150,
      force_cpu: bool = False,
  ) -> None:
    self.device = torch.device(
        "cpu" if (force_cpu or not torch.cuda.is_available()) else "cuda"
    )
    raw = torch.load(ckpt_path, map_location=self.device, weights_only=False)
    if isinstance(raw, dict) and isinstance(raw.get("model_state_dict"), dict):
      raw_sd = raw["model_state_dict"]
    elif isinstance(raw, dict) and isinstance(raw.get("state_dict"), dict):
      raw_sd = raw["state_dict"]
    elif isinstance(raw, dict):
      raw_sd = {
          k: v
          for k, v in raw.items()
          if isinstance(v, (torch.Tensor, np.ndarray))
      }
    else:
      raise ValueError("File AI đối thủ không chứa state_dict hợp lệ.")

    sd: dict[str, torch.Tensor] = {
        str(k): (v if isinstance(v, torch.Tensor) else torch.as_tensor(v))
        for k, v in raw_sd.items()
    }

    size, ch, blocks, val_ch = infer_legacy_config(raw, sd, default_size=15)
    self.size = size
    self.win_len = win_len
    self.block_two_ends = block_two_ends
    self.model = LegacyCaroNet(
        board_size=size,
        channels=ch,
        num_blocks=blocks,
        value_channels=val_ch,
    ).to(self.device)
    self.model.load_state_dict(sd, strict=False)
    self.model.eval()
    self.mcts = MCTS(
        self.model,
        self.device,
        num_sims=num_sims,
        use_amp=(self.device.type == "cuda"),
    )


class CaroAI:
  def __init__(
      self,
      size: int = 15,
      win_len: int = 5,
      block_two_ends: bool = False,
      num_sims: int = 150,
      channels: int = 96,
      num_blocks: int = 6,
      use_se: bool = True,
      lr: float = 1.5e-3,
      max_buffer: int = 500_000,
      force_cpu: bool = False,
  ) -> None:
    if force_cpu or not torch.cuda.is_available():
      self.device = torch.device("cpu")
    else:
      self.device = torch.device("cuda")

    self.use_amp = self.device.type == "cuda"
    self.size = size
    self.win_len = win_len
    self.block_two_ends = block_two_ends
    self.channels = channels
    self.num_blocks = num_blocks
    self.use_se = use_se

    self.model = CaroNet(
        board_size=size, channels=channels, num_blocks=num_blocks, use_se=use_se
    ).to(self.device)
    self.optimizer = torch.optim.AdamW(
        self.model.parameters(), lr=lr, weight_decay=1e-4
    )
    self.scaler = torch.amp.GradScaler("cuda", enabled=self.use_amp)
    self.mcts = MCTS(
        self.model, self.device, num_sims=num_sims, use_amp=self.use_amp
    )
    self.replay_buffer: deque[tuple[np.ndarray, np.ndarray, np.float32]] = deque(
        maxlen=max_buffer
    )

  def select_move(
      self,
      board: np.ndarray,
      current_player: int,
      train_mode: bool = False,
      temp: float = 0.0,
  ) -> int:
    env = CaroEnv(self.size, self.win_len, self.block_two_ends)
    env.board = board.astype(np.int8).copy()
    env.current_player = current_player
    env.move_count = int(np.count_nonzero(board))

    self.model.eval()
    pi = self.mcts.search(env, add_noise=train_mode)
    if temp > 0.0:
      probs = np.power(np.maximum(pi, 0.0), 1.0 / temp)
      s = float(probs.sum())
      if s > 0.0:
        probs /= s
        return int(np.random.choice(len(probs), p=probs))
    return int(np.argmax(pi))

  def _augment(
      self, state: np.ndarray, pi: np.ndarray
  ) -> list[tuple[np.ndarray, np.ndarray]]:
    grid_pi = pi.reshape(self.size, self.size)
    out: list[tuple[np.ndarray, np.ndarray]] = []
    for k in range(4):
      s_rot = np.rot90(state, k=k, axes=(1, 2)).copy()
      p_rot = np.rot90(grid_pi, k=k).ravel().copy()
      out.append((s_rot, p_rot))
      s_flip = np.flip(s_rot, axis=2).copy()
      p_flip = np.flip(np.rot90(grid_pi, k=k), axis=1).ravel().copy()
      out.append((s_flip, p_flip))
    return out

  def self_play_episode(self, temp_moves: int = 8) -> tuple[int, int]:
    env = CaroEnv(self.size, self.win_len, self.block_two_ends)
    env.reset()
    history: list[tuple[np.ndarray, np.ndarray, int]] = []
    done = False
    winner = 0

    self.model.eval()
    while not done:
      actor = env.current_player
      pi = self.mcts.search(env, add_noise=True)
      history.append((env.get_state(), pi, actor))
      if env.move_count < temp_moves:
        action = int(np.random.choice(len(pi), p=pi))
      else:
        action = int(np.argmax(pi))
      _, winner, done = env.step(action)

    for state, pi, actor in history:
      z = np.float32(0.0 if winner == 0 else float(winner * actor))
      for s_aug, p_aug in self._augment(state, pi):
        self.replay_buffer.append((s_aug, p_aug, z))
    return winner, env.move_count

  def play_vs_episode(
      self,
      opponent_ai: CaroAI | LegacyOpponentAI,
      learner_side: int = 1,
      temp_moves: int = 8,
      collect_from_both: bool = True,
  ) -> tuple[int, int, int]:
    env = CaroEnv(self.size, self.win_len, self.block_two_ends)
    env.reset()
    history: list[tuple[np.ndarray, np.ndarray, int]] = []
    done = False
    winner = 0

    self.model.eval()
    opponent_ai.model.eval()

    while not done:
      actor = env.current_player
      if actor == learner_side:
        pi = self.mcts.search(env, add_noise=True)
      else:
        pi = opponent_ai.mcts.search(env, add_noise=False)

      if collect_from_both or actor == learner_side:
        history.append((env.get_state().copy(), pi.copy(), actor))

      if env.move_count < temp_moves:
        action = int(np.random.choice(len(pi), p=pi))
      else:
        action = int(np.argmax(pi))
      _, winner, done = env.step(action)

    for state, pi, actor in history:
      z = np.float32(0.0 if winner == 0 else float(winner * actor))
      for s_aug, p_aug in self._augment(state, pi):
        self.replay_buffer.append((s_aug, p_aug, z))

    return winner, env.move_count, learner_side

  def train_batch(self, batch_size: int = 256, steps: int = 12) -> float | None:
    if len(self.replay_buffer) < batch_size:
      return None

    self.model.train()
    buf_list = list(self.replay_buffer)
    total_loss = 0.0

    for _ in range(steps):
      idx = np.random.choice(len(buf_list), size=batch_size, replace=False)
      states, pis, zs = zip(*[buf_list[int(i)] for i in idx])
      x = torch.from_numpy(np.stack(states)).to(self.device)
      pi_y = torch.from_numpy(np.stack(pis)).to(self.device)
      z_y = torch.from_numpy(np.stack(zs)).to(self.device)

      self.optimizer.zero_grad(set_to_none=True)
      if self.use_amp:
        with torch.amp.autocast("cuda", dtype=torch.float16):
          logits, pred_z = self.model(x)
          policy_loss = -(pi_y * F.log_softmax(logits.float(), dim=-1)).sum(
              dim=-1
          ).mean()
          value_loss = F.mse_loss(pred_z.float(), z_y)
          loss = policy_loss + value_loss
        self.scaler.scale(loss).backward()
        self.scaler.unscale_(self.optimizer)
        nn.utils.clip_grad_norm_(self.model.parameters(), max_norm=5.0)
        self.scaler.step(self.optimizer)
        self.scaler.update()
      else:
        logits, pred_z = self.model(x)
        policy_loss = -(pi_y * F.log_softmax(logits, dim=-1)).sum(
            dim=-1
        ).mean()
        value_loss = F.mse_loss(pred_z, z_y)
        loss = policy_loss + value_loss
        loss.backward()
        nn.utils.clip_grad_norm_(self.model.parameters(), max_norm=5.0)
        self.optimizer.step()

      total_loss += float(loss.item())

    return total_loss / max(1, steps)

  def save(self, path: str) -> None:
    torch.save(self.model.state_dict(), path)

  def load(self, path: str) -> None:
    sd = torch.load(path, map_location=self.device, weights_only=True)
    if (
        isinstance(sd, dict)
        and "state_dict" in sd
        and isinstance(sd["state_dict"], dict)
    ):
      sd = sd["state_dict"]
    self.model.load_state_dict(sd, strict=True)