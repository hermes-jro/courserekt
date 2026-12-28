"""Tests for reusing PDF conversions between builds."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.history.convert_pdfs import convert


def _fake_tabula(directory: str, **_: object) -> None:
    for pdf in Path(directory).glob("*.pdf"):
        pdf.with_suffix(".csv").write_bytes(b"csv:" + pdf.read_bytes())


class ConvertCacheTestCase(unittest.TestCase):
    def test_only_new_or_changed_pdfs_are_converted(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            pdfs = Path(temp) / "data" / "pdfs" / "2627" / "1"
            raw = Path(temp) / "data" / "raw" / "2627" / "1"
            pdfs.mkdir(parents=True)
            first, second = pdfs / "round_1.pdf", pdfs / "round_2.pdf"
            first.write_bytes(b"one")
            env = {"COURSEREKT_CSV_CACHE": str(Path(temp) / "cache")}
            with patch.dict(os.environ, env), patch(
                "src.history.convert_pdfs.convert_into_by_batch",
                side_effect=_fake_tabula,
            ) as tabula, patch("src.history.convert_pdfs.PdfCsvMonitorer"):
                convert([str(first)])
                convert([str(first)])
                self.assertEqual(tabula.call_count, 1)

                second.write_bytes(b"two")
                convert([str(first), str(second)])
                self.assertEqual(tabula.call_count, 2)
                self.assertEqual((raw / "round_1.csv").read_bytes(), b"csv:one")
                self.assertEqual((raw / "round_2.csv").read_bytes(), b"csv:two")

                first.write_bytes(b"revised")
                convert([str(first), str(second)])
                self.assertEqual(tabula.call_count, 3)
                self.assertEqual((raw / "round_1.csv").read_bytes(), b"csv:revised")
