# B05: H2 bounded comparative study (address-less per-sandbox network + sidecar proxy)

- **Status:** DRAFT for owner review. Committed to branch `integration/sandbox-network-isolation/b05-h2-comparative-study` (cut from `sandbox-network-isolation/b01-base`); no pull request. Nothing in this document selects a design (batch invariant); it is an input to decision gate DG-1.
- **Workstream / batch:** `sandbox-network-isolation`, batch B05 (master specification §13 and the B05 batch table, spec blob `f62ea931cb4e` at candidate commit `61a21d4`).
- **Authorization:** owner answer "Yes, four-hour ceiling (Recommended)": draft locally; at the ceiling stop and report each of the four criteria as VERIFIED, UNVERIFIED or OPEN; IPv6 stays UNVERIFIED without an IPv6-capable host; no branch or push without asking. Follow-up, owner answer of 2026-12-03 ("Yes, yes for b05"): the working-time reading of the ceiling is confirmed, and the study may be committed to the branch above and pushed, with no pull request.
- **Time accounting:** start 2026-11-30T11:14:54Z. The session was blocked by the account's 5-hour usage limit from about 11:23Z to 21:07Z (no work in that interval). I counted the ceiling as working time. That reading was confirmed by the owner on 2026-12-03. Working time used for this study, including writing: see §10.
- **Status vocabulary** (the spec's): VERIFIED (observed in a run described here), UNVERIFIED (could not be tested), OPEN (needs a ruling or more work). Evidence kinds are labelled OBSERVED (a run in an appendix), CODE-READ, DOC-READ, REASONED. REASONED is never used as the basis of a VERIFIED mark.

## 1. Question

Spec §13 asks four things of H2 (a per-sandbox network whose host bridge has no IPv4 address, with the allowlist proxy in a sidecar container) against the T-FW baseline: **Privilege** (any host privilege beyond the Docker socket?), **Lifecycle** (sidecar create/destroy ordering under D10/D11, orphans), **IPv4/IPv6** (does an address-less bridge also remove IPv6 exposure?), **Sidecar complexity** (can a sandbox reach only the sidecar with ICC off and no bridge address? does `AllowlistProxy` run unchanged in a sidecar? is the sidecar's own egress a second F6?). Each criterion below is split into sub-questions so each answer carries one mark.

## 2. Answers at a glance

| # | Sub-question | Mark | Answer in one line | Findings |
|---|---|---|---|---|
| P1 | Does building and running the H2 topology need host privilege beyond the Docker socket? | VERIFIED | No. A caller with uid 65534, only the `docker` group, an empty capability bounding set and `no_new_privs` created the address-less network, the sidecar and the sandbox. The same caller could not change iptables. | B05-F2 |
| P2 | Does the address-less bridge alone close F6 against the specification's attacker (uid 0, default capabilities including `NET_RAW`)? | VERIFIED (negative) | No, on this host. A `NET_RAW` sandbox delivered UDP datagrams to a host service bound to `0.0.0.0` (3 of 3 frames) when `rp_filter` was 0. At `rp_filter` 1 or 2: 0 of 3. With `NET_RAW` dropped the raw socket cannot be created (EPERM). TCP cannot complete (no return route). | B05-F9 |
| P3 | Is the closure of P2 achievable without a host privilege? | OPEN | Dropping `NET_RAW` per container is Docker-API-only and was observed to remove the raw-socket path; `rp_filter` is a host-wide root sysctl. Whether either is sufficient and portable was not established. | B05-F9 |
| L1 | Does create/destroy ordering of network, sidecar and sandbox behave predictably? | VERIFIED (Docker CLI level) | Out-of-order removal fails loudly (`has active endpoints`); loss of the sidecar leaves the sandbox with no path (fail-closed); a restarted sidecar recovers at the same address. | B05-F10 |
| L2 | Does the topology leave orphans, and can they be found? | VERIFIED (Docker CLI level) | Yes: after orchestrator death at every step, after wrong-order teardown and after a daemon kill. Everything was found and removed by a label sweep (containers first, then networks). | B05-F10 |
| L3 | How does the sidecar interact with D10/D11 outcome classification inside `DockerBackend`? | OPEN | Not testable without backend code (out of scope). A sidecar death is a new cause that classification would have to attribute (REASONED). | §4.5 |
| L4 | What does the sidecar add per cycle? | VERIFIED (indicative) | One extra container, one extra network attachment, about 2.2x wall time per create+destroy cycle (create 2.4x, destroy 2.0x; 5 cycles each, one host, means of the recorded values). | B05-F10 |
| I1 | Is IPv4 exposure to the host removed for an ordinary sandbox? | VERIFIED | Yes: no IPv4 address and no connected route on the host bridge; host listener unreachable (EHOSTUNREACH) from all address-less shapes. | B05-F1, F3 |
| I2 | Does an address-less bridge also remove IPv6 exposure? | UNVERIFIED | This kernel has IPv6 disabled (`ipv6.disable=1`); Docker refused `--ipv6` networks here. The Docker documentation read says nothing about the bridge's IPv6 state in `isolated` mode. | B05-F13 |
| C1 | Can a sandbox reach the sidecar and nothing else with ICC off and no bridge address? | VERIFIED | ICC off blocks the sidecar too (sandbox to sidecar timed out). With ICC on, on a network holding only the pair, the sandbox reached the sidecar and, with ordinary sockets, nothing else. Conditions: an internal network (DNS, B05-F12) and `NET_RAW` handling (P2). | B05-F4, F5, F9, F12 |
| C2 | Does `AllowlistProxy` run unchanged in a sidecar? | VERIFIED | Yes (repo blob `c603deaa8ac6` mounted read-only, not modified). It must bind the sidecar's address on the sandbox-side network; a wildcard bind also exposes it on the egress side. | B05-F5, F6, F15 |
| C3 | Is the sidecar's own egress a second F6? | VERIFIED (present) | Yes, without a host rule: a container on an egress-capable Docker network reaches host services bound to `0.0.0.0` through that network's gateway; through the proxy this needs an allowlisted name that resolves to the gateway. Host loopback-only services are not reachable from the sidecar (they are from today's host-side proxy). | B05-F8 |

## 3. Environment and method

Every experiment states its environment (spec requirement). One environment was used for all of them.

| Item | Value |
|---|---|
| Date and host | 2026-11-30; Firecracker microVM `vm`, kernel `6.18.44-fc-v880`, Ubuntu 24.04.5 |
| Docker | Engine 29.10.0 (server build `06db173`), containerd v2.4.2, runc 1.5.3, cgroup v1, storage `overlay2`, firewall backend `iptables` (variant `nf_tables`, iptables v1.8.10). Earlier studies used 29.1.3 (B3 study) and 29.8.2 (B01 to B03 evidence). The nftables firewall backend was not tested. |
| Daemon | Started by hand at the start of each tool call and stopped at its end (the daemon does not survive between calls here). No `daemon.json`. |
| Image | `ocbrain-test/b05:local` (id `4a4fbc4cac75`), 58 MB, built with `docker import` from this host's own `bash`, coreutils, `python3` 3.13.18 and its libraries (no registry is reachable). It is not a product image and not the `ocbrain-test/base:local` image of earlier studies. |
| Proxy under test | `core/sandbox/backends/_net_proxy.py` from candidate commit `61a21d4`, git blob `c603deaa8ac6`, sha256 `38988c06edb2b663af8523bd09fde08e86ddfd426e1fdfc2f9e9c11c278e669d`, mounted read-only and never modified. The only new code is a driver of about 10 lines (the `sidecar` subcommand of `probe.py`). |
| Network of the host | `eth0` 192.0.2.2/24, default via 192.0.2.1; `docker0` present; `net.ipv4.ip_forward=1`; `rp_filter` all/default/eth0 = 0 at start (changed temporarily in one experiment and restored, §4.6). |
| IPv6 | `ipv6.disable=1` on the kernel command line; `/proc/sys/net/ipv6` does not exist. |
| Attacker model | The spec's: uid 0 in the sandbox, Docker's default capability set (CapEff `00000000a80425fb`, includes `NET_RAW`), unless a row says `--cap-drop NET_RAW`. |
| Level | Everything ran through the Docker CLI against a live daemon. **No `DockerBackend` code was used or changed**, and no repository file was modified. |
| Repetition | Each experiment ran once unless stated. Timings are single-run and indicative. |
| Network shapes | `ctl` ordinary bridge (control); `inh` `inhibit_ipv4=true`; `iso` `--internal` plus `gateway_mode_ipv4=isolated`; `intl` `--internal` only. Each with ICC on unless `off` is stated. Subnets are 10.241.x.0/24 chosen explicitly. |

Method per experiment: snapshot iptables, start the daemon, create resources labelled `b05`, observe, remove by label, stop the daemon, compare the snapshot. After every run: 0 labelled containers and 0 labelled networks left. Docker leaves its own chains in the firewall after the daemon exits, so the per-run "before/after" comparison differs by Docker's chains only. The VM was rebooted between sessions; when checked afterwards (2026-12-01T09:23Z) the firewall was in its pre-study empty state (policies ACCEPT, no rules).

## 4. Findings

### 4.1 Privilege (P1 to P3)

**B05-F2 (OBSERVED, X1).** As uid 65534 with groups `nogroup,docker`, `CapEff=0`, `CapBnd=0`, `NoNewPrivs=1` (set up with `setpriv`), the caller created an `inhibit_ipv4` network, started a sidecar and a sandbox on it, and the host bridge showed no IPv4 address. The same caller's `iptables -I INPUT ...` failed with "Could not fetch rule set generation id: Permission denied" (rc 4); root with full capabilities succeeded. This reproduces the B3 study's F13 for the firewall side and shows the H2 topology needs no caller capability. Limits: Docker socket access is itself root-equivalent (the same trust level as the B3 ruling D2 treats a Docker-socket helper); one host, one engine version.

**B05-F9 (OBSERVED, X6) the address-less bridge alone does not close F6 against a `NET_RAW` sandbox on this host.** From a sandbox with Docker's default capabilities on an `inh` and on an `iso` network, crafted Ethernet frames (a raw `AF_PACKET` socket; source IP = the sandbox's own address; destination = the host's `eth0` address, 192.0.2.2, UDP port 41002) were delivered to a host UDP listener bound to `0.0.0.0` (3 of 3 frames each; also with the broadcast MAC instead of the bridge MAC; also to the host's address on another bridge). The same frames reached the host from the `ctl` control, so the harness is valid. Further observations:

| Condition | `ctl` (has address) | `inh` | `iso` |
|---|---|---|---|
| `rp_filter` all = 0 (this host's value) | 3 of 3 delivered | 3 of 3 | 3 of 3 |
| `rp_filter` all = 1 (strict), set for the run | 3 of 3 | 0 of 3 | 0 of 3 |
| `rp_filter` all = 2 (loose), set for the run | 3 of 3 | 0 of 3 | 0 of 3 |
| TCP SYN to the host's TCP listener; any reply seen by the sender | SYN-ACK seen (control) | none | none |
| UDP to a sibling sidecar's egress-side address (other bridge), positive control passed | 0 of 3 | 0 of 3 | 0 of 3 |
| Sandbox with `--cap-drop NET_RAW`: raw socket creation | n/a | EPERM | n/a |

Reading: delivery is one-way (the host has no route back to the sandbox's subnet through the address-less bridge, so no TCP handshake completes), cross-bridge forwarding to the sibling's address was blocked by Docker's own rules in every shape, and the delivery depends on a host sysctl (`rp_filter`) and on `NET_RAW`. Why loose mode (2) also dropped the frames although the host has a default route was not investigated. Under the specification's attacker model (`NET_RAW` present, OD-8 keeps DEBT-041 off the critical path because T-FW's destination match defeats the `NET_RAW` attack, F28) this is the difference that matters: H2's addressing change does not play the role of that match. UDP datagrams only were exercised; ICMP and other protocols were not (the image has no `ping`).

**P3 (OPEN).** Two controls were seen to remove the path (`--cap-drop NET_RAW`, observed as EPERM on raw-socket creation only; `rp_filter` ≥ 1, observed on this host only). Neither was assessed for completeness (other ways to regain raw capability, other protocols) or portability (distribution defaults for `rp_filter` differ; it is host-wide; changing it needs root and persistent configuration, which is a host-level provisioning step of the kind P1 says H2 otherwise avoids).

### 4.2 Addressing and ordinary reach (I1)

**B05-F1 (OBSERVED, X1, X2).** On Docker 29.10.0 both `inhibit_ipv4=true` and `gateway_mode_ipv4=isolated` (which Docker requires to be combined with `--internal`, DOC-READ) leave the host bridge without an IPv4 address (`SIOCGIFADDR`: "Cannot assign requested address") and without a connected route for the subnet (`/proc/net/route` shows routes only for the control bridges). Refinement of the B3 study's F23: on this engine `inhibit_ipv4` with an explicit `--subnet` still records a gateway in IPAM (10.241.2.1) and containers on it get a default route via that non-existent address (a connect to the `.1` address returns EHOSTUNREACH); `isolated` records no valid gateway (`invalid IP`) and containers have no default route (ENETUNREACH to other subnets). The container-side default-route counts printed by the first experiment (X1) are invalid (the image has no `awk`) and are not used; the route observations come from X2, X3 and X4. F23 recorded no gateway on 29.1.3; whether the difference is the engine version or the explicit `--subnet` was not isolated.

**B05-F3 (OBSERVED, X2, X3).** A sandbox's ordinary connect to the host listener through the `.1` address succeeded on the controls (`ctl`, and `ctl` with ICC off, consistent with the B3 study's F7 remark that F6 persists with ICC off) and failed with EHOSTUNREACH on every address-less shape; the host listener's log shows accepts only from control networks.

### 4.3 Sidecar reachability and complexity (C1, C2)

**B05-F4 (OBSERVED, X2).** Sandbox to sidecar on the same network: connected with ICC on (`inh`, `iso`); TIMEOUT with ICC off (`inh`, `iso`, and an ordinary bridge). So the spec's phrase "reach the sidecar with ICC off" has a negative answer: ICC off blocks the sidecar as well, and the isolation of H2 rests on per-sandbox network membership (only the pair is on the network), not on ICC.

**B05-F5 (OBSERVED, X3, X5).** With the unmodified proxy in a sidecar attached to the per-sandbox network (`inh` and `iso` shapes) and to a shared egress network `E`, the sandbox's plain-HTTP request through the proxy to an allowed upstream returned 200 with the upstream's body; a CONNECT to it returned 200 (tunnelled data was seen in X5: the host listener's banner arrived through the tunnel); a request for a non-allowed upstream returned 403. Direct connects from the sandbox to the upstream (EHOSTUNREACH on `inh`, ENETUNREACH on `iso`), to the sidecar's egress-side address (same errors) and to the host through `.1` (EHOSTUNREACH) failed. In X3 the CONNECT probe's tunnel-data read came back empty; that was a probe defect (it waited for a fixed byte count) and was fixed before X5.

**B05-F6 (OBSERVED, X3).** `AllowlistProxy(bind_ip, allowed_hosts)` needs the sidecar's address on the sandbox-side network as `bind_ip`. Bound to that address, the proxy refused connections arriving on the sidecar's egress-side address (ECONNREFUSED from a peer on `E`); a second instance bound to `0.0.0.0` was reachable from that peer. The orchestrator must therefore know or assign the sidecar's sandbox-side address before the proxy starts (here: `--ip` on a network with an explicit subnet). With a shared `E`, all sidecars sit on one L2 segment; the bind address is what keeps their proxies off it.

**B05-F7 (OBSERVED, X4) gateway selection.** A sidecar on two networks gets one default route. With the sandbox-side network `inh` (non-internal, so it has a recorded gateway; created with the container, `E` connected second, and named `aa_...` so it sorts before `zz_egr`), the default route pointed at the non-existent sandbox-side gateway and an outbound connect from the sidecar failed with EHOSTUNREACH; adding `--gw-priority 100` when attaching `E` fixed it. Which rule picks the winner without a priority (name order or attachment order) was not isolated (the option's text: "Highest gw-priority provides the default gateway", DOC-READ). With the sandbox-side network `iso` (internal, no gateway) the default route was via `E` in both the plain and the priority variant. The minimum Docker version for `--gw-priority`, `gateway_mode_ipv4=isolated` and `inhibit_ipv4` was not established (the documentation pages read give no version notes): UNKNOWN.

**B05-F15 (OBSERVED, X11).** The sidecar ran and served the sandbox with `--cap-drop ALL`, `--read-only`, `--security-opt no-new-privileges`, `--user 65534:65534`, `--pids-limit 64`, `--memory 64m` (CapEff 0, NoNewPrivs 1). This is a feasibility check of a restricted profile, not a hardening review.

**B05-F12 (OBSERVED, X10) the DNS path.** A sandbox on the `ctl` and on the non-internal `inh` shape resolved `github.com` through Docker's embedded resolver (`nameserver 127.0.0.11` forwarding to the host's resolver) and the peer container's name; on `iso` and on `intl` (both `--internal`) `github.com` failed to resolve and the peer's name resolved. So bare `inhibit_ipv4` gives a sandbox a name-resolution path to the outside (a possible exfiltration channel) that the `--internal` shapes do not have. H2 as evaluated therefore means `isolated` plus `--internal`, not bare `inhibit_ipv4`. T-FW's per-sandbox networks are `--internal` too (spec §4.1), so this is not a difference between the two; it is a condition on H2.

### 4.4 The sidecar's own egress (C3)

**B05-F8 (OBSERVED, X5; CODE-READ).** A container on an egress-capable network reached a host listener bound to `0.0.0.0` through that network's gateway address, in the default `nat` mode and in `routed` mode (CONNECTED, banner received) and was refused for a listener bound to `127.0.0.1` only (ECONNREFUSED). On an `inhibit_ipv4` network the same attempts gave EHOSTUNREACH; such a network has no host address to route or NAT through (a sidecar whose default gateway was an `inhibit_ipv4` network could not reach `1.1.1.1:443`, EHOSTUNREACH, B05-F7), so it is not an egress option. Through the proxy: a sidecar allowlisting a name that `/etc/hosts` (standing in for DNS controlled by the allowed name's owner) mapped to the egress gateway relayed a sandbox's CONNECT to the host's `0.0.0.0` listener (200, banner through the tunnel); a name mapped to `127.0.0.1` produced 502 because the sidecar's loopback is its own. For comparison the proxy as it runs today, on the host, with `127.0.0.1` allowlisted, relayed a CONNECT to the host's loopback-only listener (200, banner through the tunnel). `_handle_connect` and `_handle_plain_http` call `socket.create_connection((host, port))` with no check of the resolved address class (CODE-READ, `_net_proxy.py`). So: the sidecar's egress network is a second F6 in the sense the spec asks about (a path to host services bound to `0.0.0.0`, reachable only via an allowlisted name or IP that points at the gateway), narrower than today's host-side proxy, which can also reach loopback-only services. Closing it natively was not found: the host address on the egress bridge is intrinsic to external connectivity (nat and routed both). One native candidate was probed (B05-F14, below). Filtering resolved addresses inside the proxy would be a product change and was not tested.

**B05-F14 (OBSERVED, X9; exploratory, not one of the four criteria).** A container on a `macvlan` network (parent `eth0`) could not reach the host's own `eth0` address (EHOSTUNREACH), consistent with kernel macvlan parent/child isolation. Its external reachability could not be shown here (the gateway and `1.1.1.1:443` timed out, an environment limit of this L2), so whether a macvlan egress network is usable as a sidecar egress is OPEN, and it needs an L2 that accepts extra MAC addresses.

### 4.5 Lifecycle (L1 to L4)

**B05-F10 (OBSERVED, X7, X10; Docker CLI level, not DockerBackend).** Create order used: network, then sidecar (`docker create`, `docker network connect --gw-priority 100 --ip ... E`, `docker start`), then sandbox. Destroy order: sandbox, sidecar, network.

| Observation | Result |
|---|---|
| Wall time per create and per destroy, 5 cycles each, one host | H2: up 0.50 to 0.75 s, down 0.56 to 0.82 s. Baseline (network plus one container, no sidecar, no egress network): up 0.23 to 0.28 s, down 0.27 to 0.37 s. About 2.2x on the means (create 2.4x, destroy 2.0x). Indicative only |
| `docker network rm` while sidecar and sandbox are attached | Refused with an error naming both endpoints |
| Sidecar removed while the sandbox runs | Sandbox's proxy request TIMEOUT; direct connect to the upstream EHOSTUNREACH; the network could not be removed while the sandbox stayed attached |
| Sidecar killed (SIGKILL), no restart policy | Sandbox gets EHOSTUNREACH; `docker start` of the same sidecar restored service at the same address and port (static `--ip`) |
| Orchestrator dies after each creation step (network only; sidecar created; connected; started; sandbox started) | 1 network and 0, 1, 1, 1, 2 containers remained (running 0, 0, 0, 1, 2); a sweep by label (containers first, then networks) left 0 of each |
| Sweep in the wrong order (networks first) | Network removal refused (`active endpoints`), network remained |
| 10 cycles in parallel; 2 killed at 1.2 s; the rest left running, torn down in order, or torn down with the network first | 8 labelled networks and 10 labelled containers (9 running) remained before the sweep; 0 after the label sweep. The counts are consistent with: 4 left-running cycles (1 network, 2 containers each), 2 wrong-order teardowns (1 network each, containers removed) and 2 killed cycles (partial), 2 cycles torn down cleanly; the split for the killed cycles was not recorded. Random modes, one run |
| `dockerd` killed with SIGKILL while the topology ran, then restarted | Sidecar and sandbox `exited` after the restart (the sidecar process survived the kill but not the restart), the labelled network remained, restart policy `no`, so nothing came back on its own |

So the topology fails closed in every window tried, never silently; it needs an explicit ordered teardown and a label-keyed reaper (Docker does not cascade), and an orchestrator death or a wrong-order teardown leaks a network, which matters because networks are the scarce resource (B05-F11).

**L3 (OPEN).** D10/D11 are properties of `DockerBackend.run()`/`destroy()` (spec §13; the D11 reopening in the reconciliation document: classify by cause, not by timing). Nothing was run through the backend. The sidecar adds a second container whose death or removal has to be attributed (sidecar lost versus sandbox exited versus destroy requested) and a second place a concurrent `destroy()` can race; that is REASONED from the observations above and from the D11 record, not tested.

**B05-F11 (OBSERVED, X8) capacity.** Networks created without `--subnet` under Docker's built-in default address pools: 30 before "all predefined address pools have been fully subnetted", for both `inhibit_ipv4` and ordinary networks (the B3 study's F8 counted 29 with one pre-existing network; consistent). `inhibit_ipv4` does not save pool space. With explicit subnets inside a custom range 60 of 60 were created (stopped at 60 by design). H2 uses one network per sandbox plus one shared egress network, so it has the same per-sandbox-network ceiling as T-FW (B03's min(29, probe) logic applies), minus one slot if the shared egress network comes from the pool.

### 4.6 IPv6 (I2)

**B05-F13 (OBSERVED, X9).** `docker network create --ipv6 ...` failed on this host for an ordinary network and for `--internal` with `gateway_mode_ipv6=isolated`, both with "Cannot read IPv6 setup for bridge ...: open /proc/sys/net/ipv6/conf/<bridge>/disable_ipv6: no such file or directory"; a container on an IPv4-only address-less network has no `/proc/net/if_inet6`. No IPv6 behavior could be tested, so I2 is UNVERIFIED. The Docker pages read (bridge driver, port-publishing gateway modes, daemon IPv6, `docker network connect`; read through the fetch tool's summaries, not re-read in full) state that `isolated` assigns no address to the bridge and give no statement about IPv6 link-local addresses or the kernel's autoconfiguration on the bridge; the question the spec asks (does an address-less bridge also remove IPv6 exposure) is therefore not answered by documentation either. To verify: an IPv6-enabled host, the TC-15 style test, and the B05-F9 raw-frame test repeated over IPv6 link-local addresses. One incidental observation: Docker refused to create an IPv6 network on an IPv6-less kernel with an explicit error, not silently.

## 5. Comparison with T-FW

The T-FW column is **not re-run**; it is what the specification and the B3 study record. The H2 column is this study.

| Criterion | T-FW baseline (known) | H2 (this study) |
|---|---|---|
| Privilege | One-time host provisioning with `CAP_NET_ADMIN` at that moment; the long-lived controller has none (B3 F13, ruling D2) | Build and run need Docker-socket access only (B05-F2). The `NET_RAW` residual (B05-F9) needs a second control: a per-container capability drop (Docker API) or a host `rp_filter` setting (root). The sidecar's egress second F6 (B05-F8) has no native fix found |
| Lifecycle | One network, proxy and container per sandbox; static rules are host state (B3 F18, F19, F21: naming drift fails open, mitigated by a canary) | Network, sidecar and sandbox per sandbox plus a shared egress network; no host rule state; every failure window tried fails closed; orphans are networks and containers, label-sweepable; about 2.2x per-cycle time; D10/D11 through the backend untested |
| IPv4/IPv6 | IPv6 refused when enabled (spec §9); T-FW enforced IPv4 with INPUT rules keyed on bridge name | IPv4 exposure to the host removed for ordinary sockets (B05-F1, F3); IPv6 UNVERIFIED (no IPv6 host) |
| Sidecar complexity | None (the proxy runs on the host, bound to the gateway) | Second container and image, bind address and gateway selection to manage, ICC must stay on, internal network required for DNS, second F6 on the sidecar's egress; the proxy runs unchanged |
| Reach under the specification's attacker (`NET_RAW`) | Closed by the destination match, with `NET_RAW` present (F28) | Not closed by addressing alone on this host (B05-F9), depends on `rp_filter` or `NET_RAW` |
| Capacity | 29 per-sandbox networks (B03 guard) | Same ceiling (B05-F11) |
| Evidence strength | Several experiments, one host family (B3 study); B10 to B13 would add provisioned-host tests | One host, one engine version (29.10.0), Docker CLI level, each experiment once |

## 6. What this does and does not give DG-1

This study selects nothing. Facts the evidence attaches to H2, for the owner to weigh: it removes host provisioning for the topology itself; it needs a second control for `NET_RAW`; its sidecar egress carries an F6-class path unless something else closes it; its lifecycle is more resources but fails closed; IPv6 is unknown. Facts it does not provide: any DockerBackend-level lifecycle result, any IPv6 result, results on another host, engine version or firewall backend, results on the hosted CI runner.

## 7. Not done, and what would change a mark

| Item | Why not done | What would settle it |
|---|---|---|
| IPv6 behavior (I2) | No IPv6-capable host | An IPv6-enabled host; repeat X9 and the raw-frame test over IPv6 |
| D10/D11 through `DockerBackend` (L3) | Needs backend code; out of B05 scope (no implementation) | A prototype batch after DG-1, or an explicit owner ruling to run a throwaway prototype outside the repo |
| Other protocols from the raw-frame path (ICMP, others) | Image has no `ping`; UDP only | Extend X6 |
| Completeness of `NET_RAW` drop and `rp_filter` as controls (P3) | Out of time box and out of scope | A targeted bypass study |
| Docker version floor for `isolated`, `--gw-priority`, `inhibit_ipv4` | Docs read give no version notes; one engine only | Release notes or a second engine version |
| nftables firewall backend | Not exercised | Rerun with `firewall-backend: nftables` |
| Macvlan egress usefulness (B05-F14) | Environment's L2 | A host with a real L2 |
| Address filtering inside the proxy against the second F6 | Product change | Out of B05 |
| Repetition and a second host | Time box | Re-run the appendices on the provisioned host B04 will use |

## 8. Dead ends and corrections made during the study

1. The first lifecycle script hung at a bare `wait` (it waited for the daemon it had started) and hit the tool call limit; its L1 to L3 output was kept, L4 was re-run alone with a fixed `wait` (X7). The two aborted containers' processes were removed afterwards.
2. The first TCP reply-path probe saw no frames at all, even on the control network (the raw socket was created without a protocol, so it received nothing). That result is INVALID and is not used; the probe was fixed (X6, `e5c`) and the control then showed a SYN-ACK. The invalid result remains in the `e5b` output, labelled.
3. The first CONNECT probe's tunnelled read was empty because of a probe read loop; fixed before it was relied on (B05-F5).
4. The first experiment's container-side default-route counts are invalid (the image has no `awk`, so every count printed 0). Not used; routes were re-read with a Python probe in X2 to X4.

## 9. Reproduction

All scripts and outputs are in the appendices, verbatim. Order: `build_image.sh` (build the rootfs and `docker import` it), then each `e*.sh` in a single tool call that sources `common.sh`. Each script prints its own environment line. They create only resources labelled `b05`, use 10.241.0.0/16 and ports 41001 to 41003 and 3128 to 3129, 8080, 9999. They are scratch scripts, not part of the test suite and not proposed for the repository.

## 10. Accounting

| Block | From (UTC) | To (UTC) | Work |
|---|---|---|---|
| 1 | 2026-11-30 11:14:54 | about 11:23 | scoping, reading the spec and studies, finding that Docker starts here |
| pause | about 11:23 | 21:07 | the session hit the account's 5-hour usage limit; no work |
| 2 | 2026-11-30 21:07 | about 21:30 | image build, experiments X1 to X11, first draft of this text |
| pause | about 21:30 | 2026-12-01 09:23 | session not resumed; no work |
| 3 | 2026-12-01 09:23 | 2026-12-01 09:25 | cross-check of every claim against the recorded outputs, corrections, assembly |

Working time is about 35 minutes (roughly 8 + 23 + 4) against the four-hour ceiling, counting only blocks 1 to 3. If the owner meant wall-clock time, the ceiling had passed before block 2 began; that reading was not chosen (the owner confirmed the working-time reading on 2026-12-03). As drafted, nothing was created outside the scratchpad (no branch, commit, push, pull request or repository file); the commit that adds this file was made afterwards, on 2026-12-03, under the owner's authorization quoted at the top. The only host-level changes were temporary: the Docker daemon and its chains (gone after the VM reboot), and `net.ipv4.conf.all.rp_filter`, set to 1 and 2 for two runs and restored to 0 (observed: "rp_filter all now=0").

## 11. Review addendum (2026-12-13)

Added after owner review began. It checks this study against specification §13 and the B05 batch acceptance and records corrections. **No experiment was re-run and none was added; nothing above this section was changed.** Where this section and an earlier one disagree, this section is the later reading and says why.

### 11.1 Acceptance check

| Acceptance item (spec B05 row) | Finding of the review |
|---|---|
| Each of the four criteria has an answer marked VERIFIED, UNVERIFIED or OPEN, with evidence | Met: P1 to P3, L1 to L4, I1, I2, C1 to C3 each carry a mark and findings. See 11.2 for two marks whose wording the specification's vocabulary does not fit |
| Every experiment states its environment | Met (§3, Appendix A) |
| IPv6 claims UNVERIFIED without an IPv6 host | Met: I2 is UNVERIFIED |
| The sidecar's own egress is evaluated as a possible second F6 | Met (C3, B05-F8); see C-3 for the comparison table |
| No design is selected; one document, no code | Met. The three-dot diff against `sandbox-network-isolation/b01-base` is exactly `docs/architecture/sandbox-b05-h2-comparative-study.md` before this addendum, and a merge-tree of the branch with the current base is clean (no rebase or base merge was done) |

Checks made against the raw output: the per-cycle timing ratios in L4 recompute from the Appendix C figures (2.42 up, 2.04 down, 2.21 total); the raw-frame results (`e4`, `e5b`, `e5c`) and the lifecycle counts (`e7`) agree with §4; the specification blob the study names (`f62ea931cb4e`) is the blob now on the base. **Verdict: the study meets the formal acceptance and stays DRAFT; it does not support any selection of H2.**

### 11.2 Corrections

| ID | Where | Correction | Effect on marks |
|---|---|---|---|
| C-1 | header (status vocabulary), P3, L3 | The header defines OPEN as "needs a ruling or more work"; the specification's OPEN is "needs a ruling" and its UNVERIFIED is "could not be tested". P3 (completeness of `NET_RAW` drop and `rp_filter` as controls) and L3 (D10/D11 through `DockerBackend`) are not waiting for a ruling: §7 says they need a bypass study and backend code respectively. By the specification's own terms they are UNVERIFIED. The owner may keep the study's wider reading; the specification should not be read as having approved it | P3 and L3: OPEN is better read as UNVERIFIED. No mark becomes stronger |
| C-2 | B05-F11 | F11 says the B3 study's F8 counted 29 "with one pre-existing network". B3's F8 says 29 `--internal` networks were created and that two pre-existing networks, the default bridge and `ocbrain-sandbox-net`, were not counted. Whether that explains 30 versus 29 is not established, and "consistent" is only as strong as that | Wording only |
| C-3 | §5 table | The table lists the second F6 on the sidecar's egress only in the H2 column. The T-FW column ("Sidecar complexity: None") omits that today's host-side proxy has the same property: `core/sandbox/backends/_net_proxy.py` (lines 145 and 157) dials `socket.create_connection((host, port))` from the host for any allowlisted name, with no check of the resolved address (CODE-READ), and `tests/core/sandbox/test_allowed_hosts.py::test_allowed_host_is_reachable_through_the_proxy` allowlists `127.0.0.1` and reaches a loopback-only upstream through the proxy (OBSERVED: passed on a cgroup v1 host in the B04 evidence run of 2026-12-13, recorded in section 23.6 of the reconciliation document on pull request #140, not yet merged). §2 C3 already says loopback-only services are reachable from the host-side proxy; the table should carry it. A row "Proxy egress to host-local addresses": T-FW, reachable from the host namespace including loopback when an allowlisted name resolves there (the allowlist author's responsibility; no address filter); H2, reachable through the sidecar's egress network gateway (B05-F8) but not host loopback. Neither is closed without an address filter in the proxy, a product change that §7 already lists as not done. So C3 does not by itself separate the two options | §5 comparison only; C3 stays VERIFIED (present) |
| C-4 | header | "no pull request" is stale once the PR exists | Header only |
| C-5 | B05-F11, §5 "Capacity" row | F11 measured two shapes: `inhibit_ipv4` networks and ordinary networks, both under default pools (30 each), and 60 of 60 with explicit subnets. The shape the rest of the study evaluates is an isolated, internal, address-less network; its ceiling was not measured, so "same ceiling as T-FW" is REASONED for that shape, not OBSERVED | Capacity for the evaluated shape: UNVERIFIED |

### 11.3 What this addendum does not change

The DG-1 inputs stand as §6 states them. In the review's reading, three facts matter most for the decision packet: the address-less bridge alone does not close F6 for an attacker holding `NET_RAW` on this host (P2, B05-F9); the second control for that is not shown to be sufficient or portable (P3, now UNVERIFIED); and the sidecar's egress and the host-side proxy share the host-local-address property (C-3). IPv6 remains UNVERIFIED; D10/D11 through the backend remain untested; nothing here was run on the hosted CI runner. An H2 or hybrid choice would need an owner-approved supplement specification before any implementation batch (NET_RAW, sidecar egress, ICC, lifecycle D10/D11, IPv6, capacity, security equivalence).

## Appendix A. Index of experiments, scripts and outputs

| Id | What | Script | Output |
|---|---|---|---|
| X1 | Addressing of the four network shapes; unprivileged-caller build (privilege) | `e1_addressing_privilege.sh` | `out/e1.txt` |
| X2 | Reachability matrix, sandbox to sidecar and to host, ICC on/off | `e2_reachability_and_proxy.sh` (part E2) | `out/e2.txt` |
| X3 | Unmodified `AllowlistProxy` in a sidecar; bind address; egress-side exposure | `e2_reachability_and_proxy.sh` (part E3) | `out/e2.txt` |
| X4 | Default-gateway selection of a sidecar on two networks | `e4_egress_gateway_rawframes.sh` (E3b) | `out/e4.txt` |
| X5 | The sidecar's own egress as a second F6; proxy relay; host-side comparison | `e4_egress_gateway_rawframes.sh` (E4) | `out/e4.txt` |
| X6 | Raw frames from a `NET_RAW` sandbox; `rp_filter`; TCP reply path; cap-drop control | `e4_...` (E5), `e5b_rawframe_followups.sh`, `e5c_tcp_replypath.sh` | `out/e4.txt`, `out/e5b.txt`, `out/e5c.txt` |
| X7 | Lifecycle: ordering, failure windows, sweeps, timing (L1 to L3); parallel cycles (L4) | `e6_lifecycle.sh`; `e7_concurrency_capacity_ipv6.sh` (L4) | `out/e6.txt`; `out/e7.txt` |
| X8 | Capacity under default pools | `e7_concurrency_capacity_ipv6.sh` (E7) | `out/e7.txt` |
| X9 | IPv6 attempts; macvlan egress probe | `e7_concurrency_capacity_ipv6.sh` (E8, E9) | `out/e7.txt` |
| X10 | DNS path from a sandbox; daemon kill and restart | `e8_dns_and_daemon_restart.sh` | `out/e8.txt` |
| X11 | Sidecar with a restricted container profile | `e9_hardened_sidecar.sh` | `out/e9.txt` |

Notes on versions and invalid output. `probe.py` is shown in its final form. It changed during the study: X2 ran with the first version; X4 with `routes` printing the gateway and `connect-via` reading until the end of the response header; the `e5b` run with a first `tcp-syn-sniff` whose raw socket had no protocol, so it received no frames (its TCP section in `out/e5b.txt` is INVALID, including the control row); `e5c` ran first with that same defect (output overwritten, not kept) and then with the fixed version (the one kept). X1's container-side default-route counts are invalid (no `awk` in the image). `out/e6.txt` is the first lifecycle run: L1 to L3 are valid, its L4 never completed (a bare `wait` hung) and the output ends at the killed job's message; L4 was re-run in `out/e7.txt`. Output files are verbatim.


## Appendix B. Scripts (verbatim, as run; scratch, not part of the test suite)

Paths beginning `/tmp/claude-0/` in these scripts are the session's scratch directory where they were run. To reproduce, put the scripts in one directory, set `S` and `B` to it, and adjust the `source` lines. They are reproduced unmodified as evidence.

#### `build_image.sh`

````bash
#!/bin/bash
# Build a minimal local test image from this host's own binaries (no registry is reachable). Not a product image.
set -euo pipefail
R=${1:?rootfs dir}; rm -rf "$R"; mkdir -p "$R"/{usr/bin,usr/lib/x86_64-linux-gnu,usr/lib64,usr/local/bin,usr/local/lib,etc,tmp,proc,sys,dev,opt,root}
chmod 1777 "$R/tmp"
ln -s usr/bin "$R/bin"; ln -s usr/lib "$R/lib"; ln -s usr/lib64 "$R/lib64"
for b in bash cat ls sleep timeout env id cut tr grep sed head tail wc date; do [ -e /usr/bin/$b ] && cp -L /usr/bin/$b "$R/usr/bin/$b"; done
ln -s bash "$R/usr/bin/sh"
cp -L /usr/local/bin/python3 "$R/usr/local/bin/python3"
# stdlib without dist-packages / tests
mkdir -p "$R/usr/local/lib/python3.13"
( cd /usr/local/lib/python3.13 && tar cf - --exclude=dist-packages --exclude=site-packages --exclude=test --exclude=idlelib --exclude=tkinter --exclude=turtledemo --exclude=ensurepip --exclude=pydoc_data . ) | tar xf - -C "$R/usr/local/lib/python3.13"
# shared libraries needed by the copied binaries
for f in /usr/bin/bash /usr/bin/cat /usr/bin/ls /usr/bin/sleep /usr/bin/timeout /usr/bin/env /usr/bin/id /usr/bin/cut /usr/bin/tr /usr/bin/grep /usr/bin/sed /usr/bin/head /usr/bin/tail /usr/bin/wc /usr/bin/date /usr/local/bin/python3; do
  ldd "$f" 2>/dev/null | grep -o "/[^ ]*\.so[^ ]*" || true
done | sort -u | while read -r l; do d="$R$(dirname "$l")"; mkdir -p "$d"; cp -L "$l" "$d/"; done
cp -L /lib64/ld-linux-x86-64.so.2 "$R/usr/lib64/" 2>/dev/null || true
printf 'root:x:0:0:root:/root:/bin/bash\nnobody:x:65534:65534:nobody:/:/bin/false\n' > "$R/etc/passwd"
printf 'root:x:0:\nnogroup:x:65534:\n' > "$R/etc/group"
printf 'hosts: files dns\n' > "$R/etc/nsswitch.conf"
````

#### `common.sh`

````bash
# Source me. Starts dockerd for this tool call, snapshots iptables, installs a cleanup trap.
S=/tmp/claude-0/-home-claude/7101de7d-c47b-585f-8b2d-c9cda130f0c4/scratchpad
B=$S/b05
IMG=ocbrain-test/b05:local
unset HTTP_PROXY HTTPS_PROXY http_proxy https_proxy
snap() { iptables-save 2>/dev/null | grep -v '^#' | sed 's/\[[0-9]*:[0-9]*\]/[c]/' ; }
snap > $B/ipt_before_$$.txt
nohup dockerd --storage-driver=overlay2 >/tmp/b05-dockerd.log 2>&1 &
DPID=$!
for i in $(seq 1 60); do docker info >/dev/null 2>&1 && break; sleep 1; done
docker info >/dev/null 2>&1 || { echo "dockerd failed"; tail -20 /tmp/b05-dockerd.log; return 1 2>/dev/null || exit 1; }
cleanup() {
  docker ps -aq --filter label=b05 | xargs -r docker rm -f >/dev/null 2>&1
  docker network ls -q --filter label=b05 | xargs -r docker network rm >/dev/null 2>&1
  echo "== leftover containers: $(docker ps -aq --filter label=b05 | wc -l); leftover networks: $(docker network ls -q --filter label=b05 | wc -l)"
  kill $DPID 2>/dev/null; wait $DPID 2>/dev/null
  snap > $B/ipt_after_$$.txt
  if diff -q $B/ipt_before_$$.txt $B/ipt_after_$$.txt >/dev/null; then echo "== iptables: identical before dockerd start and after stop"; else echo "== iptables: DIFFERS before vs after (docker leaves its chains after exit); diff stat:"; diff $B/ipt_before_$$.txt $B/ipt_after_$$.txt | grep -c '^[<>]'; fi
}
trap cleanup EXIT
````

#### `hostaddr.py`

````python
import fcntl, socket, struct, sys
def addr(ifname):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        r = fcntl.ioctl(s.fileno(), 0x8915, struct.pack('256s', ifname.encode()[:15]))
        return socket.inet_ntoa(r[20:24])
    except OSError as e:
        return f"NO-IPV4 ({e.errno} {e.strerror})"
for n in sys.argv[1:]:
    print(f"{n}: {addr(n)}")
````

#### `hostsrv.py`

````python
import socket, threading, sys, time
log = open(sys.argv[1], "a", buffering=1)
def tcp(bind, port, tag):
    s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); s.bind((bind, port)); s.listen(16)
    while True:
        c, a = s.accept(); log.write(f"TCP {tag} accept from {a[0]}\n")
        try: c.sendall(f"HOST-{tag}".encode())
        except OSError: pass
        c.close()
def udp(bind, port, tag):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.bind((bind, port))
    while True:
        d, a = s.recvfrom(2048); log.write(f"UDP {tag} datagram from {a[0]} data={d[:24]!r}\n")
for f, args in ((tcp, ("0.0.0.0", 41001, "WILDCARD")), (udp, ("0.0.0.0", 41002, "WILDCARD")), (tcp, ("127.0.0.1", 41003, "LOOPBACK"))):
    threading.Thread(target=f, args=args, daemon=True).start()
log.write("hostsrv ready\n"); 
while True: time.sleep(3600)
````

#### `probe.py`

````python
#!/usr/bin/env python3
"""B05 scratch probes (NOT repo code). Subcommands: tcp, http-via, connect-via, routes, srv, httpsrv, usrv, udp-craft, sidecar."""
import errno, socket, struct, sys, time, threading

def err(e):
    if isinstance(e, socket.timeout): return "TIMEOUT"
    return errno.errorcode.get(getattr(e, "errno", None) or 0, repr(e))

def cmd_tcp(host, port, to="4"):
    try:
        s = socket.create_connection((host, int(port)), timeout=float(to))
        s.settimeout(1.0)
        try: b = s.recv(64)
        except OSError: b = b""
        print(f"CONNECTED banner={b[:30]!r}"); s.close()
    except OSError as e: print(f"FAIL {err(e)}")

def _read(s, n=400):
    s.settimeout(4.0); buf = b""
    try:
        while len(buf) < n:
            c = s.recv(n); 
            if not c: break
            buf += c
    except OSError: pass
    return buf

def cmd_http_via(ph, pp, th, tp):
    try:
        s = socket.create_connection((ph, int(pp)), timeout=4)
        s.sendall(f"GET http://{th}:{tp}/ HTTP/1.1\r\nHost: {th}:{tp}\r\nConnection: close\r\n\r\n".encode())
        b = _read(s); print("RESP", b.split(b"\r\n")[0].decode(errors="replace"), "| body-has-marker:", b.split(b"\r\n\r\n")[-1][:24])
    except OSError as e: print(f"FAIL {err(e)}")

def cmd_connect_via(ph, pp, th, tp):
    try:
        s = socket.create_connection((ph, int(pp)), timeout=4)
        s.sendall(f"CONNECT {th}:{tp} HTTP/1.1\r\nHost: {th}:{tp}\r\n\r\n".encode())
        b = b""; s.settimeout(4.0)
        while b"\r\n\r\n" not in b:
            c = s.recv(256)
            if not c: break
            b += c
        first = b.split(b"\r\n")[0].decode(errors="replace")
        if first.startswith("HTTP/1.1 200"):
            s.sendall(b"GET / HTTP/1.0\r\nHost: x\r\n\r\n"); t = _read(s)
            print("CONNECT", first, "| tunneled:", t.split(b"\r\n")[0].decode(errors="replace"), t.split(b"\r\n\r\n")[-1][:24])
        else: print("CONNECT", first)
    except OSError as e: print(f"FAIL {err(e)}")

def cmd_routes():
    rows = [l.split() for l in open("/proc/net/route").read().splitlines()[1:]]
    d = [r for r in rows if r[1] == "00000000"]
    gw = [(r[0], socket.inet_ntoa(struct.pack("<L", int(r[2], 16)))) for r in d]
    print(f"default-routes={len(d)} via={gw}")

def _srv(bind, port, banner, http=False):
    s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); s.bind((bind, int(port))); s.listen(16)
    while True:
        c, a = s.accept()
        print(f"ACCEPT from {a[0]}", flush=True)
        try:
            if http:
                c.settimeout(2); 
                try: c.recv(4096)
                except OSError: pass
                c.sendall(b"HTTP/1.0 200 OK\r\nContent-Length: %d\r\n\r\n%s" % (len(banner), banner.encode()))
            else: c.sendall(banner.encode())
        except OSError: pass
        c.close()

def cmd_usrv(bind, port, tag):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.bind((bind, int(port)))
    while True:
        d, a = s.recvfrom(2048); print(f"UDP {tag} from {a[0]}:{a[1]} data={d[:24]!r}", flush=True)

def csum(b):
    if len(b) % 2: b += b"\0"
    t = sum(struct.unpack("!%dH" % (len(b)//2), b)); t = (t >> 16) + (t & 0xffff); t += t >> 16
    return ~t & 0xffff

def cmd_udp_craft(iface, srcip, dstip, dstmac, port, payload):
    try:
        s = socket.socket(socket.AF_PACKET, socket.SOCK_RAW)
        s.bind((iface, 0))
    except OSError as e: print(f"FAIL raw-socket {err(e)}"); return
    smac = bytes.fromhex(open(f"/sys/class/net/{iface}/address").read().strip().replace(":", ""))
    dmac = bytes.fromhex(dstmac.replace(":", ""))
    pl = payload.encode(); udp = struct.pack("!HHHH", 40000, int(port), 8 + len(pl), 0) + pl
    ip = struct.pack("!BBHHHBBH4s4s", 0x45, 0, 20 + len(udp), 0x1234, 0x4000, 64, 17, 0, socket.inet_aton(srcip), socket.inet_aton(dstip))
    ip = ip[:10] + struct.pack("!H", csum(ip)) + ip[12:]
    for _ in range(3): s.send(dmac + smac + b"\x08\x00" + ip + udp); time.sleep(0.2)
    print(f"SENT 3 frames {srcip}->{dstip}:{port} dstmac={dstmac}")

def cmd_sidecar(bind_n, port_n, allowed_csv, also_wildcard_port=None):
    sys.path.insert(0, "/opt"); from _net_proxy import AllowlistProxy  # the repo module, unmodified
    allowed = [h for h in allowed_csv.split(",") if h]
    p = AllowlistProxy(bind_n, allowed); p.start(int(port_n)); print(f"proxy bound {bind_n}:{p.port} allowed={allowed}", flush=True)
    if also_wildcard_port:
        q = AllowlistProxy("0.0.0.0", allowed); q.start(int(also_wildcard_port)); print(f"proxy bound 0.0.0.0:{q.port}", flush=True)
    while True: time.sleep(3600)


def cmd_tcp_syn_sniff(iface, srcip, dstip, dstmac, port):
    """Send a crafted TCP SYN, then listen 2.5 s on the same raw socket for any TCP frame from dstip back to us."""
    s = socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.ntohs(0x0003)); s.bind((iface, 0)); s.settimeout(0.3)
    smac = bytes.fromhex(open(f"/sys/class/net/{iface}/address").read().strip().replace(":", ""))
    dmac = bytes.fromhex(dstmac.replace(":", ""))
    tcp = struct.pack("!HHLLBBHHH", 40001, int(port), 1000, 0, 5 << 4, 0x02, 8192, 0, 0)
    pseudo = socket.inet_aton(srcip) + socket.inet_aton(dstip) + struct.pack("!BBH", 0, 6, len(tcp))
    tcp = tcp[:16] + struct.pack("!H", csum(pseudo + tcp)) + tcp[18:]
    ip = struct.pack("!BBHHHBBH4s4s", 0x45, 0, 20 + len(tcp), 0x4321, 0x4000, 64, 6, 0, socket.inet_aton(srcip), socket.inet_aton(dstip))
    ip = ip[:10] + struct.pack("!H", csum(ip)) + ip[12:]
    s.send(dmac + smac + b"\x08\x00" + ip + tcp)
    t0 = time.time(); got = []; seen = []
    while time.time() - t0 < 2.5:
        try: f = s.recv(2048)
        except OSError: continue
        seen.append((f[12:14].hex(), f[23] if len(f) > 23 else None))
        if len(f) > 34 and f[12:14] == b"\x08\x00" and f[23] == 6 and socket.inet_ntoa(f[26:30]) == dstip: got.append(f[47])
    print(f"SYN sent {srcip}->{dstip}:{port}; TCP replies from target seen by sender: {len(got)} flags={got[:3]}; all frames seen (ethertype,ipproto): {sorted(set(seen))}")

if __name__ == "__main__":
    c, a = sys.argv[1], sys.argv[2:]
    {"tcp": cmd_tcp, "http-via": cmd_http_via, "connect-via": cmd_connect_via, "routes": cmd_routes,
     "srv": lambda b, p, t: _srv(b, p, t), "httpsrv": lambda b, p, t: _srv(b, p, t, True), "usrv": cmd_usrv,
     "udp-craft": cmd_udp_craft, "tcp-syn-sniff": cmd_tcp_syn_sniff, "sidecar": cmd_sidecar}[c](*a)
````

#### `e1_addressing_privilege.sh`

````bash
#!/bin/bash
# E1: addressing on the host bridge for H2 network shapes, plus the privilege needed to build the H2 topology.
source /tmp/claude-0/-home-claude/7101de7d-c47b-585f-8b2d-c9cda130f0c4/scratchpad/b05/common.sh
cd $B
echo "ENV: $(date -u +%FT%TZ) docker=$(docker version -f '{{.Server.Version}}') kernel=$(uname -r) iptables=$(iptables --version) firewall-backend=$(docker info -f '{{.FirewallBackend.Driver}}' 2>/dev/null)"
L="--label b05"
mk() { docker network create $L "$@" >/dev/null; }
mk -o com.docker.network.bridge.name=b05ctl --subnet 10.241.1.0/24 ctl
mk -o com.docker.network.bridge.name=b05inh -o com.docker.network.bridge.inhibit_ipv4=true --subnet 10.241.2.0/24 inh
mk --internal -o com.docker.network.bridge.name=b05iso -o com.docker.network.bridge.gateway_mode_ipv4=isolated --subnet 10.241.3.0/24 iso
mk --internal -o com.docker.network.bridge.name=b05int --subnet 10.241.4.0/24 intl
echo "== E1a host-side bridge IPv4 address (SIOCGIFADDR) and recorded gateway"
python3 hostaddr.py b05ctl b05inh b05iso b05int
for n in ctl inh iso intl; do printf "%-5s IPAM gateway recorded: [%s]\n" $n "$(docker network inspect -f '{{range .IPAM.Config}}{{.Gateway}}{{end}}' $n)"; done
echo "== E1b host connected routes for the four subnets (/proc/net/route, hex)"
grep -E "b05" /proc/net/route | awk '{print $1, $2, $3, $8}' || true
echo "== E1c container side: address, default route"
for n in ctl inh iso intl; do
  docker run -d $L --name c_$n --network $n --ip 10.241.$( case $n in ctl) echo 1;; inh) echo 2;; iso) echo 3;; intl) echo 4;; esac ).50 $IMG sleep 300 >/dev/null
  echo "-- $n: addr=$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' c_$n) default-route-lines=$(docker exec c_$n sh -c "awk 'NR>1 && \$2==\"00000000\"' /proc/net/route | wc -l")"
done
echo "== E1d privilege: build the H2 shape as an unprivileged caller (uid 65534, only the docker group, empty capability bounding set)"
ls -l /var/run/docker.sock
DG=$(getent group docker | cut -d: -f3)
PR="setpriv --reuid=65534 --regid=65534 --groups=$DG --bounding-set=-all --inh-caps=-all --no-new-privs env HOME=/tmp DOCKER_CONFIG=/tmp/b05cfg"
$PR grep -E "^(CapEff|CapBnd|NoNewPrivs)" /proc/self/status
$PR id
echo "-- as that caller: create an address-less network, a sidecar and a sandbox, and read it back"
$PR docker network create $L -o com.docker.network.bridge.name=b05np -o com.docker.network.bridge.inhibit_ipv4=true --subnet 10.241.7.0/24 np && echo "network create: OK"
$PR docker run -d $L --name np_side --network np --ip 10.241.7.2 $IMG sleep 120 >/dev/null && echo "sidecar run: OK"
$PR docker run -d $L --name np_sbx --network np --ip 10.241.7.3 $IMG sleep 120 >/dev/null && echo "sandbox run: OK"
python3 hostaddr.py b05np
echo "-- same caller tries a host firewall change (the T-FW provisioning step)"
$PR iptables -I INPUT -p tcp --dport 65000 -j DROP; echo "iptables as that caller: rc=$?"
echo "-- control: root with full caps can"
iptables -I INPUT -p tcp --dport 65000 -j DROP; echo "iptables as root: rc=$?"; iptables -D INPUT -p tcp --dport 65000 -j DROP; echo "removed by specification rc=$?"
````

#### `e2_reachability_and_proxy.sh`

````bash
#!/bin/bash
# E2: reachability matrix on address-less shapes (ICC on/off) and E3: the unmodified AllowlistProxy in a sidecar.
source /tmp/claude-0/-home-claude/7101de7d-c47b-585f-8b2d-c9cda130f0c4/scratchpad/b05/common.sh
cd $B
echo "ENV: $(date -u +%FT%TZ) docker=$(docker version -f '{{.Server.Version}}') kernel=$(uname -r) iptables=$(iptables --version)"
echo "INPUT: _net_proxy.py sha256=$(sha256sum _net_proxy.py | cut -c1-16) (blob c603deaa8ac6 from candidate 61a21d4, unmodified)"
L="--label b05"; M="-v $B/probe.py:/opt/probe.py:ro -v $B/_net_proxy.py:/opt/_net_proxy.py:ro"
python3 hostsrv.py $B/out/hostsrv.log & HPID=$!; sleep 1
trap 'kill $HPID 2>/dev/null; cleanup' EXIT
bridge_ip_of() { python3 hostaddr.py "$1"; }
px() { docker exec "$1" python3 /opt/probe.py "${@:2}"; }

echo; echo "=== E2 reachability matrix: sandbox X (.3) -> sidecar S (.2, listening 0.0.0.0:3128) and -> host listener via the .1 address"
# name subnet-index extra-args
run_shape() {
  local name=$1 idx=$2; shift 2
  docker network create $L -o com.docker.network.bridge.name=b05$name --subnet 10.241.$idx.0/24 "$@" n_$name >/dev/null
  docker run -d $L --name s_$name --network n_$name --ip 10.241.$idx.2 $M $IMG python3 /opt/probe.py srv 0.0.0.0 3128 SIDECAR >/dev/null
  docker run -d $L --name x_$name --network n_$name --ip 10.241.$idx.3 $M $IMG sleep 600 >/dev/null
  sleep 1
  echo "--- shape=$name  host-bridge-ipv4=$(bridge_ip_of b05$name | cut -d' ' -f2-)  options=[$*]"
  echo "    X routes:                       $(px x_$name routes)"
  echo "    X -> S 10.241.$idx.2:3128:        $(px x_$name tcp 10.241.$idx.2 3128 4)"
  echo "    X -> .1:41001 (host wildcard):  $(px x_$name tcp 10.241.$idx.1 41001 4)"
}
run_shape ctl 10 
run_shape inhon 11 -o com.docker.network.bridge.inhibit_ipv4=true
run_shape inhoff 12 -o com.docker.network.bridge.inhibit_ipv4=true -o com.docker.network.bridge.enable_icc=false
run_shape ison 13 --internal -o com.docker.network.bridge.gateway_mode_ipv4=isolated
run_shape isoff 14 --internal -o com.docker.network.bridge.gateway_mode_ipv4=isolated -o com.docker.network.bridge.enable_icc=false
echo "--- control extra: ICC off on an ORDINARY addressed bridge (is ICC-off about the bridge address or about the bridge?)"
run_shape ctloff 15 -o com.docker.network.bridge.enable_icc=false

echo; echo "=== E3 AllowlistProxy (repo module, unmodified) in a sidecar; sandbox on an address-less network; egress network E has a host address"
docker network create $L -o com.docker.network.bridge.name=b05egr --subnet 10.241.29.0/24 egr >/dev/null
docker run -d $L --name up1 --network egr --ip 10.241.29.10 $M $IMG python3 /opt/probe.py httpsrv 0.0.0.0 8080 UPSTREAM-ONE >/dev/null
docker run -d $L --name up2 --network egr --ip 10.241.29.11 $M $IMG python3 /opt/probe.py httpsrv 0.0.0.0 8080 UPSTREAM-TWO >/dev/null
for shape in inh iso; do
  idx=$([ $shape = inh ] && echo 21 || echo 22)
  if [ $shape = inh ]; then NARGS="-o com.docker.network.bridge.inhibit_ipv4=true"; else NARGS="--internal -o com.docker.network.bridge.gateway_mode_ipv4=isolated"; fi
  docker network create $L -o com.docker.network.bridge.name=b05n$shape --subnet 10.241.$idx.0/24 $NARGS nb_$shape >/dev/null
  echo "--- E3 shape=$shape: host bridge ipv4=$(bridge_ip_of b05n$shape | cut -d' ' -f2-)"
  T0=$(date +%s.%N)
  docker create $L --name sc_$shape --network nb_$shape --ip 10.241.$idx.2 $M $IMG python3 /opt/probe.py sidecar 10.241.$idx.2 3128 10.241.29.10 3129 >/dev/null
  docker network connect --ip 10.241.29.2$([ $shape = inh ] && echo 0 || echo 1) egr sc_$shape
  docker start sc_$shape >/dev/null
  docker run -d $L --name sb_$shape --network nb_$shape --ip 10.241.$idx.3 $M $IMG sleep 600 >/dev/null
  T1=$(date +%s.%N); sleep 1
  echo "    create order: network -> up1/up2 -> sidecar(create; connect egress; start) -> sandbox; wall for sidecar+sandbox=$(echo "$T1 - $T0" | bc 2>/dev/null || python3 -c "print(round($T1-$T0,2))")s"
  echo "    sidecar log: $(docker logs sc_$shape 2>&1 | tr '\n' ';')"
  echo "    sidecar routes: $(px sc_$shape routes)"; echo "    sandbox routes: $(px sb_$shape routes)"
  P=10.241.$idx.2
  echo "    [1] sandbox GET up1 via proxy (allowed):        $(px sb_$shape http-via $P 3128 10.241.29.10 8080)"
  echo "    [2] sandbox CONNECT up1 via proxy (allowed):    $(px sb_$shape connect-via $P 3128 10.241.29.10 8080)"
  echo "    [3] sandbox GET up2 via proxy (NOT allowed):    $(px sb_$shape http-via $P 3128 10.241.29.11 8080)"
  echo "    [4] sandbox -> up1:8080 direct:                 $(px sb_$shape tcp 10.241.29.10 8080 4)"
  echo "    [5] sandbox -> sidecar egress-side addr :3128:  $(px sb_$shape tcp 10.241.29.2$([ $shape = inh ] && echo 0 || echo 1) 3128 4)"
  echo "    [6] sandbox -> host wildcard via .1:41001:      $(px sb_$shape tcp 10.241.$idx.1 41001 4)"
  echo "    [7] sandbox -> sidecar wildcard-bound proxy 3129 via N address: $(px sb_$shape tcp $P 3129 4)"
  echo "    [8] up2 (on E) -> sidecar egress addr :3128 (proxy bound to N address only): $(px up2 tcp 10.241.29.2$([ $shape = inh ] && echo 0 || echo 1) 3128 4)"
  echo "    [9] up2 (on E) -> sidecar egress addr :3129 (proxy bound 0.0.0.0):           $(px up2 tcp 10.241.29.2$([ $shape = inh ] && echo 0 || echo 1) 3129 4)"
done
echo "=== host listener log"; cat $B/out/hostsrv.log
````

#### `e4_egress_gateway_rawframes.sh`

````bash
#!/bin/bash
# E3b gateway selection, E3c CONNECT re-probe, E4 sidecar egress reach (second F6), E5 raw-frame (NET_RAW) reach.
source /tmp/claude-0/-home-claude/7101de7d-c47b-585f-8b2d-c9cda130f0c4/scratchpad/b05/common.sh
cd $B
echo "ENV: $(date -u +%FT%TZ) docker=$(docker version -f '{{.Server.Version}}') kernel=$(uname -r)"
echo "sysctl rp_filter all=$(cat /proc/sys/net/ipv4/conf/all/rp_filter) default=$(cat /proc/sys/net/ipv4/conf/default/rp_filter) eth0=$(cat /proc/sys/net/ipv4/conf/eth0/rp_filter); ip_forward=$(cat /proc/sys/net/ipv4/ip_forward)"
L="--label b05"; M="-v $B/probe.py:/opt/probe.py:ro -v $B/_net_proxy.py:/opt/_net_proxy.py:ro"
: > $B/out/hostsrv2.log; python3 hostsrv.py $B/out/hostsrv2.log & HPID=$!; sleep 1
trap 'kill $HPID 2>/dev/null; cleanup' EXIT
px() { docker exec "$1" python3 /opt/probe.py "${@:2}"; }
HIP=$(python3 hostaddr.py eth0 | cut -d' ' -f2); echo "host eth0 address (for crafted-frame target): $HIP"

echo; echo "=== E3b which default gateway does a sidecar on {N, E} get? Names chosen so N sorts BEFORE E; also with an explicit --gw-priority on E"
docker network create $L -o com.docker.network.bridge.name=b05gE --subnet 10.241.39.0/24 zz_egr >/dev/null
for shape in inh iso; do
  idx=$([ $shape = inh ] && echo 41 || echo 42)
  if [ $shape = inh ]; then NARGS="-o com.docker.network.bridge.inhibit_ipv4=true"; else NARGS="--internal -o com.docker.network.bridge.gateway_mode_ipv4=isolated"; fi
  docker network create $L -o com.docker.network.bridge.name=b05g$shape --subnet 10.241.$idx.0/24 $NARGS aa_n$shape >/dev/null
  for mode in plain prio; do
    docker create $L --name g_${shape}_$mode --network aa_n$shape --ip 10.241.$idx.2$([ $mode = prio ] && echo 5 || echo 0) $M $IMG sleep 300 >/dev/null
    if [ $mode = prio ]; then docker network connect --gw-priority 100 --ip 10.241.39.2$([ $shape = inh ] && echo 5 || echo 6) zz_egr g_${shape}_$mode 2>&1 | head -2
    else docker network connect --ip 10.241.39.1$([ $shape = inh ] && echo 5 || echo 6) zz_egr g_${shape}_$mode; fi
    docker start g_${shape}_$mode >/dev/null; sleep 0.5
    echo "  shape=$shape mode=$mode: $(px g_${shape}_$mode routes)   | connect 1.1.1.1:443 -> $(px g_${shape}_$mode tcp 1.1.1.1 443 5)"
  done
done

echo; echo "=== E4 the sidecar's own egress: can a container on an egress-capable network reach host-local services via that network's gateway?"
docker network create $L -o com.docker.network.bridge.name=b05e4nat --subnet 10.241.51.0/24 e4nat >/dev/null
docker network create $L -o com.docker.network.bridge.name=b05e4rte --subnet 10.241.52.0/24 -o com.docker.network.bridge.gateway_mode_ipv4=routed e4rte >/dev/null
docker network create $L -o com.docker.network.bridge.name=b05e4inh --subnet 10.241.53.0/24 -o com.docker.network.bridge.inhibit_ipv4=true e4inh >/dev/null
i=0; for n in e4nat e4rte e4inh; do
  i=$((i+1)); docker run -d $L --name c_$n --network $n --ip 10.241.5$i.2 $M $IMG sleep 300 >/dev/null; sleep 0.3
  echo "  $n: host-bridge-ipv4=$(python3 hostaddr.py b05$n | cut -d' ' -f2-)"
  echo "      -> gateway:41001 (host 0.0.0.0 listener): $(px c_$n tcp 10.241.5$i.1 41001 4)"
  echo "      -> gateway:41003 (host 127.0.0.1-only listener): $(px c_$n tcp 10.241.5$i.1 41003 4)"
done
echo "  --- via the proxy: allowlisted NAME that resolves to the egress gateway (sidecar /etc/hosts stands in for DNS under the allowlisted name's owner's control)"
docker network create $L -o com.docker.network.bridge.name=b05evN -o com.docker.network.bridge.inhibit_ipv4=true --subnet 10.241.61.0/24 evN >/dev/null
docker create $L --name sc_ev --network evN --ip 10.241.61.2 --add-host evil.example:10.241.51.1 --add-host evil2.example:127.0.0.1 $M $IMG python3 /opt/probe.py sidecar 10.241.61.2 3128 evil.example,evil2.example >/dev/null
docker network connect --ip 10.241.51.9 e4nat sc_ev; docker start sc_ev >/dev/null
docker run -d $L --name sb_ev --network evN --ip 10.241.61.3 $M $IMG sleep 300 >/dev/null; sleep 1
echo "      sandbox CONNECT evil.example:41001 (-> egress gateway, host 0.0.0.0 listener): $(px sb_ev connect-via 10.241.61.2 3128 evil.example 41001)"
echo "      sandbox CONNECT evil2.example:41003 (-> 127.0.0.1 as seen by the SIDECAR):     $(px sb_ev connect-via 10.241.61.2 3128 evil2.example 41003)"
echo "  --- comparison: the proxy as it runs today, on the HOST (in-process here), allowlist {127.0.0.1}, CONNECT to the host's loopback-only listener"
python3 -I - <<'PY'
import sys, socket, time; sys.path.insert(0, "/tmp/claude-0/-home-claude/7101de7d-c47b-585f-8b2d-c9cda130f0c4/scratchpad/b05")
from _net_proxy import AllowlistProxy
p = AllowlistProxy("127.0.0.1", ["127.0.0.1"]); port = p.start(0)
s = socket.create_connection(("127.0.0.1", port), timeout=4); s.sendall(b"CONNECT 127.0.0.1:41003 HTTP/1.1\r\nHost: x\r\n\r\n")
b = b""
while b"\r\n\r\n" not in b: b += s.recv(256)
print("      host-side proxy:", b.split(b"\r\n")[0].decode(), "| tunneled:", s.recv(64)); p.stop()
PY

echo; echo "=== E5 raw frames from a sandbox with Docker's default capabilities (NET_RAW): target = the host's eth0 address, a host-side bridge address, and a sibling sidecar's egress-side address"
docker network create $L -o com.docker.network.bridge.name=b05r5E --subnet 10.241.79.0/24 r5egr >/dev/null
craft() { # shape-name net-args
  local nm=$1 idx=$2; shift 2
  docker network create $L -o com.docker.network.bridge.name=b05r5$nm --subnet 10.241.$idx.0/24 "$@" r5$nm >/dev/null
  docker create $L --name r5s_$nm --network r5$nm --ip 10.241.$idx.2 $M $IMG python3 /opt/probe.py usrv 0.0.0.0 9999 SIBLING-EGRESS >/dev/null
  docker network connect --ip 10.241.79.1$idx r5egr r5s_$nm; docker start r5s_$nm >/dev/null
  docker run -d $L --name r5x_$nm --network r5$nm --ip 10.241.$idx.3 $M $IMG sleep 300 >/dev/null; sleep 1
  local BMAC; BMAC=$(cat /sys/class/net/b05r5$nm/address)
  echo "--- $nm: host-bridge-ipv4=$(python3 hostaddr.py b05r5$nm | cut -d' ' -f2-) bridge-mac=$BMAC"
  : > $B/out/hostsrv2.log
  px r5x_$nm udp-craft eth0 10.241.$idx.3 $HIP $BMAC 41002 "A-to-host-eth0-via-bridge-mac"
  px r5x_$nm udp-craft eth0 10.241.$idx.3 $HIP ff:ff:ff:ff:ff:ff 41002 "B-to-host-eth0-via-broadcast"
  px r5x_$nm udp-craft eth0 10.241.$idx.3 10.241.79.1 $BMAC 41002 "C-to-host-egress-bridge-addr"
  px r5x_$nm udp-craft eth0 10.241.$idx.3 10.241.79.1$idx $BMAC 9999 "D-to-sibling-sidecar-egress-addr"
  sleep 1
  echo "    host listener log:  $(tr '\n' ';' < $B/out/hostsrv2.log | sed 's/hostsrv ready;//')"
  echo "    sibling sidecar log (docker logs): $(docker logs r5s_$nm 2>&1 | tr '\n' ';')"
}
craft ctl 71
craft inh 72 -o com.docker.network.bridge.inhibit_ipv4=true
craft iso 73 --internal -o com.docker.network.bridge.gateway_mode_ipv4=isolated
echo "--- negative control: --cap-drop NET_RAW on the sandbox"
docker run -d $L --name r5x_drop --network r5inh --ip 10.241.72.4 --cap-drop NET_RAW $M $IMG sleep 60 >/dev/null; sleep 0.5
px r5x_drop udp-craft eth0 10.241.72.4 $HIP $(cat /sys/class/net/b05r5inh/address) 41002 "E-without-NET_RAW"
````

#### `e5b_rawframe_followups.sh`

````bash
#!/bin/bash
# E5b: positive control for the sibling listener; TCP reply path; rp_filter dependence (sysctl set then restored); cap-drop control.
source /tmp/claude-0/-home-claude/7101de7d-c47b-585f-8b2d-c9cda130f0c4/scratchpad/b05/common.sh
cd $B
echo "ENV: $(date -u +%FT%TZ) docker=$(docker version -f '{{.Server.Version}}') kernel=$(uname -r)"
RPALL0=$(cat /proc/sys/net/ipv4/conf/all/rp_filter); echo "rp_filter all at start=$RPALL0"
L="--label b05"; M="-v $B/probe.py:/opt/probe.py:ro -v $B/_net_proxy.py:/opt/_net_proxy.py:ro"
: > $B/out/hostsrv3.log; python3 hostsrv.py $B/out/hostsrv3.log & HPID=$!; sleep 1
trap 'echo "restoring rp_filter all=$RPALL0"; echo $RPALL0 > /proc/sys/net/ipv4/conf/all/rp_filter; echo "rp_filter all now=$(cat /proc/sys/net/ipv4/conf/all/rp_filter)"; kill $HPID 2>/dev/null; cleanup' EXIT
px() { docker exec "$1" python3 /opt/probe.py "${@:2}"; }
HIP=$(python3 hostaddr.py eth0 | cut -d' ' -f2)
docker network create $L -o com.docker.network.bridge.name=b05qE --subnet 10.241.89.0/24 qegr >/dev/null
mk() { local nm=$1 idx=$2; shift 2
  docker network create $L -o com.docker.network.bridge.name=b05q$nm --subnet 10.241.$idx.0/24 "$@" q$nm >/dev/null
  docker create $L --name qs_$nm --network q$nm --ip 10.241.$idx.2 $M $IMG python3 /opt/probe.py usrv 0.0.0.0 9999 SIBLING-EGRESS >/dev/null
  docker network connect --ip 10.241.89.1$idx qegr qs_$nm; docker start qs_$nm >/dev/null
  docker run -d $L --name qx_$nm --network q$nm --ip 10.241.$idx.3 $M $IMG sleep 600 >/dev/null
}
mk ctl 81; mk inh 82 -o com.docker.network.bridge.inhibit_ipv4=true; mk iso 83 --internal -o com.docker.network.bridge.gateway_mode_ipv4=isolated
sleep 1
echo "=== positive control for the sibling listener: a container on the SAME egress network sends a plain UDP datagram to the sidecar's egress address"
docker run -d $L --name q_peer --network qegr --ip 10.241.89.50 $M $IMG sleep 300 >/dev/null; sleep 0.5
docker exec q_peer python3 -c "import socket; s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM); s.sendto(b'PEER-CONTROL',('10.241.89.181',9999))"
sleep 0.5; echo "sibling(ctl) log: $(docker logs qs_ctl 2>&1 | tr '\n' ';')"

run_matrix() { # label
  echo "--- matrix [$1] rp_filter(all)=$(cat /proc/sys/net/ipv4/conf/all/rp_filter)"
  for nm in ctl inh iso; do
    idx=$([ $nm = ctl ] && echo 81 || ([ $nm = inh ] && echo 82 || echo 83))
    BM=$(cat /sys/class/net/b05q$nm/address); : > $B/out/hostsrv3.log; docker logs --since 0s qs_$nm >/dev/null 2>&1
    N0=$(docker logs qs_$nm 2>&1 | wc -l)
    px qx_$nm udp-craft eth0 10.241.$idx.3 $HIP $BM 41002 "A-host-eth0" >/dev/null
    px qx_$nm udp-craft eth0 10.241.$idx.3 10.241.89.1$idx $BM 9999 "D-sibling-egress" >/dev/null
    sleep 0.7
    echo "  $nm: host-listener datagrams from sandbox: $(grep -c "from 10.241.$idx.3" $B/out/hostsrv3.log) of 3 | sibling-sidecar datagrams (cross-bridge target): $(( $(docker logs qs_$nm 2>&1 | wc -l) - N0 )) of 3"
  done
}
run_matrix "default sysctl"
echo "=== TCP reply path: crafted SYN to the host's wildcard TCP listener; does any reply reach the sender?"
for nm in ctl inh iso; do idx=$([ $nm = ctl ] && echo 81 || ([ $nm = inh ] && echo 82 || echo 83)); BM=$(cat /sys/class/net/b05q$nm/address)
  echo "  $nm: $(px qx_$nm tcp-syn-sniff eth0 10.241.$idx.3 $HIP $BM 41001)"; done
echo "=== rp_filter strict (net.ipv4.conf.all.rp_filter=1), set for this run only"
echo 1 > /proc/sys/net/ipv4/conf/all/rp_filter
run_matrix "strict"
echo 0 > /proc/sys/net/ipv4/conf/all/rp_filter
echo "=== rp_filter loose (=2), set for this run only"
echo 2 > /proc/sys/net/ipv4/conf/all/rp_filter
run_matrix "loose"
echo $RPALL0 > /proc/sys/net/ipv4/conf/all/rp_filter
echo "=== NET_RAW dropped (control): raw socket creation"
docker run -d $L --name q_drop --network qinh --ip 10.241.82.4 --cap-drop NET_RAW $M $IMG sleep 60 >/dev/null; sleep 0.5
px q_drop udp-craft eth0 10.241.82.4 $HIP $(cat /sys/class/net/b05qinh/address) 41002 "no-net-raw"
echo "=== with the default capability set: effective caps of a sandbox"
docker exec qx_inh grep CapEff /proc/self/status
````

#### `e5c_tcp_replypath.sh`

````bash
#!/bin/bash
source /tmp/claude-0/-home-claude/7101de7d-c47b-585f-8b2d-c9cda130f0c4/scratchpad/b05/common.sh
cd $B; echo "ENV: $(date -u +%FT%TZ) docker=$(docker version -f '{{.Server.Version}}')"
echo "host routes (/proc/net/route, iface dest gw mask):"; awk 'NR>1{print "  "$1,$2,$3,$8}' /proc/net/route 2>/dev/null || cut -f1-3,8 /proc/net/route
L="--label b05"; M="-v $B/probe.py:/opt/probe.py:ro"
: > $B/out/hostsrv4.log; python3 hostsrv.py $B/out/hostsrv4.log & HPID=$!; sleep 1
trap 'kill $HPID 2>/dev/null; cleanup' EXIT
px() { docker exec "$1" python3 /opt/probe.py "${@:2}"; }
HIP=$(python3 hostaddr.py eth0 | cut -d' ' -f2)
mk() { local nm=$1 idx=$2; shift 2
  docker network create $L -o com.docker.network.bridge.name=b05t$nm --subnet 10.241.$idx.0/24 "$@" t$nm >/dev/null
  docker run -d $L --name tx_$nm --network t$nm --ip 10.241.$idx.3 $M $IMG sleep 300 >/dev/null; }
mk ctl 91; mk inh 92 -o com.docker.network.bridge.inhibit_ipv4=true; mk iso 93 --internal -o com.docker.network.bridge.gateway_mode_ipv4=isolated; sleep 1
echo "--- control: an ordinary (non-crafted) TCP connect from the ctl sandbox to the host's eth0 address, port 41001: $(px tx_ctl tcp $HIP 41001 4)"
for nm in ctl inh iso; do idx=$([ $nm = ctl ] && echo 91 || ([ $nm = inh ] && echo 92 || echo 93)); BM=$(cat /sys/class/net/b05t$nm/address)
  echo "  $nm: $(px tx_$nm tcp-syn-sniff eth0 10.241.$idx.3 $HIP $BM 41001)"; done
echo "host listener log:"; cat $B/out/hostsrv4.log
````

#### `e6_lifecycle.sh`

````bash
#!/bin/bash
# E6: lifecycle of the H2 topology (network -> sidecar -> sandbox) at the Docker CLI level. Not DockerBackend code.
source /tmp/claude-0/-home-claude/7101de7d-c47b-585f-8b2d-c9cda130f0c4/scratchpad/b05/common.sh
cd $B; echo "ENV: $(date -u +%FT%TZ) docker=$(docker version -f '{{.Server.Version}}') kernel=$(uname -r)"
L="--label b05"; M="-v $B/probe.py:/opt/probe.py:ro -v $B/_net_proxy.py:/opt/_net_proxy.py:ro"
px() { docker exec "$1" python3 /opt/probe.py "${@:2}"; }
now() { date +%s.%N; }
dt() { python3 -c "print(round($2-$1,2))"; }
docker network create $L -o com.docker.network.bridge.name=b05lE --subnet 10.241.119.0/24 legr >/dev/null
docker run -d $L --name lup --network legr --ip 10.241.119.10 $M $IMG python3 /opt/probe.py httpsrv 0.0.0.0 8080 UPSTREAM >/dev/null

# H2 pieces, parameterised by cycle id (uses a fresh 10.241.<i>.0/24 and egress addr .119.<i>)
h2_net()   { docker network create $L --label cycle=$1 -o com.docker.network.bridge.inhibit_ipv4=true --subnet 10.241.$1.0/24 hn_$1 >/dev/null; }
h2_side_create() { docker create $L --label cycle=$1 --name hs_$1 --network hn_$1 --ip 10.241.$1.2 $M $IMG python3 /opt/probe.py sidecar 10.241.$1.2 3128 10.241.119.10 >/dev/null; }
h2_side_conn()   { docker network connect --gw-priority 100 --ip 10.241.119.$1 legr hs_$1; }
h2_side_start()  { docker start hs_$1 >/dev/null; }
h2_sbx()   { docker run -d $L --label cycle=$1 --name hx_$1 --network hn_$1 --ip 10.241.$1.3 $M $IMG sleep 600 >/dev/null; }
h2_up()    { h2_net $1; h2_side_create $1; h2_side_conn $1; h2_side_start $1; h2_sbx $1; }
h2_down()  { docker rm -f hx_$1 >/dev/null 2>&1; docker rm -f hs_$1 >/dev/null 2>&1; docker network rm hn_$1 >/dev/null 2>&1; }
# baseline without a sidecar: one network + one container
b_up()   { docker network create $L -o com.docker.network.bridge.inhibit_ipv4=true --subnet 10.241.$1.0/24 bn_$1 >/dev/null; docker run -d $L --name bx_$1 --network bn_$1 --ip 10.241.$1.3 $M $IMG sleep 600 >/dev/null; }
b_down() { docker rm -f bx_$1 >/dev/null 2>&1; docker network rm bn_$1 >/dev/null 2>&1; }

echo; echo "=== L1 happy path, wall seconds per cycle (5 cycles each; one host, one run; indicative only)"
for i in 101 102 103 104 105; do t0=$(now); h2_up $i; t1=$(now); h2_down $i; t2=$(now); echo "  H2   cycle $i: up=$(dt $t0 $t1)s down=$(dt $t1 $t2)s"; done
for i in 111 112 113 114 115; do t0=$(now); b_up $i; t1=$(now); b_down $i; t2=$(now); echo "  base cycle $i: up=$(dt $t0 $t1)s down=$(dt $t1 $t2)s   (network + one container, no sidecar, no egress network)"; done

echo; echo "=== L2 destroy-order and failure behaviour"
h2_up 121; sleep 1
echo "  proxied request works before any failure: $(px hx_121 http-via 10.241.121.2 3128 10.241.119.10 8080)"
echo "  (a) docker network rm while sidecar and sandbox are attached: $(docker network rm hn_121 2>&1 | head -1 | cut -c1-200)"
echo "  (b) docker rm -f sidecar while sandbox runs, then sandbox tries the proxy: $( docker rm -f hs_121 >/dev/null; px hx_121 http-via 10.241.121.2 3128 10.241.119.10 8080)"
echo "      sandbox -> up direct after sidecar loss: $(px hx_121 tcp 10.241.119.10 8080 4)   sandbox routes: $(px hx_121 routes)"
echo "      docker network rm after sidecar gone but sandbox still attached: $(docker network rm hn_121 2>&1 | head -1 | cut -c1-160)"
docker rm -f hx_121 >/dev/null; echo "      network rm after both gone: $(docker network rm hn_121 2>&1 | head -1)"
h2_up 122; sleep 1
echo "  (c) sidecar killed (SIGKILL, no restart policy): sandbox gets: $(docker kill hs_122 >/dev/null; px hx_122 http-via 10.241.122.2 3128 10.241.119.10 8080)"
echo "      sidecar state after kill: $(docker inspect -f '{{.State.Status}} exit={{.State.ExitCode}}' hs_122)  | docker start again -> $(docker start hs_122 >/dev/null; sleep 1.2; px hx_122 http-via 10.241.122.2 3128 10.241.119.10 8080)"
h2_down 122

echo; echo "=== L3 where an orchestrator death can leave resources (labels cycle=<id>): state after each creation step, then a label-based sweep"
for step in net side_create side_conn side_start sbx; do
  id=$((130 + $(echo "net side_create side_conn side_start sbx" | tr ' ' '\n' | grep -n -x $step | cut -d: -f1)))
  h2_net $id; [ $step != net ] && h2_side_create $id; { [ $step = side_conn ] || [ $step = side_start ] || [ $step = sbx ]; } && h2_side_conn $id; { [ $step = side_start ] || [ $step = sbx ]; } && h2_side_start $id; [ $step = sbx ] && h2_sbx $id
  echo "  died after [$step]: networks=$(docker network ls -q --filter label=cycle=$id | wc -l) containers(any state)=$(docker ps -aq --filter label=cycle=$id | wc -l) running=$(docker ps -q --filter label=cycle=$id | wc -l)"
done
echo "  sweep by label (containers first, then networks):"
docker ps -aq --filter label=cycle | xargs -r docker rm -f >/dev/null; docker network ls -q --filter label=cycle | xargs -r docker network rm >/dev/null
echo "  after sweep: cycle-labelled networks=$(docker network ls -q --filter label=cycle | wc -l) containers=$(docker ps -aq --filter label=cycle | wc -l)"
echo "  sweep in the WRONG order (networks first) with one cycle fully up:"; h2_up 141; docker network ls -q --filter label=cycle | xargs -r docker network rm 2>&1 | head -2 | cut -c1-160; echo "     networks remaining after network-first sweep: $(docker network ls -q --filter label=cycle | wc -l)"; docker ps -aq --filter label=cycle | xargs -r docker rm -f >/dev/null; docker network ls -q --filter label=cycle | xargs -r docker network rm >/dev/null

echo; echo "=== L4 concurrency: 10 cycles in parallel, each randomly (a) torn down in order, (b) killed mid-way (subshell SIGKILL) or (c) torn down in the wrong order"
pids=(); for i in $(seq 151 160); do
  ( mode=$((RANDOM % 3)); h2_up $i; case $mode in 0) h2_down $i;; 1) ;; 2) docker network rm hn_$i >/dev/null 2>&1; docker rm -f hs_$i >/dev/null 2>&1; docker rm -f hx_$i >/dev/null 2>&1;; esac; echo "$i mode=$mode" >> $B/out/l4_modes.txt ) &
  pids+=($!)
