"""CPU/CUDA OCR. Results stay paired with their original native frame."""

from threading import Condition, Thread
from time import perf_counter

import cv2

from streamguard.email_recovery import recover_emails
from streamguard.geometry import Quad
from streamguard.privacy import Edits, detect
from streamguard.recognition import CachedRecognizer, compact_decode, defer_characters
from streamguard.timeline import Snapshot, Timeline, capacity, scene_thumbnail
from streamguard.tracking import VideoTimeline, backtrack


def engine(device: str = "auto", side: int = 1280, cache: bool = True):
    """Initialize once and verify the provider for both detection and recognition."""
    import onnxruntime as ort
    from rapidocr import RapidOCR

    cuda = device != "cpu" and "CUDAExecutionProvider" in ort.get_available_providers()
    if cuda:
        try:
            ort.preload_dlls(cuda=False, cudnn=True, directory="")
        except Exception:
            if device == "cuda":
                raise
            cuda = False
    if not cuda and device == "cuda":
        raise RuntimeError("CUDA runtime unavailable")
    params = {
        "Global.use_cls": False, "Global.log_level": "error",
        "Global.return_word_box": True, "Global.return_single_char_box": True,
        "Det.limit_type": "max", "Det.limit_side_len": side,
        "Global.max_side_len": 16384,
        "EngineConfig.onnxruntime.use_cuda": cuda,
        "EngineConfig.onnxruntime.cuda_ep_cfg.cudnn_conv_algo_search": "HEURISTIC",
        "EngineConfig.onnxruntime.intra_op_num_threads": 4,
        "EngineConfig.onnxruntime.inter_op_num_threads": 1,
    }
    try:
        model = RapidOCR(params=params)
        sessions = [part.session.session for part in (model.text_det, model.text_rec)]
        for session in sessions:
            session.disable_fallback()
        providers = [session.get_providers()[0] for session in sessions]
        if cuda and providers != ["CUDAExecutionProvider"] * 2:
            raise RuntimeError("Both OCR sessions must use CUDA")
    except Exception:
        if cuda and device == "auto":
            return engine("cpu", side, cache)
        raise
    model.provider = "CUDA" if cuda else "CPU"
    model.detector_side = side
    # RapidOCR 3.6 otherwise substitutes its own size buckets in max mode.
    # Resize only the detector tensor so recognition crops keep native pixels.
    op = model.text_det.get_preprocess(side)
    op.limit_side_len = side
    model.text_det.get_preprocess = lambda _: op
    model.calc_word_boxes = defer_characters(model.calc_word_boxes)
    model.text_rec.postprocess_op = compact_decode(model.text_rec.postprocess_op)
    if cache:
        model.text_rec = CachedRecognizer(model.text_rec)
    return model


def scan(model, native, confidence, words, categories, threshold=4, edits=None):
    """Return native mask polygons and elapsed milliseconds for one input frame."""
    start = perf_counter()
    image = cv2.cvtColor(native, cv2.COLOR_BGRA2BGR)
    prepared = perf_counter()
    result = model(image, text_score=confidence)
    rows, chars = [], {}
    if isinstance(result, tuple):
        # Legacy (polygon, text, score) output.
        entries = result[0] or ()
        stages = (0, 0, 0)
        alignment = ()
    else:
        polygons = result.boxes if result.boxes is not None else ()
        entries = zip(polygons, result.txts or (), result.scores or ())
        stages = result.elapse_list or (0, 0, 0)
        alignment = result.word_results or ()
    for i, (polygon, text, score) in enumerate(entries):
        if float(score) >= confidence:
            box = Quad.from_points(polygon)
            rows.append((box, text))
            if i < len(alignment):
                chars[box] = alignment[i]
    boxes = detect(rows, words, categories, chars, native, threshold, edits)
    # Small, closely spaced lines can disappear at detector resolution.
    if ("email" in categories and isinstance(getattr(model, "detector_side", None), int)
            and max(image.shape[:2]) >= 1.5 * model.detector_side):
        boxes = recover_emails(image, rows, boxes, model.text_rec, confidence)
    ms = (perf_counter() - start) * 1000
    prep = (prepared - start) * 1000
    det, rec = (stages[0] or 0) * 1000, (stages[-1] or 0) * 1000
    model.profile = prep, det, rec, ms - prep - det - rec
    return boxes, ms


