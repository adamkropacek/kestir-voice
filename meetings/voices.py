"""Approximate anonymous speaker groups within one recording only.

No enrollment, matching between calls or persistent voice vectors. Never assign
names, never infer from language. Ambiguous or short segments keep a turn number.
"""

import os
from functools import lru_cache


@lru_cache(maxsize=1)
def _load(path):
    import onnxruntime as rt

    opts = rt.SessionOptions()
    opts.intra_op_num_threads = 1
    opts.inter_op_num_threads = 1
    return rt.InferenceSession(path, sess_options=opts, providers=["CPUExecutionProvider"])


def vector(samples, model):
    import kaldi_native_fbank as knf
    import numpy as np

    config = knf.FbankOptions()
    config.frame_opts.dither = 0
    config.frame_opts.samp_freq = 16000
    config.mel_opts.num_bins = 80
    bank = knf.OnlineFbank(config)
    bank.accept_waveform(16000, (samples * 32768).tolist())
    bank.input_finished()
    features = np.array([bank.get_frame(i) for i in range(bank.num_frames_ready)], dtype=np.float32)
    features -= features.mean(axis=0)
    emb = _load(model).run(["embs"], {"feats": features[None]})[0][0]
    return emb / max(float(np.linalg.norm(emb)), 1e-8)


class Groups:
    def __init__(self):
        self.centers = []
        self.model = os.environ.get("MEET_VOICES")

    def identify(self, samples):
        if not self.model or len(samples) < 1.45 * 16000:
            return None
        import numpy as np

        # Reject a turn with conflicting voices instead of labelling it with the loudest.
        parts = np.array_split(samples, max(1, int(len(samples) / (2.3 * 16000))))
        v = np.stack([vector(p, self.model) for p in parts])
        if not np.isfinite(v).all() or (v @ v.T).min() < 0.38:
            return None
        mean = v.mean(axis=0)
        mean /= max(np.linalg.norm(mean), 1e-8)
        scores = [float(c @ mean) for c in self.centers]
        if not scores or max(scores) < 0.38:
            if len(samples) < 2 * 16000 or len(scores) >= 16:
                return None
            self.centers.append(mean)
            return len(self.centers)
        idx = int(np.argmax(scores))
        if scores[idx] < 0.5 or (len(scores) > 1 and scores[idx] - sorted(scores)[-2] < 0.1):
            return None
        merged = 0.8 * self.centers[idx] + 0.2 * mean
        self.centers[idx] = merged / np.linalg.norm(merged)
        return idx + 1
