#!/usr/bin/env python3
"""
DaemonCraft Agent Workspace — Bootstrap and manage per-agent Hermes workspaces.

Each agent gets an isolated workspace at ~/agents/<name>/ with:
  - hermes-home/     → HERMES_HOME (config, SOUL, plugins)
  - agent-memory/    → library.db + state (DIALOGUE-HANDOFF, ALWAYS-CONTEXT)
  - app/ → ~/.hermes/hermes-agent   (shared code symlink)
  - venv/ → app/venv                (shared venv symlink)
  - scripts/         → memoryctl.py symlink for HMK
  - bin/             → gateway-run.sh launcher

Usage:
    from workspace import bootstrap_agent_workspace, get_agent_workspace_dir
    profile_dir = bootstrap_agent_workspace("pamplinas")
"""

import os
import shutil
import subprocess
from pathlib import Path
from typing import Optional

# ── Paths ────────────────────────────────────────────────────────────────────

AGENT_WORKSPACE_ROOT = Path.home() / "agents"
DEPLOY_DIR = Path.home() / ".hermes" / "hermes-agent"
HMK_REPO = Path.home() / "Documents" / "AlterMundi" / "hermes-memory-kit"

DEFAULT_MC_HOST = "localhost"
DEFAULT_MC_PORT = 25565


def get_agent_workspace_dir(name: str) -> Path:
    """Return the hermes-home directory for an agent workspace."""
    return AGENT_WORKSPACE_ROOT / name.lower().replace(" ", "-") / "hermes-home"


def get_agent_workspace_root(name: str) -> Path:
    """Return the root workspace directory for an agent."""
    return AGENT_WORKSPACE_ROOT / name.lower().replace(" ", "-")


def _ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def _symlink_exists_and_points_to(link: Path, target: Path) -> bool:
    """Check if a symlink exists and points to the expected target."""
    if not link.exists():
        return False
    if not link.is_symlink():
        return False
    try:
        return link.resolve() == target.resolve()
    except (OSError, ValueError):
        return False


def _ensure_symlink(link: Path, target: Path) -> None:
    """Create or fix a symlink. Removes broken links first."""
    if link.exists() and not link.is_symlink():
        raise FileExistsError(f"{link} exists and is not a symlink — manual cleanup needed")
    if link.is_symlink():
        link.unlink()
    link.symlink_to(target)


# ── Workspace Bootstrap ──────────────────────────────────────────────────────

def bootstrap_agent_workspace(
    name: str,
    create_memory: bool = True,
    create_plist: bool = False,
) -> Path:
    """
    Ensure a complete per-agent workspace exists at ~/agents/<name>/.

    Idempotent: safe to call repeatedly. Missing pieces are created;
    existing pieces are verified but never overwritten.

    Returns the path to hermes-home/ (the HERMES_HOME for this agent).
    """
    workspace = get_agent_workspace_root(name)
    hermes_home = workspace / "hermes-home"
    agent_memory = workspace / "agent-memory"

    # 1. Core directories
    _ensure_dir(hermes_home)
    _ensure_dir(agent_memory / "state")
    _ensure_dir(workspace / "scripts")
    _ensure_dir(workspace / "bin")
    _ensure_dir(workspace / "logs")

    # 2. Shared code via symlink (single hermes update updates ALL agents)
    app_link = workspace / "app"
    if not _symlink_exists_and_points_to(app_link, DEPLOY_DIR):
        _ensure_symlink(app_link, DEPLOY_DIR)

    # 3. Shared venv symlink
    venv_link = workspace / "venv"
    deploy_venv = DEPLOY_DIR / "venv"
    if deploy_venv.exists() and not _symlink_exists_and_points_to(venv_link, deploy_venv):
        _ensure_symlink(venv_link, deploy_venv)

    # 4. HMK scripts symlink
    memoryctl_target = HMK_REPO / "scripts" / "memoryctl.py"
    if memoryctl_target.exists():
        script_link = workspace / "scripts" / "memoryctl.py"
        if not _symlink_exists_and_points_to(script_link, memoryctl_target):
            _ensure_symlink(script_link, memoryctl_target)

    # 5. HMK-memory plugin (copy, not symlink — may need local tweaks)
    plugins_dir = hermes_home / "plugins"
    _ensure_dir(plugins_dir)
    hmk_plugin_src = HMK_REPO / "templates" / "plugins" / "hmk-memory"
    hmk_plugin_dst = plugins_dir / "hmk-memory"
    if hmk_plugin_src.exists() and not hmk_plugin_dst.exists():
        shutil.copytree(hmk_plugin_src, hmk_plugin_dst)

    # 6. dialogue-handoff plugin (continuity across restarts)
    dh_plugin_src = HMK_REPO / "templates" / "plugins" / "dialogue-handoff"
    dh_plugin_dst = plugins_dir / "dialogue-handoff"
    if dh_plugin_src.exists() and not dh_plugin_dst.exists():
        shutil.copytree(dh_plugin_src, dh_plugin_dst)

    # 7. Initialize library.db if missing
    db_path = agent_memory / "library.db"
    if create_memory and not db_path.exists():
        _init_hmk_db(workspace, agent_memory, db_path)

    # 8. Write gateway-run.sh if missing
    run_sh = workspace / "bin" / "gateway-run.sh"
    if not run_sh.exists():
        _write_gateway_run_sh(run_sh, workspace)

    # 9. macOS launchd plist (optional)
    if create_plist:
        _ensure_launchd_plist(name, workspace)

    return hermes_home


