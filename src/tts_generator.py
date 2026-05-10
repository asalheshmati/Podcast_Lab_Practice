from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

try:
    from gtts import gTTS
except ImportError:
    gTTS = None

try:
    from openai import OpenAI
except ImportError:
    OpenAI = None


def _sanitize_filename(title: str) -> str:
    safe = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in title)
    return safe.strip("_") or "podcast"


def _parse_dialogue(script: str) -> list[tuple[str, str]]:
    turns: list[tuple[str, str]] = []
    for raw_line in script.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        match = re.match(r"^(Host|Sabrina)\s*:\s*(.+)$", line, re.I)
        if match:
            speaker = match.group(1).title()
            text = match.group(2).strip()
            if text:
                turns.append((speaker, text))
    return turns


def _escape_powershell_single_quotes(text: str) -> str:
    return text.replace("'", "''")


def _generate_dialogue_audio_with_powershell(turns: list[tuple[str, str]], output_path: Path) -> str:
    if not turns:
        raise ValueError("No speaker turns were found in the podcast script.")

    lines = [
        "Add-Type -AssemblyName System.Speech",
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer",
        f"$s.SetOutputToWaveFile('{output_path.as_posix()}')",
        "function Set-Voice([string]$gender) {",
        "    try {",
        "        $voiceGender = [System.Enum]::Parse([System.Speech.Synthesis.VoiceGender], $gender)",
        "        $s.SelectVoiceByHints($voiceGender) | Out-Null",
        "    } catch {",
        "        # Fall back to the default installed voice if the requested gender is unavailable.",
        "    }",
        "}",
    ]
    for speaker, text in turns:
        gender = "Male" if speaker.lower() == "host" else "Female"
        lines.append(f"Set-Voice '{gender}'")
        lines.append(f"$s.Speak('{_escape_powershell_single_quotes(text)}')")
    lines.append("$s.Dispose()")
    ps = "\n".join(lines)
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True)
    return str(output_path)


def generate_audio(script: str, title: str = "podcast", output_dir: str = "outputs") -> str:
    Path(output_dir).mkdir(parents=True, exist_ok=True)
    output_mp3 = Path(output_dir) / f"{_sanitize_filename(title)}.mp3"
    turns = _parse_dialogue(script)

    if len(turns) >= 2:
        output_wav = Path(output_dir) / f"{_sanitize_filename(title)}.wav"
        try:
            return _generate_dialogue_audio_with_powershell(turns, output_wav)
        except Exception as exc:
            print(f"Two-voice synthesis unavailable, falling back to single-voice output: {exc}")

    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    use_openai_tts = os.getenv("OPENAI_TTS_ENABLED", "").strip() == "1"
    if api_key and use_openai_tts:
        try:
            client = OpenAI(api_key=api_key)
            speech = client.audio.speech.create(
                model=os.getenv("OPENAI_TTS_MODEL", "gpt-4o-mini-tts"),
                voice=os.getenv("OPENAI_TTS_VOICE", "alloy"),
                input=script,
            )
            speech.stream_to_file(str(output_mp3))
            return str(output_mp3)
        except Exception as exc:
            print(f"OpenAI TTS unavailable, falling back locally: {exc}")

    try:
        tts = gTTS(text=script, lang="en")
        tts.save(str(output_mp3))
        return str(output_mp3)
    except Exception:
        pass

    output_wav = Path(output_dir) / f"{_sanitize_filename(title)}.wav"
    try:
        import subprocess

        safe_script = script.replace("'", "''")
        ps = f"""
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$s.SetOutputToWaveFile('{output_wav.as_posix()}')
$s.Speak(@'
{safe_script}
'@)
$s.Dispose()
"""
        subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True)
        return str(output_wav)
    except Exception as exc:
        raise RuntimeError(f"Audio generation failed: {exc}") from exc
