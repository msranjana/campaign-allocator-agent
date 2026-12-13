"""inspect_creative backend: describe an image or sampled video frames with a
vision model. Results are cached on disk by media_path, so each asset is seen
once across the whole run."""
from __future__ import annotations

import base64
import hashlib
import json
import threading
from pathlib import Path

import cv2

from .data import DATASET

VISION_PROMPT = (
    "You are auditing an ad creative for a media buyer. Ad copy: {copy!r}.\n"
    "Describe only what is visible. For video frames, each image is labelled with its timestamp "
    "from the start of the original video. Report: (1) the opening scene; (2) when the product, "
    "demo, offer or app UI first appears (timestamp); (3) all on-screen text verbatim with timestamps; "
    "(4) people, objects, background, framing (e.g. number of items, single vs multiple); (5) any "
    "call to action, price, incentive, place or market name shown. Be factual and concise (<=180 words)."
)

_locks: dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()


def _lock(key: str) -> threading.Lock:
    with _locks_guard:
        return _locks.setdefault(key, threading.Lock())


def _jpeg_b64(img) -> str:
    h, w = img.shape[:2]
    scale = 640 / max(h, w)
    if scale < 1:
        img = cv2.resize(img, (int(w * scale), int(h * scale)))
    ok, buf = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
    return base64.standard_b64encode(buf.tobytes()).decode()


def video_frames(path: Path, max_frames: int = 8) -> tuple[list[tuple[float, str]], float]:
    cap = cv2.VideoCapture(str(path))
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    dur = n / fps if n else 0.0
    # 1 frame per second for short clips, otherwise evenly spaced
    times = [float(t) for t in range(int(dur) + 1)] if dur <= max_frames else \
        [round(i * dur / max_frames, 1) for i in range(max_frames)]
    frames = []
    for t in times:
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, img = cap.read()
        if ok:
            frames.append((t, _jpeg_b64(img)))
    cap.release()
    return frames, dur


class Vision:
    def __init__(self, client, model: str, usage, cache_dir: Path):
        self.client = client
        self.model = model
        self.usage = usage
        self.cache_dir = cache_dir
        cache_dir.mkdir(parents=True, exist_ok=True)

    def __call__(self, media_path: str, copy: str) -> dict:
        key = hashlib.sha1(media_path.encode()).hexdigest()[:16]
        cpath = self.cache_dir / f"{key}.json"
        with _lock(key):
            if cpath.exists():
                cached = json.loads(cpath.read_text(encoding="utf-8"))
                cached.pop("usage", None)
                return {**cached, "cached": True}
            path = DATASET / media_path
            if not path.exists():
                return {"error": f"media not found: {media_path}"}
            content: list[dict] = []
            meta: dict = {"media_path": media_path}
            if path.suffix.lower() in (".mp4", ".mov", ".webm"):
                frames, dur = video_frames(path)
                meta["duration_s"] = round(dur, 2)
                for t, b64 in frames:
                    content.append({"type": "text", "text": f"Frame at {int(t//60):02d}:{t%60:05.2f}"})
                    content.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": b64}})
            else:
                img = cv2.imread(str(path))
                if img is None:
                    return {"error": f"cannot read image {media_path}"}
                content.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": _jpeg_b64(img)}})
            content.append({"type": "text", "text": VISION_PROMPT.format(copy=copy)})
            resp = self.client.messages.create(model=self.model, max_tokens=2000,
                                               output_config={"effort": "low"},
                                               messages=[{"role": "user", "content": content}])
            rec = self.usage.add(self.model, resp.usage, kind="vision")
            text = "".join(b.text for b in resp.content if b.type == "text")
            out = {**meta, "description": text, "usage": rec}
            cpath.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
            return {k: v for k, v in out.items() if k != "usage"}
