"""Codex adapter for the released SkillEvaluator 1.4.0 and Harbor 0.27 runtime."""

from .benchmark_codex_legacy import (
    CATALOG_SHA256,
    NATIVE_SESSION_LOGS,
    REMOTE_CATALOG,
    BenchmarkCodex as LegacyBenchmarkCodex,
    backend_spec,
)

__all__ = ["BenchmarkCodex", "CATALOG_SHA256", "REMOTE_CATALOG", "backend_spec"]


class BenchmarkCodex(LegacyBenchmarkCodex):
    def convert_trajectory(self, logs_dir):
        if logs_dir == self.logs_dir:
            # The mounted run saves under a sibling to the protected sessions path.
            # Streamed snapshots already have Harbor's standard layout.
            logs_dir = logs_dir / NATIVE_SESSION_LOGS
            if logs_dir.is_symlink() or (logs_dir / "sessions").is_symlink():
                return None
        return super().convert_trajectory(logs_dir)
