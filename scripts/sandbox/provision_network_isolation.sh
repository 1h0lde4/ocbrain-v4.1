#!/bin/sh
# scripts/sandbox/provision_network_isolation.sh
#
# Provisioning artifact for the T-FW sandbox network-isolation design
# (docs/architecture/sandbox-network-isolation-master-specification.md, sections 4.1 and 7;
# batch B10; rulings OD-4 and OD-9; DR-1 in the 2026-12-16 decision record).
#
# What it does
#   Installs, verifies and removes the static host INPUT rules that make a per-sandbox Docker
#   network reach only its own proxy endpoint:
#     iptables  -w -I INPUT -i <prefix>+ -j DROP
#     iptables  -w -I INPUT 1 -i <prefix>+ -p tcp --dport <port> -m addrtype --dst-type LOCAL --limit-iface-in -j ACCEPT
#   and, only where the host kernel has an IPv6 stack (a PROPOSED layer, see below):
#     ip6tables -w -I INPUT -i <prefix>+ -j DROP
#   The rule text is a constant. It has no destination, host name or allowlist input (S1): the
#   proxy alone decides destinations. This script takes a mode and nothing else.
#
# Modes (exactly one argument)
#   show     print the rules this script installs. Needs no privilege.
#   install  insert the rules, DROP first and then ACCEPT, so that the state between the two
#            commands is closed. Idempotent: if the rules are already in place it changes
#            nothing. It never deletes a rule: a layout it does not recognise is refused.
#   verify   exit 0 only if the rules are in place, exactly once and in order.
#   remove   delete every copy of the rules, ACCEPT first, restoring the baseline.
#
# Exit codes
#   0 success    1 usage or constant error    2 verify failed (rules absent or drifted)
#   3 preflight failed (no privilege, tool missing, variant not the tested one)
#   4 a firewall command failed, or the layout is one install will not change
#
# Privilege and environment
#   Needs CAP_NET_ADMIN in the network namespace whose firewall it edits (listing the chain
#   needs it too). It reads no environment variable except PATH: run it with a trusted PATH.
#   The controller never runs this script and holds no firewall privilege (ruling D2, INV-4).
#
# Tested and untested
#   TESTED  : the nf_tables variant of iptables and ip6tables (1.8.10): install, verify and remove
#             against the real tools in a throwaway network namespace, plus a stand-in for the
#             refusal and interruption paths (tests/core/sandbox/test_provision_network_isolation.py;
#             evidence record in the existing-code reconciliation document, section 24).
#   NOT YET RUN: on a Docker host, with real sandbox networks. Nothing here shows that the rules
#             block anything; that is TC-01 to TC-04 and the canary (batches B11 to B13).
#   REFUSED : any other variant. The legacy variant is untested and this script exits 3 on it.
#   NOT CLAIMED: firewall managers (ufw, firewalld), manager reloads and reboot persistence. The
#             rules do not survive a reboot or a flush; the controller's behavioural canary is
#             the fail-closed detector (spec sections 7.5 and 7.6, OD-9).
#   IPv6    : the ip6tables DROP is PROPOSED (register Q34-3, layer 2), not a claim that IPv6
#             isolation holds. verify checks that the rule is present; it does not show that it
#             works. Whether the kernel has an IPv6 stack is read from /proc/sys/net/ipv6.
#   verify  : checks the rule listing. A listing is not proof of enforcement: only a behavioural
#             test is (TC-04, the canary).
#
# Single source of truth: the two assignments below. The backend must read the same values
# (S4); until batch B11 adds that, tests/core/sandbox/test_provision_network_isolation.py pins
# that no backend module defines either constant.

set -u
set -f
IFS=' 	
'
LC_ALL=C
export LC_ALL

OCB_SANDBOX_PROXY_PORT=3128
OCB_SANDBOX_BRIDGE_PREFIX=ocbsbx
IPV6_SYSCTL_DIR=/proc/sys/net/ipv6
SYSCTL_NET_DIR=/proc/sys/net

