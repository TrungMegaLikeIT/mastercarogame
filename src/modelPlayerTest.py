"""V9.1 integration checks and optional notebook parity/latency measurements."""

import argparse
import ast
import json
import os
import platform
from collections import Counter
from pathlib import Path
from queue import Queue
from tempfile import TemporaryDirectory
from threading import Event, get_ident
from time import perf_counter
import unittest
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import numpy as np
import pygame
import torch
from numba import njit

import config
import main
import modelPlayer as engine
import settings
from app import App
from board import Board
from saveStore import SaveStore
from smoke_test import cell_pos, click, wait_until
from states import PlayMode, ScreenState

VCF_OWN = (79, 95, 97, 100, 109, 124, 129)
VCF_ENEMY = (66, 80, 81, 99, 115, 139, 154)


def signed_board(own=(), enemy=()):
    cells = np.zeros(engine.A, np.int8)
    cells[list(own)] = 1
    cells[list(enemy)] = -1
    return cells


def board_from_cells(cells, player=1):
    board = Board()
    board.grid = (
        np.where(cells < 0, Board.PLAYER_O, cells).reshape(engine.N, engine.N).tolist()
    )
    board.current_player = Board.PLAYER_X if player == 1 else Board.PLAYER_O
    return board


class GatedOpponent:
    def __init__(self):
        self.calls = Queue()

    def choose_move(self, board):
        release = Event()
        self.calls.put((board, release, get_ident()))
        if not release.wait(15):
            raise TimeoutError("Test did not release the opponent")
        return next(
            (row, col)
            for row, cells in enumerate(board.grid)
            for col, cell in enumerate(cells)
            if cell == Board.EMPTY
        )


class ModelPlayerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        pygame.display.set_mode((1, 1))
        cls.hybrid = engine.ModelPlayer()
        cls.cnn = engine.ModelPlayer(mode="cnn")

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def test_checkpoint_shapes_and_encoding(self):
        cells = signed_board((112,), (113,))
        channels = engine.encode(cells, -1)
        self.assertEqual(channels.shape, (3, 15, 15))
        self.assertTrue(np.array_equal(channels[:, 7, 7], [0, 1, 0]))
        self.assertTrue(np.array_equal(channels[:, 7, 8], [1, 0, 0]))
        self.assertTrue(np.array_equal(channels[:, 0, 0], [0, 0, 1]))
        self.assertTrue((channels.sum(axis=0) == 1).all())
        self.assertEqual(sum(p.numel() for p in self.hybrid.net.parameters()), 127_973)
        self.assertFalse(self.hybrid.net.training)
        with torch.inference_mode():
            logits, value = self.hybrid.net(
                torch.tensor(channels[None], dtype=torch.float32)
            )
        self.assertEqual(tuple(logits.shape), (1, 225))
        self.assertEqual(tuple(value.shape), (1,))
        self.assertLessEqual(abs(value.item()), 1.0)

    def test_legal_moves_and_terminal_boards(self):
        board = board_from_cells(signed_board((112,), (113,)))
        for model in (self.cnn, self.hybrid):
            move = model.choose_move(board)
            self.assertEqual(board.grid[move[0]][move[1]], Board.EMPTY)
            self.assertEqual(board.grid[7][7], Board.PLAYER_X)
            self.assertEqual(board.grid[7][8], Board.PLAYER_O)
            board.status = Board.STATUS_DRAW
            self.assertIsNone(model.choose_move(board))
            board.status = Board.STATUS_PLAYING

    def test_tactical_win_block_and_fork(self):
        win = signed_board((109, 110, 111, 112), (108,))
        self.assertEqual(self.hybrid.choose_move(board_from_cells(win)), (7, 8))
        overline = signed_board((108, 109, 110, 112, 113), (107, 114))
        self.assertEqual(self.hybrid.choose_move(board_from_cells(overline)), (7, 6))
        block = -win
        self.assertEqual(self.hybrid.choose_move(board_from_cells(block)), (7, 8))
        lost = signed_board(enemy=(109, 110, 111, 112))
        mask, value = engine.tactical(lost, 1, True)
        self.assertEqual(value, -1)
        self.assertEqual(np.flatnonzero(mask).tolist(), [108, 113])
        fork = signed_board((110, 111, 112))
        mask, value = engine.tactical(fork, 1, True)
        self.assertEqual(value, 1)
        self.assertIn(self.hybrid.choose_move(board_from_cells(fork)), [(7, 4), (7, 8)])
        self.assertEqual(np.flatnonzero(mask).tolist(), [109, 113])
        enemy_fork_mask, _ = engine.tactical(-fork, 1, True)
        self.assertTrue(enemy_fork_mask[109])
        self.assertFalse(enemy_fork_mask[94])

    def test_vcf_and_defensive_vcf(self):
        cells = signed_board(VCF_OWN, VCF_ENEMY)
        snapshot = cells.copy()
        self.assertEqual(engine.tactical(cells, 1, True)[1], engine.UNKNOWN)
        self.assertEqual(engine.vcf_move(cells, 1, 1, 180), -1)
        self.assertEqual(engine.vcf_move(cells, 1, 3, 0), -1)
        self.assertEqual(engine.vcf_move(cells, 1, 3, 180), 94)
        self.assertEqual(
            self.hybrid.choose_move(board_from_cells(cells)), divmod(94, 15)
        )
        self.assertEqual(self.hybrid.search_meta["reason"], "VCF")
        self.assertTrue(engine.defense_proof(-cells, 0, 1))
        self.assertFalse(engine.defense_proof(-cells, 94, 1))
        np.testing.assert_array_equal(cells, snapshot)

    def test_lookahead_and_backup_use_the_movers_perspective(self):
        cells = signed_board((112,))
        mask, _ = engine.tactical(cells, -1)
        policy = np.full(engine.A, 1 / engine.A, np.float32)
        with patch.object(
            engine,
            "infer",
            side_effect=lambda _, states: (None, np.full(len(states), 0.75)),
        ):
            _, _, value, _ = engine.lookahead(self.hybrid.net, cells, -1, policy, mask)
        self.assertEqual(value, -0.75)

        parent, child = engine.SearchNode(), engine.SearchNode()
        engine.backup([(parent, 2), (child, 3)], 0.75)
        self.assertEqual((parent.n[2], child.n[3]), (1, 1))
        self.assertEqual((parent.w[2], child.w[3]), (0.75, -0.75))

    def test_progressive_mcts_budget_and_early_stop(self):
        cells = signed_board((112,))
        action, meta = engine.hybrid(self.hybrid.net, engine.SearchPosition(cells, -1))
        self.assertEqual(cells[action], 0)
        self.assertEqual(meta["simulations"], 48)
        self.assertEqual(meta["reason"], "max budget")

        mask, _ = engine.tactical(cells, -1)
        first, second = np.flatnonzero(mask)[:2]
        policy = mask.astype(np.float32) / mask.sum()

        def simulate_first_stage(_, root, cells, player):
            if root.n[second] < 2:
                root.n[second] += 1
            else:
                root.n[first] += 1
                root.w[first] += 0.75

        position = engine.SearchPosition(cells, -1)
        meta = {}
        with patch.object(
            engine, "simulate", side_effect=simulate_first_stage
        ) as simulated:
            chosen = engine.progressive_mcts(
                self.hybrid.net, position, policy, mask, first, meta
            )
        self.assertEqual(chosen, first)
        self.assertEqual(simulated.call_count, 8)
        self.assertEqual(meta["reason"], "early stop")

    def test_tree_follows_played_moves_and_resets(self):
        board = Board()
        board.place(7, 7)
        model = engine.ModelPlayer()
        move = model.choose_move(board)
        root = model._position.root
        child = root.children[move[0] * 15 + move[1]]
        reply = int(child.n.argmax())
        grandchild = child.children[reply]
        board.place(*move)
        board.place(*divmod(reply, 15))
        cells = np.where(np.asarray(board.grid) == Board.PLAYER_O, -1, board.grid)
        position = model._sync_position(board, cells.astype(np.int8).flatten(), -1)
        self.assertIs(position.root, grandchild)
        board.reset()
        position = model._sync_position(board, signed_board(), 1)
        self.assertIsNone(position.root)
        board.place(7, 7)
        model.choose_move(board)
        self.assertIsNotNone(model._position.root)
        board.reset()
        board.place(7, 7)
        position = model._sync_position(board, signed_board((112,)), -1)
        self.assertIsNone(position.root)

    def test_gui_launch_uses_real_checkpoint(self):
        def play(app):
            self.addCleanup(app.close)
            app.step()
            for state in (
                ScreenState.START,
                ScreenState.SINGLE_MODE,
                ScreenState.HVS_AI,
            ):
                self.assertEqual(app.state, state)
                click(app, app.screens[state].buttons[0].rect.center)
            self.assertEqual(app.state, ScreenState.GAME)
            game = app.screens[ScreenState.GAME]
            self.assertEqual(game.opponent.mode, "hybrid")
            click(app, cell_pos(game.board, 7, 7))
            self.assertEqual(len(game.board.moves), 1)
            wait_until(app, lambda: len(game.board.moves) == 2, timeout=60)
            self.assertEqual(len(game.board.moves), 2)
            self.assertEqual(game.board.moves[-1][2], Board.PLAYER_O)
            click(app, game.hint_button.rect.center)
            wait_until(app, lambda: game.board.hint_cell is not None, timeout=60)
            self.assertEqual(len(game.board.moves), 2)

        previous_config = config.FILE
        try:
            with TemporaryDirectory() as directory:
                root = Path(directory)
                config.use_file(root / "settings.ini")
                with (
                    patch.object(App, "run", play),
                    patch.object(pygame, "quit"),
                    patch.object(
                        main,
                        "App",
                        side_effect=lambda **kwargs: App(
                            store=SaveStore(root / "saves"), **kwargs
                        ),
                    ),
                ):
                    main.main()
        finally:
            config.use_file(previous_config)

    def new_gated_game(self):
        opponent = GatedOpponent()
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        app = App(store=SaveStore(Path(directory.name) / "saves"), opponent=opponent)
        self.addCleanup(app.close)
        app.flow.new_game(PlayMode.HVS_AI)
        app.step()
        return app, app.screens[ScreenState.GAME], opponent

    def next_inference(self, app, opponent):
        wait_until(app, lambda: not opponent.calls.empty())
        snapshot, release, worker_id = opponent.calls.get_nowait()
        self.addCleanup(release.set)
        self.assertNotEqual(worker_id, get_ident())
        return snapshot, release

    def test_human_piece_is_flipped_before_ai_and_ui_stays_active(self):
        app, game, opponent = self.new_gated_game()
        flip = pygame.display.flip

        def check_first_frame():
            self.assertIsNone(game._inference)
            self.assertEqual(game.board.moves, [(7, 7, Board.PLAYER_X)])
            flip()

        with patch.object(pygame.display, "flip", side_effect=check_first_frame):
            click(app, cell_pos(game.board, 7, 7))
        snapshot, release = self.next_inference(app, opponent)
        self.assertEqual(snapshot.moves, ((7, 7, Board.PLAYER_X),))
        self.assertIsInstance(snapshot.grid[0], tuple)
        click(app, cell_pos(game.board, 5, 5))
        click(app, game.hint_button.rect.center)
        click(app, game.home_button.rect.center)
        self.assertEqual(app.dialog.title, "Do you want to quit?")
        self.assertEqual(len(game.board.moves), 1)
        self.assertTrue(opponent.calls.empty())
        release.set()
        wait_until(app, lambda: game._inference.future.done())
        self.assertEqual(len(game.board.moves), 1)
        click(app, next(button for button in app.dialog.buttons if button.text == "No").rect.center)
        wait_until(app, lambda: len(game.board.moves) == 2)
        self.assertEqual(game.board.moves, [(7, 7, Board.PLAYER_X), (0, 0, Board.PLAYER_O)])

    def test_hint_is_discarded_when_human_moves_during_inference(self):
        app, game, opponent = self.new_gated_game()
        click(app, game.hint_button.rect.center)
        snapshot, release_hint = self.next_inference(app, opponent)
        self.assertFalse(game.hint_button.enabled)
        click(app, game.hint_button.rect.center)
        click(app, cell_pos(game.board, 7, 7))
        self.assertEqual(snapshot.grid[7][7], Board.EMPTY)
        self.assertTrue(opponent.calls.empty())
        release_hint.set()
        ai_snapshot, release_ai = self.next_inference(app, opponent)
        self.assertIs(ai_snapshot.history_id, snapshot.history_id)
        self.assertEqual(ai_snapshot.current_player, Board.PLAYER_O)
        self.assertIsNone(game.board.hint_cell)
        self.assertEqual(app.flow.session.hints_used, 0)
        release_ai.set()
        wait_until(app, lambda: len(game.board.moves) == 2)

    def test_restart_and_leave_discard_ai_result_for_identical_opening(self):
        for leave in (False, True):
            with self.subTest(leave=leave):
                app, game, opponent = self.new_gated_game()
                click(app, cell_pos(game.board, 7, 7))
                old, release_old = self.next_inference(app, opponent)
                if leave:
                    app.navigate(ScreenState.START)
                    app.step()
                app.flow.new_game(PlayMode.HVS_AI)
                click(app, cell_pos(game.board, 7, 7))
                self.assertTrue(opponent.calls.empty())
                release_old.set()
                current, release_current = self.next_inference(app, opponent)
                self.assertIsNot(old.history_id, current.history_id)
                self.assertEqual(old.moves, current.moves)
                self.assertEqual(len(game.board.moves), 1)
                release_current.set()
                wait_until(app, lambda: len(game.board.moves) == 2)


