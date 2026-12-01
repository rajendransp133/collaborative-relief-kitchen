"""Module M5 - optional LLM rephrasing of explanations.

The decisions and the facts always come from M1-M4. The LLM may only *reword* a finished
explanation for the people at a shelter. Without an API key (or without the `anthropic` package)
the template text is used as it is, so the project runs offline and gives the same output every time.

    pip install anthropic          # optional
    set ANTHROPIC_API_KEY=...      # Windows (export on Linux/macOS)
"""

from __future__ import annotations

import os

MODEL = "claude-opus-5-5"
PROMPT = ("Rewrite this relief-kitchen notice for the people at a shelter in 2-3 short, calm sentences. "
          "Keep every number, name, time and dietary detail exactly. Do not add any new fact or promise.\n\n")


def llm_available() -> bool:
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return False
    try:
        import anthropic  # noqa: F401
    except ImportError:
        return False
    return True


def rephrase(text: str) -> tuple[str, str]:
    """Return (text, "LLM") when an LLM is configured, else (the template text, "template")."""
    if not llm_available():
        return text, "template"
    try:
        import anthropic

        reply = anthropic.Anthropic().beta.messages.create(
            model=MODEL, max_tokens=2000, output_config={"effort": "low"},
            betas=["server-side-fallback-2026-07-01"], fallbacks="default",  # retry on another model if declined
            messages=[{"role": "user", "content": PROMPT + text}])
        out = "".join(b.text for b in reply.content if b.type == "text").strip()
        if reply.stop_reason == "refusal" or not out:
            return text, "template"
        return out, "LLM"
    except Exception:  # network or API problem: fall back to the template, never block the kitchen
        return text, "template"
