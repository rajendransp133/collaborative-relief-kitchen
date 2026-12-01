"""Module M5 - the message format the role agents use.

Messages are short and structured: one fact per message, plus where the fact came from
(`source`, e.g. "M1 CSP" or "M3 belief"). Nobody re-describes the whole environment.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass


@dataclass
class Message:
    sender: str  # chef | inventory | packaging | logistics | delivery | coordinator
    to: str
    type: str  # status | alert | request | proposal | replan | explanation
    fact: str  # what it is about, e.g. "stove C2", "order O3"
    status: str  # confirmed | estimated | forecast (M3 provenance)
    detail: str
    proposal: str = ""
    source: str = ""  # which module produced the fact

    def line(self) -> str:
        text = f"{self.sender:>11} -> {self.to:<11} [{self.type}/{self.status}] {self.fact}: {self.detail}"
        if self.proposal:
            text += f" | proposal: {self.proposal}"
        return text + (f"  ({self.source})" if self.source else "")

    def to_json(self) -> str:
        return json.dumps(asdict(self))