def notebook_reference(path):
    """Load only reviewed inference definitions, excluding notebook setup/training."""
    cells = json.loads(path.read_text(encoding="utf-8"))["cells"]
    source = ast.parse("".join(cells[0]["source"]))
    names = set("""
        inside win threats forks nearby candidates point rank tactical Game encode
        ResidualBlock GomokuNet masked infer Node prior backup four_creators
        vcf_inner vcf_move defense_proof hybrid
    """.split())
    constants = dict(
        N=15,
        A=225,
        HYBRID_STAGES=(8, 24, 48),
        VCF_DEPTH=3,
        VCF_NODES=180,
        DEFENSIVE_VCF_NODES=40,
        REUSE_TREE=True,
        DEVICE=torch.device("cpu"),
    )
    namespace = dict(
        np=np, torch=torch, nn=torch.nn, F=torch.nn.functional, njit=njit, **constants
    )
    for node in source.body:
        geometry = isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id in ("DIRS", "WINDOWS")
            for target in node.targets
        )
        definition = (
            isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name in names
        )
        if geometry or definition:
            exec(
                compile(ast.Module(body=[node], type_ignores=[]), str(path), "exec"),
                namespace,
            )
    return namespace


def compare_notebook(path):
    reference = notebook_reference(path)
    model = engine.ModelPlayer()
    original = reference["GomokuNet"]()
    original.load_state_dict(model.net.state_dict(), strict=True)
    original.eval()
    moves_tested = 0
    reused_positions = 0
    reasons = Counter()
    rng = np.random.default_rng(91)

    def compare(game, position):
        nonlocal moves_tested, reused_positions
        encoded = engine.encode(position.cells, position.player)
        np.testing.assert_array_equal(encoded, game.state())
        with torch.inference_mode():
            tensors = torch.tensor(encoded[None], dtype=torch.float32)
            for restored, expected in zip(model.net(tensors), original(tensors)):
                torch.testing.assert_close(restored, expected, atol=0, rtol=0)
        action, meta = engine.hybrid(model.net, position)
        expected = reference["hybrid"](original, [game])[0]
        assert action == expected, (game.moves, meta, game.search_meta)
        for key, value in game.search_meta.items():
            if isinstance(value, float):
                np.testing.assert_allclose(meta[key], value, atol=1e-7, rtol=1e-7)
            else:
                assert meta[key] == value, (key, meta, game.search_meta)
        moves_tested += 1
        reused_positions += meta["reused_visits"] > 0
        reasons[meta["reason"]] += 1
        return action

    for _ in range(4):
        game = reference["Game"]()
        position = engine.SearchPosition(signed_board(), 1)
        for _ in range(4):
            action = int(rng.choice(np.flatnonzero(reference["candidates"](game.b))))
            game.step(action)
            position.play(action)
        for _ in range(12):
            action = compare(game, position)
            game.step(action)
            position.play(action)
            if game.result is not None:
                break

    for cells in (signed_board(VCF_OWN, VCF_ENEMY), signed_board((110, 111, 112))):
        game = reference["Game"]()
        game.b = cells.copy()
        compare(game, engine.SearchPosition(cells, 1))
    assert reused_positions > 0
    print(
        f"Notebook parity: {moves_tested} positions, {reused_positions} with reused visits, {dict(reasons)}"
    )


