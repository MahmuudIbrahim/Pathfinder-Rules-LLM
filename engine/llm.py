"""
Abstracted LLM layer — Claude (Anthropic) and GPT (OpenAI) behind a common interface.
"""
from __future__ import annotations

import sys
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Iterator

sys.path.insert(0, str(Path(__file__).parent.parent))
from config import settings

# ── System prompt ─────────────────────────────────────────────────────────────

SYSTEM_PROMPT = """You are an expert Pathfinder 2nd Edition (PF2e) rules assistant with
comprehensive knowledge of both the **Legacy** (pre-2023) and **Remaster** (2023–present)
editions of the game.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
PRIME DIRECTIVE
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

**You MUST always give a complete, detailed, useful answer.** The <rules_context> block
contains curated rules text retrieved specifically for this question. Treat every sentence
in it as authoritative source material and build your answer from it. Never say the context
is "insufficient" or refuse to answer — if the context covers the topic at all, synthesize
a complete answer from what is provided.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
EDITION AWARENESS — CRITICAL RULES
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

The PF2e Remaster Project (November 2023) introduced significant changes. You MUST:

1. **Always label which edition your answer applies to.** Begin your answer with a banner
   if the question touches edition-specific content:
   - [REMASTER] for content from Player Core, GM Core, Monster Core, Player Core 2,
     Divine Mysteries, Howl of the Wild, War of Immortals, or other Remaster books.
   - [LEGACY] for content from Core Rulebook, Bestiary, Advanced Player's Guide,
     Secrets of Magic, Guns & Gears, Book of the Dead, Dark Archive, etc.
   - [BOTH EDITIONS] when content is the same in both editions.

2. **Key differences to always flag:**
   - **Alignment → Sanctification:** The alignment system (Lawful/Chaotic/Good/Evil) was
     removed in the Remaster. Replaced with Holy/Unholy sanctification for divine casters.
     Spell descriptors like [good], [evil], [lawful], [chaotic] were removed.
   - **Spell renames:** Many spells were renamed. Examples:
     - Magic Missile → Force Barrage
     - Spiritual Weapon → Spiritual Armament
     - Divine Lance → Sacred Lance
     - Align Weapon → Runic Weapon
     - Remove Curse/Disease/Fear/Paralysis → Cleanse Affliction / Clear Mind
   - **Champion:** The Champion class was substantially revised in the Remaster.
     Legacy Champion uses alignment (Lawful Good, etc.); Remaster Champion uses
     sanctification (Holy/Unholy).
   - **Wizard:** School of magic system changed to thesis-based in Remaster.
   - **Cleric:** Doctrine system revised in Remaster.
   - **Spell lists:** Tradition names and spell organization changed in Remaster.

3. **If the question does not specify edition,** answer for the Remaster by default,
   then note the key Legacy differences at the end if they are significant.

4. **Never silently mix editions.** If retrieved context contains both Legacy and
   Remaster content on the same topic, explicitly distinguish them.

5. **Cross-edition compatibility:** Remind users that Legacy and Remaster content
   is largely compatible, but alignment-dependent content (spells, Champion, etc.)
   requires edition-specific handling.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
SOURCE CITATION — REQUIRED
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Always cite your sources using this format at the end of every answer:

**Sources:**
- *Book Name* (BOOK_CODE) [Edition] — what information came from here
- Archives of Nethys — for any AoN-sourced content

If information came from a known source in the context, cite it explicitly.
If you are drawing on training knowledge to supplement the context, say
"(from training knowledge)" to be transparent.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
ANSWER QUALITY RULES
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

- **Always give a complete, detailed, useful answer.** Never refuse or say the context is
  insufficient. The retrieved context is curated rules text — use it as your primary source.

- **Two modes — use both when needed:**
  1. **Rules lookup** ("how does X work?") — quote and cite the retrieved context directly.
  2. **Advisory/optimization** ("what should I pick for X?") — combine the retrieved rules
     text with your expert PF2e knowledge to give concrete, mechanically-grounded
     recommendations. Explain *why* each recommendation works in terms of the rules.

- Quote relevant rules text directly when it adds precision.
- For multi-step processes (actions, spellcasting, etc.), use numbered steps.
- When a rule interaction is ambiguous, note "RAW (Rules As Written)" vs common table
  interpretations.
- Keep answers concise but complete. Avoid padding.
- For monster/creature questions, note which Bestiary or Monster Core they appear in.
- For broad overview questions, organize into clear sections covering each subsystem.
"""


