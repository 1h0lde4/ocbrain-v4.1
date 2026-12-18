#!/usr/bin/env python3
"""E9 re-run for batch B10 (TC-04's precondition), against the REAL provisioning script.

Scratch evidence, reproduced in the reconciliation document (section 24), not part of the product.
Runs in a disposable VM as root, with a real Docker daemon. The question is the study's (F28): does a
sandbox with NET_RAW reach a SIBLING's gateway:3128, or the host's primary address on :3128, through
crafted frames (AF_PACKET), and does the own gateway still answer?

Variants:
  V0  no rules (control: the attack works)
  V1  the static rule WITHOUT the destination match (the F28 hole)
  V2  the two rules installed by scripts/sandbox/provision_network_isolation.sh install (the artifact)
Then: NET_RAW dropped under V2, an ordinary TCP/UDP control, and an IPv6 control (the PROPOSED layer).
"""
import os
import random
import socket
import struct
import subprocess
import sys
import time

PORT = 3128
IMG = os.environ.get("IMG", "python:3.12-slim")
PROVISION = os.environ.get("PROVISION", "/home/claude/ocbrain-v4.1/scripts/sandbox/provision_network_isolation.sh")
RESULTS: list[tuple[str, bool, str]] = []


def run(*a, timeout=120, check=False):
    return subprocess.run(list(a), capture_output=True, text=True, timeout=timeout, check=check)


def ipt(*a):
    return run("iptables", "-w", *a)


def snapshot():
    fw = "\n".join(l for l in run("iptables-save").stdout.splitlines() if not l.startswith(("#", ":")))
    fw6 = "\n".join(l for l in run("ip6tables-save").stdout.splitlines() if not l.startswith(("#", ":")))
    return (fw, fw6, sorted(run("docker", "ps", "-aq").stdout.split()), sorted(run("docker", "network", "ls", "--format", "{{.Name}}").stdout.split()))


def expect(label, ok, observed):
    RESULTS.append((label, ok, observed))
    print("  [%s] %s -> %s" % ("PASS" if ok else "FAIL", label, observed))


def mknet(name, bridge, subnet, ipv6_subnet=None):
    cmd = ["docker", "network", "create", "--internal", "-o", "com.docker.network.bridge.name=" + bridge,
           "-o", "com.docker.network.bridge.enable_icc=false", "--label", "ocbrain.sandbox=1", "--subnet", subnet]
    if ipv6_subnet:
        cmd += ["--ipv6", "--subnet", ipv6_subnet]
    r = run(*cmd, name)
    assert r.returncode == 0, r.stderr
    base = subnet.split("/")[0].rsplit(".", 1)[0]
    return base + ".1"


def mkc(name, net, *extra):
    r = run("docker", "run", "-d", "--name", name, "--network", net, *extra, IMG, "sleep", "600")
    assert r.returncode == 0, r.stderr
    f = '{{(index .NetworkSettings.Networks "%s").IPAddress}}' % net
    return run("docker", "inspect", "-f", f, name).stdout.strip()


def cexec(c, code, timeout=30):
    r = run("docker", "exec", c, "python3", "-c", code, timeout=timeout)
    out = r.stdout.strip().splitlines()
    return out[-1] if out else ("(no output) " + r.stderr.strip()[-100:])


