from __future__ import annotations

import threading
import tkinter as tk
from collections.abc import Callable
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from multithreaded_file_search import (
    SearchRunSummary,
    build_summary_lines,
    create_sample_logs,
    default_worker_count,
    run_search,
)


class FileSearchApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Multithreaded File Search")
        self.root.geometry("920x680")
        self.root.minsize(820, 620)

        self.running = False

        self.folder_var = tk.StringVar(value=str((Path.cwd() / "sample_logs").resolve()))
        self.query_var = tk.StringVar(value="ERROR")
        self.output_var = tk.StringVar(value=str((Path.cwd() / "search_results.txt").resolve()))
        self.workers_var = tk.StringVar(value=str(default_worker_count()))
        self.delay_var = tk.StringVar(value="15")
        self.sample_files_var = tk.StringVar(value="24")
        self.lines_per_file_var = tk.StringVar(value="1200")
        self.status_var = tk.StringVar(value="Ready. Choose a folder and search word.")

        self._build_ui()

    def _build_ui(self) -> None:
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(1, weight=1)

        style = ttk.Style()
        style.configure("Header.TLabel", font=("Segoe UI", 18, "bold"))
        style.configure("Muted.TLabel", font=("Segoe UI", 10))

        header = ttk.Frame(self.root, padding=18)
        header.grid(row=0, column=0, sticky="ew")
        header.columnconfigure(0, weight=1)

        ttk.Label(header, text="Multithreaded File Search", style="Header.TLabel").grid(
            row=0, column=0, sticky="w"
        )
        ttk.Label(
            header,
            text=(
                "Search .log and .txt files with a thread pool and compare "
                "sequential vs multithreaded performance."
            ),
            style="Muted.TLabel",
        ).grid(row=1, column=0, sticky="w", pady=(4, 0))

        content = ttk.Frame(self.root, padding=(18, 0, 18, 18))
        content.grid(row=1, column=0, sticky="nsew")
        content.columnconfigure(0, weight=1)
        content.rowconfigure(1, weight=1)

        controls = ttk.LabelFrame(content, text="Search Settings", padding=14)
        controls.grid(row=0, column=0, sticky="ew")
        controls.columnconfigure(1, weight=1)

        self._add_labeled_entry(
            controls,
            row=0,
            label="Folder",
            textvariable=self.folder_var,
            button_text="Browse...",
            button_command=self.choose_folder,
        )
        self._add_labeled_entry(
            controls,
            row=1,
            label="Search Word",
            textvariable=self.query_var,
        )
        self._add_labeled_entry(
            controls,
            row=2,
            label="Output File",
            textvariable=self.output_var,
            button_text="Save As...",
            button_command=self.choose_output_file,
        )
        self._add_labeled_entry(
            controls,
            row=3,
            label="Worker Threads",
            textvariable=self.workers_var,
        )
        self._add_labeled_entry(
            controls,
            row=4,
            label="Demo I/O Delay (ms)",
            textvariable=self.delay_var,
        )
        self._add_labeled_entry(
            controls,
            row=5,
            label="Sample Files",
            textvariable=self.sample_files_var,
        )
        self._add_labeled_entry(
            controls,
            row=6,
            label="Lines Per File",
            textvariable=self.lines_per_file_var,
        )

        actions = ttk.Frame(controls)
        actions.grid(row=7, column=0, columnspan=3, sticky="ew", pady=(14, 0))
        actions.columnconfigure(0, weight=1)
        actions.columnconfigure(1, weight=1)
        actions.columnconfigure(2, weight=1)

        self.create_button = ttk.Button(actions, text="Create Demo Files", command=self.create_demo_files)
        self.create_button.grid(row=0, column=0, sticky="ew", padx=(0, 8))

        self.search_button = ttk.Button(actions, text="Start Search", command=self.start_search)
        self.search_button.grid(row=0, column=1, sticky="ew", padx=4)

        self.open_report_button = ttk.Button(actions, text="Open Report Folder", command=self.open_report_folder)
        self.open_report_button.grid(row=0, column=2, sticky="ew", padx=(8, 0))

        results = ttk.LabelFrame(content, text="Results", padding=14)
        results.grid(row=1, column=0, sticky="nsew", pady=(14, 0))
        results.columnconfigure(0, weight=1)
        results.rowconfigure(1, weight=1)

        ttk.Label(results, textvariable=self.status_var).grid(row=0, column=0, sticky="w", pady=(0, 10))

        self.results_text = tk.Text(
            results,
            wrap="word",
            font=("Consolas", 10),
            bg="#f8fafc",
            fg="#102033",
            relief="flat",
            padx=12,
            pady=12,
        )
        self.results_text.grid(row=1, column=0, sticky="nsew")

        scrollbar = ttk.Scrollbar(results, orient="vertical", command=self.results_text.yview)
        scrollbar.grid(row=1, column=1, sticky="ns")
        self.results_text.configure(yscrollcommand=scrollbar.set)

        self._set_results_text(
            "This app searches files in separate threads.\n\n"
            "1. Choose a folder.\n"
            "2. Enter the word to search.\n"
            "3. Click 'Start Search'.\n\n"
            "Tip: keep Demo I/O Delay at 15 ms if you want the thread-pool speedup to be easy to show."
        )

    def _add_labeled_entry(
        self,
        parent: ttk.LabelFrame,
        row: int,
        label: str,
        textvariable: tk.StringVar,
        button_text: str | None = None,
        button_command: Callable[[], None] | None = None,
    ) -> None:
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", pady=6, padx=(0, 10))

        entry = ttk.Entry(parent, textvariable=textvariable)
        entry.grid(row=row, column=1, sticky="ew", pady=6)

        if button_text and button_command:
            ttk.Button(parent, text=button_text, command=button_command).grid(
                row=row,
                column=2,
                sticky="ew",
                padx=(10, 0),
                pady=6,
            )

    def _set_results_text(self, text: str) -> None:
        self.results_text.delete("1.0", tk.END)
        self.results_text.insert("1.0", text)

    def choose_folder(self) -> None:
        selected = filedialog.askdirectory(initialdir=self.folder_var.get() or str(Path.cwd()))
        if selected:
            self.folder_var.set(selected)

    def choose_output_file(self) -> None:
        selected = filedialog.asksaveasfilename(
            initialdir=str(Path(self.output_var.get()).parent),
            initialfile=Path(self.output_var.get()).name,
            defaultextension=".txt",
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")],
        )
        if selected:
            self.output_var.set(selected)

    def create_demo_files(self) -> None:
        try:
            folder = Path(self.folder_var.get().strip())
            query = self._read_required_text(self.query_var, "Search Word")
            sample_files = self._read_positive_int(self.sample_files_var, "Sample Files")
            lines_per_file = self._read_positive_int(self.lines_per_file_var, "Lines Per File")
        except ValueError as error:
            messagebox.showerror("Invalid Input", str(error))
            return

        create_sample_logs(folder, query, sample_files, lines_per_file)
        self.status_var.set(f"Created demo files in {folder.resolve()}")
        self._set_results_text(
            f"Demo files created successfully.\n\nFolder: {folder.resolve()}\n"
            f"Files created: {sample_files}\nLines per file: {lines_per_file}\nQuery inserted: {query}"
        )

    def start_search(self) -> None:
        if self.running:
            return

        try:
            folder = Path(self.folder_var.get().strip())
            query = self._read_required_text(self.query_var, "Search Word")
            output_file = Path(self.output_var.get().strip())
            workers = self._read_positive_int(self.workers_var, "Worker Threads")
            simulate_io_ms = self._read_non_negative_int(self.delay_var, "Demo I/O Delay")
        except ValueError as error:
            messagebox.showerror("Invalid Input", str(error))
            return

        self.running = True
        self.search_button.state(["disabled"])
        self.create_button.state(["disabled"])
        self.status_var.set("Searching files. Please wait...")
        self._set_results_text(
            "Search started.\n\n"
            f"Folder: {folder}\n"
            f"Search word: {query}\n"
            f"Worker threads: {workers}\n"
            f"Demo I/O delay: {simulate_io_ms} ms"
        )

        worker = threading.Thread(
            target=self._run_search_worker,
            args=(folder, query, output_file, workers, simulate_io_ms),
            daemon=True,
        )
        worker.start()

    def _run_search_worker(
        self,
        folder: Path,
        query: str,
        output_file: Path,
        workers: int,
        simulate_io_ms: int,
    ) -> None:
        try:
            summary = run_search(
                folder=folder,
                query=query,
                output_file=output_file,
                workers=workers,
                simulate_io_ms=simulate_io_ms,
            )
        except Exception as error:
            self.root.after(0, self._finish_with_error, str(error))
            return

        self.root.after(0, self._finish_with_success, summary)

    def _finish_with_success(self, summary: SearchRunSummary) -> None:
        self.running = False
        self.search_button.state(["!disabled"])
        self.create_button.state(["!disabled"])
        self.status_var.set("Search finished successfully.")

        summary_text = "\n".join(build_summary_lines(summary))
        preview = self._read_report_preview(summary.output_file)
        self._set_results_text(f"{summary_text}\n\nReport preview:\n{'-' * 40}\n{preview}")

    def _finish_with_error(self, error_message: str) -> None:
        self.running = False
        self.search_button.state(["!disabled"])
        self.create_button.state(["!disabled"])
        self.status_var.set("Search failed.")
        self._set_results_text(f"Search failed.\n\n{error_message}")
        messagebox.showerror("Search Failed", error_message)

    def _read_report_preview(self, output_file: Path) -> str:
        try:
            lines = output_file.read_text(encoding="utf-8").splitlines()
        except OSError:
            return "Could not read the generated report."

        preview_lines = lines[:18]
        if len(lines) > len(preview_lines):
            preview_lines.append("...")
        return "\n".join(preview_lines)

    def _read_required_text(self, variable: tk.StringVar, field_name: str) -> str:
        value = variable.get().strip()
        if not value:
            raise ValueError(f"{field_name} cannot be empty.")
        return value

    def _read_positive_int(self, variable: tk.StringVar, field_name: str) -> int:
        value = self._read_non_negative_int(variable, field_name)
        if value <= 0:
            raise ValueError(f"{field_name} must be greater than 0.")
        return value

    def _read_non_negative_int(self, variable: tk.StringVar, field_name: str) -> int:
        raw_value = variable.get().strip()
        try:
            value = int(raw_value)
        except ValueError as error:
            raise ValueError(f"{field_name} must be a whole number.") from error

        if value < 0:
            raise ValueError(f"{field_name} cannot be negative.")
        return value

    def open_report_folder(self) -> None:
        output_path = Path(self.output_var.get().strip())
        target_folder = output_path.parent if output_path.parent.exists() else Path.cwd()
        try:
            import os

            os.startfile(target_folder)
        except OSError as error:
            messagebox.showerror("Open Folder Failed", str(error))


def main() -> None:
    root = tk.Tk()
    app = FileSearchApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
