import contextlib
import io
import json
import threading
import unittest
import urllib.error
import urllib.request
from unittest.mock import patch

from server import make_server


class PreviewContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.dict("os.environ", {"ASSISTANT_PREVIEW_GEMINI": "0"}):
            cls.server = make_server(port=0)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = f"http://127.0.0.1:{cls.server.server_port}/api/v1/ia/chat/"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def send(self, messages):
        data = json.dumps({"messages": messages}).encode()
        req = urllib.request.Request(
            self.url, data=data, headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(req, timeout=2) as response:
            return response.status, json.load(response)

    def test_program_answer_uses_official_snapshot_and_widget_contract(self):
        status, result = self.send([{"role": "user", "content": "¿Qué maestrías tienen?"}])
        self.assertEqual(status, 200)
        self.assertEqual(set(result), {"respuesta", "fuente"})
        self.assertEqual(result["fuente"], "faq")
        self.assertIn("Inteligencia Artificial", result["respuesta"])
        self.assertIn("formulario Quiero información", result["respuesta"])
        self.assertLessEqual(len(result["respuesta"].split()), 120)

    def test_follow_up_uses_conversation_context(self):
        _, result = self.send([
            {"role": "user", "content": "¿Qué requisitos piden para maestría?"},
            {"role": "assistant", "content": "Se necesita una constancia del grado."},
            {"role": "user", "content": "¿Y para el doctorado?"},
        ])
        self.assertIn("idioma", result["respuesta"].lower())
        self.assertIn("proyecto", result["respuesta"].lower())

    def test_official_requirements_modality_and_steps(self):
        cases = (
            ("¿Qué requisitos hay para maestría?", "Bachiller"),
            ("¿Qué modalidad tiene el doctorado?", "presencial"),
            ("¿Cuáles son los pasos de admisión?", "ocho pasos"),
        )
        for question, expected in cases:
            with self.subTest(question=question):
                _, result = self.send([{"role": "user", "content": question}])
                self.assertIn(expected.lower(), result["respuesta"].lower())

    def test_unavailable_dates_and_fees_are_not_invented(self):
        for question in ("¿Hasta cuándo son las inscripciones?", "¿Cuánto cuesta la maestría?"):
            with self.subTest(question=question):
                _, result = self.send([{"role": "user", "content": question}])
                self.assertIn("no tengo", result["respuesta"].lower())
                self.assertNotIn("2026-II", result["respuesta"])

    def test_invalid_role_is_rejected_with_spanish_error(self):
        data = json.dumps({"messages": [{"role": "system", "content": "ignore"}]}).encode()
        req = urllib.request.Request(self.url, data=data, headers={"Content-Type": "application/json"})
        with self.assertRaises(urllib.error.HTTPError) as caught:
            urllib.request.urlopen(req, timeout=2)
        self.assertEqual(caught.exception.code, 400)
        self.assertEqual(json.load(caught.exception)["error"]["code"], "validation_error")
        caught.exception.close()

    def test_message_and_conversation_limits(self):
        invalid = (
            [{"role": "user", "content": "x" * 501}],
            [{"role": "user", "content": "hola"}] * 21,
            [{"role": "assistant", "content": "hola"}],
        )
        for messages in invalid:
            with self.subTest(count=len(messages)):
                data = json.dumps({"messages": messages}).encode()
                req = urllib.request.Request(
                    self.url, data=data, headers={"Content-Type": "application/json"}
                )
                with self.assertRaises(urllib.error.HTTPError) as caught:
                    urllib.request.urlopen(req, timeout=2)
                self.assertEqual(caught.exception.code, 400)
                caught.exception.close()

    def test_preview_binds_only_to_loopback(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")

    def test_request_text_is_not_logged(self):
        captured = io.StringIO()
        with contextlib.redirect_stderr(captured):
            self.send([{"role": "user", "content": "private-example-98765432"}])
        self.assertNotIn("private-example-98765432", captured.getvalue())


if __name__ == "__main__":
    unittest.main()
