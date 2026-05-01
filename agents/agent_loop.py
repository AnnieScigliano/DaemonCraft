#!/usr/bin/env python3
"""
Hermes-native persistent agent loop for Minecraft bots.

Event-driven: chat messages arrive via WebSocket and trigger turns immediately.
Idle heartbeat runs every 30s when no chat activity.

Usage:
    python agent_loop.py --profile stevie --prompt "Begin."
"""

import argparse
import json
import os
import signal
import sys
import threading
import time
import urllib.request
from pathlib import Path

# Ensure Hermes is on path
HERMES_DIR = Path.home() / ".hermes" / "hermes-agent"
if str(HERMES_DIR) not in sys.path:
    sys.path.insert(0, str(HERMES_DIR))

from run_agent import AIAgent

MC_API_URL = os.getenv("MC_API_URL", "http://localhost:3001")
BOT_USERNAME = os.getenv("MC_USERNAME", "Steve").lower()

# ═══════════════════════════════════════════════════════════════════════════════
# Session persistence
# ═══════════════════════════════════════════════════════════════════════════════

STATE_DIR = Path(os.getenv("DAEMONCRAFT_STATE_DIR", Path.home() / ".local" / "share" / "daemoncraft"))
SESSION_STATE_FILE = STATE_DIR / "agent_session_state.json"
SESSION_MAX_AGE_HOURS = 24  # Consider state stale after 24h


def _get_session_state_path() -> Path:
    """Get the session state file path, incorporating cast name if available."""
    cast_name = os.getenv("CAST_NAME", "default")
    return STATE_DIR / cast_name / "agent_session_state.json"


def save_session_state(state: dict):
    """Persist session state to disk."""
    try:
        path = _get_session_state_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        state["saved_at"] = int(time.time() * 1000)
        path.write_text(json.dumps(state, indent=2, ensure_ascii=False))
    except Exception as e:
        print(f"[loop] Failed to save session state: {e}", flush=True)


def load_session_state() -> dict | None:
    """Load previous session state if it exists and is not stale."""
    try:
        path = _get_session_state_path()
        if not path.exists():
            return None
        state = json.loads(path.read_text())
        saved_at = state.get("saved_at", 0)
        age_hours = (time.time() * 1000 - saved_at) / (1000 * 3600)
        if age_hours > SESSION_MAX_AGE_HOURS:
            print(f"[loop] Session state is stale ({age_hours:.1f}h old) — starting fresh", flush=True)
            return None
        print(f"[loop] Loaded session state from {age_hours:.1f}h ago — resuming", flush=True)
        return state
    except Exception as e:
        print(f"[loop] Failed to load session state: {e}", flush=True)
        return None


def build_resume_prompt(state: dict) -> str:
    """Build a prompt that brings the agent up to speed on the previous session."""
    parts = []
    
    # Core context
    last_context = state.get("last_context", "")
    if last_context:
        parts.append(f"Previous session context:\n{last_context}")
    
    # Adventure/quest state
    adventure = state.get("adventure_state", {})
    if adventure:
        parts.append(f"\nActive adventure: {adventure.get('name', 'Unknown')}")
        parts.append(f"Phase: {adventure.get('phase', 'unknown')}")
        parts.append(f"Day: {adventure.get('day', 1)}")
    
    # World state (structures, locations)
    world = state.get("world_state", {})
    if world:
        locs = world.get("locations", [])
        if locs:
            parts.append(f"\nKnown locations:")
            for loc in locs:
                parts.append(f"  - {loc.get('name', 'Unknown')}: {loc.get('coords', '?')}")
    
    # Plan state
    plan = state.get("plan_state", {})
    if plan and plan.get("goal"):
        parts.append(f"\nPrevious goal: {plan.get('goal')}")
        tasks = plan.get("tasks", [])
        if tasks:
            pending = [t for t in tasks if t.get("status") != "done"]
            if pending:
                parts.append(f"Pending tasks ({len(pending)}):")
                for t in pending[:3]:
                    parts.append(f"  - {t.get('description', '')}")
    
    # Recent chat memory
    recent_chat = state.get("recent_chat", [])
    if recent_chat:
        parts.append(f"\nRecent conversation:")
        for msg in recent_chat[-5:]:
            parts.append(f"  {msg.get('from', 'Player')}: {msg.get('message', '')}")
    
    parts.append("\n---")
    parts.append("The server restarted. Reconnect, assess your surroundings, and continue your mission. "
                 "If the player is nearby, greet them briefly and confirm what you were working on. "
                 "If you were building something, check its state and continue.")
    
    return "\n".join(parts)