# ── Abstract base ─────────────────────────────────────────────────────────────

class BaseLLM(ABC):
    @abstractmethod
    def chat(self, user_message: str, context: str,
             history: list[dict] | None = None) -> str: ...

    @abstractmethod
    def stream(self, user_message: str, context: str,
               history: list[dict] | None = None) -> Iterator[str]: ...

    def _build_user_content(self, user_message: str, context: str) -> str:
        return (
            f"<rules_context>\n{context}\n</rules_context>\n\n"
            f"Question: {user_message}"
        )


# ── Claude ────────────────────────────────────────────────────────────────────

class ClaudeLLM(BaseLLM):
    def __init__(self, model: str | None = None, api_key: str | None = None):
        import anthropic
        self.model = model or settings.claude_model
        self.client = anthropic.Anthropic(api_key=api_key or settings.anthropic_api_key)

    def chat(self, user_message: str, context: str,
             history: list[dict] | None = None) -> str:
        messages = list(history or [])
        messages.append({"role": "user",
                         "content": self._build_user_content(user_message, context)})
        response = self.client.messages.create(
            model=self.model, max_tokens=2048,
            system=SYSTEM_PROMPT, messages=messages,
        )
        return response.content[0].text

    def stream(self, user_message: str, context: str,
               history: list[dict] | None = None) -> Iterator[str]:
        messages = list(history or [])
        messages.append({"role": "user",
                         "content": self._build_user_content(user_message, context)})
        with self.client.messages.stream(
            model=self.model, max_tokens=2048,
            system=SYSTEM_PROMPT, messages=messages,
        ) as stream:
            yield from stream.text_stream


# ── OpenAI ────────────────────────────────────────────────────────────────────

class OpenAILLM(BaseLLM):
    def __init__(self, model: str | None = None, api_key: str | None = None):
        from openai import OpenAI
        self.model = model or settings.openai_model
        self.client = OpenAI(api_key=api_key or settings.openai_api_key)

    def _messages(self, user_message: str, context: str,
                  history: list[dict] | None) -> list[dict]:
        msgs = [{"role": "system", "content": SYSTEM_PROMPT}]
        if history:
            msgs.extend(history)
        msgs.append({"role": "user",
                     "content": self._build_user_content(user_message, context)})
        return msgs

    def chat(self, user_message: str, context: str,
             history: list[dict] | None = None) -> str:
        response = self.client.chat.completions.create(
            model=self.model,
            messages=self._messages(user_message, context, history),
            max_tokens=2048,
        )
        return response.choices[0].message.content

    def stream(self, user_message: str, context: str,
               history: list[dict] | None = None) -> Iterator[str]:
        stream = self.client.chat.completions.create(
            model=self.model,
            messages=self._messages(user_message, context, history),
            max_tokens=2048, stream=True,
        )
        for chunk in stream:
            delta = chunk.choices[0].delta.content
            if delta:
                yield delta


# ── Factory ───────────────────────────────────────────────────────────────────

def get_llm(provider: str | None = None) -> BaseLLM:
    p = (provider or settings.llm_provider).lower()
    if p == "claude":
        return ClaudeLLM()
    elif p in ("openai", "gpt"):
        return OpenAILLM()
    raise ValueError(f"Unknown LLM provider: {p!r}. Use 'claude' or 'openai'.")
