#!/usr/bin/env python3
"""
Minecraft Java LAN Discovery Broadcaster (host-side for macOS)
Sends UDP multicast packets to 224.0.2.60:4445 so the dedicated server
appears in the client's LAN server list.
Run with: python3 lan-broadcast-host.py
"""
import socket
import struct
import time
import os
import sys
import subprocess

MULTICAST_GROUP = "224.0.2.60"
MULTICAST_PORT = 4445
INTERVAL = 1.5

# Server config
SERVER_HOST = os.environ.get("SERVER_HOST", "auto")
SERVER_PORT = os.environ.get("SERVER_PORT", "25565")
MOTD = os.environ.get("BROADCAST_MOTD", "DaemonCraft Dev Server")


def get_local_ip():
    """Try to find the LAN IP of this machine."""
    # Method 1: UDP trick (fast, no traffic sent)
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0)
        try:
            s.connect(("10.255.255.255", 1))
            ip = s.getsockname()[0]
        finally:
            s.close()
        if ip and not ip.startswith("127."):
            return ip
    except Exception:
        pass

    # Method 2: macOS ipconfig
    for iface in ["en0", "en1", "en2", "en3"]:
        try:
            result = subprocess.run(
                ["ipconfig", "getifaddr", iface],
                capture_output=True,
                text=True,
                timeout=2,
            )
            ip = result.stdout.strip()
            if ip and not ip.startswith("127."):
                return ip
        except Exception:
            continue

    return "127.0.0.1"


def main():
    local_ip = get_local_ip()
    if local_ip.startswith("127."):
        print("ERROR: Could not determine local LAN IP.", file=sys.stderr)
        print("Set LOCAL_IFACE env var manually.", file=sys.stderr)
        sys.exit(1)

    server_host = SERVER_HOST if SERVER_HOST != "auto" else local_ip

    message = f"[MOTD]{MOTD}[/MOTD][AD]{SERVER_PORT}[/AD]".encode("utf-8")

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    # Multicast TTL
    try:
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
    except (TypeError, OSError):
        sock.setsockopt(
            socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, struct.pack("b", 2)
        )

    # Force multicast out via the LAN interface (critical on multi-homed macs)
    try:
        sock.setsockopt(
            socket.IPPROTO_IP,
            socket.IP_MULTICAST_IF,
            socket.inet_aton(local_ip),
        )
    except OSError as e:
        print(f"Warning: could not bind multicast interface: {e}", file=sys.stderr)

    # Enable loopback so clients on this same machine can see it too
    sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_LOOP, 1)

    print(f"LAN broadcaster started: {MOTD} on {server_host}:{SERVER_PORT}")
    print(f"Interface: {local_ip}")
    print(f"Sending multicast to {MULTICAST_GROUP}:{MULTICAST_PORT} every {INTERVAL}s")
    print("Press Ctrl+C to stop.\n")

    try:
        while True:
            sent = sock.sendto(message, (MULTICAST_GROUP, MULTICAST_PORT))
            print(f"Sent {sent} bytes: {message.decode()!r}")
            time.sleep(INTERVAL)
    except KeyboardInterrupt:
        print("\nShutting down broadcaster.")
    finally:
        sock.close()


if __name__ == "__main__":
    main()