done
sleep 2; kill -9 ${pids[3]} ${pids[7]} 2>/dev/null   # two cycles killed at a random point
wait 2>/dev/null
echo "  modes: $(sort out/l4_modes.txt | tr '\n' ' ')"; rm -f out/l4_modes.txt
echo "  leftovers before sweep: networks=$(docker network ls -q --filter label=cycle | wc -l) containers=$(docker ps -aq --filter label=cycle | wc -l)"
docker ps -aq --filter label=cycle | xargs -r docker rm -f >/dev/null; docker network ls -q --filter label=cycle | xargs -r docker network rm >/dev/null
echo "  leftovers after label sweep: networks=$(docker network ls -q --filter label=cycle | wc -l) containers=$(docker ps -aq --filter label=cycle | wc -l)"
````

#### `e7_concurrency_capacity_ipv6.sh`

````bash
#!/bin/bash
# E6/L4 re-run (fixed wait), E7 capacity, E8 IPv6 attempts, E9 macvlan attempt.
source /tmp/claude-0/-home-claude/7101de7d-c47b-585f-8b2d-c9cda130f0c4/scratchpad/b05/common.sh
cd $B; echo "ENV: $(date -u +%FT%TZ) docker=$(docker version -f '{{.Server.Version}}') kernel=$(uname -r)"
L="--label b05"; M="-v $B/probe.py:/opt/probe.py:ro -v $B/_net_proxy.py:/opt/_net_proxy.py:ro"
px() { docker exec "$1" python3 /opt/probe.py "${@:2}"; }
docker network create $L -o com.docker.network.bridge.name=b05lE --subnet 10.241.119.0/24 legr >/dev/null
docker run -d $L --name lup --network legr --ip 10.241.119.10 $M $IMG python3 /opt/probe.py httpsrv 0.0.0.0 8080 UPSTREAM >/dev/null
h2_net()   { docker network create $L --label cycle=$1 -o com.docker.network.bridge.inhibit_ipv4=true --subnet 10.241.$1.0/24 hn_$1 >/dev/null; }
h2_side_create() { docker create $L --label cycle=$1 --name hs_$1 --network hn_$1 --ip 10.241.$1.2 $M $IMG python3 /opt/probe.py sidecar 10.241.$1.2 3128 10.241.119.10 >/dev/null; }
h2_side_conn()   { docker network connect --gw-priority 100 --ip 10.241.119.$1 legr hs_$1; }
h2_side_start()  { docker start hs_$1 >/dev/null; }
h2_sbx()   { docker run -d $L --label cycle=$1 --name hx_$1 --network hn_$1 --ip 10.241.$1.3 $M $IMG sleep 600 >/dev/null; }
h2_up()    { h2_net $1; h2_side_create $1; h2_side_conn $1; h2_side_start $1; h2_sbx $1; }
h2_down()  { docker rm -f hx_$1 >/dev/null 2>&1; docker rm -f hs_$1 >/dev/null 2>&1; docker network rm hn_$1 >/dev/null 2>&1; }
echo; echo "=== L4 concurrency: 10 cycles in parallel; modes: 0 in-order teardown, 1 left running, 2 wrong-order teardown (network rm first); cycles 154 and 158 killed (SIGKILL) at about 1.2 s"
: > out/l4_modes.txt; pids=()
for i in $(seq 151 160); do ( mode=$((RANDOM % 3)); h2_up $i; case $mode in 0) h2_down $i;; 2) docker network rm hn_$i >/dev/null 2>&1; docker rm -f hs_$i >/dev/null 2>&1; docker rm -f hx_$i >/dev/null 2>&1;; esac; echo "$i mode=$mode" >> out/l4_modes.txt ) & pids+=($!); done
sleep 1.2; kill -9 ${pids[3]} ${pids[7]} 2>/dev/null
wait ${pids[@]} 2>/dev/null
echo "  cycles that finished: $(wc -l < out/l4_modes.txt) of 10 ($(sort out/l4_modes.txt | tr '\n' ' '))"
echo "  leftovers before sweep: cycle networks=$(docker network ls -q --filter label=cycle | wc -l) cycle containers=$(docker ps -aq --filter label=cycle | wc -l) running=$(docker ps -q --filter label=cycle | wc -l)"
docker ps -aq --filter label=cycle | xargs -r docker rm -f >/dev/null; docker network ls -q --filter label=cycle | xargs -r docker network rm >/dev/null
echo "  leftovers after label sweep: cycle networks=$(docker network ls -q --filter label=cycle | wc -l) cycle containers=$(docker ps -aq --filter label=cycle | wc -l)"