PROG=${0##*/}

say() { printf '%s\n' "$*"; }
warn() { printf '%s: %s\n' "$PROG" "$*" >&2; }
die() {
	_rc=$1
	shift
	warn "$*"
	exit "$_rc"
}

usage() {
	warn "usage: $PROG show|install|verify|remove"
	exit 1
}

check_constants() {
	case $OCB_SANDBOX_PROXY_PORT in
	'' | *[!0-9]*) die 1 "PORT is not a number: $OCB_SANDBOX_PROXY_PORT" ;;
	esac
	if [ "$OCB_SANDBOX_PROXY_PORT" -lt 1 ] || [ "$OCB_SANDBOX_PROXY_PORT" -gt 65535 ]; then
		die 1 "PORT is out of range: $OCB_SANDBOX_PROXY_PORT"
	fi
	case $OCB_SANDBOX_BRIDGE_PREFIX in
	'' | *[!a-z0-9]*) die 1 "bridge prefix must be lower-case letters and digits: $OCB_SANDBOX_BRIDGE_PREFIX" ;;
	esac
	# An interface name is at most 15 characters and the backend appends 8 hex characters.
	if [ "${#OCB_SANDBOX_BRIDGE_PREFIX}" -gt 7 ]; then
		die 1 "bridge prefix is longer than 7 characters: $OCB_SANDBOX_BRIDGE_PREFIX"
	fi
}

# Rule arguments, as given to iptables (unquoted on purpose; set -f above stops globbing).
drop_spec() { printf '%s' "-i ${OCB_SANDBOX_BRIDGE_PREFIX}+ -j DROP"; }
accept_spec() {
	printf '%s' "-i ${OCB_SANDBOX_BRIDGE_PREFIX}+ -p tcp --dport ${OCB_SANDBOX_PROXY_PORT} -m addrtype --dst-type LOCAL --limit-iface-in -j ACCEPT"
}
# The same rules as the nf_tables variant prints them with -S (it adds "-m tcp").
drop_line() { printf '%s' "-A INPUT $(drop_spec)"; }
accept_line() {
	printf '%s' "-A INPUT -i ${OCB_SANDBOX_BRIDGE_PREFIX}+ -p tcp -m tcp --dport ${OCB_SANDBOX_PROXY_PORT} -m addrtype --dst-type LOCAL --limit-iface-in -j ACCEPT"
}

do_show() {
	say "# The rules this script installs, in insertion order. Only this text; no destination."
	say "# The ip6tables line applies only where /proc/sys/net/ipv6 exists (PROPOSED layer)."
	say "iptables -w -I INPUT $(drop_spec)"
	say "iptables -w -I INPUT 1 $(accept_spec)"
	say "ip6tables -w -I INPUT $(drop_spec)"
}

# True if the kernel has an IPv6 stack. If /proc/sys/net is unreadable the answer is unknown
# and is treated as "yes", so that the stricter branch runs.
host_has_ipv6() {
	if [ -d "$IPV6_SYSCTL_DIR" ]; then return 0; fi
	if [ -d "$SYSCTL_NET_DIR" ]; then return 1; fi
	return 0
}

# Resolve a tool, require the tested variant, and read the INPUT chain with -S.
# Sets <PREFIX>_BIN and <PREFIX>_LIST for the caller.
preflight_tool() {
	_name=$1
	_bin=$(command -v "$_name" 2>/dev/null) || die 3 "$_name not found on PATH"
	_ver=$("$_bin" --version 2>&1) || die 3 "cannot run $_bin --version: $_ver"
	case $_ver in
	*"(nf_tables)"*) ;;
	*) die 3 "unsupported $_name variant: $_ver (only the nf_tables variant was tested; spec 7.6, OD-9)" ;;
	esac
	_list=$("$_bin" -w -S INPUT 2>&1) || die 3 "cannot list the INPUT chain with $_bin (needs CAP_NET_ADMIN in this network namespace): $_list"
	say "tool: $_bin: $_ver"
	TOOL_BIN=$_bin
	TOOL_LIST=$_list
}

