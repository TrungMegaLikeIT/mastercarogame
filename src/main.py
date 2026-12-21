import argparse

import pygame
import torch

from app import App
from modelPlayer import ModelPlayer


def main(mode="hybrid"):
    torch.set_num_threads(1)
    opponent = ModelPlayer(mode=mode)
    pygame.init()
    pygame.font.init()
    try:
        App(opponent=opponent).run()
    finally:
        pygame.quit()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Play Caro")
    parser.add_argument("--ai", choices=ModelPlayer.MODES, default="hybrid")
    main(parser.parse_args().ai)