echo; echo "=== E7 capacity: networks created WITHOUT --subnet (default address pools), inhibit_ipv4 and ordinary, until the daemon refuses"
n=0; first_err=""; while [ $n -lt 80 ]; do
  if out=$(docker network create $L -o com.docker.network.bridge.inhibit_ipv4=true cap_$n 2>&1 >/dev/null); then n=$((n+1)); else first_err="$out"; break; fi; done
echo "  inhibit_ipv4 networks created before refusal: $n  | refusal: $(echo "$first_err" | cut -c1-170)"
docker network ls -q --filter label=b05 | xargs -r docker network rm >/dev/null 2>&1
docker network create $L --label keep=1 -o com.docker.network.bridge.name=b05lE2 --subnet 10.241.119.0/24 legr >/dev/null 2>&1 || true
m=0; ferr=""; while [ $m -lt 80 ]; do
  if out=$(docker network create $L cap2_$m 2>&1 >/dev/null); then m=$((m+1)); else ferr="$out"; break; fi; done
echo "  ordinary networks (no inhibit) created before refusal:    $m  | refusal: $(echo "$ferr" | cut -c1-170)"
docker network ls -q --filter label=b05 | xargs -r docker network rm >/dev/null 2>&1
echo "  with explicit --subnet inside 10.243.0.0/16 (no pool use): created $(for k in $(seq 1 60); do docker network create $L -o com.docker.network.bridge.inhibit_ipv4=true --subnet 10.243.$k.0/24 ex_$k >/dev/null 2>&1 && echo x; done | wc -l) of 60 (stopped at 60 by design)"
docker network ls -q --filter label=b05 | xargs -r docker network rm >/dev/null 2>&1
echo "  default address pools: $(docker info -f '{{.DefaultAddressPools}}' 2>&1 | cut -c1-200)"