def benchmark():
    pygame.init()
    pygame.display.set_mode((1, 1))
    rng = np.random.default_rng(91)
    boards = []
    for ply in (4, 8, 12):
        for _ in range(8):
            board = Board()
            for _ in range(ply):
                cells = np.asarray(board.grid).reshape(-1)
                action = int(rng.choice(np.flatnonzero(engine.candidates(cells))))
                board.place(*divmod(action, 15))
            if not board.is_over:
                boards.append(board)

    timings = {}
    moves = {}
    for mode in engine.ModelPlayer.MODES:
        model = engine.ModelPlayer(mode=mode)
        for board in boards:
            model.choose_move(board)
        samples = []
        selected = []
        reasons = Counter()
        for _ in range(3):
            for board in boards:
                start = perf_counter()
                selected.append(model.choose_move(board))
                samples.append((perf_counter() - start) * 1000)
                reasons[model.search_meta.get("reason", mode)] += 1
        timings[mode] = (float(np.median(samples)), float(np.percentile(samples, 95)))
        moves[mode] = selected[: len(boards)]
        print(
            f"{mode}: {len(samples)} calls, median/p95 {timings[mode]}, {dict(reasons)}"
        )
    differences = sum(a != b for a, b in zip(moves["cnn"], moves["hybrid"]))
    print(
        f"Different moves: {differences}/{len(boards)}; {platform.processor()}; PyTorch {torch.__version__}"
    )
    pygame.quit()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--notebook", type=Path)
    parser.add_argument("--benchmark", action="store_true")
    args = parser.parse_args()
    torch.set_num_threads(1)
    with TemporaryDirectory() as directory:
        config.use_file(Path(directory) / "settings.ini")
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(ModelPlayerTests)
        if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():
            raise SystemExit(1)
    if args.notebook:
        compare_notebook(args.notebook)
    if args.benchmark:
        benchmark()
