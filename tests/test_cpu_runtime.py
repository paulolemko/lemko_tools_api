"""CPU image smoke test. Run after pip check with model downloads disabled."""

import importlib.metadata
import os
from pathlib import Path
import re
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"


class ApiRuntimeTest(unittest.TestCase):
    def test_pins(self):
        for line in (ROOT / "requirements-prod.txt").read_text(encoding="utf-8").splitlines():
            match = re.fullmatch(r"([\w.-]+)==([^\s;]+)", line.strip())
            if match:
                name, pin = match.groups()
                with self.subTest(package=name):
                    self.assertEqual(importlib.metadata.version(name), pin)

    def test_application(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            env = {
                name: str(folder / name.lower())
                for name in (
                    "TRANS_DIR", "TRANSCRIPTED_SOURCE_DIR", "LOG_PATH",
                    "TRANSCRIPTIONS_CSV_PATH", "LEM_SEARCH_LOG_PATH",
                    "LEM_TRANSLATE_LOG_PATH", "LEM_TTS_LOG_PATH", "LEMFM_TTS_AUDIO_DIR",
                )
            }
            env.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", ENVIRONMENT="test")
            with patch.dict(os.environ, env), patch.object(sys, "path", [str(SCRIPTS), *sys.path]):
                from fastapi.testclient import TestClient
                import app
                import librosa
                import numba
                import phonemizer
                import psycopg2
                import rapidfuzz
                import soundfile
                import torchaudio

                self.assertEqual(Path(app.__file__).resolve(), SCRIPTS / "app.py")
                for module in (librosa, numba, phonemizer, psycopg2, rapidfuzz, soundfile, torchaudio):
                    self.assertIsNotNone(module)
                schema = app.app.openapi()
                for path in ("/v1/polish/translate/lemko", "/v1/lemko/translate/pl",
                             "/v1/transcriptions", "/v1/tts", "/v1/lemko/search"):
                    self.assertIn("post", schema["paths"][path])
                engine = SimpleNamespace(device=SimpleNamespace(type="cpu"),
                                         cfg=SimpleNamespace(model_path="test.nemo"))
                with patch.object(app, "engine", None), patch.object(app.ASREngine, "from_env") as factory:
                    factory.return_value.load.return_value = engine
                    with TestClient(app.app) as client:
                        self.assertTrue(client.get("/readyz").json()["ready"])
                        self.assertEqual(client.get("/healthz").status_code, 200)
                        self.assertEqual(client.head("/readyz").status_code, 200)
                        self.assertEqual(client.post("/v1/transcriptions").status_code, 422)
                        for path in ("/v1/lemko/search", "/v1/polish/translate/lemko", "/v1/tts"):
                            self.assertEqual(client.post(path, json={}).status_code, 422)
                    factory.return_value.load.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
