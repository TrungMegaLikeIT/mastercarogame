from pathlib import Path
import struct
import sys
import numpy as np
import torch


def resolve_checkpoint(arg_path: str | None, base_dir: Path) -> Path:
  if arg_path:
    p = Path(arg_path)
    if not p.is_absolute():
      cwd_candidate = Path.cwd() / p
      p = cwd_candidate if cwd_candidate.exists() else (base_dir / p)
    return p

  # Tìm file checkpoint phổ biến nếu người dùng không truyền tham số
  candidates = [
      Path.cwd() / "caro_ep2500.pt",
      Path.cwd() / "caro_ep2500.pth",
      base_dir / "caro_ep2500.pt",
      base_dir / "caro_ep2500.pth",
  ]
  for c in candidates:
    if c.exists():
      return c

  # Quét các file .pt / .pth trong thư mục script hoặc thư mục hiện tại
  found = []
  for folder in (base_dir, Path.cwd()):
    if folder.exists():
      found.extend(sorted(folder.glob("*.pt")))
      found.extend(sorted(folder.glob("*.pth")))

  if len(found) == 1:
    return found[0]

  raise FileNotFoundError(
      "Không tìm thấy file checkpoint.\n"
      f"Thư mục làm việc hiện tại: {Path.cwd()}\n"
      f"Thư mục chứa script: {base_dir}\n"
      f"Các file .pt/.pth tìm thấy: {[str(x) for x in found]}\n"
      "Cách chạy: python go2bin.py <đường_dẫn_file.pt> [đường_dẫn_file_out.bin]"
  )


def extract_state_dict(ckpt) -> dict[str, torch.Tensor]:
  if isinstance(ckpt, dict):
    for key in ("state_dict", "model", "model_state_dict", "net"):
      if key in ckpt and isinstance(ckpt[key], dict):
        return ckpt[key]
    if all(isinstance(v, torch.Tensor) for v in ckpt.values()):
      return ckpt
  raise ValueError(
      "Không nhận diện được cấu trúc state_dict trong file checkpoint."
  )


def convert_pt_to_bin(ckpt_path: Path, bin_path: Path) -> None:
  # Luôn map về CPU để không phụ thuộc máy có GPU/CUDA hay không
  ckpt = torch.load(ckpt_path, map_location="cpu", weights_only=True)
  state_dict = extract_state_dict(ckpt)

  bin_path.parent.mkdir(parents=True, exist_ok=True)

  total_params = 0
  with open(bin_path, "wb") as f:
    # Header: magic (4 bytes) + số lượng tensor (uint32 little-endian)
    f.write(b"CARO")
    f.write(struct.pack("<I", len(state_dict)))

    for name, tensor in state_dict.items():
      if not isinstance(tensor, torch.Tensor):
        tensor = torch.as_tensor(tensor)

      t = tensor.detach().to("cpu").contiguous()
      total_params += t.numel()

      if t.is_floating_point():
        arr = t.numpy().astype("<f4")
        dtype_code = 1
      else:
        arr = t.numpy().astype("<i8")
        dtype_code = 2

      name_bytes = name.encode("utf-8")
      f.write(struct.pack("<I", len(name_bytes)))
      f.write(name_bytes)
      f.write(struct.pack("<BB", dtype_code, arr.ndim))
      for dim in arr.shape:
        f.write(struct.pack("<Q", dim))
      f.write(arr.tobytes())

  print(f"Checkpoint nguồn : {ckpt_path}")
  print(f"File xuất ra     : {bin_path}")
  print(f"Số lượng tensor  : {len(state_dict)}")
  print(f"Tổng số phần tử  : {total_params:,}")
  print(f"Kích thước .bin  : {bin_path.stat().st_size:,} bytes")


def main() -> None:
  base_dir = Path(__file__).resolve().parent
  arg_ckpt = sys.argv[1] if len(sys.argv) > 1 else None
  arg_bin = sys.argv[2] if len(sys.argv) > 2 else None

  ckpt_path = resolve_checkpoint(arg_ckpt, base_dir)
  if not ckpt_path.exists():
    raise FileNotFoundError(f"File không tồn tại: {ckpt_path}")

  if arg_bin:
    bin_path = Path(arg_bin)
    if not bin_path.is_absolute():
      bin_path = Path.cwd() / bin_path
  else:
    bin_path = ckpt_path.with_suffix(".bin")

  convert_pt_to_bin(ckpt_path, bin_path)


if __name__ == "__main__":
  main()