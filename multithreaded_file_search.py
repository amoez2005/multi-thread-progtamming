from __future__ import annotations

import argparse
import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from threading import current_thread


TEXT_FILE_SUFFIXES = {".log", ".txt"}


@dataclass
class Match:
    line_number: int
    text: str


@dataclass
class FileSearchResult:
    path: Path
    matches: list[Match]
    thread_name: str
    duration_seconds: float


@dataclass
class SearchRunSummary:
    folder: Path
    output_file: Path
    query: str
    workers: int
    files_scanned: int
    matches_found: int
    sequential_time: float
    threaded_time: float

    @property
    def speedup(self) -> float:
        if self.threaded_time <= 0:
            return 0.0
        return self.sequential_time / self.threaded_time


def default_worker_count() -> int:
    return max(4, min(32, (os.cpu_count() or 1) * 2))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Search for a string in all .log and .txt files inside a folder. "
            "The program compares sequential execution with multithreaded execution."
        )
    )
    parser.add_argument(
        "folder",
        nargs="?",
        default="sample_logs",
        help="Folder that contains the files to search. Default: sample_logs",
    )
    parser.add_argument(
        "--query",
        default=None,
        help="Text to search for. If omitted, the program asks for it interactively",
    )
    parser.add_argument(
        "--output",
        default="search_results.txt",
        help="Output report file. Default: search_results.txt",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=default_worker_count(),
        help="Number of worker threads. Default: depends on the machine",
    )
    parser.add_argument(
        "--create-sample-data",
        action="store_true",
        help="Create sample log files in the target folder before searching",
    )
    parser.add_argument(
        "--sample-files",
        type=int,
        default=24,
        help="How many sample files to create when --create-sample-data is used",
    )
    parser.add_argument(
        "--lines-per-file",
        type=int,
        default=1200,
        help="How many lines each sample file should contain",
    )
    parser.add_argument(
        "--simulate-io-ms",
        type=int,
        default=0,
        help=(
            "Optional delay added after reading each file. "
            "Useful for making the thread-pool speedup easier to see during demos."
        ),
    )
    return parser.parse_args()


def resolve_query(provided_query: str | None) -> str:
    if provided_query is not None:
        return provided_query

    entered_query = input("Enter the word to search: ").strip()
    if entered_query:
        return entered_query

    print("No text entered. Using default query: ERROR")
    return "ERROR"


def create_sample_logs(target_folder: Path, query: str, file_count: int, lines_per_file: int) -> None:
    target_folder.mkdir(parents=True, exist_ok=True)

    services = ("auth", "billing", "gateway", "notifications")
    for file_index in range(file_count):
        service_folder = target_folder / services[file_index % len(services)]
        service_folder.mkdir(parents=True, exist_ok=True)

        file_path = service_folder / f"log_{file_index + 1:02d}.log"
        lines: list[str] = []

        for line_number in range(1, lines_per_file + 1):
            if line_number % 200 == 0:
                lines.append(
                    f"2026-05-04 10:{file_index:02d}:{line_number % 60:02d} {query} "
                    f"Request failed in module {services[file_index % len(services)]}"
                )
            elif line_number % 75 == 0:
                lines.append(
                    f"2026-05-04 10:{file_index:02d}:{line_number % 60:02d} WARNING "
                    f"Retrying operation for user {1000 + line_number}"
                )
            else:
                lines.append(
                    f"2026-05-04 10:{file_index:02d}:{line_number % 60:02d} INFO "
                    f"Processed message {file_index + 1}-{line_number}"
                )

        file_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def collect_files(folder: Path) -> list[Path]:
    return sorted(
        path
        for path in folder.rglob("*")
        if path.is_file() and path.suffix.lower() in TEXT_FILE_SUFFIXES
    )


def search_in_file(path: Path, query: str, simulate_io_ms: int = 0) -> FileSearchResult:
    start = time.perf_counter()
    matches: list[Match] = []
    lowered_query = query.casefold()

    with path.open("r", encoding="utf-8", errors="ignore") as source:
        for line_number, line in enumerate(source, start=1):
            if lowered_query in line.casefold():
                matches.append(Match(line_number=line_number, text=line.rstrip()))

    if simulate_io_ms > 0:
        time.sleep(simulate_io_ms / 1000)

    duration_seconds = time.perf_counter() - start
    return FileSearchResult(
        path=path,
        matches=matches,
        thread_name=current_thread().name,
        duration_seconds=duration_seconds,
    )


def search_sequential(files: list[Path], query: str, simulate_io_ms: int) -> tuple[list[FileSearchResult], float]:
    start = time.perf_counter()
    results = [search_in_file(path, query, simulate_io_ms) for path in files]
    total_duration = time.perf_counter() - start
    return results, total_duration


def search_with_thread_pool(
    files: list[Path],
    query: str,
    workers: int,
    simulate_io_ms: int,
) -> tuple[list[FileSearchResult], float]:
    start = time.perf_counter()
    results: list[FileSearchResult] = []

    with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="file-worker") as executor:
        futures = [executor.submit(search_in_file, path, query, simulate_io_ms) for path in files]
        for future in as_completed(futures):
            results.append(future.result())

    total_duration = time.perf_counter() - start
    return sorted(results, key=lambda item: item.path), total_duration


