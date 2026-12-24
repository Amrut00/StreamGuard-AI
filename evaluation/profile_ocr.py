"""Fixed local OCR experiments. Report timings and polygon parity, never OCR strings."""

import argparse
from collections import Counter, defaultdict
from contextlib import ExitStack
import json
import os
from time import perf_counter, process_time
from unittest.mock import patch

import cv2
import numpy as np

from run_webpii import OUT, manifest, load_test, selected_images
from benchmarks.benchmark_privacy import scenario
from benchmarks.video_benchmark import scene
from benchmarks.resources import start_gpu_monitor, report_gpu, working_set
from streamguard import ocr, privacy
from streamguard.tracking import follow


PAGES = (287, 464, 650, 1052, 1403, 2048, 2637, 3160, 3874, 4241, 4436, 4459)


def frames():
    sparse = np.full((720, 1280, 4), 255, np.uint8)
    cv2.putText(sparse, "Phone: 9000000001", (75, 160), 0, 1, (0, 0, 0, 255), 2)
    yield "sparse", sparse
    for _ in range(4):
        yield "static", scene(30)[0]
    for i in (0, 6, 14, 30, 33, 70, 115):
        yield "editing", scenario(i, True)[0]
    for i in (0, 6, 12, 18, 24, 30, 36, 42):
        yield "motion", scene(i)[0]
    records = manifest()
    _, shards = load_test()
    for i, image in selected_images(shards, PAGES):
        assert i in records
        yield "web", cv2.cvtColor(image, cv2.COLOR_BGR2BGRA)


def instrument(stack, model, times):
    """Time nested library calls. Subtract shared intervals before reporting."""
    def wrap(owner, attr, name):
        original = getattr(owner, attr)

        def observe(*args, **kwargs):
            if name == "recovery":
                nested = times["lookup" if hasattr(model.text_rec, "base") else "recognition"]
            start = perf_counter()
            result = original(*args, **kwargs)
            times[name] += 1000 * (perf_counter() - start)
            if name == "recovery":
                # Charge the optional batch to recognition only once.
                key = "lookup" if hasattr(model.text_rec, "base") else "recognition"
                times["recovery_extra"] += times[name] - (times[key] - nested)
            if name == "ort":
                times["batches"] += 1
                times["output_mib"] += result[0].nbytes / 2**20
            if name == "lookup":
                times["crops"] += len(args[1].img)
                times["hits"] += args[0].hits
            return result
        stack.enter_context(patch.object(owner, attr, observe))

    rec = model.text_rec
    base = getattr(rec, "base", rec)
    if base is not rec:
        wrap(type(rec), "__call__", "lookup")
    wrap(type(base), "__call__", "recognition")
    wrap(base.session.session, "run", "ort")
    wrap(base, "postprocess_op", "decode")
    wrap(model, "preprocess_img", "resize")
    wrap(model, "detect_and_crop", "detector")
    wrap(model, "crop_text_regions", "crop")
    wrap(model, "calc_word_boxes", "geometry")
    wrap(model, "cal_rec_boxes", "projection")
    wrap(ocr, "recover_emails", "recovery")
    wrap(ocr, "detect", "rules")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch", type=int, default=6)
    parser.add_argument("--no-cache", action="store_true")
    parser.add_argument("--repeat", type=int, default=2)
    parser.add_argument("--algo", choices=["HEURISTIC", "DEFAULT"])
    parser.add_argument("--eager", action="store_true", help="Project all characters")
    parser.add_argument("--stock-decode", action="store_true", help="Use two score reductions")
    parser.add_argument("--threads", type=int)
    args = parser.parse_args()
    samples = list(frames())
    reference = json.loads((OUT.parent / "webpii-4.2.3/predictions.json").read_text())
    expected = {p["row"]: p["polygons"] for p in reference["results"]}
    monitor = start_gpu_monitor()
    start = perf_counter()
    from rapidocr import RapidOCR

    def create(params):
        prefix = "EngineConfig.onnxruntime."
        if args.algo:
            params[prefix + "cuda_ep_cfg.cudnn_conv_algo_search"] = args.algo
        if args.threads:
            params[prefix + "intra_op_num_threads"] = args.threads
        return RapidOCR(params=params)

    with ExitStack() as settings:
        settings.enter_context(patch("rapidocr.RapidOCR", create))
        if args.eager:
            settings.enter_context(patch.object(ocr, "defer_characters", lambda project: project))
        if args.stock_decode:
            settings.enter_context(patch.object(ocr, "compact_decode", lambda decoder: decoder))
        model = ocr.engine("cuda", cache=not args.no_cache)
    rec = model.text_rec
    getattr(rec, "base", rec).rec_batch_num = args.batch
    print("init seconds", round(perf_counter() - start, 3), "cold sparse ms",
          round(ocr.scan(model, samples[0][1], .5, [], privacy.CATEGORIES)[1], 2), flush=True)
    times = Counter()
    peak = 0
    with ExitStack() as stack:
        instrument(stack, model, times)
        for rep in range(args.repeat):
            totals = defaultdict(Counter)
            changes = 0
            pages = iter(PAGES)
            last = previous = None
            start, cpu = perf_counter(), process_time()
            for kind, image in samples:
                if not args.no_cache and (kind != last or kind == "web"):
                    rec.cache.clear()
                    rec.used = 0
                times.clear()
                boxes, ms = ocr.scan(model, image, .5, [], privacy.CATEGORIES)
                times["scan"] = ms
                times["prep"] = model.profile[0] + times.pop("resize")
                times["detector"] -= times["crop"]
                if not args.eager:
                    times["geometry"] += times["projection"]
                    times["rules"] -= times["projection"]
                if not args.no_cache:
                    times["lookup"] -= times["recognition"]
                t = perf_counter()
                privacy.censor(image, boxes, [], 6)
                times["render"] = 1000 * (perf_counter() - t)
                if kind == "motion" and last == kind:
                    t = perf_counter()
                    for box in previous_boxes:
                        follow(previous, image, box)
                    times["follow"] = 1000 * (perf_counter() - t)
                if kind == "web":
                    changes += not np.array_equal([b.points for b in boxes], expected[next(pages)])
                previous, previous_boxes, last = image, boxes, kind
                peak = max(peak, working_set())
                times["n"] = 1
                totals[kind].update(times)
            print("pass", rep, "polygon changes", changes, "peak MiB", round(peak),
                  "CPU %", round(100 * (process_time()-cpu)/(perf_counter()-start)/os.cpu_count(), 2))
            for kind, data in totals.items():
                print(kind, {k: round(float(v/data["n"]), 2) for k, v in data.items() if k != "n"},
                      flush=True)
    report_gpu(monitor, "device peak MiB / GPU %")


if __name__ == "__main__":
    main()
