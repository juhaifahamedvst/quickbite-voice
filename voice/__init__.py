"""QuickBite Voice. Nothing from this computer goes to anybody: onnxruntime must know that, too."""

import os

os.environ.setdefault("ORT_DISABLE_TELEMETRY", "1")  # read when onnxruntime is imported