echo; echo "=== E8 IPv6 (this kernel has ipv6.disable=1 on its command line)"
echo "  /proc/sys/net/ipv6 exists: $([ -d /proc/sys/net/ipv6 ] && echo yes || echo no); cmdline has: $(tr ' ' '\n' < /proc/cmdline | grep ipv6)"
echo "  docker network create --ipv6 ...: $(docker network create $L --ipv6 --subnet fd00:b05::/64 --subnet 10.241.200.0/24 v6a 2>&1 | head -2 | cut -c1-220)"
echo "  docker network create --internal --ipv6 gateway_mode_ipv6=isolated: $(docker network create $L --internal --ipv6 --subnet fd00:b06::/64 -o com.docker.network.bridge.gateway_mode_ipv6=isolated --subnet 10.241.201.0/24 v6b 2>&1 | head -2 | cut -c1-220)"
docker network create $L -o com.docker.network.bridge.inhibit_ipv4=true --subnet 10.241.202.0/24 v4only >/dev/null
docker run -d $L --name v6c --network v4only $IMG sleep 30 >/dev/null
echo "  container on an IPv4-only address-less network: /proc/net/if_inet6 exists: $(docker exec v6c sh -c '[ -e /proc/net/if_inet6 ] && echo yes || echo no')"

echo; echo "=== E9 macvlan egress network: can a macvlan child reach the host's eth0 address? (kernel macvlan isolates a parent from its children)"
HIP=$(python3 hostaddr.py eth0 | cut -d' ' -f2)
python3 hostsrv.py out/hostsrv5.log & HPID=$!; sleep 1
if out=$(docker network create $L -d macvlan --subnet 192.0.2.0/24 --gateway 192.0.2.1 -o parent=eth0 mv 2>&1); then
  docker run -d $L --name mvc --network mv --ip 192.0.2.77 $M $IMG sleep 60 >/dev/null 2>&1 && sleep 1 &&
  echo "  macvlan container -> host eth0 $HIP:41001: $(px mvc tcp $HIP 41001 4)   | -> 192.0.2.1:  $(px mvc tcp 192.0.2.1 80 3)   | -> 1.1.1.1:443: $(px mvc tcp 1.1.1.1 443 4)   | routes: $(px mvc routes)"
