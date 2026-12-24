# GlassAgent · A Glass-Box Coding Agent

> **A coding agent you can actually read. ~1,200 lines of Python, zero third-party dependencies, six files that explain the whole mechanism.**

Production AI coding agents are hundreds of thousands of lines long. GlassAgent goes the other way: it is built to be read in one afternoon, run locally, and modified freely.

- **Zero-config verification**: a built-in offline scripted model runs the full "read → edit → test" loop with no API key and no network.
- **One file, one idea**: six small modules, all annotated in Chinese (with an English README and docs to come).
- **Real execution**: actual tool calls, unified diffs, unit tests, command allow-list, and JSONL event traces.
- **Original implementation**: designed from first principles using only the Python standard library.

## Quick start

Requires Python 3.10+, no packages to install. First enter the extracted `glass-agent` directory (the one containing `glassagent/` and `README.md`), then run:

```bash
python3 -m glassagent demo
```

> **On Windows, replace every `python3` below with `python`**: the official Windows installer only ships `python.exe`, while `python3` hits the Microsoft Store stub and fails with "Python was not found". If you see `No module named glassagent`, you are not in the project root directory.

The agent works on an isolated copy of `examples/sample_project`: it finds a `ZeroDivisionError` in `average([])`, applies a minimal edit, adds two unit tests, runs `python3 -m unittest discover -v`, and confirms all 3 tests pass. The original example is never modified.

```bash
pip install -e .
glass-agent demo --out /tmp/my-demo --keep --trace /tmp/trace.jsonl
glass-agent replay /tmp/trace.jsonl
```

## The six building blocks

| # | Concept | File |
|---|---|---|
| 1 | Tool Contract | `glassagent/schema.py` |
| 2 | Workspace Fence | `glassagent/sandbox.py` |
| 3 | Context Assembler | `glassagent/context.py` |
| 4 | Event Ledger | `glassagent/trace.py` |
| 5 | Model Backend | `glassagent/model.py` |
| 6 | Agent Loop | `glassagent/agent.py` |

## Using a real model

Set any OpenAI-compatible endpoint (DeepSeek, Qwen, Kimi, OpenAI, local Ollama, etc.):

```bash
export OPENAI_API_KEY="your-key"
export OPENAI_BASE_URL="https://api.openai.com/v1"
export GLASS_MODEL="gpt-4o-mini"

python3 -m glassagent run "Fix average([]) in calculator.py and add a test" \
    --workspace /path/to/your/project --trace /tmp/run.jsonl
```

Use `--script script.json` to drive the agent offline with a custom sequence of tool calls.

## Tests

```bash
python3 -m compileall -q glassagent tests
python3 -m unittest discover -s tests -v
python3 -m glassagent demo
```

32 automated tests cover path traversal and symlink escape, command allow-list, schema validation, history trimming, HTTP protocol parsing, budget limits, and CLI end-to-end flows. CI runs on Python 3.10, 3.11, and 3.12.

## Safety note

This is an **educational project**, not a production sandbox. The path fence and command allow-list prevent common mistakes, but real isolation requires a container or VM.

## License

MIT — see [LICENSE](LICENSE).
