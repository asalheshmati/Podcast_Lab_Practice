from __future__ import annotations

import os
import re

try:
    from openai import OpenAI
except ImportError:
    OpenAI = None

from .data_processor import SourcePayload

HOST_NAME = "Host"
GUEST_NAME = "Sabrina"
MAX_PODCAST_WORDS = 320


def _fallback_script(content: str, title: str) -> str:
    words = content.split()
    summary = " ".join(words[:180])
    return (
        f"{HOST_NAME}: Welcome back. Today we're exploring {title}.\n"
        f"{GUEST_NAME}: I pulled out the clearest ideas from the source and kept it simple for listeners.\n"
        f"{HOST_NAME}: Let's recap the key ideas in a quick, student-friendly way.\n"
        f"{GUEST_NAME}: {summary}\n"
        f"{HOST_NAME}: That's the core takeaway.\n"
        f"{GUEST_NAME}: Exactly. Keep this recap in mind, and thanks for listening."
    )


def build_podcast_script(
    payload: SourcePayload,
    model: str = "gpt-4o-mini",
    audience: str = "general audience",
    tone: str = "clear and friendly",
    host_name: str = HOST_NAME,
    guest_name: str = GUEST_NAME,
    max_words: int = MAX_PODCAST_WORDS,
) -> str:
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key or OpenAI is None:
        return _fallback_script(payload.content, payload.title)

    client = OpenAI(api_key=api_key)
    prompt = f"""
You are creating a short two-voice podcast script for a {audience}.
Keep the tone {tone}.
The podcast must be a dialogue between a male host named {host_name} and a female guest named {guest_name}.
The guest is Sabrina and she should sound knowledgeable, warm, and concise.
The full episode must stay under 3 minutes when spoken aloud.
Target length: {max_words} words or fewer.
Use 6 to 8 short turns total.
Structure:
- opening greeting
- a brief overview of the source
- 3 important takeaways
- a short closing

Format every line exactly as:
{host_name}: ...
{guest_name}: ...

Do not include stage directions, bullets, or narrator text.
Do not write more than one paragraph per speaker turn.

Source title: {payload.title}
Source type: {payload.source_type}

Source content:
{payload.content}
"""

    response = client.chat.completions.create(
        model=model,
        messages=[
            {
                "role": "system",
                "content": (
                    "You write concise, speaker-labeled podcast scripts "
                    "that are ready for two-voice audio synthesis."
                ),
            },
            {"role": "user", "content": prompt},
        ],
        temperature=0.6,
    )
    script = response.choices[0].message.content.strip()
    script = re.sub(r"\n{3,}", "\n\n", script)
    return script
