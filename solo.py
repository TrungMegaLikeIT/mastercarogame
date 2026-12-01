from __future__ import annotations

import argparse
from pathlib import Path
import struct
import time
from typing import cast

from caro_ai import CaroAI, CaroEnv
import numpy as np
import torch


def load_bin(bin_path: Path) -> dict[str, torch.Tensor]:
  tensors: dict[str, torch.Tensor] = {}
  with open(bin_path, "rb") as f:
    magic = f.read(4)
    if magic != b"CARO":
      raise ValueError(f"Header không hợp lệ: {magic!r}")
    (count,) = struct.unpack("<I", f.read(4))
    for _ in range(count):
      (name_len,) = struct.unpack("<I", f.read(4))
      name = f.read(name_len).decode("utf-8")
      dtype_code, ndim = struct.unpack("<BB", f.read(2))
      shape = struct.unpack("<" + "Q" * ndim, f.read(8 * ndim))
      elem_count = int(np.prod(shape))
      if dtype_code == 1:
        raw = f.read(elem_count * 4)
        arr = np.frombuffer(raw, dtype="<f4").astype(np.float32)
      elif dtype_code == 2:
        raw = f.read(elem_count * 8)
        arr = np.frombuffer(raw, dtype="<i8").astype(np.int64)
      else:
        raise ValueError(f"Dtype không hỗ trợ ({dtype_code}) cho tensor {name}")
      tensors[name] = torch.from_numpy(arr.reshape(shape).copy())
  return tensors


def extract_state_dict(ckpt: object) -> dict[str, torch.Tensor]:
  if isinstance(ckpt, dict):
    for key in ("state_dict", "model", "model_state_dict", "net"):
      sub = ckpt.get(key)
      if isinstance(sub, dict):
        return cast(dict[str, torch.Tensor], sub)
    if ckpt and all(isinstance(v, torch.Tensor) for v in ckpt.values()):
      return cast(dict[str, torch.Tensor], ckpt)
  raise ValueError("Không nhận diện được state_dict trong file checkpoint.")


def make_ai(
    size: int,
    win_len: int,
    block_two_ends: bool,
    num_sims: int,
    force_cpu: bool,
) -> CaroAI:
  ai = CaroAI(
      size=size,
      win_len=win_len,
      block_two_ends=block_two_ends,
      num_sims=num_sims,
  )
  if force_cpu or not torch.cuda.is_available():
    device = torch.device("cpu")
    ai.device = device
    ai.model = ai.model.to(device)
    ai.mcts.device = device
  ai.model.eval()
  return ai


def format_coord(action: int, size: int) -> str:
  r, c = divmod(action, size)
  col_label = chr(ord("A") + c + (1 if c >= 8 else 0))
  return f"{col_label}{r + 1}"


def play_one_game(
    black_ai: CaroAI,
    white_ai: CaroAI,
    size: int = 15,
    win_len: int = 5,
    block_two_ends: bool = False,
    temp: float = 0.0,
    record_moves: bool = False,
) -> tuple[int, int, list[str]]:
  env = CaroEnv(size=size, win_len=win_len, block_two_ends=block_two_ends)
  env.reset()
  done = False
  winner = 0
  move_log: list[str] = []

  while not done:
    current = env.current_player
    active_ai = black_ai if current == 1 else white_ai
    action = active_ai.select_move(
        env.board, current, train_mode=False, temp=temp
    )

    if record_moves and env.move_count < 12:
      side = "B" if current == 1 else "W"
      move_log.append(f"{env.move_count + 1}:{side}@{format_coord(action, size)}")

    _, winner, done = env.step(action)

  return winner, env.move_count, move_log


def run_solo(
    pt_path: Path,
    bin_path: Path,
    num_games: int = 20,
    num_sims: int = 100,
    print_every: int = 5,
    force_cpu: bool = False,
    temp: float = 0.0,
    seed: int = 42,
) -> None:
  np.random.seed(seed)
  torch.manual_seed(seed)

  size = 15
  win_len = 5
  block_two_ends = False

  ai_pt = make_ai(size, win_len, block_two_ends, num_sims=num_sims, force_cpu=force_cpu)
  ai_bin = make_ai(size, win_len, block_two_ends, num_sims=num_sims, force_cpu=force_cpu)

  ckpt = torch.load(pt_path, map_location="cpu", weights_only=True)
  sd_pt = extract_state_dict(ckpt)
  sd_bin = load_bin(bin_path)

  ai_pt.model.load_state_dict(sd_pt, strict=True)
  ai_bin.model.load_state_dict(sd_bin, strict=True)
  ai_pt.model.eval()
  ai_bin.model.eval()

  print(
      f"Device: {ai_pt.device} | Sims: {num_sims} | Games: {num_games}",
      flush=True,
  )

  bin_wins = 0
  pt_wins = 0
  draws = 0
  total_moves = 0
  t0 = time.perf_counter()

  for game_idx in range(1, num_games + 1):
    bin_is_black = (game_idx % 2 == 1)
    need_log = game_idx <= 2

    if bin_is_black:
      winner, moves, move_log = play_one_game(
          ai_bin,
          ai_pt,
          size=size,
          win_len=win_len,
          block_two_ends=block_two_ends,
          temp=temp,
          record_moves=need_log,
      )
      bin_side = 1
    else:
      winner, moves, move_log = play_one_game(
          ai_pt,
          ai_bin,
          size=size,
          win_len=win_len,
          block_two_ends=block_two_ends,
          temp=temp,
          record_moves=need_log,
      )
      bin_side = -1

    total_moves += moves
    if winner == 0:
      draws += 1
      res_str = "DRAW"
    elif winner == bin_side:
      bin_wins += 1
      res_str = "BIN WIN"
    else:
      pt_wins += 1
      res_str = "PT WIN"

    if need_log and move_log:
      print(f"  [Sample ván {game_idx}] " + " ".join(move_log), flush=True)

    if game_idx % print_every == 0 or game_idx == num_games:
      side_str = "BLACK" if bin_is_black else "WHITE"
      print(
          f"[Game {game_idx:03d}/{num_games:03d}] BIN={side_str} -> {res_str} ({moves} moves)",
          flush=True,
      )

  elapsed = time.perf_counter() - t0
  print("-" * 58, flush=True)
  print(f"Tổng số ván : {num_games} ({elapsed:.2f}s)", flush=True)
  print(f"BIN thắng   : {bin_wins}", flush=True)
  print(f"PT thắng    : {pt_wins}", flush=True)
  print(f"Hòa         : {draws}", flush=True)
  print(f"Số nước TB  : {total_moves / max(1, num_games):.1f}", flush=True)


def parse_args() -> argparse.Namespace:
  base = Path(__file__).resolve().parent
  parser = argparse.ArgumentParser(description="Solo .bin vs .pt với CaroAI + MCTS")
  parser.add_argument("--pt", type=Path, default=base / "caro_ep2000.pt")
  parser.add_argument("--bin", type=Path, default=base / "caro_ep2000.bin")
  parser.add_argument("--games", type=int, default=20)
  parser.add_argument("--sims", type=int, default=100)
  parser.add_argument("--every", type=int, default=5)
  parser.add_argument("--temp", type=float, default=0.0)
  parser.add_argument("--seed", type=int, default=42)
  parser.add_argument("--cpu", action="store_true")
  return parser.parse_args()


if __name__ == "__main__":
  args = parse_args()
  run_solo(
      pt_path=args.pt,
      bin_path=args.bin,
      num_games=args.games,
      num_sims=args.sims,
      print_every=args.every,
      force_cpu=args.cpu,
      temp=args.temp,
      seed=args.seed,
  )