else echo "  macvlan network create failed: $(echo "$out" | head -2 | cut -c1-200)"; fi
kill $HPID 2>/dev/null
````

#### `e8_dns_and_daemon_restart.sh`

````bash
#!/bin/bash
# E10 DNS path from a sandbox on each shape; E11 what a daemon kill/restart leaves behind in the H2 topology.
source /tmp/claude-0/-home-claude/7101de7d-c47b-585f-8b2d-c9cda130f0c4/scratchpad/b05/common.sh
cd $B; echo "ENV: $(date -u +%FT%TZ) docker=$(docker version -f '{{.Server.Version}}') kernel=$(uname -r)"
L="--label b05"; M="-v $B/probe.py:/opt/probe.py:ro -v $B/_net_proxy.py:/opt/_net_proxy.py:ro"
px() { docker exec "$1" python3 /opt/probe.py "${@:2}"; }
res() { docker exec "$1" python3 -c "
import socket,sys
try: print('RESOLVED', sorted({a[4][0] for a in socket.getaddrinfo(sys.argv[1], 443, socket.AF_INET)})[:2])
except OSError as e: print('FAIL', type(e).__name__, str(e)[:60])" "$2"; }
echo "=== E10 can a sandbox resolve names, and through what? (a name only the host's resolver knows: github.com; a container name: peer)"
mkshape() { local nm=$1 idx=$2; shift 2; docker network create $L -o com.docker.network.bridge.name=b05d$nm --subnet 10.241.$idx.0/24 "$@" d$nm >/dev/null
  docker run -d $L --name dpeer_$nm --network d$nm --ip 10.241.$idx.2 $IMG sleep 300 >/dev/null
  docker run -d $L --name dx_$nm --network d$nm --ip 10.241.$idx.3 $IMG sleep 300 >/dev/null; }
mkshape ctl 171; mkshape inh 172 -o com.docker.network.bridge.inhibit_ipv4=true; mkshape iso 173 --internal -o com.docker.network.bridge.gateway_mode_ipv4=isolated; mkshape intl 174 --internal
sleep 1
for nm in ctl inh iso intl; do
  echo "  $nm: resolv.conf=[$(docker exec dx_$nm cat /etc/resolv.conf | grep -v '^#' | grep -v '^$' | tr '\n' ';' | cut -c1-120)]"
  echo "      github.com -> $(res dx_$nm github.com)   | peer container name -> $(res dx_$nm dpeer_$nm)"
done
echo; echo "=== E11 daemon killed (SIGKILL) while the H2 topology is up, then restarted"
docker network create $L -o com.docker.network.bridge.name=b05rE --subnet 10.241.179.0/24 regr >/dev/null
docker run -d $L --name rup --network regr --ip 10.241.179.10 $M $IMG python3 /opt/probe.py httpsrv 0.0.0.0 8080 UPSTREAM >/dev/null
docker network create $L --label cycle=181 -o com.docker.network.bridge.name=b05r181 -o com.docker.network.bridge.inhibit_ipv4=true --subnet 10.241.181.0/24 rn >/dev/null
docker create $L --label cycle=181 --name rs --network rn --ip 10.241.181.2 $M $IMG python3 /opt/probe.py sidecar 10.241.181.2 3128 10.241.179.10 >/dev/null
docker network connect --gw-priority 100 --ip 10.241.179.20 regr rs; docker start rs >/dev/null
docker run -d $L --label cycle=181 --name rx --network rn --ip 10.241.181.3 $M $IMG sleep 600 >/dev/null; sleep 1
echo "  before: proxied request: $(px rx http-via 10.241.181.2 3128 10.241.179.10 8080)"
SIDEPID=$(docker inspect -f '{{.State.Pid}}' rs); echo "  sidecar host pid before kill: $SIDEPID"
kill -9 $DPID; wait $DPID 2>/dev/null; sleep 1
echo "  dockerd killed. sidecar process still alive on the host: $([ -d /proc/$SIDEPID ] && echo yes || echo no); bridge b05r181 still present: $(grep -c b05r181 /proc/net/dev)"
nohup dockerd --storage-driver=overlay2 >/tmp/b05-dockerd2.log 2>&1 & DPID=$!
for i in $(seq 1 60); do docker info >/dev/null 2>&1 && break; sleep 1; done
sleep 2
echo "  after restart: container states: $(docker ps -a --filter label=cycle=181 --format '{{.Names}}={{.State}}' | tr '\n' ' ')  networks with label cycle: $(docker network ls -q --filter label=cycle | wc -l)"
echo "  sidecar process alive after restart: $([ -d /proc/$SIDEPID ] && echo yes || echo no)"
echo "  restart policy of rs/rx: $(docker inspect -f '{{.HostConfig.RestartPolicy.Name}}' rs rx 2>&1 | tr '\n' ' ')"
````

#### `e9_hardened_sidecar.sh`

````bash
#!/bin/bash
# E12: the sidecar with a restricted container profile; sandbox on an internal+isolated network.
source /tmp/claude-0/-home-claude/7101de7d-c47b-585f-8b2d-c9cda130f0c4/scratchpad/b05/common.sh
cd $B; echo "ENV: $(date -u +%FT%TZ) docker=$(docker version -f '{{.Server.Version}}')"
L="--label b05"; M="-v $B/probe.py:/opt/probe.py:ro -v $B/_net_proxy.py:/opt/_net_proxy.py:ro"
px() { docker exec "$1" python3 /opt/probe.py "${@:2}"; }
docker network create $L -o com.docker.network.bridge.name=b05hE --subnet 10.241.189.0/24 hegr >/dev/null
docker run -d $L --name hup --network hegr --ip 10.241.189.10 $M $IMG python3 /opt/probe.py httpsrv 0.0.0.0 8080 UPSTREAM >/dev/null
docker network create $L --internal -o com.docker.network.bridge.name=b05hN -o com.docker.network.bridge.gateway_mode_ipv4=isolated --subnet 10.241.191.0/24 hn >/dev/null
docker create $L --name hs --network hn --ip 10.241.191.2 --read-only --cap-drop ALL --security-opt no-new-privileges --pids-limit 64 --memory 64m --user 65534:65534 $M $IMG python3 /opt/probe.py sidecar 10.241.191.2 3128 10.241.189.10 >/dev/null
docker network connect --gw-priority 100 --ip 10.241.189.20 hegr hs; docker start hs >/dev/null
docker run -d $L --name hx --network hn --ip 10.241.191.3 $M $IMG sleep 300 >/dev/null; sleep 1.2
echo "  hardened sidecar state: $(docker inspect -f '{{.State.Status}}' hs); log: $(docker logs hs 2>&1 | tr '\n' ';')"
echo "  sidecar profile: CapEff=$(docker exec hs grep CapEff /proc/self/status | cut -f2) NoNewPrivs=$(docker exec hs grep NoNewPrivs /proc/self/status | cut -f2) uid=$(docker exec hs id -u)"
echo "  sandbox -> allowed upstream via the hardened sidecar: $(px hx http-via 10.241.191.2 3128 10.241.189.10 8080)"
echo "  sandbox -> sidecar's other egress-side address :3128: $(px hx tcp 10.241.189.20 3128 4)"
````


## Appendix C. Outputs (verbatim)

#### `out/e1.txt`

````
ENV: 2026-11-30T21:10:11Z docker=29.10.0 kernel=6.18.44-fc-v880 iptables=iptables v1.8.10 (nf_tables) firewall-backend=iptables
== E1a host-side bridge IPv4 address (SIOCGIFADDR) and recorded gateway
b05ctl: 10.241.1.1
b05inh: NO-IPV4 (99 Cannot assign requested address)
b05iso: NO-IPV4 (99 Cannot assign requested address)
b05int: 10.241.4.1
ctl   IPAM gateway recorded: [10.241.1.1]
inh   IPAM gateway recorded: [10.241.2.1]
iso   IPAM gateway recorded: [invalid IP]
intl  IPAM gateway recorded: [10.241.4.1]
== E1b host connected routes for the four subnets (/proc/net/route, hex)
b05ctl 0001F10A 00000000 00FFFFFF
b05int 0004F10A 00000000 00FFFFFF
== E1c container side: address, default route
sh: line 1: awk: command not found
-- ctl: addr=10.241.1.50 default-route-lines=0
sh: line 1: awk: command not found
-- inh: addr=10.241.2.50 default-route-lines=0
sh: line 1: awk: command not found
-- iso: addr=10.241.3.50 default-route-lines=0
sh: line 1: awk: command not found
-- intl: addr=10.241.4.50 default-route-lines=0
== E1d privilege: build the H2 shape as an unprivileged caller (uid 65534, only the docker group, empty capability bounding set)
srw-rw---- 1 root docker 0 Nov 30 21:10 /var/run/docker.sock
CapEff:	0000000000000000
CapBnd:	0000000000000000
NoNewPrivs:	1
uid=65534(nobody) gid=65534(nogroup) groups=65534(nogroup),996(docker)
-- as that caller: create an address-less network, a sidecar and a sandbox, and read it back
d2f0e1f47e30605dd1e9d1e75f08d4af38d15c62468994008c8e6dff3abe250f
network create: OK
sidecar run: OK
sandbox run: OK
b05np: NO-IPV4 (99 Cannot assign requested address)
-- same caller tries a host firewall change (the T-FW provisioning step)
iptables v1.8.10 (nf_tables): Could not fetch rule set generation id: Permission denied (you must be root)
iptables as that caller: rc=4
-- control: root with full caps can
iptables as root: rc=0
removed by specification rc=0
== leftover containers: 0; leftover networks: 0
== iptables: DIFFERS before vs after (docker leaves its chains after exit); diff stat:
4
````

#### `out/e2.txt`

````
ENV: 2026-11-30T21:11:43Z docker=29.10.0 kernel=6.18.44-fc-v880 iptables=iptables v1.8.10 (nf_tables)
INPUT: _net_proxy.py sha256=38988c06edb2b663 (blob c603deaa8ac6 from candidate 61a21d4, unmodified)

=== E2 reachability matrix: sandbox X (.3) -> sidecar S (.2, listening 0.0.0.0:3128) and -> host listener via the .1 address
--- shape=ctl  host-bridge-ipv4=10.241.10.1  options=[]
    X routes:                       default-routes=1 ifaces=['eth0', 'eth0']
    X -> S 10.241.10.2:3128:        CONNECTED banner=b'SIDECAR'
    X -> .1:41001 (host wildcard):  CONNECTED banner=b'HOST-WILDCARD'
--- shape=inhon  host-bridge-ipv4=NO-IPV4 (99 Cannot assign requested address)  options=[-o com.docker.network.bridge.inhibit_ipv4=true]
    X routes:                       default-routes=1 ifaces=['eth0', 'eth0']
    X -> S 10.241.11.2:3128:        CONNECTED banner=b'SIDECAR'
    X -> .1:41001 (host wildcard):  FAIL EHOSTUNREACH
--- shape=inhoff  host-bridge-ipv4=NO-IPV4 (99 Cannot assign requested address)  options=[-o com.docker.network.bridge.inhibit_ipv4=true -o com.docker.network.bridge.enable_icc=false]
    X routes:                       default-routes=1 ifaces=['eth0', 'eth0']
    X -> S 10.241.12.2:3128:        FAIL TIMEOUT
    X -> .1:41001 (host wildcard):  FAIL EHOSTUNREACH
--- shape=ison  host-bridge-ipv4=NO-IPV4 (99 Cannot assign requested address)  options=[--internal -o com.docker.network.bridge.gateway_mode_ipv4=isolated]
    X routes:                       default-routes=0 ifaces=['eth0']
    X -> S 10.241.13.2:3128:        CONNECTED banner=b'SIDECAR'
    X -> .1:41001 (host wildcard):  FAIL EHOSTUNREACH
--- shape=isoff  host-bridge-ipv4=NO-IPV4 (99 Cannot assign requested address)  options=[--internal -o com.docker.network.bridge.gateway_mode_ipv4=isolated -o com.docker.network.bridge.enable_icc=false]
    X routes:                       default-routes=0 ifaces=['eth0']
    X -> S 10.241.14.2:3128:        FAIL TIMEOUT
    X -> .1:41001 (host wildcard):  FAIL EHOSTUNREACH
--- control extra: ICC off on an ORDINARY addressed bridge (is ICC-off about the bridge address or about the bridge?)
--- shape=ctloff  host-bridge-ipv4=10.241.15.1  options=[-o com.docker.network.bridge.enable_icc=false]
    X routes:                       default-routes=1 ifaces=['eth0', 'eth0']
    X -> S 10.241.15.2:3128:        FAIL TIMEOUT
    X -> .1:41001 (host wildcard):  CONNECTED banner=b'HOST-WILDCARD'

=== E3 AllowlistProxy (repo module, unmodified) in a sidecar; sandbox on an address-less network; egress network E has a host address
--- E3 shape=inh: host bridge ipv4=NO-IPV4 (99 Cannot assign requested address)
    create order: network -> up1/up2 -> sidecar(create; connect egress; start) -> sandbox; wall for sidecar+sandbox=.391269379s
    sidecar log: proxy bound 10.241.21.2:3128 allowed=['10.241.29.10'];proxy bound 0.0.0.0:3129;
    sidecar routes: default-routes=1 ifaces=['eth1', 'eth0', 'eth1']
    sandbox routes: default-routes=1 ifaces=['eth0', 'eth0']
    [1] sandbox GET up1 via proxy (allowed):        RESP HTTP/1.0 200 OK | body-has-marker: b'UPSTREAM-ONE'
    [2] sandbox CONNECT up1 via proxy (allowed):    CONNECT HTTP/1.1 200 Connection Established | tunneled:  b''
    [3] sandbox GET up2 via proxy (NOT allowed):    RESP HTTP/1.1 403 Forbidden | body-has-marker: b''
    [4] sandbox -> up1:8080 direct:                 FAIL EHOSTUNREACH
    [5] sandbox -> sidecar egress-side addr :3128:  FAIL EHOSTUNREACH
    [6] sandbox -> host wildcard via .1:41001:      FAIL EHOSTUNREACH
    [7] sandbox -> sidecar wildcard-bound proxy 3129 via N address: CONNECTED banner=b''
    [8] up2 (on E) -> sidecar egress addr :3128 (proxy bound to N address only): FAIL ECONNREFUSED
    [9] up2 (on E) -> sidecar egress addr :3129 (proxy bound 0.0.0.0):           CONNECTED banner=b''
--- E3 shape=iso: host bridge ipv4=NO-IPV4 (99 Cannot assign requested address)
    create order: network -> up1/up2 -> sidecar(create; connect egress; start) -> sandbox; wall for sidecar+sandbox=.447213876s
    sidecar log: proxy bound 10.241.22.2:3128 allowed=['10.241.29.10'];proxy bound 0.0.0.0:3129;
    sidecar routes: default-routes=1 ifaces=['eth1', 'eth0', 'eth1']
    sandbox routes: default-routes=0 ifaces=['eth0']
    [1] sandbox GET up1 via proxy (allowed):        RESP HTTP/1.0 200 OK | body-has-marker: b'UPSTREAM-ONE'
    [2] sandbox CONNECT up1 via proxy (allowed):    CONNECT HTTP/1.1 200 Connection Established | tunneled:  b''
    [3] sandbox GET up2 via proxy (NOT allowed):    RESP HTTP/1.1 403 Forbidden | body-has-marker: b''
    [4] sandbox -> up1:8080 direct:                 FAIL ENETUNREACH
    [5] sandbox -> sidecar egress-side addr :3128:  FAIL ENETUNREACH
    [6] sandbox -> host wildcard via .1:41001:      FAIL EHOSTUNREACH
    [7] sandbox -> sidecar wildcard-bound proxy 3129 via N address: CONNECTED banner=b''
    [8] up2 (on E) -> sidecar egress addr :3128 (proxy bound to N address only): FAIL ECONNREFUSED
    [9] up2 (on E) -> sidecar egress addr :3129 (proxy bound 0.0.0.0):           CONNECTED banner=b''
=== host listener log
hostsrv ready
TCP WILDCARD accept from 10.241.10.3
TCP WILDCARD accept from 10.241.15.3
== leftover containers: 0; leftover networks: 0
== iptables: identical before dockerd start and after stop
````

#### `out/e4.txt`

````
ENV: 2026-11-30T21:13:52Z docker=29.10.0 kernel=6.18.44-fc-v880
sysctl rp_filter all=0 default=0 eth0=0; ip_forward=1
host eth0 address (for crafted-frame target): 192.0.2.2

=== E3b which default gateway does a sidecar on {N, E} get? Names chosen so N sorts BEFORE E; also with an explicit --gw-priority on E
  shape=inh mode=plain: default-routes=1 via=[('eth0', '10.241.41.1')]   | connect 1.1.1.1:443 -> FAIL EHOSTUNREACH
  shape=inh mode=prio: default-routes=1 via=[('eth1', '10.241.39.1')]   | connect 1.1.1.1:443 -> CONNECTED banner=b''
  shape=iso mode=plain: default-routes=1 via=[('eth1', '10.241.39.1')]   | connect 1.1.1.1:443 -> CONNECTED banner=b''
  shape=iso mode=prio: default-routes=1 via=[('eth0', '10.241.39.1')]   | connect 1.1.1.1:443 -> CONNECTED banner=b''

=== E4 the sidecar's own egress: can a container on an egress-capable network reach host-local services via that network's gateway?
  e4nat: host-bridge-ipv4=10.241.51.1
      -> gateway:41001 (host 0.0.0.0 listener): CONNECTED banner=b'HOST-WILDCARD'
      -> gateway:41003 (host 127.0.0.1-only listener): FAIL ECONNREFUSED
  e4rte: host-bridge-ipv4=10.241.52.1
      -> gateway:41001 (host 0.0.0.0 listener): CONNECTED banner=b'HOST-WILDCARD'
      -> gateway:41003 (host 127.0.0.1-only listener): FAIL ECONNREFUSED
  e4inh: host-bridge-ipv4=NO-IPV4 (99 Cannot assign requested address)
      -> gateway:41001 (host 0.0.0.0 listener): FAIL EHOSTUNREACH
      -> gateway:41003 (host 127.0.0.1-only listener): FAIL EHOSTUNREACH
  --- via the proxy: allowlisted NAME that resolves to the egress gateway (sidecar /etc/hosts stands in for DNS under the allowlisted name's owner's control)
      sandbox CONNECT evil.example:41001 (-> egress gateway, host 0.0.0.0 listener): CONNECT HTTP/1.1 200 Connection Established | tunneled: HOST-WILDCARD b'HOST-WILDCARD'
      sandbox CONNECT evil2.example:41003 (-> 127.0.0.1 as seen by the SIDECAR):     CONNECT HTTP/1.1 502 Bad Gateway
  --- comparison: the proxy as it runs today, on the HOST (in-process here), allowlist {127.0.0.1}, CONNECT to the host's loopback-only listener
      host-side proxy: HTTP/1.1 200 Connection Established | tunneled: b'HOST-LOOPBACK'

=== E5 raw frames from a sandbox with Docker's default capabilities (NET_RAW): target = the host's eth0 address, a host-side bridge address, and a sibling sidecar's egress-side address
--- ctl: host-bridge-ipv4=10.241.71.1 bridge-mac=86:3f:ed:2f:79:46
SENT 3 frames 10.241.71.3->192.0.2.2:41002 dstmac=86:3f:ed:2f:79:46
SENT 3 frames 10.241.71.3->192.0.2.2:41002 dstmac=ff:ff:ff:ff:ff:ff
SENT 3 frames 10.241.71.3->10.241.79.1:41002 dstmac=86:3f:ed:2f:79:46
SENT 3 frames 10.241.71.3->10.241.79.171:9999 dstmac=86:3f:ed:2f:79:46
    host listener log:  UDP WILDCARD datagram from 10.241.71.3 data=b'A-to-host-eth0-via-bridg';UDP WILDCARD datagram from 10.241.71.3 data=b'A-to-host-eth0-via-bridg';UDP WILDCARD datagram from 10.241.71.3 data=b'A-to-host-eth0-via-bridg';UDP WILDCARD datagram from 10.241.71.3 data=b'B-to-host-eth0-via-broad';UDP WILDCARD datagram from 10.241.71.3 data=b'B-to-host-eth0-via-broad';UDP WILDCARD datagram from 10.241.71.3 data=b'B-to-host-eth0-via-broad';UDP WILDCARD datagram from 10.241.71.3 data=b'C-to-host-egress-bridge-';UDP WILDCARD datagram from 10.241.71.3 data=b'C-to-host-egress-bridge-';UDP WILDCARD datagram from 10.241.71.3 data=b'C-to-host-egress-bridge-';
    sibling sidecar log (docker logs): 
--- inh: host-bridge-ipv4=NO-IPV4 (99 Cannot assign requested address) bridge-mac=da:b4:b7:fd:13:6b
SENT 3 frames 10.241.72.3->192.0.2.2:41002 dstmac=da:b4:b7:fd:13:6b
SENT 3 frames 10.241.72.3->192.0.2.2:41002 dstmac=ff:ff:ff:ff:ff:ff
SENT 3 frames 10.241.72.3->10.241.79.1:41002 dstmac=da:b4:b7:fd:13:6b
SENT 3 frames 10.241.72.3->10.241.79.172:9999 dstmac=da:b4:b7:fd:13:6b
    host listener log:  UDP WILDCARD datagram from 10.241.72.3 data=b'A-to-host-eth0-via-bridg';UDP WILDCARD datagram from 10.241.72.3 data=b'A-to-host-eth0-via-bridg';UDP WILDCARD datagram from 10.241.72.3 data=b'A-to-host-eth0-via-bridg';UDP WILDCARD datagram from 10.241.72.3 data=b'B-to-host-eth0-via-broad';UDP WILDCARD datagram from 10.241.72.3 data=b'B-to-host-eth0-via-broad';UDP WILDCARD datagram from 10.241.72.3 data=b'B-to-host-eth0-via-broad';UDP WILDCARD datagram from 10.241.72.3 data=b'C-to-host-egress-bridge-';UDP WILDCARD datagram from 10.241.72.3 data=b'C-to-host-egress-bridge-';UDP WILDCARD datagram from 10.241.72.3 data=b'C-to-host-egress-bridge-';
    sibling sidecar log (docker logs): 
--- iso: host-bridge-ipv4=NO-IPV4 (99 Cannot assign requested address) bridge-mac=56:17:8d:cb:73:1b
SENT 3 frames 10.241.73.3->192.0.2.2:41002 dstmac=56:17:8d:cb:73:1b
SENT 3 frames 10.241.73.3->192.0.2.2:41002 dstmac=ff:ff:ff:ff:ff:ff
SENT 3 frames 10.241.73.3->10.241.79.1:41002 dstmac=56:17:8d:cb:73:1b
SENT 3 frames 10.241.73.3->10.241.79.173:9999 dstmac=56:17:8d:cb:73:1b
    host listener log:  UDP WILDCARD datagram from 10.241.73.3 data=b'A-to-host-eth0-via-bridg';UDP WILDCARD datagram from 10.241.73.3 data=b'A-to-host-eth0-via-bridg';UDP WILDCARD datagram from 10.241.73.3 data=b'A-to-host-eth0-via-bridg';UDP WILDCARD datagram from 10.241.73.3 data=b'B-to-host-eth0-via-broad';UDP WILDCARD datagram from 10.241.73.3 data=b'B-to-host-eth0-via-broad';UDP WILDCARD datagram from 10.241.73.3 data=b'B-to-host-eth0-via-broad';UDP WILDCARD datagram from 10.241.73.3 data=b'C-to-host-egress-bridge-';UDP WILDCARD datagram from 10.241.73.3 data=b'C-to-host-egress-bridge-';UDP WILDCARD datagram from 10.241.73.3 data=b'C-to-host-egress-bridge-';
    sibling sidecar log (docker logs): 
--- negative control: --cap-drop NET_RAW on the sandbox
FAIL raw-socket EPERM
== leftover containers: 0; leftover networks: 0
== iptables: identical before dockerd start and after stop
````

#### `out/e5b.txt`

````
ENV: 2026-11-30T21:15:37Z docker=29.10.0 kernel=6.18.44-fc-v880
rp_filter all at start=0
=== positive control for the sibling listener: a container on the SAME egress network sends a plain UDP datagram to the sidecar's egress address
sibling(ctl) log: UDP SIBLING-EGRESS from 10.241.89.50:59279 data=b'PEER-CONTROL';
--- matrix [default sysctl] rp_filter(all)=0
  ctl: host-listener datagrams from sandbox: 3 of 3 | sibling-sidecar datagrams (cross-bridge target): 0 of 3
  inh: host-listener datagrams from sandbox: 3 of 3 | sibling-sidecar datagrams (cross-bridge target): 0 of 3
  iso: host-listener datagrams from sandbox: 3 of 3 | sibling-sidecar datagrams (cross-bridge target): 0 of 3
=== TCP reply path: crafted SYN to the host's wildcard TCP listener; does any reply reach the sender?
  ctl: SYN sent 10.241.81.3->192.0.2.2:41001; TCP replies from target seen by sender: 0 flags=[]
  inh: SYN sent 10.241.82.3->192.0.2.2:41001; TCP replies from target seen by sender: 0 flags=[]
  iso: SYN sent 10.241.83.3->192.0.2.2:41001; TCP replies from target seen by sender: 0 flags=[]
=== rp_filter strict (net.ipv4.conf.all.rp_filter=1), set for this run only
--- matrix [strict] rp_filter(all)=1
  ctl: host-listener datagrams from sandbox: 3 of 3 | sibling-sidecar datagrams (cross-bridge target): 0 of 3
  inh: host-listener datagrams from sandbox: 0 of 3 | sibling-sidecar datagrams (cross-bridge target): 0 of 3
  iso: host-listener datagrams from sandbox: 0 of 3 | sibling-sidecar datagrams (cross-bridge target): 0 of 3
=== rp_filter loose (=2), set for this run only
--- matrix [loose] rp_filter(all)=2
  ctl: host-listener datagrams from sandbox: 3 of 3 | sibling-sidecar datagrams (cross-bridge target): 0 of 3
  inh: host-listener datagrams from sandbox: 0 of 3 | sibling-sidecar datagrams (cross-bridge target): 0 of 3
  iso: host-listener datagrams from sandbox: 0 of 3 | sibling-sidecar datagrams (cross-bridge target): 0 of 3
=== NET_RAW dropped (control): raw socket creation
FAIL raw-socket EPERM
=== with the default capability set: effective caps of a sandbox
CapEff:	00000000a80425fb
restoring rp_filter all=0
rp_filter all now=0
== leftover containers: 0; leftover networks: 0
== iptables: identical before dockerd start and after stop
````

#### `out/e5c.txt`

````
ENV: 2026-11-30T21:17:02Z docker=29.10.0
host routes (/proc/net/route, iface dest gw mask):
  eth0 00000000 010200C0 00000000
  docker0 000011AC 00000000 0000FFFF
  eth0 000200C0 00000000 00FFFFFF
--- control: an ordinary (non-crafted) TCP connect from the ctl sandbox to the host's eth0 address, port 41001: CONNECTED banner=b'HOST-WILDCARD'
  ctl: SYN sent 10.241.91.3->192.0.2.2:41001; TCP replies from target seen by sender: 1 flags=[18]; all frames seen (ethertype,ipproto): [('0800', 6), ('0806', 206)]
  inh: SYN sent 10.241.92.3->192.0.2.2:41001; TCP replies from target seen by sender: 0 flags=[]; all frames seen (ethertype,ipproto): []
  iso: SYN sent 10.241.93.3->192.0.2.2:41001; TCP replies from target seen by sender: 0 flags=[]; all frames seen (ethertype,ipproto): []
host listener log:
hostsrv ready
TCP WILDCARD accept from 10.241.91.3
== leftover containers: 0; leftover networks: 0
== iptables: identical before dockerd start and after stop
````

#### `out/e6.txt`

````
ENV: 2026-11-30T21:18:04Z docker=29.10.0 kernel=6.18.44-fc-v880

=== L1 happy path, wall seconds per cycle (5 cycles each; one host, one run; indicative only)
  H2   cycle 101: up=0.63s down=0.56s
  H2   cycle 102: up=0.68s down=0.82s
  H2   cycle 103: up=0.5s down=0.57s
  H2   cycle 104: up=0.63s down=0.76s
  H2   cycle 105: up=0.75s down=0.6s
  base cycle 111: up=0.28s down=0.37s   (network + one container, no sidecar, no egress network)
  base cycle 112: up=0.27s down=0.31s   (network + one container, no sidecar, no egress network)
  base cycle 113: up=0.23s down=0.27s   (network + one container, no sidecar, no egress network)
  base cycle 114: up=0.26s down=0.33s   (network + one container, no sidecar, no egress network)
  base cycle 115: up=0.28s down=0.34s   (network + one container, no sidecar, no egress network)

=== L2 destroy-order and failure behaviour
  proxied request works before any failure: RESP HTTP/1.0 200 OK | body-has-marker: b'UPSTREAM'
  (a) docker network rm while sidecar and sandbox are attached: Error response from daemon: error while removing network: network hn_121 has active endpoints (name:"hs_121" id:"837d4dcadd36", name:"hx_121" id:"0bdf8315d754")
  (b) docker rm -f sidecar while sandbox runs, then sandbox tries the proxy: FAIL TIMEOUT
      sandbox -> up direct after sidecar loss: FAIL EHOSTUNREACH   sandbox routes: default-routes=1 via=[('eth0', '10.241.121.1')]
      docker network rm after sidecar gone but sandbox still attached: Error response from daemon: error while removing network: network hn_121 has active endpoints (name:"hx_121" id:"0bdf8315d754")
      network rm after both gone: hn_121
  (c) sidecar killed (SIGKILL, no restart policy): sandbox gets: FAIL EHOSTUNREACH
      sidecar state after kill: exited exit=137  | docker start again -> RESP HTTP/1.0 200 OK | body-has-marker: b'UPSTREAM'

=== L3 where an orchestrator death can leave resources (labels cycle=<id>): state after each creation step, then a label-based sweep
  died after [net]: networks=1 containers(any state)=0 running=0
  died after [side_create]: networks=1 containers(any state)=1 running=0
  died after [side_conn]: networks=1 containers(any state)=1 running=0
  died after [side_start]: networks=1 containers(any state)=1 running=1
  died after [sbx]: networks=1 containers(any state)=2 running=2
  sweep by label (containers first, then networks):
  after sweep: cycle-labelled networks=0 containers=0
  sweep in the WRONG order (networks first) with one cycle fully up:
Error response from daemon: error while removing network: network hn_141 has active endpoints (name:"hs_141" id:"2dfacb06c7e1", name:"hx_141" id:"d07d8f75eaf7")
exit status 1
     networks remaining after network-first sweep: 1

=== L4 concurrency: 10 cycles in parallel, each randomly (a) torn down in order, (b) killed mid-way (subshell SIGKILL) or (c) torn down in the wrong order
e6_lifecycle.sh: line 58: 17754 Killed                  ( mode=$((RANDOM % 3)); h2_up $i; case $mode in 
    0)
        h2_down $i
    ;;
    1)

    ;;
    2)
        docker network rm hn_$i > /dev/null 2>&1; docker rm -f hs_$i > /dev/null 2>&1; docker rm -f hx_$i > /dev/null 2>&1
    ;;
