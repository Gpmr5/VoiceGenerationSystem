import wave
from io import BytesIO
import unittest

from app.speech import SpeechUnavailable, engine_command, synthesize


class SpeechTest(unittest.TestCase):
    def test_invalid_input(self):
        for text, voice in [("   ", "mn"), ("Монгол", "another"), ("а" * 1201, "mn")]:
            with self.assertRaises(ValueError):
                synthesize(text, voice)

    def test_mongolian_variants_produce_different_wav_audio(self):
        try:
            engine_command()
        except SpeechUnavailable as error:
            self.skipTest(str(error))
        plain = synthesize("Өнөөдөр монгол хэлээр ярьж байна.", "mn")
        variant = synthesize("Өнөөдөр монгол хэлээр ярьж байна.", "mn-f3")
        self.assertNotEqual(plain, variant)
        for clip in (plain, variant):
            with wave.open(BytesIO(clip), "rb") as wav:
                self.assertEqual(wav.getnchannels(), 1)
                self.assertGreater(wav.getnframes(), wav.getframerate())

    def test_sentence_chunks_preserve_punctuation_and_decimals(self):
        from app.speech import split_sentences

        self.assertEqual(
            split_sentences("Сайн байна уу? 2.5 цаг болно.\nДараа уулзъя!"),
            ["Сайн байна уу?", "2.5 цаг болно.", "Дараа уулзъя!"],
        )
