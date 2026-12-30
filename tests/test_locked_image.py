"""Runtime checks that use neither production data nor network access."""
from importlib import metadata
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


def canonical(value):
    return re.sub(r"[-_.]+", "-", value.lower())


class ImageTest(unittest.TestCase):
    def test_locked_environment(self):
        self.assertEqual(sys.version_info[:2], (3, 12))
        lock = json.loads((ROOT / "runtime/linux-amd64.json").read_text(encoding="utf-8"))
        installed = {canonical(p.name): p.version for p in metadata.distributions()}
        self.assertEqual({name: row["version"] for name, row in lock.items()}, installed)
        self.assertNotIn("qdrant-client", installed)
        self.assertNotIn("portalocker", installed)

    def test_fasttext(self):
        import fasttext
        with tempfile.TemporaryDirectory() as work:
            corpus = Path(work) / "toy.txt"
            corpus.write_text(("__label__a book and story\n__label__b garden and flowers\n") * 20,
                              encoding="utf-8")
            # fastText 0.9.3 initializes a matrix in ten blocks. Cover each block,
            # including the tail, even when running this tiny test on one CPU.
            model = fasttext.train_supervised(str(corpus), dim=10, epoch=5, thread=10, verbose=0)
            saved = Path(work) / "toy.bin"
            model.save_model(str(saved))
            model = fasttext.load_model(str(saved))
            self.assertEqual(len(model.get_word_vector("book")), 10)
            labels, probabilities = model.predict("story")
            self.assertEqual(len(labels), 1)
            self.assertEqual(len(probabilities), 1)
            self.assertTrue(0 <= probabilities[0] <= 1.001)
            self.assertEqual(model.test(str(corpus))[0], 40)

    def test_audio(self):
        import librosa
        import numpy as np
        import torch
        from pyannote.core import Segment
        samples = np.sin(np.linspace(0, 20, 1600)).astype(np.float32)
        tensor = torch.from_numpy(samples)
        samples[0] = 0.125
        self.assertEqual(tensor[0].item(), 0.125)
        self.assertTrue(np.all(tensor.numpy() == samples))
        reduced = librosa.resample(samples, orig_sr=16000, target_sr=8000)
        self.assertEqual(len(reduced), 800)
        self.assertTrue(np.isfinite(reduced).all())
        self.assertEqual((Segment(0, 2) & Segment(1, 3)).duration, 1)

    def test_tokenizer(self):
        from nltk.tokenize import word_tokenize
        self.assertEqual(word_tokenize("Welcome home."), ["Welcome", "home", "."])


if __name__ == "__main__":
    unittest.main()
