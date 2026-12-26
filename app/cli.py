import argparse
from pathlib import Path

from app.server import serve
from app.speech import SpeechUnavailable, VOICES, synthesize


def main():
    parser = argparse.ArgumentParser(description="JARVIS · Текстийг дуу хоолой болгох")
    commands = parser.add_subparsers(dest="command", required=True)
    web = commands.add_parser("serve", help="Браузерын тоглуулагч асаах")
    web.add_argument("--port", type=int, default=8005)
    speech = commands.add_parser("speak", help="Текстээс WAV үүсгэх")
    speech.add_argument("text")
    speech.add_argument("--voice", choices=VOICES, default="mn")
    speech.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == "serve":
            serve(args.port)
        else:
            audio = synthesize(args.text, args.voice)
            with args.output.open("xb") as file:
                file.write(audio)
            print(args.output)
    except (ValueError, OSError, SpeechUnavailable) as error:
        parser.exit(2, f"{error}\n")


if __name__ == "__main__":
    main()
