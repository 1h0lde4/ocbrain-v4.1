#!/usr/bin/env python3
"""IPv6 control for the PROPOSED layer (register Q34-3), against the REAL provisioning script, on a kernel
with an IPv6 stack and a real Docker daemon. Scratch evidence (reproduced in section 24), not product code.
Question: with an IPv6-enabled sandbox network (which the B11 guard will refuse to create), does the script's
ip6tables DROP stop a sandbox reaching a host listener over IPv6, and is it the rule that does it?"""
import os, socket, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import e9_rerun as e
run, expect, mknet, mkc, tcp = e.run, e.expect, e.mknet, e.mkc, e.tcp

def main():
    base = e.snapshot()
    print("kernel:", os.uname().release, "| ip6tables:", run("ip6tables", "--version").stdout.strip(), "| /proc/sys/net/ipv6:", os.path.isdir("/proc/sys/net/ipv6"))
    s = None
    try:
        gw4 = mknet("e10-a", "ocbsbx5", "10.231.21.0/24", "fd00:231:21::/64")
        ip4 = mkc("e10a", "e10-a")
        r = run("docker", "inspect", "-f", '{{(index .NetworkSettings.Networks "e10-a").GlobalIPv6Address}}', "e10a")
        ip6 = r.stdout.strip()
        gw6 = run("docker", "network", "inspect", "-f", "{{range .IPAM.Config}}{{.Gateway}} {{end}}", "e10-a").stdout.split()
        gw6 = [g for g in gw6 if ":" in g][0]
        print("setup: container v4 %s v6 %s | gateway v6 %s" % (ip4, ip6, gw6))
        s = socket.socket(socket.AF_INET6, socket.SOCK_STREAM); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("::", 40125)); s.listen(8)
        c0 = tcp("e10a", gw6, 40125, "6")
        expect("V0 no rules: IPv6 TCP from the sandbox to a wildcard host listener through the gateway", c0 == "CONNECTED", c0)
        inst = run("sh", e.PROVISION, "install")
        print("  install output: " + " | ".join(l for l in inst.stdout.splitlines() if l.strip()))
        expect("provisioning script installed both families (rc 0, ipv6 line present)", inst.returncode == 0 and "ipv6" in inst.stdout, "rc=%d" % inst.returncode)
        print("  ip6tables INPUT: " + run("ip6tables", "-w", "-S", "INPUT").stdout.strip().replace("\n", " | "))
        ver = run("sh", e.PROVISION, "verify")
        expect("verify rc 0 with the IPv6 rule present", ver.returncode == 0, "rc=%d" % ver.returncode)
        c1 = tcp("e10a", gw6, 40125, "6")
        expect("V2 script rules: the same IPv6 connect is dropped", c1 != "CONNECTED", c1)
        run("ip6tables", "-w", "-D", "INPUT", "1")
        ver2 = run("sh", e.PROVISION, "verify")
        expect("verify rc 2 when only the IPv6 rule is deleted by hand", ver2.returncode == 2, "rc=%d" % ver2.returncode)
        run("sh", e.PROVISION, "remove")
        rr = run("sh", e.PROVISION, "install")
        expect("reinstall after drift (remove, install) rc 0", rr.returncode == 0, "rc=%d" % rr.returncode)
        run("sh", e.PROVISION, "remove")
        c2 = tcp("e10a", gw6, 40125, "6")
        expect("after removal the IPv6 connect succeeds again (it was the rule)", c2 == "CONNECTED", c2)
    finally:
        if s: s.close()
        run("docker", "rm", "-f", "e10a"); run("docker", "network", "rm", "e10-a"); run("sh", e.PROVISION, "remove")
    after = e.snapshot()
    expect("baseline after cleanup equals baseline before", after == base, "equal" if after == base else "DIFFERS")
    print("SUMMARY e10: %d passed, %d failed" % (sum(1 for x in e.RESULTS if x[1]), sum(1 for x in e.RESULTS if not x[1])))
    return 0 if all(x[1] for x in e.RESULTS) else 1
sys.exit(main())
