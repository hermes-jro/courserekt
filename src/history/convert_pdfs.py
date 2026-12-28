import argparse
import hashlib
import os
import shutil
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory

from tabula.io import convert_into_by_batch

from lib.PdfCsvMonitorer import PdfCsvMonitorer

from . import logger


def _raw_destination(pdf_file: Path) -> Path:
    """Map a report beneath data/pdfs to the matching safe data/raw path."""
    source = pdf_file.resolve(strict=True)
    if source.suffix.lower() != ".pdf":
        raise ValueError(f"Expected a PDF file, got {source}")

    parts = source.parts
    markers = [
        index
        for index in range(len(parts) - 1)
        if parts[index:index + 2] == ("data", "pdfs")
    ]
    if len(markers) != 1:
        raise ValueError(f"PDF is not under exactly one data/pdfs directory: {source}")

    data_index = markers[0]
    raw_root = Path(*parts[:data_index + 1], "raw").resolve()
    destination = Path(
        *parts[:data_index + 1],
        "raw",
        *parts[data_index + 2:],
    ).with_suffix(".csv").resolve()
    destination.relative_to(raw_root)
    return destination


def _cache_path(source: Path) -> Path | None:
    """Locate the cached CSV for these exact PDF bytes and converter settings."""
    cache_root = os.environ.get("COURSEREKT_CSV_CACHE")
    if not cache_root:
        return None
    settings = f"tabula-py {version('tabula-py')} csv pages=all lattice"
    digest = hashlib.sha256(settings.encode() + b"\0" + source.read_bytes())
    return Path(cache_root) / f"{digest.hexdigest()}.csv"


def _store_in_cache(csv_file: Path, cached: Path) -> None:
    """Publish atomically so an interrupted build cannot leave a partial CSV."""
    if csv_file.stat().st_size == 0:
        return
    cached.parent.mkdir(parents=True, exist_ok=True)
    partial = cached.with_suffix(f".{os.getpid()}.tmp")
    shutil.copyfile(csv_file, partial)
    partial.replace(cached)


def convert(pdf_files: list[str]) -> None:
    """Convert NUS PDF reports into raw CSV files, reusing cached conversions."""
    logger.debug("convert invoked with arguments: %s", pdf_files)

    pending: list[str] = []
    for pdf_file in pdf_files:
        source = Path(pdf_file).resolve(strict=True)
        cached = _cache_path(source)
        if cached is None or not cached.is_file():
            pending.append(pdf_file)
            continue
        destination = _raw_destination(source)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(cached, destination)

    logger.info("Reused %s conversions; converting %s PDFs.",
                len(pdf_files) - len(pending), len(pending))
    if pending:
        _convert_with_tabula(pending)


def _convert_with_tabula(pdf_files: list[str]) -> None:
    """Convert every given PDF, saving each result in the cache if enabled."""

    # Use opaque temporary names and an explicit mapping. Decoding a source path
    # from an output filename would allow delimiter-based path traversal.
    with TemporaryDirectory(prefix="courserekt-pdfs-") as tmp_directory:
        tmp_path = Path(tmp_directory)
        destinations: dict[str, Path] = {}
        cache_paths: dict[str, Path | None] = {}
        for index, pdf_file in enumerate(pdf_files):
            source = Path(pdf_file).resolve(strict=True)
            temporary_stem = f"report-{index:04d}"
            destinations[temporary_stem] = _raw_destination(source)
            cache_paths[temporary_stem] = _cache_path(source)
            shutil.copy2(source, tmp_path / f"{temporary_stem}.pdf")

        monitorer = PdfCsvMonitorer(tmp_directory)
        monitorer.start()
        try:
            convert_into_by_batch(
                tmp_directory,
                output_format="csv",
                pages="all",
                lattice=True,
                silent=True,
            )
        finally:
            monitorer.stop()

        for temporary_stem, destination in destinations.items():
            generated_csv = tmp_path / f"{temporary_stem}.csv"
            if not generated_csv.is_file():
                raise FileNotFoundError(
                    f"Tabula did not generate the expected output {generated_csv.name}"
                )
            cached = cache_paths[temporary_stem]
            if cached is not None:
                _store_in_cache(generated_csv, cached)
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(generated_csv, destination)


def main() -> None:
    parser = argparse.ArgumentParser(description="Convert PDFs to CSV")
    parser.add_argument("pdf_files", nargs="+", help="List of PDF files to convert")
    args = parser.parse_args()
    convert(args.pdf_files)


if __name__ == "__main__":
    main()
