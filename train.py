from __future__ import annotations

import argparse
import os
import re
import time

from caro_ai import CaroAI
import torch


def get_latest_checkpoint(save_dir: str) -> tuple[str | None, int]:
  if not os.path.isdir(save_dir):
    return None, 0
  pattern = re.compile(r"^caro_ep(\d+)\.pt$")
  best_ep, best_path = 0, None
  for fname in os.listdir(save_dir):
    m = pattern.match(fname)
    if m and int(m.group(1)) > best_ep:
      best_ep = int(m.group(1))
      best_path = os.path.join(save_dir, fname)
  return best_path, best_ep


def parse_args() -> argparse.Namespace:
  p = argparse.ArgumentParser(description="Train tiếp CaroAI luật HP + Item")
  p.add_argument("--save-dir", type=str, default="checkpoints_item_v2")
  p.add_argument("--pretrained-bin", type=str, default="caro_model.bin")
  p.add_argument("--episodes", type=int, default=6000)
  p.add_argument("--base-dmg", type=int, default=10)
  p.add_argument("--item-interval", type=int, default=3)
  p.add_argument("--normal-weight", type=float, default=1.0)
  p.add_argument("--heal-def-weight", type=float, default=0.4)
  p.add_argument("--epic-weight", type=float, default=0.2)
  p.add_argument("--item-eps", type=float, default=0.15)
  p.add_argument("--batch-size", type=int, default=256)
  p.add_argument("--steps", type=int, default=4)
  p.add_argument("--save-every", type=int, default=100)
  p.add_argument("--item-log-every", type=int, default=50)
  p.add_argument("--lr", type=float, default=3e-5)
  p.add_argument("--freeze-eps", type=int, default=80)
  p.add_argument("--max-turns", type=int, default=300)
  p.add_argument("--cpu", action="store_true")
  return p.parse_args()


def main() -> None:
  args = parse_args()
  os.makedirs(args.save_dir, exist_ok=True)

  ai = CaroAI(
      size=15,
      win_len=5,
      base_dmg=args.base_dmg,
      channels=32,
      num_blocks=5,
      lr=args.lr,
      max_turns=args.max_turns,
      item_interval=args.item_interval,
      normal_weight=args.normal_weight,
      heal_def_weight=args.heal_def_weight,
      epic_weight=args.epic_weight,
      item_eps=args.item_eps,
      force_cpu=args.cpu,
  )

  ckpt_path, start_ep = get_latest_checkpoint(args.save_dir)
  using_pretrained = False

  if ckpt_path:
    ai.load(ckpt_path)
    for pg in ai.optimizer.param_groups:
      pg["lr"] = args.lr
    print(
        f"Tiếp tục từ {ckpt_path} (ep {start_ep + 1} -> {args.episodes}, LR={args.lr:.1e})",
        flush=True,
    )
  elif args.pretrained_bin and os.path.isfile(args.pretrained_bin):
    loaded, total = ai.load_pretrained_bin(args.pretrained_bin)
    using_pretrained = True
    print(f"Đã nạp {loaded}/{total} tensor từ {args.pretrained_bin}", flush=True)
    if args.freeze_eps > 0:
      ai.set_backbone_frozen(True, new_lr=args.lr)

  remaining_eps = max(1, args.episodes - start_ep)
  scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(
      ai.optimizer, T_max=remaining_eps, eta_min=1e-6
  )

  try:
    for ep in range(start_ep + 1, args.episodes + 1):
      t0 = time.perf_counter()

      if using_pretrained and args.freeze_eps > 0 and ep == args.freeze_eps + 1:
        ai.set_backbone_frozen(False, new_lr=args.lr * 0.3)
        scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(
            ai.optimizer, T_max=max(1, args.episodes - ep + 1), eta_min=1e-6
        )

      winner, turns, items_used = ai.self_play_episode()
      loss = ai.train_batch(batch_size=args.batch_size, steps=args.steps)
      if loss is not None:
        scheduler.step()

      loss_str = f"{loss:.4f}" if loss is not None else "buffering"
      print(
          f"Ep {ep:04d}/{args.episodes:04d} | W{winner:+d} | Turns {turns:03d} | "
          f"Items {items_used:02d} | Buf {len(ai.replay_buffer):06d} | "
          f"Loss {loss_str} | {time.perf_counter() - t0:.2f}s",
          flush=True,
      )

      if args.item_log_every > 0 and ep % args.item_log_every == 0:
        print(f"   [{ai.get_item_summary()}]", flush=True)
        ai.reset_item_stats()

      if ep % args.save_every == 0 or ep == args.episodes:
        out_path = os.path.join(args.save_dir, f"caro_ep{ep:04d}.pt")
        ai.save(out_path)
        print(f"--> Đã lưu {out_path}", flush=True)

  except KeyboardInterrupt:
    print("\nĐã dừng train.", flush=True)


if __name__ == "__main__":
  main()