def count_matches(results: list[FileSearchResult]) -> int:
    return sum(len(result.matches) for result in results)


def build_summary_lines(summary: SearchRunSummary) -> list[str]:
    lines = [
        f"Folder: {summary.folder.resolve()}",
        f"Query: {summary.query}",
        f"Files scanned: {summary.files_scanned}",
        f"Matches found: {summary.matches_found}",
        f"Worker threads used: {summary.workers}",
        f"Sequential time: {summary.sequential_time:.4f} seconds",
        f"Thread pool time: {summary.threaded_time:.4f} seconds",
    ]
    if summary.threaded_time > 0:
        lines.append(f"Speedup: {summary.speedup:.2f}x")
    lines.append(f"Report written to: {summary.output_file.resolve()}")
    return lines


def write_report(
    output_file: Path,
    folder: Path,
    query: str,
    workers: int,
    sequential_results: list[FileSearchResult],
    threaded_results: list[FileSearchResult],
    sequential_time: float,
    threaded_time: float,
) -> None:
    output_file.parent.mkdir(parents=True, exist_ok=True)
    total_matches = count_matches(threaded_results)
    speedup = sequential_time / threaded_time if threaded_time > 0 else 0.0
    used_threads = sorted({result.thread_name for result in threaded_results})

    lines = [
        "MULTITHREADED FILE SEARCH REPORT",
        "=" * 40,
        f"Folder: {folder.resolve()}",
        f"Query: {query}",
        f"Files scanned: {len(threaded_results)}",
        f"Worker threads requested: {workers}",
        f"Worker threads used: {', '.join(used_threads)}",
        f"Sequential time: {sequential_time:.4f} seconds",
        f"Thread pool time: {threaded_time:.4f} seconds",
        f"Speedup: {speedup:.2f}x",
        f"Total matches: {total_matches}",
        "",
        "MATCHES",
        "=" * 40,
    ]

    for result in threaded_results:
        if not result.matches:
            continue

        lines.append(f"[{result.path}] processed by {result.thread_name}")
        for match in result.matches:
            lines.append(f"  line {match.line_number}: {match.text}")
        lines.append("")

    if total_matches == 0:
        lines.append("No matching lines were found.")

    lines.extend(
        [
            "",
            "PER-FILE DURATIONS",
            "=" * 40,
        ]
    )
    threaded_lookup = {result.path: result for result in threaded_results}
    for sequential_result in sequential_results:
        threaded_result = threaded_lookup[sequential_result.path]
        lines.append(
            f"{sequential_result.path.name}: sequential={sequential_result.duration_seconds:.4f}s, "
            f"threaded={threaded_result.duration_seconds:.4f}s"
        )

    output_file.write_text("\n".join(lines) + "\n", encoding="utf-8")


def run_search(
    folder: Path,
    query: str,
    output_file: Path,
    workers: int | None = None,
    simulate_io_ms: int = 0,
) -> SearchRunSummary:
    files = collect_files(folder)
    if not files:
        raise FileNotFoundError(
            "No .log or .txt files were found. "
            "Use --create-sample-data to generate a demo dataset."
        )

    requested_workers = workers if workers is not None else default_worker_count()
    worker_count = max(1, min(requested_workers, len(files)))

    sequential_results, sequential_time = search_sequential(files, query, simulate_io_ms)
    threaded_results, threaded_time = search_with_thread_pool(
        files,
        query,
        worker_count,
        simulate_io_ms,
    )

    sequential_match_count = count_matches(sequential_results)
    threaded_match_count = count_matches(threaded_results)
    if sequential_match_count != threaded_match_count:
        raise RuntimeError(
            "Sequential and threaded search returned different results. "
            "This indicates a bug in the program."
        )

    write_report(
        output_file=output_file,
        folder=folder,
        query=query,
        workers=worker_count,
        sequential_results=sequential_results,
        threaded_results=threaded_results,
        sequential_time=sequential_time,
        threaded_time=threaded_time,
    )

    return SearchRunSummary(
        folder=folder,
        output_file=output_file,
        query=query,
        workers=worker_count,
        files_scanned=len(files),
        matches_found=threaded_match_count,
        sequential_time=sequential_time,
        threaded_time=threaded_time,
    )


def main() -> int:
    args = parse_args()
    folder = Path(args.folder)
    output_file = Path(args.output)
    query = resolve_query(args.query)

    if args.create_sample_data:
        create_sample_logs(folder, query, args.sample_files, args.lines_per_file)
        print(f"Sample files created in: {folder.resolve()}")

    try:
        summary = run_search(
            folder=folder,
            query=query,
            output_file=output_file,
            workers=args.workers,
            simulate_io_ms=args.simulate_io_ms,
        )
    except FileNotFoundError as error:
        print(error)
        return 1

    for line in build_summary_lines(summary):
        print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
