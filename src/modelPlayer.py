"""Caro AI player.

Loads the trained policy/value network (GomokuNet) and picks a move with the
hybrid search algorithm from the training reference:

1. cheap tactical checks (win / block / fork);
2. VCF proof search for forced wins;
3. one-ply look-ahead using the value head;
4. batched progressive MCTS guided by the policy prior and value head.

The tactical helpers are kept in plain Python + NumPy (no JIT), so the first
move is fast and there is no compile pause. Both checkpoints are supported:
``caro_model.pth`` (freestyle rule) and ``vncaromodel.pth`` (Vietnamese
"chặn 2 đầu" rule). The win rule of the search follows ``board.rule``.
"""

from pathlib import Path

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

from board import Board

N = 15
A = N * N
DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")
HYBRID_STAGES = (8, 24, 48)
REUSE_TREE = True
DEFENSIVE_VCF_NODES = 40
VCF_DEPTH, VCF_NODES = 3, 180
DIRS = ((0, 1), (1, 0), (1, 1), (1, -1))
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


def inside(r, c):
    return 0 <= r < N and 0 <= c < N


def win(b, a, p, vn):
    """Does placing stone ``p`` at ``a`` win under the current rule?"""
    r = a // N
    c = a - r * N
    for dr, dc in DIRS:
        count = 1
        ends = 0
        for sign in (-1, 1):
            x = r + sign * dr
            y = c + sign * dc
            while 0 <= x < N and 0 <= y < N and b[x * N + y] == p:
                count += 1
                x += sign * dr
                y += sign * dc
            if 0 <= x < N and 0 <= y < N and b[x * N + y] == 0:
                ends += 1
        if count >= 5 and (not vn or count > 5 or ends >= 1):
            return True
    return False


def threats(b, p, vn):
    """Empty cells where ``p`` completes a winning line immediately."""
    out = np.zeros(A, np.bool_)
    vals = b[WINDOWS]
    own = (vals == p).sum(axis=1)
    empties = (vals == 0).sum(axis=1)
    rows = np.flatnonzero((own == 4) & (empties == 1))
    if len(rows) == 0:
        return out
    cells = WINDOWS[rows][vals[rows] == 0]
    if not vn:
        out[cells] = True
        return out
    for a in np.unique(cells):
        a = int(a)
        b[a] = p
        won = win(b, a, p, True)
        b[a] = 0
        if won:
            out[a] = True
    return out


def forks(b, p, vn=False):
    out = np.zeros(A, np.bool_)
    vals = b[WINDOWS]
    own = (vals == p).sum(axis=1)
    is_empty = vals == 0
    rows = np.flatnonzero((own == 3) & (is_empty.sum(axis=1) == 2))
    if len(rows) == 0:
        return out
    first = np.full(A, -1, np.int32)
    for r in rows:
        cells = WINDOWS[r][is_empty[r]]
        e2 = int(cells[0])
        e1 = int(cells[1])
        if first[e1] != -1 and first[e1] != e2:
            out[e1] = True
        if first[e2] != -1 and first[e2] != e1:
            out[e2] = True
        first[e1] = e2
        first[e2] = e1
    if not vn or not out.any():
        return out
    # Under the Vietnamese rule a "four" blocked on both ends is dead, so a
    # geometric fork may be fake.  Verify that the move really creates two
    # distinct immediate winning threats.
    valid = np.zeros(A, np.bool_)
    for a in np.flatnonzero(out):
        a = int(a)
        b[a] = p
        if threats(b, p, True).sum() >= 2:
            valid[a] = True
        b[a] = 0
    return valid


def nearby(b, a):
    r = a // N
    c = a - r * N
    for dr in range(-2, 3):
        rr = r + dr
        if rr < 0 or rr >= N:
            continue
        for dc in range(-2, 3):
            cc = c + dc
            if 0 <= cc < N and b[rr * N + cc] != 0:
                return True
    return False


