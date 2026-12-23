"""Reuse pixel-identical recognition crops in a bounded, in-memory cache."""

from collections import OrderedDict
from time import perf_counter


MAX_CACHE_BYTES = 8 * 1024 * 1024
MAX_CACHE_ENTRIES = 256


class CachedRecognizer:
    """Recognize identical crops once, then restore their original batch order."""

    def __init__(self, recognizer):
        self.base = recognizer
        self.session = recognizer.session
        self.cache = OrderedDict()
        self.used = 0
        self.hits = 0

    def __call__(self, args):
        from rapidocr.ch_ppocr_rec.typings import TextRecInput, TextRecOutput

        start = perf_counter()
        images = args.img
        keys, missing, values = [], [], []
        duplicate_indices = {}
        first_index = {}
        for index, image in enumerate(images):
            key = None
            if image.nbytes <= MAX_CACHE_BYTES:
                key = (image.shape, image.dtype.str, args.return_word_box, image.tobytes())
            keys.append(key)
            values.append(self.cache.get(key))
            if values[-1] is not None:
                self.cache.move_to_end(key)
            elif key is not None and key in first_index:
                duplicate_indices[index] = first_index[key]
            else:
                first_index[key] = index
                missing.append(index)
        self.hits = len(images) - len(missing)
        if missing:
            batch = TextRecInput([images[i] for i in missing], args.return_word_box)
            output = self.base(batch)
            for j, i in enumerate(missing):
                values[i] = output.txts[j], output.scores[j], output.word_results[j]
                key = keys[i]
                if key is not None:
                    self.cache[key] = values[i]
                    self.used += len(key[3])
                    while self.used > MAX_CACHE_BYTES or len(self.cache) > MAX_CACHE_ENTRIES:
                        old, _ = self.cache.popitem(last=False)
                        self.used -= len(old[3])
        for i, original in duplicate_indices.items():
            values[i] = values[original]
        texts, scores, words = zip(*values)
        # RapidOCR 3.6 reads WordInfo and replaces the output tuple with new
        # coordinates. The cached recognition metadata stays unchanged.
        return TextRecOutput(images, texts, scores, words, perf_counter() - start)
