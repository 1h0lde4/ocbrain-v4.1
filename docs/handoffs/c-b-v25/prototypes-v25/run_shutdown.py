import subprocess, sys, time
for name, exe in (("3.12", "/home/claude/venv312/bin/python"), ("3.11", "/home/claude/venv311/bin/python")):
    for mode in ("hang", "runner", "late", "report"):
        t0 = time.monotonic()
        try:
            p = subprocess.run([exe, "shutdown_probe.py", mode], capture_output=True, text=True, timeout=4)
            res = f"exit code {p.returncode} after {time.monotonic()-t0:.2f} s"; out = p.stdout.strip()
        except subprocess.TimeoutExpired as e:
            res = "HUNG: killed after the 4 s hard timeout"; out = (e.stdout or b"").decode() if isinstance(e.stdout, bytes) else (e.stdout or "")
        print(f"python {name} mode={mode:<7} -> {res}")
        for ln in out.strip().splitlines(): print("      |", ln)
