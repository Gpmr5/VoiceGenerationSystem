"""Run the local eSpeak NG speech synthesizer and return a complete WAV file."""

from io import BytesIO
from pathlib import Path
import re
from shutil import which
import subprocess
from tempfile import TemporaryDirectory
import wave


MAX_TEXT = 1200
MAX_STREAM_TEXT = 24000
VOICES = {
    "mn": ("Монгол", "mn"),
    "mn-f3": ("Монгол · өндөр өнгө", "mn+f3"),
    "en-us": ("Англи · АНУ", "en-us"),
}


class SpeechUnavailable(RuntimeError):
    pass


def engine_command() -> list[str]:
    runtime = Path(__file__).resolve().parents[1] / ".runtime" / "espeak"
    executable = runtime / "bin" / "espeak-ng"
    if executable.is_file():
        return [str(executable), f"--path={runtime / 'share'}"]
    if installed := which("espeak-ng"):
        return [installed]
    raise SpeechUnavailable("eSpeak NG олдсонгүй. README-ийн суулгах зааврыг үзнэ үү.")


def validate_text(text: str, voice: str, *, limit: int = MAX_TEXT) -> str:
    if voice not in VOICES:
        raise ValueError("Жагсаалтаас хоолой сонгоно уу.")
    text = text.strip()
    if not text or len(text) > limit or "\x00" in text:
        raise ValueError(f"1–{limit} тэмдэгттэй текст оруулна уу.")
    text.encode("utf-8")
    return text


def split_sentences(text: str) -> list[str]:
    parts = []
    for sentence in re.split(r"(?<=[.!?…。！？])\s+|\n+", text):
        sentence = sentence.strip()
        while len(sentence) > MAX_TEXT:
            cut = sentence.rfind(" ", 0, MAX_TEXT + 1)
            cut = cut if cut > 0 else MAX_TEXT
            parts.append(sentence[:cut])
            sentence = sentence[cut:].lstrip()
        if sentence:
            parts.append(sentence)
    return parts


def synthesize(text: str, voice: str = "mn") -> bytes:
    text = validate_text(text, voice)
    with TemporaryDirectory(prefix="jarvis-voice-") as directory:
        output = Path(directory) / "speech.wav"
        try:
            subprocess.run(
                [*engine_command(), "--stdin", "-b", "1", "-v", VOICES[voice][1], "-w", str(output)],
                input=text.encode("utf-8"), capture_output=True, check=True, timeout=20,
            )
            audio = output.read_bytes()
            with wave.open(BytesIO(audio), "rb") as wav:
                if wav.getnframes() <= 0:
                    raise SpeechUnavailable("Дууны өгөгдөл үүссэнгүй.")
        except subprocess.CalledProcessError as error:
            if b"Failed to read voice" in error.stderr or b"specified espeak-ng voice does not exist" in error.stderr:
                raise SpeechUnavailable("Таны eSpeak NG хувилбарт сонгосон хоолой алга.") from error
            raise SpeechUnavailable("Дуу хоолой үүсгэхэд алдаа гарлаа.") from error
        except (OSError, subprocess.TimeoutExpired, wave.Error, EOFError) as error:
            raise SpeechUnavailable("WAV дуу үүсгэж чадсангүй.") from error
    return audio