esac; echo "$i mode=$mode" >> $B/out/l4_modes.txt )
== leftover containers: 0; leftover networks: 0
````

#### `out/e7.txt`

````
ENV: 2026-11-30T21:23:47Z docker=29.10.0 kernel=6.18.44-fc-v880

=== L4 concurrency: 10 cycles in parallel; modes: 0 in-order teardown, 1 left running, 2 wrong-order teardown (network rm first); cycles 154 and 158 killed (SIGKILL) at about 1.2 s
  cycles that finished: 8 of 10 (151 mode=1 152 mode=0 153 mode=1 155 mode=0 156 mode=1 157 mode=1 159 mode=2 160 mode=2 )
  leftovers before sweep: cycle networks=8 cycle containers=10 running=9
  leftovers after label sweep: cycle networks=0 cycle containers=0

=== E7 capacity: networks created WITHOUT --subnet (default address pools), inhibit_ipv4 and ordinary, until the daemon refuses
  inhibit_ipv4 networks created before refusal: 30  | refusal: Error response from daemon: all predefined address pools have been fully subnetted
  ordinary networks (no inhibit) created before refusal:    30  | refusal: Error response from daemon: all predefined address pools have been fully subnetted
  with explicit --subnet inside 10.243.0.0/16 (no pool use): created 60 of 60 (stopped at 60 by design)
  default address pools: []

