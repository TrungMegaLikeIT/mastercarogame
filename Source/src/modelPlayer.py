"""Checkpoint-compatible Gomoku V9.1 Hybrid inference for the Normal and Vietnamese rules."""

from pathlib import Path

import numpy as np
import torch
from numba import njit
from torch import nn
from torch.nn import functional as F

import settings
from board import Board

N = settings.BOARD_ROWS
A = N * N
UNKNOWN = 2
MODEL_METADATA = {
    "encoding": "own,enemy,empty",
    "board_size": 15,
    "channels": 32,
    "blocks": 5,
}

CHECKPOINT_RULES = {
    "freestyle": ("normal", 91),
    "caro-vn-overline-always-edge-blocked": ("vietnam", "91-vn-2"),
}

DIRS = np.array([[0, 1], [1, 0], [1, 1], [1, -1]], np.int32)
WINDOWS = np.array(
    [
        [(r + k * dr) * N + c + k * dc for k in range(5)]
        for r in range(N)
        for c in range(N)
        for dr, dc in DIRS
        if 0 <= r + 4 * dr < N and 0 <= c + 4 * dc < N
    ],
    np.int32,
)


# Freestyle rules and tactical evaluation.
@njit(cache=True)
def inside(r, c):
    return 0 <= r < N and 0 <= c < N


@njit(cache=True)
def win(b, a, p, vietnam=False):
    r, c = a // N, a % N
    for dr, dc in DIRS:
        count = 1
        open_ends = 0
        for sign in (-1, 1):
            x, y = r + sign * dr, c + sign * dc
            while inside(x, y) and b[x * N + y] == p:
                count += 1
                x += sign * dr
                y += sign * dc
            if vietnam and inside(x, y) and b[x * N + y] == 0:
                open_ends += 1
        if count > settings.WIN_LENGTH:
            return True
        if count == settings.WIN_LENGTH and (not vietnam or open_ends):
            return True
    return False


@njit(cache=True)
def threats(b, p, vietnam=False):
    # Any empty cell completing a 5-cell window is a winning move.
    out = np.zeros(A, np.bool_)
    for w in WINDOWS:
        count, empty = 0, -1
        for a in w:
            if b[a] == p:
                count += 1
            elif b[a] == 0:
                empty = a
            else:
                break
        if count == 4 and empty >= 0 and (not vietnam or win(b, empty, p, True)):
            # count=4 implies one empty or one enemy; empty excludes enemy
            out[empty] = True
    return out


@njit(cache=True)
def forks(b, p):
    # Valid as a fork detector when p has no existing winning move.
    # Two distinct completion squares after placing the candidate.
    first = np.full(A, -1, np.int32)
    out = np.zeros(A, np.bool_)
    for w in WINDOWS:
        count, e1, e2 = 0, -1, -1
        for a in w:
            if b[a] == p:
                count += 1
            elif b[a] == 0:
                e2 = e1
                e1 = a
        if count == 3 and e2 >= 0:
            if first[e1] != -1 and first[e1] != e2:
                out[e1] = True
            if first[e2] != -1 and first[e2] != e1:
                out[e2] = True
            first[e1] = e2
            first[e2] = e1
    return out


@njit(cache=True)
def nearby(b, a):
    r, c = a // N, a % N
    for dr in range(-2, 3):
        for dc in range(-2, 3):
            if inside(r + dr, c + dc) and b[(r + dr) * N + c + dc] != 0:
                return True
    return False


