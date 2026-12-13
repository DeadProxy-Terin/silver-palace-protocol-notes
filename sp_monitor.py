#!/usr/bin/env python3
import hashlib
import math
import os
import shutil
import socket
import ssl
import struct
import subprocess
import time
import urllib.error
import urllib.request
import wave
from datetime import datetime

# ==========================================================
# SILVER PALACE ASIA / GLOBAL SERVER MONITOR (LINUX)
# ==========================================================
HTTP_TARGETS = [
    {"name": "asia-dir-root", "url": "https://pd-release-asia-dir.silverpalacegame.com/", "method": "GET", "mode": "auto"},
    {"name": "globalurlsvr-root", "url": "https://pd-release-os-globalurlsvr.silverpalacegame.com/", "method": "GET", "mode": "auto"},
    {"name": "launch-ob-sp", "url": "https://launch-server-ob.silverpalacegame.com/", "method": "GET", "mode": "auto"},
    {"name": "launch-ob-el", "url": "https://launch-server-ob.elementagames.com/", "method": "GET", "mode": "auto"},
    {"name": "launch-getGameDataV7", "url": "https://launch-server-ob.silverpalacegame.com/api/v2/launch/getGameDataV7", "method": "POST", "mode": "auto"},
    {"name": "launch-checkUpdate", "url": "https://launch-server-ob.silverpalacegame.com/api/v2/launch/checkUpdate", "method": "POST", "mode": "auto"},
    {"name": "dyconfigsg", "url": "https://dyconfigsg.happyelements.com/", "method": "GET", "mode": "auto"},
]

TCP_TARGETS = [
    {"name": "asia-gatesvr01-30011", "host": "pd-release-asia-gatesvr01.silverpalacegame.com", "port": 30011},
    {"name": "asia-gatesvr01-30048", "host": "pd-release-asia-gatesvr01.silverpalacegame.com", "port": 30048},
    {"name": "asia-gatesvr02-30045", "host": "pd-release-asia-gatesvr02.silverpalacegame.com", "port": 30045},
    {"name": "asia-gatesvr03-30032", "host": "pd-release-asia-gatesvr03.silverpalacegame.com", "port": 30032},
]

# Only include static-IP hosts here to avoid false alarms from short-TTL CDN DNS rotation
DNS_HOSTS = [
    "pd-release-asia-dir.silverpalacegame.com",
    "pd-release-asia-gatesvr01.silverpalacegame.com",
    "pd-release-asia-gatesvr02.silverpalacegame.com",
    "pd-release-asia-gatesvr03.silverpalacegame.com",
]

POLL_INTERVAL_SEC = 8  # Keep >= 5s to avoid WAF / CDN rate-limiting
ALARM_WAV = "/tmp/sp_alarm.wav"
HEADERS = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) SilverPalaceMonitor/1.0"}


def create_alarm_wav(path=ALARM_WAV):
    if os.path.exists(path):
        return
    sample_rate = 44100
    tone_dur = 0.22
    with wave.open(path, "w") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        for freq in [880, 1320, 880, 1320]:
            for i in range(int(sample_rate * tone_dur)):
                val = int(20000 * math.sin(2 * math.pi * freq * i / sample_rate))
                frames.extend(struct.pack("<h", val))
        wf.writeframes(bytes(frames))


def trigger_alarm(title, message):
    print(f"\n🚨 [{datetime.now().strftime('%H:%M:%S')}] {title}: {message} 🚨\a")
    if shutil.which("notify-send"):
        try:
            subprocess.Popen(["notify-send", "-u", "critical", title, message])
        except Exception:
            pass
    for bin_name, args in [
        ("pw-play", [ALARM_WAV]),
        ("paplay", [ALARM_WAV]),
        ("aplay", ["-q", ALARM_WAV]),
        ("mpv", ["--no-video", "--really-quiet", ALARM_WAV]),
        ("ffplay", ["-nodisp", "-autoexit", "-loglevel", "quiet", ALARM_WAV]),
    ]:
        if shutil.which(bin_name):
            for _ in range(3):
                try:
                    subprocess.run([bin_name] + args, check=False)
                except Exception:
                    pass
            return


