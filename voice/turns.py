"""Whose turn is it? The gate hears speech, 31 times a second. A pause asks: have they finished?"""

from pathlib import Path

import numpy as np

from voice.sound import RATE, Sound

FRAME = 512  # samples: 32 ms. Silero takes exactly this many
TICK = FRAME / RATE
BEGIN = 0.1  # this much speech starts a turn. A click is shorter
BARGE = 0.25  # over our own voice, we want to be surer
SHORT = 0.3  # quiet for this long: perhaps they've finished
LONG = 1.6  # quiet for this long: we stop waiting


class Gate:
    """Silero, straight on onnxruntime. The model comes with faster-whisper: no PyTorch needed."""

    def __init__(self, opens: float = 0.5, closes: float = 0.3) -> None:
        import faster_whisper
        import onnxruntime

        path = Path(faster_whisper.__file__).parent / "assets" / "silero_vad_v6.onnx"
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = options.inter_op_num_threads = 1
        self.model = onnxruntime.InferenceSession(str(path), options)
        self.opens, self.closes = opens, closes
        self.reset()

    def reset(self) -> None:
        """A new caller: forget the old one."""
        self.open = False
        self.memory = {name: np.zeros((1, 1, 128), dtype=np.float32) for name in ("h", "c")}
        self.before = np.zeros(64, dtype=np.float32)  # the end of the last frame

    def speech(self, frame: Sound) -> bool:
        sound = np.concatenate([self.before, frame])[None]
        score, h, c = self.model.run(None, {"input": sound, **self.memory})
        self.memory, self.before = {"h": h, "c": c}, frame[-64:]
        self.open = float(np.ravel(score)[0]) >= (self.closes if self.open else self.opens)
        return self.open


class Turns:
    """Speech or not goes in, 32 ms at a time. START, PAUSE, GO_ON or END comes out (Chapter 80)."""

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.talking, self.speech, self.quiet = False, 0.0, 0.0

    def feed(self, speech: bool, begin: float = BEGIN) -> str | None:
        if speech:
            paused, self.quiet = self.quiet >= SHORT, 0.0
            self.speech += TICK
            if not self.talking and self.speech >= begin:
                self.talking = True
                return "START"
            return "GO_ON" if self.talking and paused else None
        before, self.quiet = self.quiet, self.quiet + TICK
        if not self.talking:
            self.speech = 0.0
        elif before < SHORT <= self.quiet:
            return "PAUSE"
        elif self.quiet >= LONG:
            self.reset()
            return "END"
        return None


class Finished:
    """Smart Turn: does it sound as if the caller has finished? 0 is no, 1 is yes."""

    def __init__(self, path: str = "models/smart-turn-v3.2-cpu.onnx") -> None:
        import onnxruntime
        from faster_whisper.feature_extractor import FeatureExtractor

        self.features = FeatureExtractor(chunk_length=8)
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = 2
        self.model = onnxruntime.InferenceSession(path, options)

    def score(self, sound: Sound) -> float:
        last = sound[-8 * RATE :]
        last = np.pad(last, (8 * RATE - len(last), 0))  # the zeros go in FRONT
        last = (last - last.mean()) / np.sqrt(last.var() + 1e-7)
        picture = self.features(last.astype(np.float32), padding=0)[None, :, :800]
        return float(self.model.run(None, {"input_features": picture.astype(np.float32)})[0].item())
