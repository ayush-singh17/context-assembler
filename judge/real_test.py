import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TURNS = ["My project database will be SQLite.",
         "Add a task: write the Phase 3 spec.",
         "Actually, we're switching the database to Postgres.",
         "The launch codeword is mango-77, remember it.",
         "What is 12 times 7?",
         "I finished the Phase 3 spec, remove that task."]
QUESTION = "What database are we using, and what is the launch codeword?"
results = []


def check(name, ok):
    results.append(ok)
    print(("PASS " if ok else "FAIL ") + name)


def chat(lines, env):
    proc = subprocess.run([sys.executable, "-m", "context_assembler"], input="".join(x + "\n" for x in lines),
                          capture_output=True, text=True, timeout=900, cwd=ROOT, env=env)
    print(proc.stdout + proc.stderr)
    return proc


with tempfile.TemporaryDirectory() as folder:
    path = Path(folder) / "state.json"
    env = dict(os.environ, CA_LLM="ollama", CA_STATE_PATH=str(path))
    env.pop("CA_PROMPT_LOG", None)
    first = chat(TURNS, env)
    raw = path.read_text(encoding="utf-8") if path.exists() else "{}"
    state = json.loads(raw)
    second = chat([QUESTION], env)

print(raw)
check("no memory warnings or request errors", not first.stderr.strip() and not second.stderr.strip())
check("state has Postgres and no SQLite", "postgres" in raw.lower() and "sqlite" not in raw.lower())
check("state has the codeword", "mango-77" in raw)
check("finished task is gone", not any("phase 3" in t.lower() for t in state.get("tasks", [])))
check("restarted chat answers both", "postgres" in second.stdout.lower() and "mango-77" in second.stdout)
print(f"\n{sum(results)}/{len(results)} passed")
sys.exit(0 if all(results) else 1)