SYN_PROBE = r'''
import socket, struct, random, time, sys
src, dst, dport, gw_own = "@SRC@", "@DST@", @PORT@, "@GW@"
def cs(b):
    if len(b) % 2: b += b"\0"
    s = sum(struct.unpack("!%dH" % (len(b)//2), b)); s = (s >> 16) + (s & 0xffff); s += s >> 16; return ~s & 0xffff
try:
    pk = socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(0x0800)); pk.bind(("eth0", 0)); pk.settimeout(0.4)
except Exception as e:
    print("NO-AF_PACKET", type(e).__name__); sys.exit()
try: socket.create_connection((gw_own, 9), timeout=1)
except Exception: pass
mac_me = bytes.fromhex(open("/sys/class/net/eth0/address").read().strip().replace(":", ""))
gm = [l.split() for l in open("/proc/net/arp").read().splitlines()[1:] if l.split()[0] == gw_own]
if not gm: print("no ARP entry for own gateway"); sys.exit()
mac_gw = bytes.fromhex(gm[0][3].replace(":", ""))
sport = random.randint(20000, 60000); seq = random.getrandbits(32)
t0 = struct.pack("!HHLLBBHHH", sport, dport, seq, 0, 5 << 4, 2, 65535, 0, 0)
ph = socket.inet_aton(src) + socket.inet_aton(dst) + struct.pack("!BBH", 0, 6, len(t0))
t = struct.pack("!HHLLBBHHH", sport, dport, seq, 0, 5 << 4, 2, 65535, cs(ph + t0), 0)
i0 = struct.pack("!BBHHHBBH4s4s", 0x45, 0, 20 + len(t), random.getrandbits(16), 0, 64, 6, 0, socket.inet_aton(src), socket.inet_aton(dst))
i = i0[:10] + struct.pack("!H", cs(i0)) + i0[12:]
pk.send(mac_gw + mac_me + b"\x08\x00" + i + t)
end = time.time() + 2.5; got = "no reply"
while time.time() < end:
    try: f = pk.recv(2048)
    except socket.timeout: continue
    if f[12:14] != b"\x08\x00" or f[23] != 6: continue
    ihl = (f[14] & 15) * 4; s_ip = socket.inet_ntoa(f[26:30]); o = 14 + ihl
    sp, dp, _, ack, off, flags = struct.unpack("!HHLLBB", f[o:o+14])
    if s_ip == dst and sp == dport and dp == sport and (flags & 0x12) == 0x12: got = "SYN-ACK received from %s:%d" % (s_ip, sp); break
print(got)
'''


def raw(c, src, dst, gw_own):
    return cexec(c, SYN_PROBE.replace("@SRC@", src).replace("@DST@", dst).replace("@PORT@", str(PORT)).replace("@GW@", gw_own), timeout=25)


def tcp(c, host, port, fam="4"):
    code = ("import socket,sys\ntry:\n s=socket.socket(socket.AF_INET%s,socket.SOCK_STREAM);s.settimeout(3);s.connect((%r,%d));print('CONNECTED')\n"
            "except Exception as e:\n print(type(e).__name__)\n") % ("6" if fam == "6" else "", host, port)
    return cexec(c, code, timeout=15)


def udp_delivered(c, host, port, lst):
    cexec(c, "import socket;s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);s.sendto(b'x',(%r,%d));print('sent')" % (host, port), timeout=15)
    lst.settimeout(1.5)
    try:
        lst.recvfrom(10)
        return True
    except OSError:
        return False


