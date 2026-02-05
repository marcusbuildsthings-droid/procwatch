#!/usr/bin/env python3
"""procwatch - Process monitor CLI."""

import json
import os
import signal
import sys
import time
from collections import defaultdict
from typing import Any, Dict, List, Optional

import click
import psutil


def get_process_info(proc: psutil.Process, include_cmd: bool = True) -> Optional[Dict[str, Any]]:
    """Get process info dict, returns None if process no longer exists."""
    try:
        with proc.oneshot():
            info = {
                "pid": proc.pid,
                "name": proc.name(),
                "status": proc.status(),
                "username": proc.username(),
                "cpu_percent": proc.cpu_percent(),
                "memory_percent": round(proc.memory_percent(), 2),
                "memory_mb": round(proc.memory_info().rss / 1024 / 1024, 1),
                "create_time": proc.create_time(),
                "ppid": proc.ppid(),
            }
            if include_cmd:
                try:
                    info["cmdline"] = proc.cmdline()
                except (psutil.AccessDenied, psutil.ZombieProcess):
                    info["cmdline"] = []
            return info
    except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
        return None


def format_time(timestamp: float) -> str:
    """Format timestamp as relative time."""
    elapsed = time.time() - timestamp
    if elapsed < 60:
        return f"{int(elapsed)}s"
    elif elapsed < 3600:
        return f"{int(elapsed / 60)}m"
    elif elapsed < 86400:
        return f"{int(elapsed / 3600)}h"
    else:
        return f"{int(elapsed / 86400)}d"


def truncate(s: str, max_len: int) -> str:
    """Truncate string with ellipsis."""
    return s[:max_len-1] + "…" if len(s) > max_len else s


@click.group()
@click.version_option()
def main():
    """Process monitor CLI - list, filter, watch, and manage processes."""
    pass


@main.command()
@click.option("--sort", "-s", type=click.Choice(["pid", "name", "cpu", "mem", "time"]),
              default="cpu", help="Sort by field (default: cpu)")
@click.option("--filter", "-f", "name_filter", help="Filter by process name (case-insensitive)")
@click.option("--user", "-u", help="Filter by username")
@click.option("--limit", "-n", type=int, default=25, help="Number of processes to show (default: 25)")
@click.option("--all", "-a", "show_all", is_flag=True, help="Show all processes (no limit)")
@click.option("--json", "as_json", is_flag=True, help="Output as JSON")
def list(sort: str, name_filter: Optional[str], user: Optional[str], 
         limit: int, show_all: bool, as_json: bool):
    """List processes with sorting and filtering."""
    # First pass to get CPU percentages
    procs = []
    for proc in psutil.process_iter():
        try:
            proc.cpu_percent()  # Initialize CPU measurement
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    
    # Brief sleep for CPU measurement
    time.sleep(0.1)
    
    # Second pass to collect info
    for proc in psutil.process_iter():
        info = get_process_info(proc)
        if info is None:
            continue
        
        # Apply filters
        if name_filter and name_filter.lower() not in info["name"].lower():
            continue
        if user and user != info["username"]:
            continue
        
        procs.append(info)
    
    # Sort
    sort_keys = {
        "pid": lambda x: x["pid"],
        "name": lambda x: x["name"].lower(),
        "cpu": lambda x: x["cpu_percent"],
        "mem": lambda x: x["memory_percent"],
        "time": lambda x: x["create_time"],
    }
    procs.sort(key=sort_keys[sort], reverse=(sort in ["cpu", "mem"]))
    
    # Limit
    if not show_all and limit:
        procs = procs[:limit]
    
    if as_json:
        click.echo(json.dumps(procs, indent=2))
        return
    
    # Table output
    if not procs:
        click.echo("No processes found matching criteria.")
        return
    
    click.echo(f"{'PID':>7}  {'USER':<12}  {'CPU%':>5}  {'MEM%':>5}  {'MEM':>7}  {'TIME':>5}  NAME")
    click.echo("-" * 70)
    for p in procs:
        click.echo(
            f"{p['pid']:>7}  {truncate(p['username'], 12):<12}  "
            f"{p['cpu_percent']:>5.1f}  {p['memory_percent']:>5.1f}  "
            f"{p['memory_mb']:>6.1f}M  {format_time(p['create_time']):>5}  "
            f"{truncate(p['name'], 30)}"
        )