def _init_hmk_db(workspace: Path, agent_memory: Path, db_path: Path) -> None:
    """Initialize the HMK SQLite database."""
    venv_python = DEPLOY_DIR / "venv" / "bin" / "python"
    if not venv_python.exists():
        venv_python = shutil.which("python3") or "python3"

    env = {
        **os.environ,
        "HMK_AGENT_MEMORY_BASE": str(agent_memory),
        "HMK_HERMES_HOME": str(workspace / "hermes-home"),
        "HMK_DB_PATH": str(db_path),
    }
    try:
        subprocess.run(
            [str(venv_python), str(HMK_REPO / "scripts" / "memoryctl.py"), "init"],
            cwd=str(HMK_REPO),
            env=env,
            check=True,
            capture_output=True,
            text=True,
            timeout=30,
        )
    except subprocess.CalledProcessError as e:
        print(f"[workspace] Warning: HMK init failed: {e.stderr}", file=os.sys.stderr)
    except FileNotFoundError:
        print(f"[workspace] Warning: memoryctl.py not found at {HMK_REPO / 'scripts' / 'memoryctl.py'}", file=os.sys.stderr)


def _write_gateway_run_sh(path: Path, workspace: Path) -> None:
    """Write the gateway launcher script for this workspace."""
    hermes_home = workspace / "hermes-home"
    content = f'''#!/bin/bash
# Gateway runner for {workspace.name}
set -e
export HERMES_HOME="{hermes_home}"
export HMK_AGENT_MEMORY_BASE="{workspace / 'agent-memory'}"
export HMK_DB_PATH="{workspace / 'agent-memory' / 'library.db'}"
export HERMES_AGENT_MEMORY_BASE="{workspace / 'agent-memory'}"
# cd to deploy so imports resolve from the shared codebase
cd "{DEPLOY_DIR}"
exec "{DEPLOY_DIR / 'venv' / 'bin' / 'python'}" -m hermes_cli.main gateway run --replace
'''
    path.write_text(content)
    path.chmod(0o755)


def _ensure_launchd_plist(name: str, workspace: Path) -> None:
    """Create a macOS launchd plist for the agent gateway."""
    plist_name = f"ai.hermes.gateway.{name.lower().replace(' ', '-')}.plist"
    plist_path = Path.home() / "Library" / "LaunchAgents" / plist_name
    if plist_path.exists():
        return

    hermes_home = workspace / "hermes-home"
    label = f"ai.hermes.gateway.{name.lower().replace(' ', '-')}"
    content = f'''<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>{label}</string>
    <key>ProgramArguments</key>
    <array>
        <string>{DEPLOY_DIR / "venv" / "bin" / "python"}</string>
        <string>-m</string>
        <string>hermes_cli.main</string>
        <string>gateway</string>
        <string>run</string>
        <string>--replace</string>
    </array>
    <key>EnvironmentVariables</key>
    <dict>
        <key>HERMES_HOME</key>
        <string>{hermes_home}</string>
        <key>HERMES_AGENT_MEMORY_BASE</key>
        <string>{workspace / "agent-memory"}</string>
        <key>HMK_AGENT_MEMORY_BASE</key>
        <string>{workspace / "agent-memory"}</string>
        <key>HMK_DB_PATH</key>
        <string>{workspace / "agent-memory" / "library.db"}</string>
        <key>PYTHONPATH</key>
        <string>{DEPLOY_DIR}</string>
    </dict>
    <key>WorkingDirectory</key>
    <string>{DEPLOY_DIR}</string>
    <key>RunAtLoad</key>
    <true/>
    <key>KeepAlive</key>
    <true/>
    <key>StandardOutPath</key>
    <string>{workspace / "logs" / "gateway.out"}</string>
    <key>StandardErrorPath</key>
    <string>{workspace / "logs" / "gateway.err"}</string>
</dict>
</plist>
'''
    plist_path.write_text(content)
    print(f"[workspace] Created launchd plist: {plist_path}")


# ── Workspace Utilities ──────────────────────────────────────────────────────

def workspace_exists(name: str) -> bool:
    """Check if a workspace exists and has the minimum required structure."""
    root = get_agent_workspace_root(name)
    return (
        root.exists()
        and (root / "hermes-home").is_dir()
        and (root / "app").exists()
        and (root / "agent-memory").is_dir()
    )


def list_workspaces() -> list[str]:
    """List all existing agent workspace names."""
    if not AGENT_WORKSPACE_ROOT.exists():
        return []
    return [
        d.name
        for d in AGENT_WORKSPACE_ROOT.iterdir()
        if d.is_dir() and (d / "hermes-home").is_dir()
    ]


def remove_workspace(name: str, keep_memory: bool = False) -> None:
    """
    Remove an agent workspace. Use with caution — this deletes state.

    If keep_memory=True, preserves agent-memory/ before deletion.
    """
    root = get_agent_workspace_root(name)
    if not root.exists():
        return

    if keep_memory:
        backup = AGENT_WORKSPACE_ROOT / f"{name}-memory-backup"
        shutil.copytree(root / "agent-memory", backup, dirs_exist_ok=True)
        print(f"[workspace] Memory backed up to {backup}")

    shutil.rmtree(root)
    print(f"[workspace] Removed workspace for {name}")
