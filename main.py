import pygame
import torch

from app import App
from model_player import ModelPlayer


def main():
    torch.set_num_threads(1)
    opponent = ModelPlayer()
    pygame.init()
    pygame.font.init()
    try:
        App(opponent=opponent).run()
    finally:
        pygame.quit()


if __name__ == "__main__":
    main()
