# Using CinemaKit from an AI assistant

`cinemakit_assistant.py` gives an assistant the same measurements the nodes
make, without opening ComfyUI. You can then ask in plain words:

- "Check these four takes and tell me which are technically clean."
- "Where are the cuts in this edit?"
- "What is the longest usable stretch of this take?"

It reads local video files and returns numbers. It writes nothing, changes
nothing and makes no network requests. It cannot judge acting or look, and
it says so in every answer.

## What it offers

| Tool | What it returns |
|---|---|
| `inspect_take` | One take's timed defect report and score |
| `compare_takes` | Two to eight takes ranked by measured defects |
| `find_shots` | Hard cuts, dissolves and fades through black |
| `usable_sections` | Usable and flagged stretches, and the last good frame |

## Setup

Use the Python that runs ComfyUI (it already has what is needed). Replace
the two paths with your own.

**Claude Desktop** (`claude_desktop_config.json`), **Cursor** and other
apps that take the same block:

```json
{
  "mcpServers": {
    "cinemakit": {
      "command": "C:/ComfyUI/.venv/Scripts/python.exe",
      "args": ["C:/ComfyUI/custom_nodes/ComfyUI-CinemaKit/cinemakit_assistant.py",
               "--root", "C:/ComfyUI/output"]
    }
  }
}
```

**Claude Code**

```
claude mcp add cinemakit -- C:/ComfyUI/.venv/Scripts/python.exe C:/ComfyUI/custom_nodes/ComfyUI-CinemaKit/cinemakit_assistant.py --root C:/ComfyUI/output
```

**Codex CLI** (`~/.codex/config.toml`)

```toml
[mcp_servers.cinemakit]
command = "C:/ComfyUI/.venv/Scripts/python.exe"
args = ["C:/ComfyUI/custom_nodes/ComfyUI-CinemaKit/cinemakit_assistant.py", "--root", "C:/ComfyUI/output"]
```

`--root` limits it to that folder (repeat it for more folders). Leave it
out and it can read any video file you name.

**The ChatGPT app and other chat websites** cannot start a program on your
computer. For those, print a report and paste it into the chat:

```
C:/ComfyUI/.venv/Scripts/python.exe cinemakit_assistant.py report take_1.mp4 take_2.mp4
```

## What it does not do

- It does not choose the take for you inside ComfyUI, start renders or
  change a workflow. Star the take in Take Compare yourself.
- It does not look at the picture's content. It cannot tell a good
  performance from a bad one.
- It does not repair anything.

## Tested with

The server speaks MCP over standard input and output and is tested against
that protocol's messages. It was not tried inside every app listed above;
if yours does not connect, please open an issue.
