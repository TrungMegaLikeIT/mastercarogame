"""Round-robin Elo benchmark for Caro bots.

Usage:
    python src/benchmark_elo.py --rule normal --games 4
"""
import argparse
import math

import torch

from board import Board
from botRoster import bots_for_rule
from gameRule import rule_by_key
from modelPlayer import ModelPlayer


def expected_score(rating_a, rating_b):
    return 1.0 / (1.0 + math.pow(10.0, (rating_b - rating_a) / 400.0))


def update_elo(rating_a, rating_b, score_a, k=32.0):
    ea = expected_score(rating_a, rating_b)
    return rating_a + k * (score_a - ea), rating_b + k * ((1.0 - score_a) - (1.0 - ea))


def play_match(player_x, player_o, rule):
    board = Board()
    board.set_rule(rule)
    while not board.is_over:
        mover = player_x if board.current_player == Board.PLAYER_X else player_o
        move = mover.choose_move(board)
        if move is None or not board.place(*move):
            break
    if board.status == Board.STATUS_X_WINS:
        return 1.0
    if board.status == Board.STATUS_O_WINS:
        return 0.0
    return 0.5


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--rule", default="normal", choices=("normal", "vietnam"))
    parser.add_argument("--games", type=int, default=2, help="Games per pair (even recommended)")
    args = parser.parse_args()

    torch.set_num_threads(1)
    rule = rule_by_key(args.rule)
    bots = bots_for_rule(args.rule)
    if len(bots) < 2:
        print(f"Need at least 2 bots for rule '{args.rule}' to run a tournament.")
        return

    ratings = {b.bot_id: float(b.elo) for b in bots}
    players = {
        b.bot_id: ModelPlayer(b.resolved_model_path(), mode=b.mode) for b in bots
    }

    for i in range(len(bots)):
        for j in range(i + 1, len(bots)):
            a, b = bots[i], bots[j]
            for g in range(args.games):
                if g % 2 == 0:
                    score_a = play_match(players[a.bot_id], players[b.bot_id], rule)
                else:
                    score_a = 1.0 - play_match(players[b.bot_id], players[a.bot_id], rule)
                ratings[a.bot_id], ratings[b.bot_id] = update_elo(
                    ratings[a.bot_id], ratings[b.bot_id], score_a
                )
                print(f"{a.name} vs {b.name} (g{g+1}): {score_a:.1f}  ->  {ratings[a.bot_id]:.0f} / {ratings[b.bot_id]:.0f}")

    print("\nFinal Elo Leaderboard:")
    for bot in sorted(bots, key=lambda x: ratings[x.bot_id], reverse=True):
        print(f"  {bot.name:<18} {ratings[bot.bot_id]:7.1f}  ({bot.mode})")


if __name__ == "__main__":
    main()
