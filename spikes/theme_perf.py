"""Dev helper: start-up time, idle CPU and style-switch time per style (D-063).

Run: .venv\\Scripts\\python spikes\\theme_perf.py [seconds] [style ...]
For each style, starts ``python -m wisp --test-mode --fresh --theme <style>`` (made-up data,
nothing real: wisp/testmode), times launch → "Startup ready" in its log, waits 10 s, then
measures the CPU time of the process tree over the window (as spikes/idle_cpu.py does) with the
island and the test-controls window showing. Prints a Markdown table. The windows are Wisp's own;
it stops each copy when done.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from idle_cpu import PROCESS_QUERY_LIMITED_INFORMATION, _kernel32, cpu_seconds, process_tree

from wisp.settings import STYLES
from wisp.testmode import DATA_DIR

PROCESS_TERMINATE = 0x0001
SYNCHRONIZE = 0x00100000


def _kill_tree(root: int) -> None:
    """Terminate the venv launcher and its real pythonw child, waiting for handles to close."""
    pids = process_tree(root)
    handles = []
    for pid in reversed(pids):
        handle = _kernel32.OpenProcess(PROCESS_TERMINATE | SYNCHRONIZE, False, pid)
        if handle:
            _kernel32.TerminateProcess(handle, 0)
            handles.append(handle)
    for handle in handles:
        _kernel32.WaitForSingleObject(handle, 5000)
        _kernel32.CloseHandle(handle)


def measure(style: str, window: float) -> tuple[float, float, float]:
    log = DATA_DIR / "logs" / "wisp.log"
    log.unlink(missing_ok=True)  # don't match a previous run before --fresh wipes the folder
    pythonw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    started = time.monotonic()
    proc = subprocess.Popen([pythonw if os.path.exists(pythonw) else sys.executable, "-m", "wisp",
                             "--test-mode", "--fresh", "--theme", style])
    try:
        ready = None
        while time.monotonic() - started < 60:
            if log.exists() and "Startup ready" in log.read_text(encoding="utf-8",
                                                                 errors="replace"):
                ready = time.monotonic() - started
                break
            time.sleep(0.05)
        if ready is None:
            raise SystemExit(f"{style}: no 'Startup ready' line within 60 s")
        time.sleep(10)
        handles = [_kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
                   for pid in process_tree(proc.pid)]
        handles = [h for h in handles if h]
        start_cpu, start = sum(map(cpu_seconds, handles)), time.monotonic()
        time.sleep(window)
        used = sum(map(cpu_seconds, handles)) - start_cpu
        elapsed = time.monotonic() - start
        for handle in handles:
            _kernel32.CloseHandle(handle)
        text = log.read_text(encoding="utf-8", errors="replace")
        applied = [float(m) for m in re.findall(r"Style \S+ .*applied in (\d+) ms", text)]
        return ready * 1000, 100 * used / elapsed, max(applied, default=0.0)
    finally:
        _kill_tree(proc.pid)
        proc.wait(10)


def main() -> None:
    numbers = [a for a in sys.argv[1:] if re.fullmatch(r"[\d.]+", a)]
    window = float(numbers[0]) if numbers else 30.0
    styles = [a for a in sys.argv[1:] if a in STYLES] or STYLES
    print("| Style | Start-up (launch → ready) | Idle CPU (% of one core) | Slowest style apply |")
    print("|---|---|---|---|")
    for style in styles:
        startup, cpu, apply_ms = measure(style, window)
        print(f"| {style} | {startup:.0f} ms | {cpu:.2f} % | {apply_ms:.0f} ms |", flush=True)


if __name__ == "__main__":
    main()