list_input() { "$1" -w -S INPUT 2>&1; }
count_exact() { printf '%s\n' "$1" | grep -c -x -F -- "$2"; }
nth_rule() { printf '%s\n' "$1" | grep '^-A INPUT ' | sed -n "${2}p"; }

# Classify the IPv4 pair in $1 (a chain listing). Sets V4_STATE and V4_DETAIL.
#   absent     neither rule is present
#   canonical  each present exactly once, ACCEPT as rule 1 and DROP as rule 2
#   resume     only DROP, as rule 1 (a previous install stopped between its two commands)
#   drifted    anything else
classify_v4() {
	_a=$(count_exact "$1" "$(accept_line)")
	_d=$(count_exact "$1" "$(drop_line)")
	_r1=$(nth_rule "$1" 1)
	_r2=$(nth_rule "$1" 2)
	V4_DETAIL="accept copies=$_a, drop copies=$_d, rule 1=[$_r1], rule 2=[$_r2]"
	if [ "$_a" = 0 ] && [ "$_d" = 0 ]; then
		V4_STATE=absent
	elif [ "$_a" = 1 ] && [ "$_d" = 1 ] && [ "$_r1" = "$(accept_line)" ] && [ "$_r2" = "$(drop_line)" ]; then
		V4_STATE=canonical
	elif [ "$_a" = 0 ] && [ "$_d" = 1 ] && [ "$_r1" = "$(drop_line)" ]; then
		V4_STATE=resume
	else
		V4_STATE=drifted
	fi
}

# Classify the IPv6 DROP in $1. Sets V6_STATE (absent, canonical, drifted) and V6_DETAIL.
classify_v6() {
	_d=$(count_exact "$1" "$(drop_line)")
	_r1=$(nth_rule "$1" 1)
	V6_DETAIL="drop copies=$_d, rule 1=[$_r1]"
	if [ "$_d" = 0 ]; then
		V6_STATE=absent
	elif [ "$_d" = 1 ] && [ "$_r1" = "$(drop_line)" ]; then
		V6_STATE=canonical
	else
		V6_STATE=drifted
	fi
}

run_fw() { # run_fw <tool> <args...>; die 4 on failure
	_tool=$1
	shift
	_out=$("$_tool" -w "$@" 2>&1) || die 4 "$_tool -w $* failed: $_out"
}

evidence() { say "kernel: $(uname -r)"; }

do_install() {
	evidence
	preflight_tool iptables
	V4_BIN=$TOOL_BIN
	V4_LIST=$TOOL_LIST
	V6=no
	if host_has_ipv6; then
		V6=yes
		preflight_tool ip6tables
		V6_BIN=$TOOL_BIN
		V6_LIST=$TOOL_LIST
	else
		say "ipv6: skipped (the kernel exposes no IPv6 stack: $IPV6_SYSCTL_DIR is absent)"
	fi
	# Decide for both families before changing either, so that a refusal changes nothing.
	classify_v4 "$V4_LIST"
	_s4=$V4_STATE
	_d4=$V4_DETAIL
	_s6=none
	if [ "$V6" = yes ]; then
		classify_v6 "$V6_LIST"
		_s6=$V6_STATE
		_d6=$V6_DETAIL
	fi
	[ "$_s4" != drifted ] || die 4 "INPUT holds the IPv4 rules in a layout install will not change ($_d4). Run remove, then install."
	[ "$_s6" != drifted ] || die 4 "INPUT holds the IPv6 rule in a layout install will not change ($_d6). Run remove, then install."

	case $_s4 in
	canonical) say "ipv4: already installed" ;;
	absent)
		run_fw "$V4_BIN" -I INPUT $(drop_spec)
		run_fw "$V4_BIN" -I INPUT 1 $(accept_spec)
		say "ipv4: installed"
		;;
	resume)
		run_fw "$V4_BIN" -I INPUT 1 $(accept_spec)
		say "ipv4: completed an interrupted install"
		;;
	esac
	if [ "$V6" = yes ]; then
		if [ "$_s6" = canonical ]; then
			say "ipv6: already installed"
		else
			run_fw "$V6_BIN" -I INPUT $(drop_spec)
			say "ipv6: installed"
		fi
	fi
	do_check_after install
}