def extract_state_from_response(response: str, tool_calls: list) -> dict:
    """Extract structured state updates from agent response and tool calls.
    
    Returns partial state dict that can be merged into session_state.
    """
    state_updates = {}
    
    # Look for adventure/quest mentions in response
    if response:
        # Simple heuristics to detect adventure state
        lower = response.lower()
        if any(w in lower for w in ["aventura", "adventure", "quest", "misión", "mission"]):
            # Try to extract adventure name
            import re
            # Match patterns like "aventura 'X'", "adventure: X", etc.
            matches = re.findall(r'(?:aventura|adventure|quest)[\s:]*["\']?([^"\'\n.]+)', response, re.I)
            if matches:
                state_updates["adventure_state"] = {"name": matches[0].strip()}
        
        # Detect locations/coordinates
        coord_pattern = r'\(?\s*(-?\d+)\s*,?\s*(-?\d+)\s*,?\s*(-?\d+)\s*\)?'
        coords = re.findall(coord_pattern, response)
        if coords:
            locations = []
            for c in coords[:5]:  # Max 5 locations
                locations.append({
                    "name": "mentioned location",
                    "coords": f"{c[0]}, {c[1]}, {c[2]}"
                })
            if locations:
                state_updates.setdefault("world_state", {})["locations"] = locations
    
    # Extract from tool calls
    for tc in tool_calls:
        name = tc.get("name", "")
        args_str = tc.get("args", "")
        try:
            args = json.loads(args_str) if isinstance(args_str, str) else args_str
        except:
            args = {}
        
        if name == "mc_plan":
            action = args.get("action", "")
            if action == "set_goal":
                state_updates["plan_state"] = {
                    "goal": args.get("goal", ""),
                    "tasks": args.get("tasks", []),
                }
            elif action == "clear_goal":
                state_updates["plan_state"] = {}
        
        elif name in ("mc_build", "mc_place"):
            # Track building locations
            x, y, z = args.get("x"), args.get("y"), args.get("z")
            if x is not None and z is not None:
                locs = state_updates.setdefault("world_state", {}).setdefault("locations", [])
                locs.append({
                    "name": args.get("structure", "build"),
                    "coords": f"{x}, {y or '?'}, {z}"
                })
    
    return state_updates


# ═══════════════════════════════════════════════════════════════════════════════
# Module-level helpers (safe to call from threads)
# ═══════════════════════════════════════════════════════════════════════════════