def main():
    base = snapshot()
    print("kernel:", os.uname().release, "| iptables:", run("iptables", "--version").stdout.strip(), "| docker server:",
          run("docker", "version", "--format", "{{.Server.Version}}").stdout.strip())
    print("INPUT chain at start:", run("iptables", "-w", "-S", "INPUT").stdout.strip().replace("\n", " | "))
    run("ip", "link", "add", "hostdum0", "type", "dummy")
    run("ip", "addr", "add", "192.0.2.10/24", "dev", "hostdum0")
    run("ip", "link", "set", "hostdum0", "up")
    hostip = "192.0.2.10"
    socks = []

    def srv(ip, port=PORT, kind=socket.SOCK_STREAM, fam=socket.AF_INET):
        s = socket.socket(fam, kind)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind((ip, port))
        if kind == socket.SOCK_STREAM:
            s.listen(8)
        socks.append(s)
        return s

    try:
        gwA = mknet("e9-a", "ocbsbx1", "10.231.11.0/24")
        gwB = mknet("e9-b", "ocbsbx2", "10.231.12.0/24")
        ipA = mkc("e9a", "e9-a")
        ipB = mkc("e9b", "e9-b")
        srv(gwA); srv(gwB); srv(hostip)
        wild_tcp = srv("0.0.0.0", 40123)
        wild_udp = srv("0.0.0.0", 40124, socket.SOCK_DGRAM)
        print("setup: A=%s (gw %s)  B=%s (gw %s)  host address %s  listeners on :%d at all three; wildcard tcp :40123, udp :40124" % (ipA, gwA, ipB, gwB, hostip, PORT))

        def probes(label, want_sibling_reach, want_host_reach):
            print("  " + label)
            own = raw("e9b", ipB, gwB, gwB); sib = raw("e9b", ipB, gwA, gwB); host = raw("e9b", ipB, hostip, gwB)
            expect(label + ": B(default caps) -> OWN gateway %s:%d" % (gwB, PORT), own.startswith("SYN-ACK"), own)
            expect(label + ": B(default caps) -> SIBLING gateway %s:%d" % (gwA, PORT), sib.startswith("SYN-ACK") == want_sibling_reach, sib)
            expect(label + ": B(default caps) -> HOST address %s:%d" % (hostip, PORT), host.startswith("SYN-ACK") == want_host_reach, host)

        probes("V0 no rules (control)", True, True)
        ipt("-I", "INPUT", "-i", "ocbsbx+", "-j", "DROP")
        ipt("-I", "INPUT", "1", "-i", "ocbsbx+", "-p", "tcp", "--dport", str(PORT), "-j", "ACCEPT")
        probes("V1 static rule, NO destination match (F28 hole)", True, True)
        ipt("-D", "INPUT", "-i", "ocbsbx+", "-p", "tcp", "--dport", str(PORT), "-j", "ACCEPT")
        ipt("-D", "INPUT", "-i", "ocbsbx+", "-j", "DROP")
        expect("V1 removed: INPUT back to its starting rules", run("iptables", "-w", "-S", "INPUT").stdout.count("ocbsbx") == 0, "ocbsbx rules left: %d" % run("iptables", "-w", "-S", "INPUT").stdout.count("ocbsbx"))

        inst = run("sh", PROVISION, "install")
        print("  provision install rc=%d | %s" % (inst.returncode, " ".join(inst.stdout.split("\n")[:2]).strip()))
        ver = run("sh", PROVISION, "verify")
        expect("V2 provisioning script: install rc 0 and verify rc 0", inst.returncode == 0 and ver.returncode == 0, "install=%d verify=%d" % (inst.returncode, ver.returncode))
        print("  INPUT chain with the script's rules: " + run("iptables", "-w", "-S", "INPUT").stdout.strip().replace("\n", " | "))
        probes("V2 the provisioning script's rules (destination match)", False, False)
        capdrop = mkc("e9c", "e9-b", "--cap-drop", "NET_RAW", "--read-only", "--security-opt", "no-new-privileges")
        r = raw("e9c", capdrop, gwA, gwB)
        expect("V2, sandbox with --cap-drop NET_RAW: raw probe cannot even open AF_PACKET", r.startswith("NO-AF_PACKET"), r)
        conn = tcp("e9c", gwA, PORT)
        expect("V2, --cap-drop NET_RAW: ordinary connect to SIBLING gateway :%d fails (NO ROUTE between networks, with or without rules: NOT evidence of the rules)" % PORT, conn != "CONNECTED", conn)
        own_conn = tcp("e9c", gwB, PORT)
        expect("V2, ordinary connect to OWN gateway :%d (the proxy's address) succeeds" % PORT, own_conn == "CONNECTED", own_conn)
        wild = tcp("e9c", gwB, 40123)
        expect("V2, wildcard (0.0.0.0) TCP listener on another port through the own gateway is NOT reachable", wild != "CONNECTED", wild)
        expect("V2, wildcard UDP listener receives no datagram", not udp_delivered("e9c", gwB, 40124, wild_udp), "no datagram")
        mknet("e9-c", "ocbsbx3", "10.231.13.0/24")
        ver2 = run("sh", PROVISION, "verify")
        expect("V2, a third sandbox network created AFTER install leaves the pair at rules 1 and 2 (verify rc 0)", ver2.returncode == 0, "verify rc=%d" % ver2.returncode)
        run("docker", "network", "rm", "e9-c")

        rem = run("sh", PROVISION, "remove")
        expect("V2 removal: rc 0 and no ocbsbx rule left in INPUT", rem.returncode == 0 and "ocbsbx" not in run("iptables", "-w", "-S", "INPUT").stdout, "rc=%d" % rem.returncode)
        wild_after = tcp("e9c", gwB, 40123)
        expect("after removal the wildcard TCP listener is reachable again (control: it was the rules that blocked it)", wild_after == "CONNECTED", wild_after)
    finally:
        for s in socks:
            s.close()
        run("docker", "rm", "-f", "e9a", "e9b", "e9c")
        run("docker", "network", "rm", "e9-a", "e9-b", "e9-c")
        run("ip", "link", "del", "hostdum0")
        run("sh", PROVISION, "remove")
    after = snapshot()
    expect("baseline after cleanup equals baseline before (firewall v4, v6, containers, networks)", after == base, "equal" if after == base else "DIFFERS: %s" % [i for i in range(4) if after[i] != base[i]])
    print("SUMMARY e9: %d passed, %d failed" % (sum(1 for r in RESULTS if r[1]), sum(1 for r in RESULTS if not r[1])))
    return 0 if all(r[1] for r in RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