@main.command()
@click.argument("pid", type=int)
@click.option("--interval", "-i", type=float, default=1.0, help="Update interval in seconds")
@click.option("--json", "as_json", is_flag=True, help="Output as JSON (single snapshot)")
def watch(pid: int, interval: float, as_json: bool):
    """Watch a specific process by PID."""
    try:
        proc = psutil.Process(pid)
    except psutil.NoSuchProcess:
        click.echo(f"Error: No process with PID {pid}", err=True)
        sys.exit(1)
    
    if as_json:
        info = get_process_info(proc)
        if info:
            click.echo(json.dumps(info, indent=2))
        else:
            click.echo(json.dumps({"error": "Process not found"}))
        return
    
    try:
        while True:
            info = get_process_info(proc)
            if info is None:
                click.echo(f"\nProcess {pid} has terminated.")
                break
            
            # Clear screen and show info
            click.clear()
            click.echo(f"Watching PID {pid} - Press Ctrl+C to stop\n")
            click.echo(f"Name:       {info['name']}")
            click.echo(f"Status:     {info['status']}")
            click.echo(f"User:       {info['username']}")
            click.echo(f"CPU:        {info['cpu_percent']:.1f}%")
            click.echo(f"Memory:     {info['memory_percent']:.1f}% ({info['memory_mb']:.1f} MB)")
            click.echo(f"Running:    {format_time(info['create_time'])}")
            click.echo(f"Parent PID: {info['ppid']}")
            if info.get("cmdline"):
                cmd = " ".join(info["cmdline"])
                click.echo(f"\nCommand:\n  {truncate(cmd, 100)}")
            
            time.sleep(interval)
    except KeyboardInterrupt:
        click.echo("\nStopped watching.")


@main.command()
@click.argument("pid", type=int, required=False)
@click.option("--json", "as_json", is_flag=True, help="Output as JSON")
def tree(pid: Optional[int], as_json: bool):
    """Show process tree (from specific PID or full tree)."""
    # Build parent->children map
    children_map = defaultdict(list)
    proc_info = {}
    
    for proc in psutil.process_iter():
        info = get_process_info(proc, include_cmd=False)
        if info:
            proc_info[info["pid"]] = info
            children_map[info["ppid"]].append(info["pid"])
    
    def build_tree(p: int, depth: int = 0) -> List[Dict]:
        """Build tree structure recursively."""
        result = []
        if p in proc_info:
            node = {**proc_info[p], "depth": depth, "children": []}
            for child_pid in sorted(children_map.get(p, [])):
                node["children"].extend(build_tree(child_pid, depth + 1))
            result.append(node)
        else:
            # Process not found, but might have children (kernel threads, etc.)
            for child_pid in sorted(children_map.get(p, [])):
                result.extend(build_tree(child_pid, depth))
        return result
    
    def print_tree(nodes: List[Dict], prefix: str = ""):
        """Print tree with ASCII art."""
        for i, node in enumerate(nodes):
            is_last = i == len(nodes) - 1
            connector = "└── " if is_last else "├── "
            click.echo(f"{prefix}{connector}{node['pid']} {node['name']}")
            
            child_prefix = prefix + ("    " if is_last else "│   ")
            # Get children from our map
            child_nodes = [build_tree(c)[0] for c in children_map.get(node["pid"], []) 
                          if c in proc_info]
            if child_nodes:
                print_tree(child_nodes, child_prefix)
    
    if pid:
        if pid not in proc_info:
            click.echo(f"Error: No process with PID {pid}", err=True)
            sys.exit(1)
        tree_data = build_tree(pid)
    else:
        # Start from init (PID 1) or common roots
        roots = [p for p, info in proc_info.items() if info["ppid"] == 0 or info["ppid"] not in proc_info]
        tree_data = []
        for root in sorted(roots):
            tree_data.extend(build_tree(root))
    
    if as_json:
        click.echo(json.dumps(tree_data, indent=2))
        return
    
    print_tree(tree_data)