@njit(cache=True)
def candidates(b):
    out = np.zeros(A, np.bool_)
    for a in range(A):
        if b[a] == 0 and nearby(b, a):
            out[a] = True
    if not out.any() and b[A // 2] == 0:
        out[A // 2] = True
    return out


@njit(cache=True)
def point(b, a, p, vietnam=False):
    # V9.1 ranks both contiguous and broken patterns.
    r, c = a // N, a % N
    total = 0
    for dr, dc in DIRS:
        length = 1
        ends = 0
        for sign in (-1, 1):
            x, y = r + sign * dr, c + sign * dc
            while inside(x, y) and b[x * N + y] == p:
                length += 1
                x += sign * dr
                y += sign * dc
            if inside(x, y) and b[x * N + y] == 0:
                ends += 1
        if length > 5 or (length == 5 and (not vietnam or ends)):
            return 1000000
        score = 0
        if ends == 2:
            if length == 4:
                score = 50000
            elif length == 3:
                score = 3000
            elif length == 2:
                score = 160
            else:
                score = 4
        elif ends == 1:
            if length == 4:
                score = 7000
            elif length == 3:
                score = 300
            elif length == 2:
                score = 25
        for start in range(-4, 1):
            own = 0
            valid = True
            for k in range(5):
                t = start + k
                x, y = r + t * dr, c + t * dc
                if not inside(x, y) or b[x * N + y] == -p:
                    valid = False
                    break
                if t == 0 or b[x * N + y] == p:
                    own += 1
            if valid:
                if own == 5 and not vietnam:
                    return 1000000
                if own == 4:
                    score = max(score, 6500)
                elif own == 3:
                    score = max(score, 450)
                elif own == 2:
                    score = max(score, 40)
        total += score
    return total


@njit(cache=True)
def rank(b, p, width=10, vietnam=False):
    if vietnam:
        mask, _ = vietnam_tactical(b, p)
        ids = np.flatnonzero(mask)
    else:
        w = threats(b, p)
        if w.any():
            return np.flatnonzero(w)[:width]
        w = threats(b, -p)
        if w.any():
            return np.flatnonzero(w)[:width]
        ids = np.flatnonzero(candidates(b))
    scores = np.empty(len(ids), np.int64)
    for i, a in enumerate(ids):
        scores[i] = (
            100 * point(b, a, p, vietnam)
            + 105 * point(b, a, -p, vietnam)
            - abs(a // N - N // 2)
            - abs(a % N - N // 2)
        )
    return ids[np.argsort(scores)[::-1][:width]]


@njit(cache=True)
def tactical(b, p, root=False, vietnam=False):
    if vietnam:
        return vietnam_tactical(b, p, check_fork=root)
    # Return candidate mask, exact value (2 means unknown), policy is uniform if solved.
    own = threats(b, p)
    opp = threats(b, -p)
    if own.any():
        return own, 1
    if opp.sum() >= 2:
        return opp, -1
    if opp.any():
        return opp, UNKNOWN
    f = forks(b, p)
    if f.any():
        return f, 1
    mask = candidates(b)
    # Root anti-fork defense: remove moves allowing a verified enemy fork,
    # but keep all candidates if no safe move can be found.
    if root and forks(b, -p).any():
        safe = mask.copy()
        for a in np.flatnonzero(mask):
            b[a] = p
            # If our move creates an immediate threat, enemy must answer it.
            if not threats(b, p).any() and forks(b, -p).any():
                safe[a] = False
            b[a] = 0
        if safe.any():
            mask = safe
    return mask, UNKNOWN


# Bounded proof search for victory by continuous fours.
@njit(cache=True)
def four_creators(b, p):
    out = np.zeros(A, np.bool_)
    for w in WINDOWS:
        own = 0
        e1 = -1
        e2 = -1
        for a in w:
            if b[a] == p:
                own += 1
            elif b[a] == 0:
                e2 = e1
                e1 = a
        if own == 3 and e2 >= 0:
            out[e1] = True
            out[e2] = True
    return out


@njit(cache=True)
def vietnam_defenses(b, p, enemy_wins):
    """Consider both occupying a winning square and blocking a line from outside."""
    result = np.zeros(A, np.bool_)
    threats_to_block = np.flatnonzero(enemy_wins)
    for action in np.flatnonzero(b == 0):
        if win(b, action, p, True):
            result[action] = True
            continue
        b[action] = p
        safe = True
        for threat in threats_to_block:
            if b[threat] == 0 and win(b, threat, -p, True):
                safe = False
                break
        b[action] = 0
        result[action] = safe
    return result


@njit(cache=True)
def vietnam_tactical(b, p, check_fork=False):
    own = threats(b, p, True)
    if own.any():
        return own, 1
    enemy = threats(b, -p, True)
    if enemy.any():
        safe = vietnam_defenses(b, p, enemy)
        if safe.any():
            return safe, UNKNOWN
        return candidates(b), -1

    if check_fork:
        forks = np.zeros(A, np.bool_)
        for action in np.flatnonzero(four_creators(b, p)):
            b[action] = p
            followups = threats(b, p, True)
            if followups.sum() >= 2 and not threats(b, -p, True).any():
                forks[action] = not vietnam_defenses(b, -p, followups).any()
            b[action] = 0
        if forks.any():
            return forks, 1
    return candidates(b), UNKNOWN


# Recompile the recursive VCF call chain in each process.
@njit
def vcf_inner(b, p, depth, budget):
    if depth <= 0 or budget[0] <= 0:
        return -1
    budget[0] -= 1
    own = threats(b, p)
    opp = threats(b, -p)
    if own.any():
        return np.flatnonzero(own)[0]
    if opp.sum() >= 2:
        return -1
    moves = four_creators(b, p)
    if opp.any():
        moves = moves & opp
    for a in np.flatnonzero(moves):
        b[a] = p
        t = threats(b, p)
        enemy = threats(b, -p)
        success = False
        if not enemy.any():
            if t.sum() >= 2:
                success = True
            elif t.sum() == 1 and depth > 1:
                d = np.flatnonzero(t)[0]
                b[d] = -p
                if not win(b, d, -p):
                    success = vcf_inner(b, p, depth - 1, budget) >= 0
                b[d] = 0
        b[a] = 0
        if success:
            return a
        if budget[0] <= 0:
            break
    return -1  # unknown, NOT proof of loss


@njit
def vietnam_vcf_inner(b, p, depth, budget):
    if depth <= 0 or budget[0] <= 0:
        return -1
    budget[0] -= 1
    own = threats(b, p, True)
    if own.any():
        return np.flatnonzero(own)[0]

    moves = four_creators(b, p)
    enemy = threats(b, -p, True)
    if enemy.any():
        moves &= vietnam_defenses(b, p, enemy)
    for action in np.flatnonzero(moves):
        b[action] = p
        followups = threats(b, p, True)
        proven = False
        if followups.any() and not threats(b, -p, True).any():
            replies = np.flatnonzero(vietnam_defenses(b, -p, followups))
            proven = len(replies) == 0 or depth > 1
            if depth > 1:
                for reply in replies:
                    b[reply] = -p
                    child_proof = vietnam_vcf_inner(b, p, depth - 1, budget)
                    b[reply] = 0
                    if child_proof < 0:
                        proven = False
                        break
        b[action] = 0
        if proven:
            return action
        if budget[0] <= 0:
            break
    return -1


@njit
def vcf_move(b, p, depth, nodes, vietnam=False):
    budget = np.array([nodes], np.int32)
    if vietnam:
        return vietnam_vcf_inner(b, p, depth, budget)
    return vcf_inner(b, p, depth, budget)


@njit
def defense_proof(
    b,
    a,
    p,
    depth=settings.AI_DEFENSIVE_VCF_DEPTH,
    nodes=settings.AI_DEFENSIVE_VCF_NODES,
    vietnam=False,
):
    b[a] = p
    lost = False
    if not win(b, a, p, vietnam):
        lost = vcf_move(b, -p, depth, nodes, vietnam) >= 0
    b[a] = 0
    return lost


class SearchPosition:
    """Signed flat board and the MCTS subtree for the current game position."""

    def __init__(self, cells, player, vietnam=False):
        self.cells = cells
        self.player = player
        self.vietnam = vietnam
        self.root = None

    def play(self, action):
        self.root = self.root.children.get(action) if self.root is not None else None
        self.cells[action] = self.player
        self.player = -self.player


def encode(cells, player):
    return np.stack((cells == player, cells == -player, cells == 0)).reshape(3, N, N)


class ResidualBlock(nn.Module):
    def __init__(self, c):
        super().__init__()
        self.conv1 = nn.Conv2d(c, c, 3, padding=1)
        self.bn1 = nn.BatchNorm2d(c)
        self.conv2 = nn.Conv2d(c, c, 3, padding=1)
        self.bn2 = nn.BatchNorm2d(c)

    def forward(self, x):
        return F.relu(x + self.bn2(self.conv2(F.relu(self.bn1(self.conv1(x))))))


class GomokuNet(nn.Module):
    def __init__(self, blocks=5):
        super().__init__()
        c = 32
        self.conv_init = nn.Conv2d(3, c, 3, padding=1)
        self.bn_init = nn.BatchNorm2d(c)
        self.res_blocks = nn.ModuleList([ResidualBlock(c) for _ in range(blocks)])
        self.policy_conv1 = nn.Conv2d(c, c // 2, 3, padding=1)
        self.policy_bn1 = nn.BatchNorm2d(c // 2)
        self.policy_conv2 = nn.Conv2d(c // 2, 1, 3, padding=1)
        self.value_conv = nn.Conv2d(c, 1, 1)
        self.value_bn = nn.BatchNorm2d(1)
        self.value_fc1 = nn.Linear(A, 128)
        self.value_fc2 = nn.Linear(128, 1)

    def forward(self, x):
        h = F.relu(self.bn_init(self.conv_init(x)))
        for block in self.res_blocks:
            h = block(h)
        logits = self.policy_conv2(
            F.relu(self.policy_bn1(self.policy_conv1(h)))
        ).flatten(1)
        v = F.relu(self.value_bn(self.value_conv(h))).flatten(1)
        v = torch.tanh(self.value_fc2(F.relu(self.value_fc1(v)))).squeeze(1)
        return logits, v


@torch.inference_mode()
def infer(net, states):
    inputs = torch.as_tensor(np.asarray(states), dtype=torch.float32)
    logits, values = net(inputs)
    occupied = inputs[:, :2].any(dim=1).flatten(1)
    policy = logits.float().masked_fill(occupied, -1e9).softmax(dim=1)
    return policy.numpy(), values.numpy()


# PUCT uses per-edge visit counts and cumulative values.
class SearchNode:
    def __init__(self):
        self.prior = None
        self.n = np.zeros(A, np.int32)
        self.w = np.zeros(A, np.float32)
        self.children = {}


def search_prior(b, p, policy, mask, vietnam=False):
    policy_width, heuristic_width = settings.AI_MCTS_WIDTHS
    ids = np.flatnonzero(mask)
    top = ids[np.argsort(policy[ids])[-policy_width:]]
    heur = rank(b, p, heuristic_width, vietnam)
    heur = heur[mask[heur]]
    selected = np.unique(np.concatenate([top, heur]))
    out = np.zeros(A, np.float32)
    out[selected] = np.maximum(policy[selected], 1e-8)
    out /= out.sum()
    if len(heur):
        mass = settings.AI_MCTS_HEURISTIC_MASS
        out *= 1 - mass
        out[heur] += mass / len(heur)
    return out


def backup(path, v):
    for node, a in reversed(path):
        v = -v
        node.n[a] += 1
        node.w[a] += v


def lookahead(net, cells, player, policy, mask, vietnam=False):
    """Score the union of neural and heuristic candidates from the mover's side."""
    policy_width, heuristic_width = settings.AI_LOOKAHEAD_WIDTHS
    ids = np.flatnonzero(mask)
    top_policy = ids[np.argsort(policy[ids])[-policy_width:]]
    heuristic = rank(cells, player, heuristic_width, vietnam)
    actions = np.unique(np.r_[top_policy, heuristic[mask[heuristic]]])
    values = np.empty(len(actions), np.float32)
    leaves, leaf_indices = [], []
    enemy_has_four = four_creators(cells, -player).any()

    for index, action in enumerate(actions):
        child = cells.copy()
        child[action] = player
        if win(child, action, player, vietnam):
            values[index] = 1.0
        elif not (child == 0).any():
            values[index] = 0.0
        else:
            _, outcome = tactical(child, -player, vietnam=vietnam)
            if outcome != UNKNOWN:
                values[index] = -outcome
            elif enemy_has_four and defense_proof(cells, action, player, vietnam=vietnam):
                values[index] = -1.0
            else:
                leaves.append(encode(child, -player))
                leaf_indices.append(index)

    if leaves:
        _, estimates = infer(net, leaves)
        clip = settings.AI_LOOKAHEAD_VALUE_CLIP
        values[leaf_indices] = np.clip(-estimates, -clip, clip)

    scores = values + settings.AI_LOOKAHEAD_POLICY_WEIGHT * np.log(
        np.maximum(policy[actions], 1e-8)
    )
    safe = values > -0.999
    if safe.any():
        scores[~safe] = -1e6
    order = np.argsort(scores)[::-1]
    best = order[0]
    margin = float(scores[best] - scores[order[1]]) if len(order) > 1 else 1.0
    allowed = mask.copy()
    if safe.any():
        allowed[actions[~safe]] = False
    return int(actions[best]), margin, values[best], allowed


def simulate(net, root, cells, player, vietnam=False):
    """Run one PUCT simulation and back up the leaf value with alternating signs."""
    cells = cells.copy()
    node = root
    path = []
    while True:
        quality = node.w / np.maximum(node.n, 1)
        exploration = (
            settings.AI_MCTS_PUCT
            * node.prior
            * np.sqrt(1 + node.n.sum())
            / (1 + node.n)
        )
        action = int(
            np.argmax(np.where(node.prior > 0, quality + exploration, -np.inf))
        )
        cells[action] = player
        path.append((node, action))
        if win(cells, action, player, vietnam):
            backup(path, -1.0)
            return
        if not (cells == 0).any():
            backup(path, 0.0)
            return

        player = -player
        if action not in node.children:
            node.children[action] = SearchNode()
        node = node.children[action]
        if node.prior is None:
            mask, outcome = tactical(cells, player, vietnam=vietnam)
            if outcome == UNKNOWN:
                policy, value = infer(net, [encode(cells, player)])
                node.prior = search_prior(cells, player, policy[0], mask, vietnam)
                outcome = value[0]
            backup(path, float(outcome))
            return


def progressive_mcts(net, position, policy, allowed, lookahead_move, meta):
    cells, player = position.cells, position.player
    root = position.root if settings.AI_REUSE_TREE else None
    if root is None:
        root = SearchNode()
    root.prior = search_prior(cells, player, policy, allowed, position.vietnam)
    excluded = root.prior <= 0
    root.n[excluded] = 0
    root.w[excluded] = 0
    if settings.AI_REUSE_TREE:
        position.root = root
    meta["reused_visits"] = int(root.n.sum())

    stages = settings.AI_MCTS_STAGES
    previous = None
    simulations = 0
    for stage in stages:
        for _ in range(stage - simulations):
            simulate(net, root, cells, player, position.vietnam)
        simulations = stage
        action = int(root.n.argmax())
        runner = int(np.argsort(root.n)[::-1][1])
        quality = root.w / np.maximum(root.n, 1)
        share = float(root.n[action] / max(root.n.sum(), 1))
        gap = float(quality[action] - quality[runner])
        confident = (
            root.n[runner] >= settings.AI_MCTS_RUNNER_VISITS
            and share >= settings.AI_MCTS_VISIT_SHARE
            and gap > settings.AI_MCTS_Q_GAP
            and (action == previous or action == lookahead_move)
        )
        if confident or stage == stages[-1]:
            meta.update(
                simulations=simulations,
                visit_share=share,
                q_gap=gap,
                reason="early stop" if stage < stages[-1] else "max budget",
            )
            return action
        previous = action


def hybrid(net, position):
    cells, player = position.cells, position.player
    policies, values = infer(net, [encode(cells, player)])
    policy = policies[0]
    mask, outcome = tactical(cells, player, root=True, vietnam=position.vietnam)
    meta = dict(
        simulations=0, reused_visits=0, reason="tactical", value=float(values[0])
    )
    raw = int(np.argmax(np.where(mask, policy, -1)))
    if outcome != UNKNOWN or mask.sum() == 1:
        return raw, meta

    proof = vcf_move(
        cells, player, settings.AI_VCF_DEPTH, settings.AI_VCF_NODES, position.vietnam
    )
    if proof >= 0:
        meta["reason"] = "VCF"
        return int(proof), meta

    best, margin, value, allowed = lookahead(net, cells, player, policy, mask, position.vietnam)
    meta.update(lookahead_move=best, policy_move=raw, lookahead_margin=margin)
    if (
        best == raw
        and margin > settings.AI_AGREEMENT_MARGIN
        and policy[best] > settings.AI_AGREEMENT_POLICY
        and value > settings.AI_AGREEMENT_VALUE
    ):
        meta["reason"] = "policy/value agreement"
        return best, meta

    action = progressive_mcts(net, position, policy, allowed, best, meta)
    return action, meta


class ModelPlayer:
    MODES = ("hybrid", "cnn")
    returns_fixed_x = True

    def __init__(
        self,
        checkpoint_path=Path(__file__).with_name("caro_model.pth"),
        *,
        mode="hybrid",
    ):
        if mode not in self.MODES:
            raise ValueError(f"Unsupported Caro inference mode: {mode}")
        checkpoint = torch.load(checkpoint_path, map_location="cpu", weights_only=True)
        if any(
            checkpoint.get(key) != expected for key, expected in MODEL_METADATA.items()
        ):
            raise ValueError("Unsupported Caro model checkpoint")

        self.rule = checkpoint.get("rule")
        if (
            self.rule not in CHECKPOINT_RULES
            or checkpoint.get("format_version") != CHECKPOINT_RULES[self.rule][1]
            or checkpoint.get("directional_adapters", 0) != 0
        ):
            raise ValueError("Unsupported Caro model rules")

        self.rule_key = CHECKPOINT_RULES[self.rule][0]
        self.board_size = checkpoint["board_size"]
        self.mode = mode
        self.net = GomokuNet()
        self.net.load_state_dict(checkpoint["model_state_dict"], strict=True)
        self.net.eval()
        self.search_meta = {}
        self._history_id = None
        self._history = ()
        self._position = None

    def _sync_position(self, board, cells, player):
        history = tuple(board.moves)
        history_id = getattr(board, "history_id", board.moves)
        position = self._position
        if (
            position is not None
            and history_id is self._history_id
            and history[: len(self._history)] == self._history
        ):
            for row, col, piece in history[len(self._history) :]:
                action = row * self.board_size + col
                if position.cells[action] != 0 or position.player != (
                    1 if piece == Board.PLAYER_X else -1
                ):
                    position = None
                    break
                position.play(action)
        else:
            position = None
        if (
            position is None
            or position.player != player
            or not np.array_equal(position.cells, cells)
        ):
            position = SearchPosition(cells, player, vietnam=self.rule_key == "vietnam")
        self._history_id = history_id
        self._history = history
        self._position = position
        return position

    @torch.inference_mode()
    def choose_move(self, board):
        if board.rows != self.board_size or board.cols != self.board_size:
            raise ValueError("The Caro board size must match the model checkpoint")

        if (getattr(board, "rule_key", None) or board.rule.key) != self.rule_key:
            raise ValueError("The Caro board rules must match the model checkpoint")

        cells = np.asarray(board.grid, dtype=np.int8).flatten()
        cells[cells == Board.PLAYER_O] = -1
        empty = cells == 0
        self.search_meta = {}
        if board.is_over or not empty.any():
            self._history_id = None
            self._history = ()
            self._position = None
            return None

        player = 1 if board.current_player == Board.PLAYER_X else -1
        if self.mode == "cnn":
            inputs = torch.as_tensor(encode(cells, player)[None], dtype=torch.float32)
            logits, _ = self.net(inputs)
            action = (
                logits[0]
                .masked_fill(~torch.from_numpy(empty), -torch.inf)
                .argmax()
                .item()
            )
        else:
            position = self._sync_position(board, cells, player)
            action, self.search_meta = hybrid(self.net, position)
        return divmod(action, self.board_size)

    @torch.inference_mode()
    def evaluate_position(self, state):
        """Return raw fixed-X value estimate v in [-1, 1] for a classic state.

        Backend network outputs are from the side-to-move perspective; this
        adapter flips the sign to X's fixed point of view exactly once.  No
        clamping or rounding happens here (gameEvaluation owns that).
        """
        rows = int(getattr(state, "rows", self.board_size))
        cols = int(getattr(state, "cols", self.board_size))
        if rows != self.board_size or cols != self.board_size:
            raise ValueError("The Caro board size must match the model checkpoint")
        rule_key = getattr(state, "rule_key", None)
        if rule_key is not None and rule_key != self.rule_key:
            raise ValueError("The Caro board rules must match the model checkpoint")
        grid = getattr(state, "grid", None)
        if grid is None or len(grid) != rows or any(len(row) != cols for row in grid):
            raise ValueError("Invalid position grid")
        cells = np.asarray(grid, dtype=np.int8).flatten()
        cells[cells == Board.PLAYER_O] = -1
        current = getattr(state, "current_player", "X")
        current_str = "X" if current in ("X", "x", 1) else "O"
        player = 1 if current_str == "X" else -1
        inputs = torch.as_tensor(encode(cells, player)[None], dtype=torch.float32)
        _, values = self.net(inputs)
        side_value = float(values[0])
        return side_value if current_str == "X" else -side_value