class Worker:
    """Run OCR off the preview thread with one replaceable pending input."""

    def __init__(self, hz, confidence, words, categories, device="auto", delay=2,
                 mode="strict", fps=30, buffer_mib=1024, side=1280, threshold=4):
        self.device = device
        self.side = side
        self.mode = mode
        self.budget = buffer_mib * 2**20
        self.queue_rate = fps if mode == "smooth" else min(fps, hz)
        self.provider = "loading"
        self.timeline = VideoTimeline(delay, hz) if mode == "smooth" else Timeline(delay, self.budget)
        self.period = 1 / hz
        self.options = confidence, words, categories, threshold
        self.condition = Condition()
        self.pending = self.shape = self.result = None
        self.generation = self.sequence = self.scans = 0
        self.failed = self.stopped = False
        self.thread = Thread(target=self.run, daemon=True)
        self.thread.start()

    def submit(self, native, captured=None, copy_ms=0, source=None):
        if captured is None:
            captured = perf_counter()
        with self.condition:
            if (source, native.shape) != self.shape:
                self.timeline.slots = capacity(self.timeline.delay, self.queue_rate,
                                               native.nbytes, self.budget)
                # Discard in-flight results from a different source or size.
                self.generation += 1
                self.shape = source, native.shape
                self.timeline.clear()
                self.result = None
            self.sequence += 1
            frame = Snapshot(self.sequence, captured, native, [], 0, copy_ms)
            if self.mode == "smooth":
                self.timeline.push(frame)
            self.pending = self.generation, frame
            self.condition.notify()

    def run(self):
        try:
            model = engine(self.device, self.side)
            self.provider = model.provider
            deadline = 0
            edits = Edits()
            previous_source = thumbnail = None
            while True:
                with self.condition:
                    while not self.stopped:
                        delay = deadline - perf_counter()
                        if self.pending is None or (self.mode == "strict" and
                                self.timeline.full(self.pending[1].pixels.nbytes)):
                            self.condition.wait()
                        elif delay <= 0:
                            break
                        else:
                            self.condition.wait(delay)
                    if self.stopped:
                        return
                    generation, frame = self.pending
                    # Inspect the first buffered frame after startup or resize.
                    if self.mode == "smooth" and self.result is None and self.timeline.queue:
                        frame = self.timeline.queue[0]
                    if frame is self.pending[1]:
                        self.pending = None
                start = perf_counter()
                deadline = start + self.period
                source = generation, frame.scene
                thumbnail, cut = scene_thumbnail(frame.pixels, thumbnail)
                if source != previous_source or cut:
                    edits = Edits()
                previous_source = source
                boxes, ms = scan(model, frame.pixels, *self.options, edits)
                with self.condition:
                    self.scans += 1
                    if generation == self.generation:
                        self.result = frame.sequence, boxes, ms, start
                        frame.boxes, frame.inference_ms, frame.inspected = boxes, ms, True
                        if self.mode == "strict":
                            self.timeline.add(frame)
                        else:
                            self.timeline.complete(frame)
        except Exception:
            # Never pass OCR text or library exception details to the UI.
            with self.condition:
                self.failed = True
                self.timeline.clear()

    def output(self, now: float) -> tuple[Snapshot | None, str]:
        with self.condition:
            if self.failed:
                return None, "OCR FAILED - blocked"
            if self.mode == "smooth":
                return self.timeline.poll(now)
            previous = self.timeline.current
            result = self.timeline.poll(now, self.sequence)
            frame = result[0]
            if frame is not None and frame is not previous:
                masks = set(frame.boxes)
                backtrack(frame, self.timeline.queue, masks)
                frame.tracked = len(masks) - len(frame.boxes)
                frame.boxes = sorted(masks, key=tuple)
            self.condition.notify()
            return result

    def state(self):
        """Diagnostic for the latest submission only. Use output() for playback."""
        with self.condition:
            if self.failed:
                return "OCR FAILED - blocked", [], 0, self.scans
            if self.result is None:
                return "OCR starting - blocked", [], 0, self.scans
            sequence, boxes, ms, _ = self.result
            if sequence != self.sequence:
                return "Result stale for current input", [], ms, self.scans
            return "", boxes, ms, self.scans

    def close(self):
        with self.condition:
            self.stopped = True
            self.pending = None
            self.condition.notify()
        self.thread.join(timeout=3)