@main.command()
@click.option("--interval", "-i", type=float, default=2.0, help="Update interval in seconds")
@click.option("--limit", "-n", type=int, default=15, help="Number of processes to show")
def top(interval: float, limit: int):
    """Live process monitor (like top)."""
    # Initialize CPU measurements
    for proc in psutil.process_iter():
        try:
            proc.cpu_percent()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    
    try:
        while True:
            time.sleep(interval)
            
            # Collect and sort by CPU
            procs = []
            for proc in psutil.process_iter():
                info = get_process_info(proc, include_cmd=False)
                if info:
                    procs.append(info)
            
            procs.sort(key=lambda x: x["cpu_percent"], reverse=True)
            procs = procs[:limit]
            
            # System stats
            cpu_pct = psutil.cpu_percent()
            mem = psutil.virtual_memory()
            
            click.clear()
            click.echo(f"CPU: {cpu_pct:5.1f}%    Memory: {mem.percent:5.1f}% ({mem.used / 1024**3:.1f}GB / {mem.total / 1024**3:.1f}GB)")
            click.echo(f"Processes: {len(list(psutil.process_iter()))}    Press Ctrl+C to stop\n")
            
            click.echo(f"{'PID':>7}  {'USER':<10}  {'CPU%':>5}  {'MEM%':>5}  {'MEM':>7}  NAME")
            click.echo("-" * 60)
            for p in procs:
                click.echo(
                    f"{p['pid']:>7}  {truncate(p['username'], 10):<10}  "
                    f"{p['cpu_percent']:>5.1f}  {p['memory_percent']:>5.1f}  "
                    f"{p['memory_mb']:>6.1f}M  {truncate(p['name'], 25)}"
                )
    except KeyboardInterrupt:
        click.echo("\nStopped.")


@main.command()
@click.argument("target")
@click.option("--signal", "-s", type=int, default=15, help="Signal to send (default: 15/SIGTERM)")
@click.option("--force", "-9", "force", is_flag=True, help="Force kill (SIGKILL)")
@click.option("--yes", "-y", is_flag=True, help="Skip confirmation")
@click.option("--json", "as_json", is_flag=True, help="Output as JSON")
def kill(target: str, signal_num: int, force: bool, yes: bool, as_json: bool):
    """Kill processes by PID or name pattern.
    
    TARGET can be a PID (number) or a name pattern (matched case-insensitive).
    """
    if force:
        signal_num = 9
    
    # Determine if target is PID or name
    try:
        target_pid = int(target)
        is_pid = True
    except ValueError:
        target_pid = None
        is_pid = False
    
    # Find matching processes
    matches = []
    for proc in psutil.process_iter():
        info = get_process_info(proc, include_cmd=False)
        if info is None:
            continue
        
        if is_pid:
            if info["pid"] == target_pid:
                matches.append(info)
        else:
            if target.lower() in info["name"].lower():
                matches.append(info)
    
    if not matches:
        result = {"success": False, "error": f"No processes found matching '{target}'"}
        if as_json:
            click.echo(json.dumps(result))
        else:
            click.echo(f"No processes found matching '{target}'", err=True)
        sys.exit(1)
    
    if as_json:
        # In JSON mode, just kill without prompting
        results = []
        for p in matches:
            try:
                os.kill(p["pid"], signal_num)
                results.append({"pid": p["pid"], "name": p["name"], "killed": True})
            except ProcessLookupError:
                results.append({"pid": p["pid"], "name": p["name"], "killed": False, "error": "Process not found"})
            except PermissionError:
                results.append({"pid": p["pid"], "name": p["name"], "killed": False, "error": "Permission denied"})
        click.echo(json.dumps({"success": True, "results": results}))
        return
    
    # Interactive mode
    click.echo(f"Found {len(matches)} process(es) matching '{target}':\n")
    for p in matches:
        click.echo(f"  PID {p['pid']:>7}: {p['name']} (user: {p['username']})")
    
    if not yes:
        sig_name = "SIGKILL" if signal_num == 9 else f"signal {signal_num}"
        if not click.confirm(f"\nSend {sig_name} to {len(matches)} process(es)?"):
            click.echo("Cancelled.")
            return
    
    # Kill them
    for p in matches:
        try:
            os.kill(p["pid"], signal_num)
            click.echo(f"Killed PID {p['pid']} ({p['name']})")
        except ProcessLookupError:
            click.echo(f"PID {p['pid']} already terminated")
        except PermissionError:
            click.echo(f"Permission denied for PID {p['pid']}", err=True)