def candidates(b):
    """Empty cells within distance 2 of a stone (center on an empty board)."""
    occ = (b != 0).reshape(N, N)
    if occ.any():
        padded = np.zeros((N + 4, N + 4), np.int32)
        padded[2:N + 2, 2:N + 2] = occ
        integral = np.zeros((N + 5, N + 5), np.int32)
        integral[1:, 1:] = padded.cumsum(0).cumsum(1)
        near = (
            integral[5:N + 5, 5:N + 5]
            - integral[0:N, 5:N + 5]
            - integral[5:N + 5, 0:N]
            + integral[0:N, 0:N]
        ) > 0
        out = ((b == 0).reshape(N, N) & near).reshape(A)
    else:
        out = np.zeros(A, np.bool_)
    if not out.any() and b[A // 2] == 0:
        out[A // 2] = True
    return out


def _point(b, a, p, vn):
    """Heuristic score for stone ``p`` at ``a`` (``b`` is a Python list)."""
    r = a // N
    c = a - r * N
    total = 0
    for dr, dc in DIRS:
        length = 1
        ends = 0
        for sign in (-1, 1):
            x = r + sign * dr
            y = c + sign * dc
            while 0 <= x < N and 0 <= y < N and b[x * N + y] == p:
                length += 1
                x += sign * dr
                y += sign * dc
            if 0 <= x < N and 0 <= y < N and b[x * N + y] == 0:
                ends += 1
        if length >= 5 and (not vn or length > 5 or ends >= 1):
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
                x = r + t * dr
                y = c + t * dc
                if x < 0 or x >= N or y < 0 or y >= N or b[x * N + y] == -p:
                    valid = False
                    break
                if t == 0 or b[x * N + y] == p:
                    own += 1
            if valid:
                if own == 5:
                    if not vn:
                        return 1000000
                    b[a] = p
                    won = win(b, a, p, True)
                    b[a] = 0
                    if won:
                        return 1000000
                    score = max(score, 6500)
                elif own == 4:
                    score = max(score, 6500)
                elif own == 3:
                    score = max(score, 450)
                elif own == 2:
                    score = max(score, 40)
        total += score
    return total


def point(b, a, p, vn):
    return _point(b.tolist(), int(a), p, vn)


def rank(b, p, width, vn):
    w = threats(b, p, vn)
    if w.any():
        return np.flatnonzero(w)[:width]
    w = threats(b, -p, vn)
    if w.any():
        return np.flatnonzero(w)[:width]
    ids = np.flatnonzero(candidates(b))
    cells = b.tolist()
    scores = np.empty(len(ids), np.int64)
    for i, a in enumerate(ids):
        ai = int(a)
        scores[i] = (
            100 * _point(cells, ai, p, vn)
            + 105 * _point(cells, ai, -p, vn)
            - abs(ai // N - N // 2)
            - abs(ai % N - N // 2)
        )
    return ids[np.argsort(scores)[::-1][:width]]


def tactical(b, p, root, vn):
    own = threats(b, p, vn)
    opp = threats(b, -p, vn)
    if own.any():
        return own, 1
    if opp.sum() >= 2:
        return opp, -1
    if opp.any():
        return opp, 2
    f = forks(b, p, vn)
    if f.any():
        return f, 1
    mask = candidates(b)
    if root and forks(b, -p, vn).any():
        safe = mask.copy()
        for a in np.flatnonzero(mask):
            b[a] = p
            if not threats(b, p, vn).any() and forks(b, -p, vn).any():
                safe[a] = False
            b[a] = 0
        if safe.any():
            mask = safe
    return mask, 2


class Game:
    def __init__(self, vn=False):
        self.b = np.zeros(A, np.int8)
        self.p = 1
        self.last = -1
        self.result = None
        self.moves = []
        self.vn = bool(vn)
        self._trees = {}
        self.search_meta = {}

    def clone(self):
        g = Game(self.vn)
        g.b = self.b.copy()
        g.p = self.p
        g.last = self.last
        g.result = self.result
        g.moves = self.moves.copy()
        return g

    def step(self, a):
        a = int(a)
        assert self.result is None and 0 <= a < A and self.b[a] == 0
        self._trees = {
            k: node.children[a] for k, node in self._trees.items() if a in node.children
        }
        self.b[a] = self.p
        self.last = a
        self.moves.append(a)
        if win(self.b, a, self.p, self.vn):
            self.result = self.p
        elif not (self.b == 0).any():
            self.result = 0
        self.p = -self.p

    def state(self):
        return encode(self.b, self.p, self.last)


def encode(b, p, last):
    x = np.zeros((3, A), np.int8)
    x[0] = b == p
    x[1] = b == -p
    x[2] = b == 0
    return x.reshape(3, N, N)


class ResidualBlock(nn.Module):
    def __init__(self, channels):
        super().__init__()
        self.conv1 = nn.Conv2d(channels, channels, 3, padding=1)
        self.bn1 = nn.BatchNorm2d(channels)
        self.conv2 = nn.Conv2d(channels, channels, 3, padding=1)
        self.bn2 = nn.BatchNorm2d(channels)

    def forward(self, x):
        features = F.relu(self.bn1(self.conv1(x)))
        return F.relu(x + self.bn2(self.conv2(features)))


class GomokuNet(nn.Module):
    """Policy + value network shared by both checkpoints (ZKY 32x5)."""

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


def masked(logits, x):
    occupied = (x[:, 0] + x[:, 1]).reshape(-1, A) > 0
    return logits.float().masked_fill(occupied, -1e9)


SYMMETRY = True


def _symmetry_maps():
    """Index permutations for the 8 board symmetries (D4).

    ``gather`` transforms a flat state into each symmetric view; ``inverse``
    maps a policy logit vector from a symmetric view back to the original.
    """
    idx = np.arange(A).reshape(N, N)
    gather, inverse = [], []
    for flip in (False, True):
        base = idx[:, ::-1] if flip else idx
        for k in range(4):
            mapped = np.rot90(base, k).reshape(-1)
            gather.append(mapped)
            inverse.append(np.argsort(mapped))
    return gather, inverse


_SYM_GATHER, _SYM_INVERSE = _symmetry_maps()


def _softmax_masked(logits, occupied):
    logits = logits.copy()
    logits[occupied] = -1e9
    logits -= logits.max(axis=1, keepdims=True)
    e = np.exp(logits)
    e[occupied] = 0.0
    total = e.sum(axis=1, keepdims=True)
    return (e / np.maximum(total, 1e-30)).astype(np.float32)


@torch.inference_mode()
def infer(net, states):
    if len(states) == 0:
        return np.zeros((0, A), np.float32), np.zeros(0, np.float32)
    batch = np.asarray(states)
    n = len(batch)
    flat = batch.reshape(n, 3, A)
    occupied = (flat[:, 0] + flat[:, 1]) > 0
    if net is None:
        return _softmax_masked(np.zeros((n, A), np.float32), occupied), np.zeros(
            n, np.float32
        )
    net.eval()
    if SYMMETRY:
        syms = np.empty((8, n, 3, A), np.int8)
        for s, mapped in enumerate(_SYM_GATHER):
            syms[s] = flat[:, :, mapped]
        inputs = syms.reshape(8 * n, 3, N, N)
    else:
        inputs = batch.reshape(n, 3, N, N)
    logits_all = np.empty((len(inputs), A), np.float32)
    values_all = np.empty(len(inputs), np.float32)
    for i in range(0, len(inputs), 128):
        x = torch.as_tensor(
            inputs[i:i + 128], device=DEVICE, dtype=torch.float32
        )
        logits, values = net(x)
        logits_all[i:i + 128] = logits.cpu().numpy()
        values_all[i:i + 128] = values.cpu().numpy()
    if SYMMETRY:
        logits_all = logits_all.reshape(8, n, A)
        logits = np.zeros((n, A), np.float32)
        for s, inv in enumerate(_SYM_INVERSE):
            logits += logits_all[s][:, inv]
        logits /= 8.0
        values = values_all.reshape(8, n).mean(axis=0)
    else:
        logits = logits_all
        values = values_all
    return _softmax_masked(logits, occupied), values.astype(np.float32)


class Node:
    def __init__(self):
        self.prior = None
        self.n = np.zeros(A, np.int32)
        self.w = np.zeros(A, np.float32)
        self.children = {}


def prior(b, p, policy, mask, vn):
    ids = np.flatnonzero(mask)
    top = ids[np.argsort(policy[ids])[-20:]]
    heur = rank(b, p, 8, vn)
    heur = heur[mask[heur]]
    selected = np.unique(np.concatenate([top, heur]))
    out = np.zeros(A, np.float32)
    out[selected] = np.maximum(policy[selected], 1e-8)
    out /= out.sum()
    if len(heur):
        out *= 0.85
        out[heur] += 0.15 / len(heur)
    return out


def backup(path, v):
    for node, a in reversed(path):
        v = -v
        node.n[a] += 1
        node.w[a] += v


def four_creators(b, p):
    out = np.zeros(A, np.bool_)
    vals = b[WINDOWS]
    own = (vals == p).sum(axis=1)
    is_empty = vals == 0
    rows = np.flatnonzero((own == 3) & (is_empty.sum(axis=1) == 2))
    for r in rows:
        cells = WINDOWS[r][is_empty[r]]
        out[cells] = True
    return out


def vcf_inner(b, p, depth, budget, vn):
    if depth <= 0 or budget[0] <= 0:
        return -1
    budget[0] -= 1
    own = threats(b, p, vn)
    opp = threats(b, -p, vn)
    if own.any():
        return int(np.flatnonzero(own)[0])
    if opp.sum() >= 2:
        return -1
    moves = four_creators(b, p)
    if opp.any():
        moves = moves & opp
    for a in np.flatnonzero(moves):
        a = int(a)
        b[a] = p
        t = threats(b, p, vn)
        enemy = threats(b, -p, vn)
        success = False
        if not enemy.any():
            if t.sum() >= 2:
                success = True
            elif t.sum() == 1 and depth > 1:
                d = int(np.flatnonzero(t)[0])
                b[d] = -p
                if not win(b, d, -p, vn):
                    success = vcf_inner(b, p, depth - 1, budget, vn) >= 0
                b[d] = 0
        b[a] = 0
        if success:
            return a
        if budget[0] <= 0:
            break
    return -1


def vcf_move(b, p, depth, nodes, vn):
    return vcf_inner(b, p, depth, [nodes], vn)


def defense_proof(b, a, p, vn):
    b[a] = p
    lost = False
    if not win(b, a, p, vn):
        lost = vcf_move(b, -p, 2, DEFENSIVE_VCF_NODES, vn) >= 0
    b[a] = 0
    return lost


def hybrid(net, games):
    ps, vs = infer(net, [g.state() for g in games])
    result = [-1] * len(games)
    roots = {}
    rows = {}
    masks = {}
    budgets = {}
    prev = {}
    leaves = []
    meta = []
    for i, (g, p) in enumerate(zip(games, ps)):
        mask, z = tactical(g.b, g.p, True, g.vn)
        g.search_meta = dict(
            simulations=0, reused_visits=0, reason="tactical", value=float(vs[i])
        )
        if z != 2 or mask.sum() == 1:
            result[i] = int(np.argmax(np.where(mask, p, -1)))
            continue
        proof = vcf_move(g.b, g.p, VCF_DEPTH, VCF_NODES, g.vn)
        if proof >= 0:
            result[i] = int(proof)
            g.search_meta["reason"] = "VCF"
            continue
        ids = np.flatnonzero(mask)
        top = ids[np.argsort(p[ids])[-10:]]
        h = rank(g.b, g.p, 4, g.vn)
        ids = np.unique(np.r_[top, h[mask[h]]])
        row = np.full(len(ids), np.nan, np.float32)
        rows[i] = (ids, row)
        masks[i] = mask.copy()
        enemy_has_four = bool(four_creators(g.b, -g.p).any())
        for j, a in enumerate(ids):
            nxt = g.clone()
            nxt.step(a)
            if nxt.result is not None:
                row[j] = nxt.result * g.p
            else:
                _, z = tactical(nxt.b, nxt.p, False, g.vn)
                if z != 2:
                    row[j] = -z
                elif enemy_has_four and defense_proof(g.b, int(a), g.p, g.vn):
                    row[j] = -1.0
                else:
                    leaves.append(nxt.state())
                    meta.append((row, j))
    if leaves:
        _, values = infer(net, leaves)
        for (row, j), v in zip(meta, values):
            row[j] = float(np.clip(-v, -0.98, 0.98))
    for i, (ids, row) in rows.items():
        g = games[i]
        p = ps[i]
        score = row + 0.08 * np.log(np.maximum(p[ids], 1e-8))
        safe = row > -0.999
        if safe.any():
            score[~safe] = -1e6
        order = np.argsort(score)[::-1]
        a = int(ids[order[0]])
        margin = float(score[order[0]] - score[order[1]]) if len(order) > 1 else 1.0
        raw = int(np.argmax(np.where(masks[i], p, -1)))
        g.search_meta.update(lookahead_move=a, policy_move=raw, lookahead_margin=margin)
        if a == raw and margin > 0.20 and p[a] > 0.50 and row[order[0]] > -0.65:
            result[i] = a
            g.search_meta["reason"] = "policy/value agreement"
            continue
        k = ("hybrid", id(net))
        node = g._trees.get(k) if REUSE_TREE else None
        if node is None:
            node = Node()
        allowed = masks[i].copy()
        if safe.any():
            allowed[ids[~safe]] = False
        node.prior = prior(g.b, g.p, p, allowed, g.vn)
        node.n[node.prior <= 0] = 0
        node.w[node.prior <= 0] = 0
        if REUSE_TREE:
            g._trees[k] = node
        roots[i] = node
        budgets[i] = 0
        prev[i] = None
        g.search_meta.update(
            reason="progressive MCTS", reused_visits=int(node.n.sum())
        )
    active = set(roots)
    for iteration in range(HYBRID_STAGES[-1]):
        if not active:
            break
        batch = []
        xx = []
        for i in sorted(active):
            g = games[i]
            node = roots[i]
            b = g.b.copy()
            p = g.p
            path = []
            budgets[i] += 1
            while True:
                q = node.w / np.maximum(node.n, 1)
                u = 1.6 * node.prior * np.sqrt(1 + node.n.sum()) / (1 + node.n)
                a = int(np.argmax(np.where(node.prior > 0, q + u, -np.inf)))
                b[a] = p
                path.append((node, a))
                if win(b, a, p, g.vn):
                    backup(path, -1.0)
                    break
                if not (b == 0).any():
                    backup(path, 0.0)
                    break
                p = -p
                if a not in node.children:
                    node.children[a] = Node()
                node = node.children[a]
                if node.prior is None:
                    mask, z = tactical(b, p, False, g.vn)
                    if z != 2:
                        backup(path, float(z))
                        break
                    batch.append((node, path, b.copy(), p, mask, g.vn))
                    xx.append(encode(b, p, a))
                    break
        if xx:
            pp, vv = infer(net, xx)
            for (node, path, b, p, mask, vn), pol, v in zip(batch, pp, vv):
                node.prior = prior(b, p, pol, mask, vn)
                backup(path, float(v))
        if iteration + 1 not in HYBRID_STAGES:
            continue
        for i in list(active):
            root = roots[i]
            a = int(root.n.argmax())
            ids = np.argsort(root.n)[::-1]
            runner = int(ids[1])
            q = root.w / np.maximum(root.n, 1)
            share = float(root.n[a] / max(root.n.sum(), 1))
            gap = float(q[a] - q[runner])
            stable = prev[i] == a
            prev[i] = a
            agree = a == games[i].search_meta["lookahead_move"]
            confident = (
                root.n[runner] >= 2
                and share >= 0.55
                and gap > 0.22
                and (stable or agree)
            )
            if confident or iteration + 1 == HYBRID_STAGES[-1]:
                result[i] = a
                active.remove(i)
                games[i].search_meta.update(
                    simulations=budgets[i],
                    visit_share=share,
                    q_gap=gap,
                    reason=(
                        "early stop"
                        if confident and iteration + 1 < HYBRID_STAGES[-1]
                        else "max budget"
                    ),
                )
    assert all(a >= 0 and g.b[a] == 0 for g, a in zip(games, result))
    return result


class ModelPlayer:
    def __init__(self, checkpoint_path=Path(__file__).with_name("caro_model.pth")):
        checkpoint = torch.load(checkpoint_path, map_location="cpu", weights_only=True)
        if checkpoint["encoding"] != "own,enemy,empty" or checkpoint.get(
            "directional_adapters", 0
        ) != 0:
            raise ValueError("Unsupported Caro model checkpoint")
        if checkpoint["rule"] not in ("freestyle", "caro-vn-overline-always-edge-blocked"):
            raise ValueError("Unsupported Caro model rule: %r" % (checkpoint["rule"],))
        if checkpoint["board_size"] != N or checkpoint["channels"] != 32:
            raise ValueError("Unsupported Caro model shape")

        self.board_size = checkpoint["board_size"]
        self.rule = checkpoint["rule"]
        self.net = GomokuNet(checkpoint["blocks"])
        self.net.load_state_dict(checkpoint["model_state_dict"], strict=True)
        self.net.to(DEVICE).eval().requires_grad_(False)
        self._game = None

    def _matches_board(self, game, board, vn):
        if game.vn != vn:
            return False
        player = 1 if board.current_player == Board.PLAYER_X else -1
        if game.p != player:
            return False
        for row in range(N):
            for col in range(N):
                cell = board.grid[row][col]
                if cell == Board.PLAYER_X:
                    expected = 1
                elif cell == Board.PLAYER_O:
                    expected = -1
                else:
                    expected = 0
                if game.b[row * N + col] != expected:
                    return False
        return True

    def _to_game(self, board):
        vn = board.rule.key == "vietnam"
        moves = [row * N + col for row, col, _ in board.moves]
        game = self._game
        if (
            game is not None
            and game.result is None
            and len(game.moves) <= len(moves)
            and moves[: len(game.moves)] == game.moves
            and game.vn == vn
        ):
            try:
                for index in range(len(game.moves), len(moves)):
                    game.step(moves[index])
                if self._matches_board(game, board, vn):
                    return game
            except (AssertionError, IndexError):
                pass
        game = Game(vn)
        for row in range(N):
            for col in range(N):
                cell = board.grid[row][col]
                if cell == Board.PLAYER_X:
                    game.b[row * N + col] = 1
                elif cell == Board.PLAYER_O:
                    game.b[row * N + col] = -1
        game.p = 1 if board.current_player == Board.PLAYER_X else -1
        game.last = moves[-1] if moves else -1
        game.moves = moves
        self._game = game
        return game

    @torch.inference_mode()
    def choose_move(self, board):
        if board.rows != self.board_size or board.cols != self.board_size:
            raise ValueError("The Caro board size must match the model checkpoint")
        if board.is_over or not any(
            cell == Board.EMPTY for row in board.grid for cell in row
        ):
            return None

        game = self._to_game(board)
        index = int(hybrid(self.net, [game])[0])
        return divmod(index, N)
