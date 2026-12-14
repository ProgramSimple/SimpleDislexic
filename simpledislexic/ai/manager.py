"""Decides when local AI may run and keeps resource use in line with the
device tier (Plan: low = disabled, mid = on demand, high = always on unless idle)."""
from __future__ import annotations

from dataclasses import dataclass

from simpledislexic.i18n import N_

# English here: translated with tr() where they are shown.
EXAM_BLOCK_MESSAGE = N_("Exam mode is turned on. AI features are disabled.")
AI_WARNING = N_("AI mode increases resource usage and may crash devices that are not powerful "
                "enough. It is not recommended for extremely low powered devices, continue with "
                "CAUTION.")


@dataclass(frozen=True)
class AIPolicy:
    mode: str  # "off" | "partial" | "on"
    reason: str = ""

    @property
    def enabled(self) -> bool:
        return self.mode != "off"

    def keep_alive(self, idle_minutes: int) -> str | int:
        """How long Ollama keeps the model in memory after a request."""
        return f"{idle_minutes}m" if self.mode == "on" else 0


def effective_policy(tier: str, ai_mode: str, exam_mode: bool) -> AIPolicy:
    if exam_mode:
        return AIPolicy("off", EXAM_BLOCK_MESSAGE)
    if tier == "low":
        return AIPolicy("off", N_("AI features are turned off on low-end devices."))
    if ai_mode not in ("partial", "on"):
        return AIPolicy("off", N_("AI mode is turned off. You can turn it on in Settings."))
    return AIPolicy(ai_mode)


def default_ai_mode(tier: str) -> str:
    return {"low": "off", "mid": "partial", "high": "on"}.get(tier, "off")