def log_agent_turn(turn_data: dict):
    """Send turn data to bot server for dashboard display."""
    payload = json.dumps(turn_data).encode("utf-8")
    req = urllib.request.Request(
        f"{MC_API_URL}/agent/log",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            pass
    except Exception:
        pass


def send_heartbeat(next_turn_in: float | None = None, turn_in_progress: bool = False):
    """Send heartbeat countdown to bot server for dashboard display."""
    payload = json.dumps({
        "nextTurnIn": next_turn_in,
        "turnInProgress": turn_in_progress,
    }).encode("utf-8")
    req = urllib.request.Request(
        f"{MC_API_URL}/agent/heartbeat",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=2) as resp:
            pass
    except Exception:
        pass


def _send_chat_chunks(text: str, max_len: int = 240):
    """Send SAY: lines to Minecraft chat. 
    
    We do NOT truncate — the model must learn to generate short SAY: lines.
    If a line exceeds the Minecraft protocol limit (~256 bytes), we reject it
    with a loud error so the model sees the failure and corrects its behavior.
    
    For multi-line responses, split on newlines and send each line separately.
    """
    text = text.strip()
    if not text:
        return

    lines = [ln.strip() for ln in text.split("\n") if ln.strip()]
    
    for i, line in enumerate(lines):
        # Reject lines that are too long for Minecraft protocol
        # Minecraft chat limit is 256 bytes; we use 240 chars as safe threshold
        if len(line) > max_len:
            print(
                f"[loop] CHAT TOO LONG ({len(line)} chars, max {max_len}). "
                f"NOT SENT. The model must generate shorter SAY: lines. "
                f"Content: {line[:80]}...",
                flush=True,
            )
            continue
        
        try:
            payload = json.dumps({"message": line}).encode("utf-8")
            req = urllib.request.Request(
                f"{MC_API_URL}/chat/send",
                data=payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=5) as resp:
                pass
            print(f"[loop] Auto-sent: {line[:80]}", flush=True)
        except Exception as e:
            print(f"[loop] Auto-chat failed: {e}", flush=True)
        # Small delay between lines so they arrive in order
        if i < len(lines) - 1:
            time.sleep(0.3)


def _extract_say_lines(text: str) -> list[str]:
    """Parse SAY: formatted lines from agent responses.

    Format: 'SAY: <message>' — one per line. Only the text after 'SAY: ' is sent.
    Lines without SAY: prefix are ignored (internal monologue, reasoning, etc.).
    """
    lines = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if line.upper().startswith("SAY:"):
            msg = line[4:].strip()
            if msg:
                lines.append(msg)
    return lines


def _safe_trim_history(messages: list, max_msgs: int = 20) -> list:
    """Trim conversation history without breaking tool_call chains.

    If a tool result message is kept, its parent assistant message (containing
    the matching tool_call) must also be kept. Otherwise tool_call_id refs
    become orphaned and the API rejects with 400.
    """
    if len(messages) <= max_msgs:
        return messages

    keep_from = len(messages) - max_msgs

    # Collect all tool_call_ids from tool messages inside the proposed window
    tool_ids_in_window = set()
    for msg in messages[keep_from:]:
        if msg.get("role") == "tool" and msg.get("tool_call_id"):
            tool_ids_in_window.add(msg["tool_call_id"])

    # Ensure every assistant that owns those tool_calls is also in the window
    for i, msg in enumerate(messages):
        if msg.get("role") == "assistant" and msg.get("tool_calls"):
            for tc in msg["tool_calls"]:
                tc_id = tc.get("id")
                if tc_id and tc_id in tool_ids_in_window:
                    keep_from = min(keep_from, i)

    return messages[keep_from:]


# ═══════════════════════════════════════════════════════════════════════════════
# Plan helpers
# ═══════════════════════════════════════════════════════════════════════════════

def fetch_plan() -> dict:
    """Fetch the bot's current plan from the bot server."""
    try:
        with urllib.request.urlopen(f"{MC_API_URL}/plan", timeout=5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data.get("data", {})
    except Exception:
        return {}


def format_plan(plan: dict) -> str:
    """Format the plan as a string to inject into the prompt."""
    if not plan or not plan.get("goal"):
        return ""
    goal = plan.get("goal", "")
    tasks = plan.get("tasks", [])
    done = sum(1 for t in tasks if t.get("status") == "done")
    total = len(tasks)

    if total > 0 and done == total:
        return (
            f"Your goal '{goal}' is COMPLETE. All {total} tasks finished.\n"
            f"Announce your success to the player with mc_chat, then EITHER:\n"
            f"  1. Ask what they'd like you to work on next\n"
            f"  2. Set your own goal based on what would be useful (check status, inventory, surroundings)\n"
            f"If you choose option 2, use mc_plan(action='set_goal', goal='...', tasks=[...]) to commit.\n"
        )

    lines = [
        f"Your current goal: {goal}",
        f"Task progress: {done}/{total} done",
    ]
    for i, t in enumerate(tasks):
        sym = {
            "done": "[x]",
            "in_progress": "[->]",
            "blocked": "[!]",
        }.get(t.get("status", ""), "[ ]")
        desc = t.get("description", "")
        att = f" (attempt {t.get('attempts', 0)})" if t.get("attempts") else ""
        lines.append(f"  {sym} {i + 1}. {desc}{att}")
    return "\n".join(lines)


def load_profile_config(profile_name: str) -> dict:
    """Load config from a Hermes profile directory."""
    from hermes_cli.profiles import get_profile_dir, profile_exists

    if not profile_exists(profile_name):
        raise ValueError(f"Profile '{profile_name}' does not exist")

    profile_dir = get_profile_dir(profile_name)
    config_path = profile_dir / "config.yaml"

    config = {}
    if config_path.exists():
        import yaml
        config = yaml.safe_load(config_path.read_text()) or {}

    # Load .env into os.environ so API keys are available
    env_path = profile_dir / ".env"
    if env_path.exists():
        from dotenv import load_dotenv
        load_dotenv(dotenv_path=str(env_path), override=True)

    return config, profile_dir


def build_system_prompt(profile_dir: Path) -> str:
    """Build system prompt from SOUL.md and other context files."""
    parts = []

    soul = profile_dir / "SOUL.md"
    if soul.exists():
        parts.append(soul.read_text())

    for name in ("AGENTS.md", ".cursorrules"):
        f = profile_dir / name
        if f.exists():
            parts.append(f.read_text())

    return "\n\n".join(parts) if parts else None


# ═══════════════════════════════════════════════════════════════════════════════
# WebSocket chat trigger
# ═══════════════════════════════════════════════════════════════════════════════

chat_event = threading.Event()
pending_messages = []
message_lock = threading.Lock()
last_chat_time = int(time.time() * 1000)
ws_connected = threading.Event()
turn_in_progress = threading.Event()
current_agent = None
next_turn_time = None
countdown_lock = threading.Lock()
cancel_event = threading.Event()

# ── Standby mode ───────────────────────────────────────────────────────────────
# When standby is enabled, the bot stays connected to Minecraft but skips
# autonomous turns (heartbeat). It only responds to player chat messages.
# Controlled via STANDBY_FILE (touched by daemoncraft.py pause/resume).
STANDBY_FILE = os.getenv("STANDBY_FILE", "")


def _is_standby() -> bool:
    if not STANDBY_FILE:
        return False
    return Path(STANDBY_FILE).exists()


def _refresh_standby(signum=None, frame=None):
    """SIGUSR1 handler — wakes the main loop so it re-reads the standby file immediately.
    The control file is the source of truth; we do NOT toggle it here (daemoncraft.py manages it)."""
    if not STANDBY_FILE:
        return
    sf = Path(STANDBY_FILE)
    state = "ON" if sf.exists() else "OFF"
    print(f"[loop] Standby signal received — standby is {state}", flush=True)
    # Wake the main loop so it notices the change immediately
    chat_event.set()


# Wire SIGUSR1 for instant refresh
signal.signal(signal.SIGUSR1, _refresh_standby)


def _wire_tool_cancel_event(event) -> bool:
    """Find the minecraft_tools module (loaded by Hermes) and wire the cancel event."""
    for mod_name in ("tools.minecraft_tools", "minecraft_tools", "hermescraft.minecraft_tools"):
        mod = sys.modules.get(mod_name)
        if mod and hasattr(mod, "set_cancel_event"):
            mod.set_cancel_event(event)
            print(f"[loop] Wired cancel event into {mod_name}", flush=True)
            return True
    return False


def _ws_on_message(ws, message):
    global last_chat_time, pending_messages, chat_event
    try:
        data = json.loads(message)
        msg_type = data.get("type")
        if msg_type == "chat":
            msgs = data.get("data", [])
            new_msgs = [
                m for m in msgs
                if m.get("time", 0) > last_chat_time
                and m.get("from", "").lower() != BOT_USERNAME
            ]
            if new_msgs:
                with message_lock:
                    pending_messages.extend(new_msgs)
                    last_chat_time = max(m.get("time", 0) for m in new_msgs)
                chat_event.set()
                if turn_in_progress.is_set() and current_agent is not None:
                    try:
                        cancel_event.set()
                        current_agent._interrupt_requested = True
                        print("[ws] Chat arrived during turn — interrupting to respond now", flush=True)
                    except Exception:
                        pass
        elif msg_type == "status":
            pass
        else:
            pass
    except Exception as e:
        print(f"[ws] Error: {e}", flush=True)


def _ws_on_open(ws):
    ws_connected.set()
    print("[ws] Connected to bot WebSocket", flush=True)


def _ws_on_close(ws, close_status_code, close_msg):
    ws_connected.clear()
    print(f"[ws] Disconnected: {close_status_code} {close_msg}", flush=True)


def _ws_listener():
    import websocket
    ws_url = MC_API_URL.replace("http://", "ws://").replace("https://", "wss://") + "/ws"
    while True:
        try:
            ws = websocket.WebSocketApp(
                ws_url,
                on_message=_ws_on_message,
                on_open=_ws_on_open,
                on_close=_ws_on_close,
            )
            ws.run_forever(ping_interval=30, ping_timeout=10)
        except Exception as e:
            print(f"[ws] Connection error: {e}. Retrying in 5s...", flush=True)
        ws_connected.clear()
        time.sleep(5)


def start_ws_listener():
    t = threading.Thread(target=_ws_listener, daemon=True)
    t.start()
    ws_connected.wait(timeout=5)


# ═══════════════════════════════════════════════════════════════════════════════
# Countdown timer
# ═══════════════════════════════════════════════════════════════════════════════

def _countdown_timer(interval: int):
    print("[loop] Countdown timer started", flush=True)
    while True:
        try:
            time.sleep(5)
            with countdown_lock:
                target = next_turn_time
            in_progress = turn_in_progress.is_set()
            if target is None:
                if in_progress:
                    send_heartbeat(next_turn_in=None, turn_in_progress=True)
                else:
                    send_heartbeat(next_turn_in=None, turn_in_progress=False)
                continue
            remaining = target - time.time()
            if remaining > 0 and not in_progress:
                print(f"[loop] Next turn in {int(remaining)}s...", flush=True)
                send_heartbeat(next_turn_in=remaining, turn_in_progress=False)
            elif in_progress:
                send_heartbeat(next_turn_in=None, turn_in_progress=True)
            else:
                print("[loop] Turn starting now...", flush=True)
                send_heartbeat(next_turn_in=0, turn_in_progress=False)
        except Exception as e:
            print(f"[loop] Countdown thread error: {e}", flush=True)
            time.sleep(5)


def start_countdown(interval: int):
    t = threading.Thread(target=_countdown_timer, args=(interval,), daemon=True)
    t.start()


# ═══════════════════════════════════════════════════════════════════════════════
# Main loop
# ═══════════════════════════════════════════════════════════════════════════════

def run_agent_loop(profile_name: str, initial_prompt: str, interval: int = 30):
    """Run an AIAgent in a persistent event-driven loop."""
    config, profile_dir = load_profile_config(profile_name)

    model_cfg = config.get("model", {})
    if isinstance(model_cfg, dict):
        model = model_cfg.get("default", "")
    else:
        model = str(model_cfg)

    provider = None
    base_url = None
    providers = config.get("providers", {})
    if providers and isinstance(providers, dict):
        first_key = next(iter(providers))
        pcfg = providers[first_key]
        if isinstance(pcfg, dict):
            provider = pcfg.get("provider") or first_key
            base_url = pcfg.get("base_url")

    toolsets = config.get("toolsets", [])
    if not toolsets:
        toolsets = config.get("platform_toolsets", {}).get("cli", [])

    system_prompt = build_system_prompt(profile_dir)
    mc_api_url = os.getenv("MC_API_URL", "")

    print(f"[loop] Starting persistent agent: {profile_name}")
    print(f"[loop] Model: {model}")
    print(f"[loop] Provider: {provider}")
    print(f"[loop] Base URL: {base_url}")
    print(f"[loop] Toolsets: {toolsets}")
    print(f"[loop] MC_API_URL: {mc_api_url}")
    print(f"[loop] Interval: {interval}s")

    agent = AIAgent(
        model=model,
        provider=provider,
        base_url=base_url,
        enabled_toolsets=toolsets,
        ephemeral_system_prompt=system_prompt,
        platform="cli",
        quiet_mode=True,
        skip_context_files=True,
        skip_memory=False,
        reasoning_config={"enabled": False},
        max_iterations=8,
    )

    global current_agent
    current_agent = agent

    global next_turn_time

def run_agent_loop(profile_name: str, initial_prompt: str, interval: int = 30):
    """Run an AIAgent in a persistent event-driven loop."""
    config, profile_dir = load_profile_config(profile_name)

    model_cfg = config.get("model", {})
    if isinstance(model_cfg, dict):
        model = model_cfg.get("default", "")
    else:
        model = str(model_cfg)

    provider = None
    base_url = None
    providers = config.get("providers", {})
    if providers and isinstance(providers, dict):
        first_key = next(iter(providers))
        pcfg = providers[first_key]
        if isinstance(pcfg, dict):
            provider = pcfg.get("provider") or first_key
            base_url = pcfg.get("base_url")

    toolsets = config.get("toolsets", [])
    if not toolsets:
        toolsets = config.get("platform_toolsets", {}).get("cli", [])

    system_prompt = build_system_prompt(profile_dir)
    mc_api_url = os.getenv("MC_API_URL", "")

    print(f"[loop] Starting persistent agent: {profile_name}")
    print(f"[loop] Model: {model}")
    print(f"[loop] Provider: {provider}")
    print(f"[loop] Base URL: {base_url}")
    print(f"[loop] Toolsets: {toolsets}")
    print(f"[loop] MC_API_URL: {mc_api_url}")
    print(f"[loop] Interval: {interval}s")

    agent = AIAgent(
        model=model,
        provider=provider,
        base_url=base_url,
        enabled_toolsets=toolsets,
        ephemeral_system_prompt=system_prompt,
        platform="cli",
        quiet_mode=True,
        skip_context_files=True,
        skip_memory=False,
        reasoning_config={"enabled": False},
        max_iterations=8,
    )

    global current_agent
    current_agent = agent

    global next_turn_time

    conversation_history = []
    turn_count = 0
    _cancel_wired = False

    # ── Load previous session state ──
    prev_state = load_session_state()
    resumed_from_state = False
    if prev_state:
        resumed_from_state = True
        # Restore conversation history if available and recent
        prev_history = prev_state.get("conversation_history", [])
        if prev_history and len(prev_history) <= 20:
            conversation_history = prev_history
            print(f"[loop] Restored {len(conversation_history)} messages from previous session", flush=True)

    start_ws_listener()
    start_countdown(interval)

    # Session state accumulator
    session_state = {
        "adventure_state": prev_state.get("adventure_state", {}) if prev_state else {},
        "world_state": prev_state.get("world_state", {}) if prev_state else {},
        "plan_state": prev_state.get("plan_state", {}) if prev_state else {},
        "recent_chat": prev_state.get("recent_chat", []) if prev_state else [],
        "last_context": prev_state.get("last_context", "") if prev_state else "",
    }

    try:
        while True:
            turn_count += 1
            print(f"[loop] Turn {turn_count}", flush=True)

            # Wire cancel event into tools (Hermes loads modules lazily; retry until found)
            if not _cancel_wired:
                if _wire_tool_cancel_event(cancel_event):
                    _cancel_wired = True

            with countdown_lock:
                next_turn_time = time.time() + interval

            triggered = chat_event.wait(timeout=interval)
            chat_event.clear()

            msgs = []
            if triggered:
                with message_lock:
                    msgs = list(pending_messages)
                    pending_messages.clear()
                if msgs:
                    senders = ", ".join({m.get("from", "Player") for m in msgs})
                    print(f"[loop] Chat trigger from {senders}", flush=True)
                    with countdown_lock:
                        next_turn_time = None

            is_chat_triggered = bool(msgs)

            # Standby mode: skip autonomous turns, but still respond to chat
            if _is_standby() and not is_chat_triggered:
                print("[loop] Standby mode — skipping autonomous turn", flush=True)
                send_heartbeat(next_turn_in=interval, turn_in_progress=False)
                continue

            plan = fetch_plan()
            plan_context = format_plan(plan)

            if msgs:
                chat_lines = "\n".join([
                    f"- {m.get('from', 'Player')}: {m.get('message', '')}"
                    for m in msgs
                ])
                prompt = (
                    f"New chat messages — respond immediately:\n{chat_lines}\n\n"
                    f"If this is a new task or request from the player, handle it right away. "
                    f"Remember: if the player gives you a NEW task that replaces your current work, "
                    f"FIRST call mc_plan(action='clear_goal') to wipe the old plan, "
                    f"THEN create a new plan with mc_plan(action='set_goal', ...)."
                )
                # Accumulate chat messages for session state
                session_state["recent_chat"].extend(msgs)
                session_state["recent_chat"] = session_state["recent_chat"][-20:]  # Keep last 20
            elif turn_count == 1:
                if resumed_from_state:
                    prompt = build_resume_prompt(prev_state)
                else:
                    prompt = initial_prompt
            else:
                prompt = (
                    "Continue your current activity. Check your status, surroundings, "
                    "and any pending commands. Act as your character would."
                )

            if plan_context:
                prompt = f"{plan_context}\n\n{prompt}"

            turn_log = {
                "turn": turn_count,
                "time": int(time.time() * 1000),
                "prompt": prompt,
                "response": "",
                "tool_calls": [],
                "error": None,
            }

            agent._interrupt_requested = False
            cancel_event.clear()
            turn_in_progress.set()
            send_heartbeat(next_turn_in=None, turn_in_progress=True)
            try:
                result = agent.run_conversation(
                    user_message=prompt,
                    conversation_history=conversation_history,
                )

                conversation_history = result.get("messages", [])
                conversation_history = _safe_trim_history(conversation_history, max_msgs=20)

                response = result.get("final_response", "")
                turn_log["response"] = response

                is_budget_error = (
                    "maximum iterations" in (response or "")
                    or "couldn't summarize" in (response or "")
                    or "tool_call_id" in (response or "")
                )

                mc_chat_used = False
                for msg in conversation_history:
                    if msg.get("role") == "assistant" and msg.get("tool_calls"):
                        for tc in msg["tool_calls"]:
                            name = tc.get("function", {}).get("name", "")
                            turn_log["tool_calls"].append({
                                "name": name,
                                "args": tc.get("function", {}).get("arguments", ""),
                            })
                            if name == "mc_chat":
                                mc_chat_used = True

                if is_budget_error:
                    print("[loop] Budget exhausted — tools executed but summary failed. Will retry next turn.", flush=True)
                    conversation_history = []
                elif response and (is_chat_triggered or os.getenv("MC_ALWAYS_CHAT", "").lower() in ("1", "true", "yes")):
                    # Auto-send response text to Minecraft chat.
                    # We send even if mc_chat was used, because the final response
                    # may contain additional narrative text beyond what mc_chat sent.
                    # BUT: never leak framework interruption messages into the game.
                    chat_msg = response.strip()
                    if chat_msg and not chat_msg.startswith("Operation interrupted"):
                        chat_format = os.getenv("MC_CHAT_FORMAT", "").lower()
                        if chat_format == "say_lines":
                            say_lines = _extract_say_lines(chat_msg)
                            if say_lines:
                                for line in say_lines:
                                    _send_chat_chunks(line, max_len=240)
                            else:
                                print("[loop] No SAY: lines found in response — nothing sent to chat.", flush=True)
                        else:
                            _send_chat_chunks(chat_msg)

                if response and not is_budget_error:
                    print(f"[loop] Response: {response[:200]}", flush=True)
                    
                    # ── Save session state ──
                    try:
                        state_updates = extract_state_from_response(response, turn_log["tool_calls"])
                        # Merge updates into session_state
                        for key, val in state_updates.items():
                            if isinstance(val, dict) and isinstance(session_state.get(key), dict):
                                session_state[key].update(val)
                            else:
                                session_state[key] = val
                        
                        # Update plan state from current plan
                        current_plan = fetch_plan()
                        if current_plan and current_plan.get("goal"):
                            session_state["plan_state"] = current_plan
                        
                        # Update context
                        session_state["last_context"] = response[:2000]  # Keep last 2000 chars
                        session_state["conversation_history"] = conversation_history
                        
                        save_session_state(session_state)
                    except Exception as e:
                        print(f"[loop] Failed to save session state: {e}", flush=True)

            except Exception as e:
                turn_log["error"] = str(e)
                print(f"[loop] Error during turn: {e}", flush=True)
            finally:
                turn_in_progress.clear()
                send_heartbeat(next_turn_in=None, turn_in_progress=False)

            log_agent_turn(turn_log)

    except KeyboardInterrupt:
        print("[loop] Interrupted. Exiting.")


def main():
    parser = argparse.ArgumentParser(description="Hermes-native persistent agent loop")
    parser.add_argument("--profile", required=True, help="Hermes profile name")
    parser.add_argument("--prompt", default="Begin.", help="Initial prompt")
    parser.add_argument("--interval", type=int, default=30, help="Seconds between idle turns")
    args = parser.parse_args()

    run_agent_loop(args.profile, args.prompt, args.interval)


if __name__ == "__main__":
    main()