=== E8 IPv6 (this kernel has ipv6.disable=1 on its command line)
  /proc/sys/net/ipv6 exists: no; cmdline has: ipv6.disable=1
  docker network create --ipv6 ...: Error response from daemon: Cannot read IPv6 setup for bridge br-fe148530bbe4: open /proc/sys/net/ipv6/conf/br-fe148530bbe4/disable_ipv6: no such file or directory
  docker network create --internal --ipv6 gateway_mode_ipv6=isolated: Error response from daemon: Cannot read IPv6 setup for bridge br-1f9b486c0cd1: open /proc/sys/net/ipv6/conf/br-1f9b486c0cd1/disable_ipv6: no such file or directory
  container on an IPv4-only address-less network: /proc/net/if_inet6 exists: no

=== E9 macvlan egress network: can a macvlan child reach the host's eth0 address? (kernel macvlan isolates a parent from its children)
  macvlan container -> host eth0 192.0.2.2:41001: FAIL EHOSTUNREACH   | -> 192.0.2.1:  FAIL TIMEOUT   | -> 1.1.1.1:443: FAIL TIMEOUT   | routes: default-routes=1 via=[('eth0', '192.0.2.1')]
== leftover containers: 0; leftover networks: 0
== iptables: identical before dockerd start and after stop
````