def check_http(url, method="GET"):
    headers = dict(HEADERS)
    data = None
    if method == "POST":
        headers["Content-Type"] = "application/json"
        data = b"{}"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    ctx = ssl.create_default_context()
    try:
        with urllib.request.urlopen(req, timeout=8, context=ctx) as resp:
            body = resp.read()
            return resp.status, hashlib.sha256(body).hexdigest(), body.decode("utf-8", errors="ignore")
    except urllib.error.HTTPError as e:
        body = e.read()
        return e.code, hashlib.sha256(body).hexdigest(), body.decode("utf-8", errors="ignore")
    except Exception as e:
        return "NET_ERR", str(e), ""


def check_tcp(host, port):
    try:
        with socket.create_connection((host, port), timeout=4):
            return "OPEN", "OK"
    except Exception as e:
        return "CLOSED", type(e).__name__


def check_dns(host):
    try:
        _, _, ips = socket.gethostbyname_ex(host)
        return tuple(sorted(set(ips)))
    except Exception:
        return ()


def main():
    create_alarm_wav()
    print("=== Silver Palace Server Monitor (Linux) ===")

    http_base = {}
    for target in HTTP_TARGETS:
        method = target.get("method", "GET")
        s1, h1, _ = check_http(target["url"], method)
        time.sleep(0.8)
        s2, h2, txt2 = check_http(target["url"], method)
        mode = target.get("mode", "auto")
        if mode == "auto":
            mode = "status_only" if (s1 != "NET_ERR" and s1 == s2 and h1 != h2) else "strict"
        http_base[target["name"]] = {"status": s2, "hash": h2, "mode": mode}
        print(f"[HTTP] {target['name']:<22} status={s2} mode={mode} preview={' '.join(txt2[:65].split())}")

    tcp_base = {}
    for target in TCP_TARGETS:
        state, msg = check_tcp(target["host"], target["port"])
        tcp_base[target["name"]] = state
        print(f"[TCP ] {target['name']:<22} {state} ({msg})")

    dns_base = {}
    for host in DNS_HOSTS:
        ips = check_dns(host)
        dns_base[host] = ips
        print(f"[DNS ] {host:<46} {list(ips)}")

    print(f"\nMonitoring active every {POLL_INTERVAL_SEC}s... (Press Ctrl+C to stop)\n")

    while True:
        time.sleep(POLL_INTERVAL_SEC)
        now = datetime.now().strftime("%H:%M:%S")
        changes = []

        for target in HTTP_TARGETS:
            name = target["name"]
            status, body_hash, txt = check_http(target["url"], target.get("method", "GET"))
            if status == "NET_ERR":
                print(f"[{now}] [HTTP] {name}: NET_ERR ({body_hash})")
                continue
            baseline = http_base[name]
            if status != baseline["status"]:
                changes.append(f"HTTP {name}: {baseline['status']} -> {status}")
                baseline["status"] = status
                baseline["hash"] = body_hash
            elif baseline["mode"] == "strict" and body_hash != baseline["hash"]:
                changes.append(f"HTTP {name}: body changed (status={status}, {' '.join(txt[:80].split())})")
                baseline["hash"] = body_hash

        for target in TCP_TARGETS:
            name = target["name"]
            state, msg = check_tcp(target["host"], target["port"])
            if state != tcp_base[name]:
                changes.append(f"TCP {name}: {tcp_base[name]} -> {state} ({msg})")
                tcp_base[name] = state

        for host in DNS_HOSTS:
            ips = check_dns(host)
            if ips and ips != dns_base[host]:
                changes.append(f"DNS {host}: {list(dns_base[host])} -> {list(ips)}")
                dns_base[host] = ips

        if changes:
            summary = " | ".join(changes)
            trigger_alarm("Silver Palace Monitor", summary)
        else:
            print(f"[{now}] All targets stable (no changes detected).")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopped.")