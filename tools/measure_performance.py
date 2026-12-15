"""F8: timing and memory with a 10-minute stereo file (48 kHz). Runs without a screen:

    QT_QPA_PLATFORM=offscreen python tools/measure_performance.py /tmp/long10min.wav

The test file is created if it does not exist (about 115 MB). "sync" is the time the user interface is blocked,
"background" the time until the worker threads are done (the display updates when they finish).
"""
import os
import resource
import sys
import time

import numpy as np
import soundfile as sf
from PySide6.QtCore import QThreadPool
from PySide6.QtWidgets import QApplication

FS = 48000


def main(path: str):
    app = QApplication([])
    app.setOrganizationName("AudioAnalyzerPerf")
    app.setApplicationName("AudioAnalyzerPerf")
    from audioanalyzer.gui.main_window import MainWindow

    if not os.path.exists(path):
        rng = np.random.default_rng(0)
        n = 600 * FS
        t = np.arange(n) / FS
        x = (0.3 * np.sin(2 * np.pi * 440 * t) * (np.sin(2 * np.pi * 0.5 * t) > 0)
             + 0.05 * rng.normal(size=n)).astype(np.float32)
        sf.write(path, np.column_stack([x, 0.7 * x]), FS, subtype="PCM_16")

    w = MainWindow()
    w.resize(1400, 950)
    w.show()
    app.processEvents()

    def settle() -> float:
        t0 = time.perf_counter()
        while QThreadPool.globalInstance().activeThreadCount() > 0:
            app.processEvents()
            time.sleep(0.002)
        app.processEvents()
        return time.perf_counter() - t0

    t0 = time.perf_counter()
    w.open_file(path)
    t_open = time.perf_counter() - t0
    print(f"open file                            sync {t_open * 1000:7.1f} ms   + background {settle() * 1000:7.1f} ms")
    st = w.state
    spec = w.rows["spectrogram"]
    steps = [("zoom view to 10 s", lambda: st.set_view(100, 110)),
             ("pan 1 s", lambda: st.pan(0.1)),
             ("zoom out to the whole file", lambda: st.set_view(0, 600)),
             ("zoom to 0.05 s", lambda: st.set_view(300, 300.05)),
             ("next block", lambda: st.step_block(1)),
             ("region of 60 s", lambda: st.set_region((10 * FS, 70 * FS))),
             ("N = 8192", lambda: st.set_stft(type(st.stft)(8192, "hann", 0.75))),
             ("analysis channel left", lambda: st.set_channel("left")),
             ("logarithmic frequency axis", lambda: spec.set_log_frequency(True)),
             ("region spectrum of the whole file", lambda: (st.set_region(None), spec.set_side_mode("region")))]
    for name, fn in steps:
        t0 = time.perf_counter()
        fn()
        t_sync = time.perf_counter() - t0
        print(f"{name:36s} sync {t_sync * 1000:7.1f} ms   + background {settle() * 1000:7.1f} ms")
    print(f"peak memory (RSS, Linux/macOS): {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024:.0f} MB")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "long10min.wav")
