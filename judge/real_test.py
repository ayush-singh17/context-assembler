import json
import os
import re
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
    env["CA_NOTES_DIR"] = str(Path(folder) / "notes")
    notes = Path(folder) / "notes"
    notes.mkdir()
    for number, topic in enumerate(["Team lunch ideas", "Old logo feedback", "Holiday calendar", "Reading list",
                                    "Meeting etiquette", "Keyboard shortcuts", "Office plants"]):
        (notes / f"note{number}.md").write_text(f"# {topic}\n\nNothing about servers here.\n", encoding="utf-8")
    (notes / "deploy.md").write_text("# Deployment and server settings\n\nThe staging server listens on port 7431.\n",
                                     encoding="utf-8")
    early = chat(TURNS[:2], env)
    added = path.exists() and "phase 3" in path.read_text(encoding="utf-8").lower()
    first = chat(TURNS[2:], env)
    first.stderr += early.stderr
    raw = path.read_text(encoding="utf-8") if path.exists() else "{}"
    state = json.loads(raw)
    second = chat([QUESTION], env)
    third = chat(["What port does the staging server use?"], env)

print(raw)
with tempfile.TemporaryDirectory() as folder:
    path = Path(folder) / "state.json"
    big = {"decisions": {"database": "Postgres"}, "facts": {f"item_{i}": "old meeting detail " * 3 for i in range(300)}}
    path.write_text(json.dumps(big), encoding="utf-8")
    env = dict(os.environ, CA_LLM="ollama", CA_STATE_PATH=str(path), CA_NOTES_DIR=str(Path(folder) / "none"),
               CA_INSPECT_PATH=str(Path(folder) / "last_prompt.xml"))
    env.pop("CA_PROMPT_LOG", None)
    crowded = chat(["What database are we using?", "/inspect"], env)
check("still answers correctly with 300 distracting facts",
      "postgres" in crowded.stdout.lower() and "total" in crowded.stdout.lower())
replies = early.stdout + first.stdout
check("updates get a short Understood", replies.count("Understood.") >= 4)
check("ordinary questions are still answered", "84" in replies)
check("no tool syntax leaks into replies", "read_note" not in replies)
claims = re.findall(r"(?i)\bi(?:'ve| have)\b|\bhas been\b|\btask (?:added|removed|completed)\b", early.stdout + first.stdout)
check("no reply claims to have done something", not claims)
check("the task was added before it was removed", added)
check("finds the answer in the right note", "7431" in third.stdout and not third.stderr.strip())
check("no memory warnings or request errors", not first.stderr.strip() and not second.stderr.strip())
check("state has Postgres and no SQLite", "postgres" in raw.lower() and "sqlite" not in raw.lower())
check("state has the codeword", "mango-77" in raw)
check("finished task is gone", not any("phase 3" in t.lower() for t in state.get("tasks", [])))
check("restarted chat answers both", "postgres" in second.stdout.lower() and "mango-77" in second.stdout)
print(f"\n{sum(results)}/{len(results)} passed")
sys.exit(0 if all(results) else 1)
