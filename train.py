from __future__ import annotations

import argparse
import os
import re
import time
from caro_ai import CaroAI, LegacyOpponentAI
import torch

SAVE_DIR = "checkpoints_v2"
BOARD_SIZE = 15
WIN_LEN = 5
BLOCK_TWO_ENDS = False
NUM_SIMS = 200
CHANNELS = 100
NUM_BLOCKS = 6
USE_SE = True
TOTAL_EPISODES = 3000
BATCH_SIZE = 512
TRAIN_STEPS_PER_EP = 8
SAVE_EVERY = 100
MAX_BUFFER = 5000000
LR = 1e-3
SYNC_OPP_EVERY = 50


def get_latest_checkpoint(save_dir: str) -> tuple[str | None, int]:
  if not os.path.isdir(save_dir):
    return None, 0
  pattern = re.compile(r"^caro_ep(\d+)\.pt$")
  best_ep = 0
  best_path = None
  for fname in os.listdir(save_dir):
    m = pattern.match(fname)
    if m:
      ep = int(m.group(1))
      if ep > best_ep:
        best_ep = ep
        best_path = os.path.join(save_dir, fname)
  return best_path, best_ep


def parse_args() -> argparse.Namespace:
  parser = argparse.ArgumentParser(
      description="Huấn luyện CaroAI 15x15 (Self-play hoặc 2 AI đấu nhau)"
  )
  parser.add_argument("--save-dir", type=str, default=SAVE_DIR)
  parser.add_argument("--episodes", type=int, default=TOTAL_EPISODES)
  parser.add_argument("--sims", type=int, default=NUM_SIMS)
  parser.add_argument("--channels", type=int, default=CHANNELS)
  parser.add_argument("--blocks", type=int, default=NUM_BLOCKS)
  parser.add_argument("--batch-size", type=int, default=BATCH_SIZE)
  parser.add_argument("--steps", type=int, default=TRAIN_STEPS_PER_EP)
  parser.add_argument("--save-every", type=int, default=SAVE_EVERY)
  parser.add_argument("--block-two-ends", action="store_true")
  parser.add_argument("--cpu", action="store_true")
  parser.add_argument(
      "--vs-opponent",
      action="store_true",
      help="Bật chế độ cho 2 con AI đấu với nhau",
  )
  parser.add_argument(
      "--opp-ckpt",
      type=str,
      default=None,
      help=(
          "Đường dẫn file AI đối thủ (ví dụ caro_model.bin hoặc"
          " lastest_model.pth.v91)"
      ),
  )
  parser.add_argument(
      "--sync-opp-every",
      type=int,
      default=SYNC_OPP_EVERY,
      help="Số ván cập nhật lại bản sao đối thủ khi không dùng --opp-ckpt",
  )
  parser.add_argument(
      "--only-learner-data",
      action="store_true",
      help="Chỉ lưu mẫu huấn luyện từ các nước đi của AI đang train",
  )
  return parser.parse_args()


def build_ai(args: argparse.Namespace, block_two_ends: bool) -> CaroAI:
  return CaroAI(
      size=BOARD_SIZE,
      win_len=WIN_LEN,
      block_two_ends=block_two_ends,
      num_sims=args.sims,
      channels=args.channels,
      num_blocks=args.blocks,
      use_se=USE_SE,
      lr=LR,
      max_buffer=MAX_BUFFER,
      force_cpu=args.cpu,
  )


def main() -> None:
  args = parse_args()
  block_two_ends = BLOCK_TWO_ENDS or args.block_two_ends

  os.makedirs(args.save_dir, exist_ok=True)
  ai = build_ai(args, block_two_ends)

  opponent_ai: CaroAI | LegacyOpponentAI | None = None
  fixed_opp = False
  if args.vs_opponent:
    if args.opp_ckpt:
      opponent_ai = LegacyOpponentAI(
          ckpt_path=args.opp_ckpt,
          win_len=WIN_LEN,
          block_two_ends=block_two_ends,
          num_sims=args.sims,
          force_cpu=args.cpu,
      )
      fixed_opp = True
    else:
      opponent_ai = build_ai(args, block_two_ends)

  scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(
      ai.optimizer, T_max=max(1, args.episodes), eta_min=1e-4
  )

  mode_str = "2-AI VS" if args.vs_opponent else "SELF-PLAY"
  print(
      f"Mode: {mode_str} | Device: {ai.device} | Board: {BOARD_SIZE}x{BOARD_SIZE} | "
      f"Net: ch={args.channels}, blocks={args.blocks}, se={USE_SE} | "
      f"Sims: {args.sims} | Block2Ends: {block_two_ends}",
      flush=True,
  )
  if args.vs_opponent:
    opp_desc = args.opp_ckpt if fixed_opp else f"snapshot/{args.sync_opp_every}ep"
    print(f"Opponent: {opp_desc}", flush=True)

  ckpt_path, start_ep = get_latest_checkpoint(args.save_dir)
  if ckpt_path:
    ai.load(ckpt_path)
    for _ in range(start_ep):
      scheduler.step()
    print(
        f"Đã tải checkpoint: {ckpt_path} (tiếp tục từ ván {start_ep + 1})",
        flush=True,
    )

  if isinstance(opponent_ai, CaroAI) and not fixed_opp:
    opponent_ai.model.load_state_dict(ai.model.state_dict())

  for ep in range(start_ep + 1, args.episodes + 1):
    t0 = time.perf_counter()

    if isinstance(opponent_ai, CaroAI) and not fixed_opp and ep > 1 and (ep - 1) % args.sync_opp_every == 0:
      opponent_ai.model.load_state_dict(ai.model.state_dict())

    if opponent_ai is not None:
      learner_side = 1 if (ep % 2 == 1) else -1
      winner, moves, side = ai.play_vs_episode(
          opponent_ai=opponent_ai,
          learner_side=learner_side,
          temp_moves=8,
          collect_from_both=not args.only_learner_data,
      )
      res_tag = (
          "DRAW"
          if winner == 0
          else ("AI_TRAIN_WIN" if winner == side else "OPP_WIN")
      )
    else:
      winner, moves = ai.self_play_episode(temp_moves=8)
      res_tag = f"W{winner:+d}"

    loss = ai.train_batch(batch_size=args.batch_size, steps=args.steps)
    scheduler.step()
    dt = time.perf_counter() - t0

    loss_str = f"{loss:.4f}" if loss is not None else "waiting_buffer"
    cur_lr = scheduler.get_last_lr()[0]
    print(
        f"Ep {ep:04d}/{args.episodes:04d} | {res_tag:12s} | "
        f"Moves: {moves:03d} | Buf: {len(ai.replay_buffer):06d} | "
        f"Loss: {loss_str} | LR: {cur_lr:.1e} | {dt:.1f}s",
        flush=True,
    )

    if ep % args.save_every == 0 or ep == args.episodes:
      out_path = os.path.join(args.save_dir, f"caro_ep{ep:04d}.pt")
      ai.save(out_path)
      print(f"--> Đã lưu: {out_path}", flush=True)


if __name__ == "__main__":
  try:
    main()
  except KeyboardInterrupt:
    print(
        "\nĐã dừng train theo yêu cầu. Chạy lại train.py để tiếp tục từ checkpoint gần nhất.",
        flush=True,
    )