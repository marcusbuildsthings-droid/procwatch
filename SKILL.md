# procwatch - Process Monitor CLI

Monitor, filter, watch, and manage processes from the command line.

## Prerequisites

```bash
pip install procwatch
```

## Quick Reference

| Task | Command |
|------|---------|
| List by CPU | `procwatch list` |
| List by memory | `procwatch list --sort mem` |
| Filter by name | `procwatch list --filter python` |
| Watch PID | `procwatch watch 12345` |
| Process tree | `procwatch tree` |
| Tree from PID | `procwatch tree 12345` |
| Live monitor | `procwatch top` |
| Kill by PID | `procwatch kill 12345 -y` |
| Kill by name | `procwatch kill python -y` |
| Force kill | `procwatch kill python -9 -y` |
| Process info | `procwatch info 12345` |

## Commands

### list - List Processes

```bash
procwatch list [OPTIONS]

Options:
  --sort, -s    Sort by: pid, name, cpu, mem, time (default: cpu)
  --filter, -f  Filter by process name (case-insensitive)
  --user, -u    Filter by username
  --limit, -n   Number to show (default: 25)
  --all, -a     Show all (no limit)
  --json        JSON output
```

### watch - Watch a Process

```bash
procwatch watch PID [OPTIONS]

Options:
  --interval, -i  Update interval in seconds (default: 1.0)
  --json          Single snapshot as JSON (non-interactive)
```

### tree - Process Tree

```bash
procwatch tree [PID] [OPTIONS]

Options:
  --json  JSON output

# Full tree
procwatch tree

# Tree from specific process
procwatch tree 12345
```

### top - Live Monitor

```bash
procwatch top [OPTIONS]

Options:
  --interval, -i  Update interval (default: 2.0)
  --limit, -n     Processes to show (default: 15)
```

### kill - Kill Processes

```bash
procwatch kill TARGET [OPTIONS]

TARGET: PID (number) or name pattern (string)

Options:
  --signal, -s  Signal number (default: 15/SIGTERM)
  --force, -9   SIGKILL (force kill)
  --yes, -y     Skip confirmation
  --json        JSON output (no prompts)
```

### info - Detailed Process Info

```bash
procwatch info PID [OPTIONS]

Options:
  --json  JSON output
```

## JSON Output Examples

### List Processes

```bash
procwatch list --limit 3 --json
```

```json
[
  {
    "pid": 1234,
    "name": "python",
    "status": "running",
    "username": "ape",
    "cpu_percent": 45.2,
    "memory_percent": 2.3,
    "memory_mb": 180.5,
    "create_time": 1738699200.0,
    "ppid": 1,
    "cmdline": ["python", "script.py"]
  }
]
```

### Kill Result

```bash
procwatch kill python --json
```

```json
{
  "success": true,
  "results": [
    {"pid": 1234, "name": "python", "killed": true},
    {"pid": 5678, "name": "python3", "killed": true}
  ]
}
```

### Process Info

```bash
procwatch info 1234 --json
```

```json
{
  "pid": 1234,
  "name": "python",
  "status": "running",
  "username": "ape",
  "create_time": 1738699200.0,
  "cpu_percent": 12.5,
  "memory_percent": 2.3,
  "memory_rss_mb": 180.5,
  "memory_vms_mb": 420.1,
  "ppid": 1,
  "num_threads": 4,
  "nice": 0,
  "exe": "/usr/bin/python3",
  "cwd": "/home/ape/project",
  "cmdline": ["python", "script.py"],
  "open_files": 12,
  "connections": 3
}
```

## Common Patterns

### Find and Kill Hung Process

```bash
# Find it
procwatch list --filter stuck_app --json | jq '.[0].pid'

# Kill it
procwatch kill stuck_app -9 -y
```

### Monitor Resource Hog

```bash
# Find high CPU process
PID=$(procwatch list --sort cpu --limit 1 --json | jq '.[0].pid')

# Watch it
procwatch watch $PID
```

### Check if Process Running

```bash
procwatch list --filter myapp --json | jq 'length > 0'
```

### Get All Python Processes

```bash
procwatch list --filter python --all --json
```

## Exit Codes

- `0`: Success
- `1`: Error (process not found, permission denied, etc.)

## Notes

- Requires `psutil` (installed automatically)
- Some operations require appropriate permissions
- CPU percentages need brief sampling time (~0.1s)
- Works on macOS, Linux, and Windows
