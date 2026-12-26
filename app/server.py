"""Serve the voice generation interface on loopback."""

from base64 import b64encode
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
import json
from select import select
from socket import MSG_DONTWAIT, MSG_PEEK

from app.speech import MAX_STREAM_TEXT, MAX_TEXT, SpeechUnavailable, VOICES, split_sentences, synthesize, validate_text


ASSETS = {
    "/": ("index.html", "text/html"),
    "/player.js": ("player.js", "text/javascript"),
    "/voice.js": ("voice.js", "text/javascript"),
    "/style.css": ("style.css", "text/css"),
}
MAX_BODY = MAX_TEXT * 12 + 128  # JSON can escape one code point as two surrogate units.


class VoiceHandler(BaseHTTPRequestHandler):
    def setup(self):
        self.request.settimeout(8)
        super().setup()

    def local_request(self):
        host = self.headers.get("Host")
        port = self.server.server_port
        return (
            host in {f"127.0.0.1:{port}", f"localhost:{port}"}
            and self.headers.get("Origin") in {None, f"http://{host}"}
        )

    def respond(self, status: int, content_type: str, body: bytes):
        try:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def send_json(self, status: int, value):
        self.respond(status, "application/json; charset=utf-8", json.dumps(value, ensure_ascii=False).encode())

    def do_GET(self):
        if not self.local_request():
            self.send_json(403, {"error": "Дэлгэцийг локал хаягаар нээнэ үү."})
        elif self.path == "/api/voices":
            self.send_json(200, [{"id": key, "label": voice[0]} for key, voice in VOICES.items()])
        elif self.path in ASSETS:
            name, kind = ASSETS[self.path]
            data = files("app").joinpath("web", name).read_bytes()
            self.respond(200, kind + "; charset=utf-8", data)
        else:
            self.send_json(404, {"error": "Хуудас олдсонгүй."})

    def do_POST(self):
        if not self.local_request():
            self.send_json(403, {"error": "Дэлгэцийг локал хаягаар нээнэ үү."})
            return
        if self.path not in {"/api/speech", "/api/speech/stream"}:
            self.send_json(404, {"error": "Үйлдэл олдсонгүй."})
            return
        if self.headers.get_content_type() != "application/json":
            self.send_json(415, {"error": "JSON хүсэлт шаардлагатай."})
            return
        length = self.headers.get("Content-Length", "")
        if not length.isascii() or not length.isdecimal() or len(length) > 8:
            self.send_json(400, {"error": "Хүсэлтийн хэмжээ буруу байна."})
            return
        streamed = self.path == "/api/speech/stream"
        if int(length) > (MAX_STREAM_TEXT * 12 + 128 if streamed else MAX_BODY):
            self.send_json(413, {"error": "Текстийн хэмжээ хэтэрсэн."})
            return
        try:
            request = json.loads(self.rfile.read(int(length)))
            if not isinstance(request, dict) or not isinstance(request.get("text"), str) or not isinstance(request.get("voice"), str):
                raise ValueError("Текст ба хоолой шаардлагатай.")
            voice = request["voice"]
            text = validate_text(request["text"], voice, limit=MAX_STREAM_TEXT if streamed else MAX_TEXT)
            if streamed:
                self.stream_speech(text, voice)
                return
            audio = synthesize(text, voice)
        except (TimeoutError, ConnectionError):
            self.send_json(408, {"error": "Хүсэлт хугацаандаа ирсэнгүй."})
        except (json.JSONDecodeError, UnicodeError):
            self.send_json(400, {"error": "Текстийн кодчилол эсвэл JSON бүтэц буруу байна."})
        except ValueError as error:
            self.send_json(400, {"error": str(error)})
        except SpeechUnavailable as error:
            self.send_json(503, {"error": str(error)})
        else:
            self.respond(200, "audio/wav", audio)


    def client_connected(self):
        readable, _, _ = select([self.connection], [], [], 0)
        if not readable:
            return True
        try:
            return bool(self.connection.recv(1, MSG_PEEK | MSG_DONTWAIT))
        except BlockingIOError:
            return True

    def stream_speech(self, text: str, voice: str):
        sentences = split_sentences(text)
        self.close_connection = True
        try:
            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            for index, sentence in enumerate(sentences, 1):
                if not self.client_connected():
                    return
                try:
                    audio = synthesize(sentence, voice)
                except SpeechUnavailable as error:
                    self.write_event({"type": "error", "error": str(error)})
                    return
                self.write_event({
                    "type": "audio", "index": index, "total": len(sentences),
                    "wav": b64encode(audio).decode("ascii"),
                })
            self.write_event({"type": "done"})
        except (ConnectionError, TimeoutError):
            pass  # Cancelling playback closes the browser request.

    def write_event(self, event: dict):
        self.wfile.write((json.dumps(event, ensure_ascii=False) + "\n").encode())
        self.wfile.flush()


def serve(port: int):
    with ThreadingHTTPServer(("127.0.0.1", port), VoiceHandler) as server:
        print(f"http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
