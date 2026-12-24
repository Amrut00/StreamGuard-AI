"""Check on-demand character coordinates and score equivalence on fictional inputs."""

import unittest
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np

from streamguard.geometry import Quad
from streamguard.recognition import compact_decode, defer_characters


class RecognitionTests(unittest.TestCase):
    def test_decode_matches_rapidocr_with_blanks_duplicates_and_ties(self):
        from rapidocr.ch_ppocr_rec.utils import CTCLabelDecode

        decoder = CTCLabelDecode(character=list("abc"))
        data = np.random.default_rng(42).random((3, 32, 5), dtype=np.float32)
        data[0] = 0
        data[1, :4, 1:3] = 1
        for words in (False, True):
            options = dict(wh_ratio_list=[2, 4, 6], max_wh_ratio=6)
            expected = decoder(data, words, **options)
            self.assertEqual(compact_decode(decoder)(data, words, **options), expected)

    def test_defer_projection_until_partial_and_reuse(self):
        quad = Quad(((0, 0), (180, 0), (180, 20), (0, 20)))
        glyphs = tuple((char, .99, ((i*20, 0), (i*20+18, 0),
                                    (i*20+18, 20), (i*20, 20)))
                       for i, char in enumerate("abc123xyz"))
        project = Mock(return_value=(glyphs,))
        result = SimpleNamespace(txts=("ordinary", "abc123xyz"), word_results=(1, 2))
        lines = defer_characters(project)(["first", "second"], [1, 2], result)
        result.word_results = lines
        self.assertEqual(quad.substring("abc123xyz", 0, 9, lines[1]), quad)
        project.assert_not_called()
        for start, end in ((0, 3), (3, 6)):
            self.assertEqual(quad.substring("abc123xyz", start, end, lines[1]),
                             quad.substring("abc123xyz", start, end, glyphs))
        project.assert_called_once()
        images, boxes, line = project.call_args.args
        self.assertEqual((images, boxes, line.txts, line.word_results),
                         (["second"], [2], ("abc123xyz",), (2,)))
        self.assertIs(result.word_results, lines)

    def test_empty_projection_preserves_conservative_fallback(self):
        q = Quad(((0, 0), (80, 0), (80, 20), (0, 20)))
        result = SimpleNamespace(txts=("Phone:2",), word_results=(None,))
        chars, = defer_characters(Mock(return_value=()))([0], [0], result)
        self.assertEqual(q.substring("Phone:2", 6, 7, chars), q)