@main.command()
@click.argument("pid", type=int)
@click.option("--json", "as_json", is_flag=True, help="Output as JSON")
def info(pid: int, as_json: bool):
    """Show detailed info about a process."""
    try:
        proc = psutil.Process(pid)
    except psutil.NoSuchProcess:
        if as_json:
            click.echo(json.dumps({"error": f"No process with PID {pid}"}))
        else:
            click.echo(f"Error: No process with PID {pid}", err=True)
        sys.exit(1)
    
    try:
        with proc.oneshot():
            info = {
                "pid": proc.pid,
                "name": proc.name(),
                "status": proc.status(),
                "username": proc.username(),
                "create_time": proc.create_time(),
                "cpu_percent": proc.cpu_percent(),
                "memory_percent": round(proc.memory_percent(), 2),
                "memory_rss_mb": round(proc.memory_info().rss / 1024 / 1024, 1),
                "memory_vms_mb": round(proc.memory_info().vms / 1024 / 1024, 1),
                "ppid": proc.ppid(),
                "num_threads": proc.num_threads(),
                "nice": proc.nice(),
            }
            try:
                info["cmdline"] = proc.cmdline()
                info["exe"] = proc.exe()
                info["cwd"] = proc.cwd()
            except (psutil.AccessDenied, psutil.ZombieProcess):
                pass
            try:
                info["open_files"] = len(proc.open_files())
                info["connections"] = len(proc.net_connections())
            except (psutil.AccessDenied, psutil.ZombieProcess):
                pass
    except (psutil.NoSuchProcess, psutil.AccessDenied) as e:
        if as_json:
            click.echo(json.dumps({"error": str(e)}))
        else:
            click.echo(f"Error: {e}", err=True)
        sys.exit(1)
    
    if as_json:
        click.echo(json.dumps(info, indent=2))
        return
    
    click.echo(f"PID:         {info['pid']}")
    click.echo(f"Name:        {info['name']}")
    click.echo(f"Status:      {info['status']}")
    click.echo(f"User:        {info['username']}")
    click.echo(f"Parent PID:  {info['ppid']}")
    click.echo(f"Threads:     {info['num_threads']}")
    click.echo(f"Nice:        {info['nice']}")
    click.echo(f"CPU:         {info['cpu_percent']:.1f}%")
    click.echo(f"Memory:      {info['memory_percent']:.1f}% (RSS: {info['memory_rss_mb']:.1f} MB, VMS: {info['memory_vms_mb']:.1f} MB)")
    click.echo(f"Running:     {format_time(info['create_time'])}")
    if "exe" in info:
        click.echo(f"Executable:  {info['exe']}")
    if "cwd" in info:
        click.echo(f"Working dir: {info['cwd']}")
    if "cmdline" in info and info["cmdline"]:
        click.echo(f"Command:     {' '.join(info['cmdline'][:10])}")
    if "open_files" in info:
        click.echo(f"Open files:  {info['open_files']}")
    if "connections" in info:
        click.echo(f"Connections: {info['connections']}")


if __name__ == "__main__":
    main()
