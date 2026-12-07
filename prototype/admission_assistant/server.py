"""Local-only admission assistant preview with the frontend's existing API shape."""

import json
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from answers import answer
from gemini_preview import GeminiPreview


PATH = "/api/v1/ia/chat/"
MAX_BODY_BYTES = 16_384
ALLOWED_ORIGINS = {
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
}


class ValidationError(Exception):
    pass


def validate(payload):
    if not isinstance(payload, dict) or set(payload) != {"messages"}:
        raise ValidationError("Envía una conversación válida.")
    messages = payload["messages"]
    if not isinstance(messages, list) or not 1 <= len(messages) <= 20:
        raise ValidationError("Envía entre 1 y 20 mensajes.")
    for message in messages:
        if not isinstance(message, dict) or set(message) != {"role", "content"}:
            raise ValidationError("Cada mensaje debe tener rol y contenido.")
        if message["role"] not in {"user", "assistant"}:
            raise ValidationError("El rol del mensaje no es válido.")
        if not isinstance(message["content"], str) or not 1 <= len(message["content"].strip()) <= 500:
            raise ValidationError("Envía mensajes de hasta 500 caracteres.")
    if messages[-1]["role"] != "user":
        raise ValidationError("La última entrada debe ser una pregunta del visitante.")
    return messages


class ChatHandler(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass  # Never write visitor text or response text to access logs.

    def respond(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        origin = self.headers.get("Origin")
        if origin in ALLOWED_ORIGINS:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
        self.end_headers()
        self.wfile.write(body)

    def error(self, status, code, message):
        self.respond(status, {"error": {"code": code, "message": message, "request_id": uuid.uuid4().hex[:12]}})

    def do_OPTIONS(self):
        if self.path != PATH or self.headers.get("Origin") not in ALLOWED_ORIGINS:
            self.error(404, "not_found", "Ruta no encontrada.")
            return
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", self.headers["Origin"])
        self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_POST(self):
        if self.path != PATH:
            self.error(404, "not_found", "Ruta no encontrada.")
            return
        try:
            if self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
                raise ValidationError("Envía el contenido como JSON.")
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= MAX_BODY_BYTES:
                raise ValidationError("La solicitud es demasiado larga o está vacía.")
            payload = json.loads(self.rfile.read(length))
            messages = validate(payload)
        except (ValueError, json.JSONDecodeError, ValidationError) as exc:
            message = str(exc) if isinstance(exc, ValidationError) else "El JSON de la solicitud no es válido."
            self.error(400, "validation_error", message)
            return
        self.respond(200, self.preview.try_answer(messages) or answer(messages))


def make_server(port=8765):
    class LocalHandler(ChatHandler):
        preview = GeminiPreview.from_local_settings()

    return ThreadingHTTPServer(("127.0.0.1", port), LocalHandler)


if __name__ == "__main__":
    print("Admission assistant preview: http://127.0.0.1:8765/api/v1/ia/chat/")
    with make_server() as server:
        server.serve_forever()
