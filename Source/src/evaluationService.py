"""Background runner and per-position LRU cache for post-game evaluation.

The service owns a dedicated single-worker executor; it never shares
``GameScreen._worker`` (which is reserved for AI moves).  Stale results are
discarded logically via request/epoch/history tokens; threads are never
killed.  Only per-position model values are cached (never the final S and
never exception/NaN fallbacks).
"""

from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import logging
import threading

import settings
from gameEvaluation import (
    aggregate_evaluation,
    evaluate_frame,
    frame_position_state,
    frames_for_snapshot,
)
from positionEval import FallbackEvaluator, make_default_evaluator


logger = logging.getLogger(__name__)


class EvaluationService:
    def __init__(self, evaluator=None, max_workers=1):
        self._evaluator = evaluator
        self._executor = ThreadPoolExecutor(
            max_workers=max(1, int(max_workers)),
            thread_name_prefix="game-eval",
        )
        self._lock = threading.Lock()
        self._cache_lock = threading.Lock()
        self._next_token = 0
        self._latest_token = None
        self._latest_request_id = None
        self._latest_history_id = None
        self._latest_epoch = None
        self._latest_snapshot = None
        self._latest_evaluator = None
        self._latest_frames = ()
        self._latest_total = 0
        self._pending = False
        self._result = None
        self._error = None
        self._closed = False
        self._cache = OrderedDict()
        self.hits = 0
        self.misses = 0

    # -- evaluator/cache helpers -----------------------------------------
    def _resolve_evaluator(self, evaluator):
        if evaluator is not None:
            return evaluator
        if self._evaluator is not None:
            return self._evaluator
        return make_default_evaluator()

    @staticmethod
    def _cache_namespace(evaluator):
        if evaluator is None:
            return None
        evaluator_id = getattr(evaluator, "evaluator_id", None)
        if not evaluator_id or evaluator_id == "fallback":
            return None
        if not callable(getattr(evaluator, "evaluate", None)):
            return None
        contract = getattr(evaluator, "contract_version", None)
        version = getattr(evaluator, "model_version", None)
        if version is None:
            version = getattr(evaluator, "version", None)
        return (evaluator_id, contract, version)

    @staticmethod
    def _cache_key(evaluator, state):
        namespace = EvaluationService._cache_namespace(evaluator)
        if namespace is None:
            return None
        return (
            namespace,
            state.rule_key,
            state.rows,
            state.cols,
            state.win_length,
            state.current_player,
            state.grid,
            state.moves,
            state.last_move,
            state.status,
            state.end_reason,
            state.resigned_by,
        )

    def _cache_get(self, key):
        if key is None or not getattr(settings, "GAME_EVAL_CACHE_ENABLED", True):
            return None
        with self._cache_lock:
            value = self._cache.get(key)
            if value is not None:
                self._cache.move_to_end(key)
                self.hits += 1
            else:
                self.misses += 1
            return value

    def _cache_put(self, key, value):
        if key is None or not getattr(settings, "GAME_EVAL_CACHE_ENABLED", True):
            return
        capacity = max(1, int(getattr(settings, "GAME_EVAL_CACHE_CAPACITY", 64)))
        with self._cache_lock:
            self._cache[key] = value
            self._cache.move_to_end(key)
            while len(self._cache) > capacity:
                self._cache.popitem(last=False)

    def clear_cache(self):
        with self._cache_lock:
            self._cache.clear()
            self.hits = 0
            self.misses = 0

    def cache_size(self):
        with self._cache_lock:
            return len(self._cache)

    # -- public API -------------------------------------------------------
    def evaluate_review_frame(self, snapshot, frame, moves=None):
        """Score one edited review frame using the service's evaluator."""
        evaluator = self._resolve_evaluator(None)
        fallback = FallbackEvaluator()
        contract_version = int(
            getattr(settings, "AI_EVAL_CONTRACT_VERSION", 1)
        )
        return evaluate_frame(
            snapshot,
            frame,
            evaluator,
            fallback,
            contract_version,
            log_state={},
            moves=moves,
        )

    def start(self, snapshot, evaluator=None, history_id=None):
        return self.request(snapshot, history_id=history_id, evaluator=evaluator)

    def request(self, snapshot, history_id=None, evaluator=None):
        """Queue an evaluation and return its token/request id (or None)."""
        chosen = self._resolve_evaluator(evaluator)
        try:
            frames = tuple(frames_for_snapshot(snapshot))
        except Exception as exc:
            logger.warning("Could not build evaluation frames: %s", exc)
            return None
        with self._lock:
            if self._closed:
                return None
            self._next_token += 1
            token = self._next_token
            self._latest_token = token
            self._latest_request_id = token
            self._latest_history_id = history_id
            self._latest_epoch = int(getattr(snapshot, "epoch", token) or token)
            self._latest_snapshot = snapshot
            self._latest_evaluator = chosen
            self._latest_frames = frames
            position_count = sum(1 for frame in frames if not frame.result_frame)
            self._latest_total = position_count
            self._pending = True
            self._result = None
            self._error = None

        use_async = bool(getattr(settings, "GAME_EVAL_ASYNC", True))
        if not use_async:
            self._run(token, history_id, snapshot, chosen, frames)
            return token
        try:
            self._executor.submit(
                self._run, token, history_id, snapshot, chosen, frames
            )
        except RuntimeError:
            with self._lock:
                if self._latest_token == token:
                    self._pending = False
                    self._error = "executor closed"
        return token

    def _is_current(self, token, history_id):
        with self._lock:
            return (
                not self._closed
                and self._latest_token == token
                and self._latest_history_id == history_id
            )

    def _run(self, token, history_id, snapshot, evaluator, frames):
        fallback = FallbackEvaluator()
        contract_version = int(getattr(settings, "AI_EVAL_CONTRACT_VERSION", 1))
        log_state = {}
        working = list(frames)
        try:
            for index, frame in enumerate(working):
                if frame.terminal or frame.result_frame:
                    continue
                if not self._is_current(token, history_id):
                    return
                state = frame_position_state(snapshot, frame)
                cache_key = self._cache_key(evaluator, state)
                cached = self._cache_get(cache_key)
                if cached is not None:
                    p_x, fallback_used, source, evaluator_id = cached
                    updated = replace(
                        frame,
                        position_score=p_x,
                        fallback_used=fallback_used,
                        source=source,
                        evaluator_id=evaluator_id,
                        cached=True,
                    )
                else:
                    updated = evaluate_frame(
                        snapshot,
                        frame,
                        evaluator,
                        fallback,
                        contract_version,
                        log_state=log_state,
                    )
                    if cache_key is not None and updated.source == "model":
                        self._cache_put(
                            cache_key,
                            (
                                updated.position_score,
                                updated.fallback_used,
                                updated.source,
                                updated.evaluator_id,
                            ),
                        )
                if not self._is_current(token, history_id):
                    return
                working[index] = updated
                with self._lock:
                    if self._latest_token != token:
                        return
                    self._latest_frames = tuple(working)
            if not self._is_current(token, history_id):
                return
            result = aggregate_evaluation(
                snapshot,
                tuple(working),
                evaluator_id=getattr(evaluator, "evaluator_id", "fallback"),
                contract_version=contract_version,
                complete=True,
                error=None,
            )
            result = replace(result, request_id=token, token=token)
            error = None
        except Exception as exc:  # defensive: UI shows a recoverable message
            logger.exception("Game evaluation failed")
            result = None
            error = str(exc)
        with self._lock:
            if self._closed or self._latest_token != token:
                return
            if self._latest_history_id != history_id:
                return
            self._pending = False
            self._latest_frames = tuple(working)
            self._result = result
            self._error = error

    def _partial_counts(self, frames):
        position_frames = [f for f in frames if not f.result_frame]
        total = len(position_frames)
        evaluated = sum(
            1 for f in position_frames if f.position_score is not None
        )
        fallback_count = sum(
            1 for f in position_frames if f.fallback_used
        )
        evaluated_needed = sum(
            1 for f in position_frames if not getattr(f, "terminal", False)
        )
        return evaluated, total, fallback_count, evaluated_needed

    def poll(self, history_id=None):
        with self._lock:
            if self._pending or self._result is None:
                return None
            if self._latest_token is None:
                return None
            if history_id is not None and self._latest_history_id != history_id:
                return None
            return self._result

    def current(self, history_id=None):
        """Thread-safe read snapshot for the UI/progress display."""
        with self._lock:
            result = self._result
            frames = result.frames if result is not None else self._latest_frames
            evaluated, total, fallback_count, needed_count = self._partial_counts(frames)
            complete = bool(result is not None and not self._pending)
            if complete:
                evaluated = total
            return {
                "snapshot": self._latest_snapshot,
                "snapshot_id": (
                    int(getattr(self._latest_snapshot, "snapshot_id", 0))
                    if self._latest_snapshot is not None
                    else 0
                ),
                "epoch": self._latest_epoch,
                "token": self._latest_token,
                "pending": self._pending,
                "complete": complete,
                "result": result,
                "frames": frames,
                "error": self._error,
                "evaluated": evaluated,
                "total": total,
                "fallback_frames": fallback_count,
                "all_fallback": bool(
                    complete and needed_count > 0 and fallback_count >= needed_count
                ),
                "some_fallback": bool(fallback_count > 0),
                "history_id": self._latest_history_id,
            }

    def progress(self):
        current = self.current()
        return {
            "evaluated": current["evaluated"],
            "total": current["total"],
            "pending": current["pending"],
            "error": current["error"],
            "hits": self.hits,
            "misses": self.misses,
        }

    def status(self):
        current = self.current()
        with self._lock:
            hits = self.hits
            misses = self.misses
            pending = self._pending
            error = self._error
            result = self._result
        return {
            "pending": pending,
            "error": error,
            "result": result,
            "complete": current["complete"],
            "evaluated": current["evaluated"],
            "total": current["total"],
            "frames": current["frames"],
            "hits": hits,
            "misses": misses,
            "snapshot_id": current["snapshot_id"],
            "epoch": current["epoch"],
        }

    def cancel(self, epoch=None, history_id=None):
        """Cancel the current job (or a matching epoch) logically."""
        with self._lock:
            if self._latest_token is None:
                return False
            if epoch is not None and epoch not in (
                self._latest_epoch,
                self._latest_token,
            ):
                return False
            if history_id is not None and self._latest_history_id != history_id:
                return False
            self._latest_token = None
            self._latest_request_id = None
            self._latest_snapshot = None
            self._latest_evaluator = None
            self._latest_frames = ()
            self._latest_total = 0
            self._latest_epoch = None
            self._pending = False
            self._result = None
            self._error = None
            return True

    def reset(self, history_id=None):
        """Compatibility alias: cancel current work and clear current snapshot."""
        cancelled = self.cancel()
        if history_id is not None:
            with self._lock:
                self._latest_history_id = history_id
        return cancelled

    def close(self):
        with self._lock:
            self._closed = True
            self._latest_token = None
            self._latest_request_id = None
            self._pending = False
            self._latest_frames = ()
            self._result = None
        try:
            self._executor.shutdown(wait=False, cancel_futures=True)
        except Exception:
            pass
        with self._cache_lock:
            self._cache.clear()

    def shutdown(self):
        self.close()
