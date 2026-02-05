# procwatch

Process monitor CLI - list, filter, watch, and manage processes.

## Installation

```bash
pip install procwatch
```

## Usage

### List Processes

```bash
# List top processes by CPU
procwatch list

# Sort by memory
procwatch list --sort mem

# Filter by name
procwatch list --filter python

# Filter by user
procwatch list --user root

# Show all (no limit)
procwatch list --all

# JSON output
procwatch list --json
```

### Watch a Process

```bash
# Watch a specific PID
procwatch watch 12345

# Custom interval
procwatch watch 12345 --interval 0.5

# Single snapshot as JSON
procwatch watch 12345 --json
```

### Process Tree

```bash
# Full process tree
procwatch tree

# Tree from specific PID
procwatch tree 12345

# JSON output
procwatch tree --json
```

### Live Monitor (like top)

```bash
# Live monitor
procwatch top

# Custom interval and limit
procwatch top --interval 1 --limit 20
```

### Kill Processes

```bash
# Kill by PID
procwatch kill 12345

# Kill by name pattern
procwatch kill python

# Force kill (SIGKILL)
procwatch kill python --force

# Skip confirmation
procwatch kill 12345 --yes

# JSON output (no prompts)
procwatch kill python --json
```

### Process Info

```bash
# Detailed info about a process
procwatch info 12345

# JSON output
procwatch info 12345 --json
```

## For AI Agents

See [SKILL.md](SKILL.md) for agent-optimized documentation.

## License

MIT