# After a change, read the chains again and require the canonical layout.
do_check_after() {
	classify_v4 "$(list_input "$V4_BIN")"
	[ "$V4_STATE" = canonical ] || die 4 "after $1 the IPv4 layout is not canonical ($V4_DETAIL)"
	if [ "$V6" = yes ]; then
		classify_v6 "$(list_input "$V6_BIN")"
		[ "$V6_STATE" = canonical ] || die 4 "after $1 the IPv6 layout is not canonical ($V6_DETAIL)"
	fi
	say "ok: the layout after $1 is canonical"
}

do_verify() {
	evidence
	preflight_tool iptables
	_l4=$TOOL_LIST
	_bad=0
	classify_v4 "$_l4"
	if [ "$V4_STATE" = canonical ]; then
		say "ok: ipv4 rules present once, ACCEPT as rule 1 and DROP as rule 2"
	else
		say "FAIL: ipv4 rules are $V4_STATE ($V4_DETAIL)"
		_bad=1
	fi
	if host_has_ipv6; then
		preflight_tool ip6tables
		classify_v6 "$TOOL_LIST"
		if [ "$V6_STATE" = canonical ]; then
			say "ok: ipv6 DROP present once as rule 1"
		else
			say "FAIL: ipv6 rule is $V6_STATE ($V6_DETAIL)"
			_bad=1
		fi
	else
		say "ipv6: skipped (the kernel exposes no IPv6 stack: $IPV6_SYSCTL_DIR is absent)"
	fi
	say "note: a rule listing is not proof of enforcement; only a behavioural test is (TC-04, the canary)"
	[ "$_bad" = 0 ] || exit 2
}

# Delete every copy of one rule, with a bound.
remove_copies() { # remove_copies <tool> <spec>
	_n=0
	while "$1" -w -C INPUT $2 >/dev/null 2>&1; do
		run_fw "$1" -D INPUT $2
		_n=$((_n + 1))
		[ "$_n" -le 16 ] || die 4 "more than 16 copies of a rule; stopping"
	done
	say "removed $_n copy(ies) of: $2"
}

do_remove() {
	evidence
	preflight_tool iptables
	V4_BIN=$TOOL_BIN
	remove_copies "$V4_BIN" "$(accept_spec)"
	remove_copies "$V4_BIN" "$(drop_spec)"
	V6=no
	if host_has_ipv6; then
		V6=yes
		preflight_tool ip6tables
		V6_BIN=$TOOL_BIN
		remove_copies "$V6_BIN" "$(drop_spec)"
	else
		say "ipv6: skipped (the kernel exposes no IPv6 stack: $IPV6_SYSCTL_DIR is absent)"
	fi
	_left4=$(count_exact "$(list_input "$V4_BIN")" "$(accept_line)")$(count_exact "$(list_input "$V4_BIN")" "$(drop_line)")
	[ "$_left4" = 00 ] || die 4 "an IPv4 rule is still present after remove"
	if [ "$V6" = yes ]; then
		[ "$(count_exact "$(list_input "$V6_BIN")" "$(drop_line)")" = 0 ] || die 4 "the IPv6 rule is still present after remove"
	fi
	say "ok: removed"
}

[ "$#" -eq 1 ] || usage
check_constants
case $1 in
show) do_show ;;
install) do_install ;;
verify) do_verify ;;
remove) do_remove ;;
*) usage ;;
esac