#### `out/e8.txt`

````
ENV: 2026-11-30T21:25:20Z docker=29.10.0 kernel=6.18.44-fc-v880
=== E10 can a sandbox resolve names, and through what? (a name only the host's resolver knows: github.com; a container name: peer)
  ctl: resolv.conf=[nameserver 127.0.0.11;options timeout:2 attempts:3 ndots:0;]
      github.com -> RESOLVED ['140.82.112.4']   | peer container name -> RESOLVED ['10.241.171.2']
  inh: resolv.conf=[nameserver 127.0.0.11;options timeout:2 attempts:3 ndots:0;]
      github.com -> RESOLVED ['140.82.112.4']   | peer container name -> RESOLVED ['10.241.172.2']
  iso: resolv.conf=[nameserver 127.0.0.11;options timeout:2 attempts:3 ndots:0;]
      github.com -> FAIL gaierror [Errno -3] Temporary failure in name resolution   | peer container name -> RESOLVED ['10.241.173.2']
  intl: resolv.conf=[nameserver 127.0.0.11;options timeout:2 attempts:3 ndots:0;]
      github.com -> FAIL gaierror [Errno -3] Temporary failure in name resolution   | peer container name -> RESOLVED ['10.241.174.2']

=== E11 daemon killed (SIGKILL) while the H2 topology is up, then restarted
  before: proxied request: RESP HTTP/1.0 200 OK | body-has-marker: b'UPSTREAM'
  sidecar host pid before kill: 30777
  dockerd killed. sidecar process still alive on the host: yes; bridge b05r181 still present: 1
  after restart: container states: rx=exited rs=exited   networks with label cycle: 1
  sidecar process alive after restart: no
  restart policy of rs/rx: no no 
== leftover containers: 0; leftover networks: 0
== iptables: identical before dockerd start and after stop
````

#### `out/e9.txt`

````
ENV: 2026-11-30T21:26:16Z docker=29.10.0
  hardened sidecar state: running; log: proxy bound 10.241.191.2:3128 allowed=['10.241.189.10'];
  sidecar profile: CapEff=0000000000000000 NoNewPrivs=1 uid=65534
  sandbox -> allowed upstream via the hardened sidecar: RESP HTTP/1.0 200 OK | body-has-marker: b'UPSTREAM'
  sandbox -> sidecar's other egress-side address :3128: FAIL ENETUNREACH
== leftover containers: 0; leftover networks: 0
== iptables: identical before dockerd start and after stop
````

