import ipaddress
import socket
from unittest import mock

import pytest
from hypothesis import given, settings, strategies as st

from scheduler_api.netguard import BlockedAddress, is_public_ip, resolve_public


def _v4_in(cidr):
  net = ipaddress.ip_network(cidr)
  return st.integers(0, net.num_addresses - 1).map(
    lambda n: ipaddress.IPv4Address(int(net.network_address) + n)
  )


def _v6_in(cidr):
  net = ipaddress.ip_network(cidr)
  return st.integers(0, net.num_addresses - 1).map(
    lambda n: ipaddress.IPv6Address(int(net.network_address) + n)
  )


# Non-public IPv4 classes: loopback, private, link-local, multicast,
# reserved, unspecified, carrier-grade NAT.
NON_PUBLIC_V4_NETS = [
  "127.0.0.0/8", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16",
  "169.254.0.0/16", "224.0.0.0/4", "240.0.0.0/4", "0.0.0.0/32",
  "100.64.0.0/10",
]
non_public_v4 = st.sampled_from(NON_PUBLIC_V4_NETS).flatmap(_v4_in)

# Public IPv4: first octet in blocks that are globally routable.
public_v4 = st.one_of(
  st.integers(12, 99), st.integers(101, 125)
).flatmap(lambda a: _v4_in(f"{a}.0.0.0/8"))

NON_PUBLIC_V6_NETS = [
  "::1/128", "::/128", "fc00::/7", "fe80::/10", "ff00::/8",
]
non_public_v6 = st.sampled_from(NON_PUBLIC_V6_NETS).flatmap(_v6_in)

# 2600::/16 is global unicast space.
public_v6 = _v6_in("2600::/16")


def _mapped(v4):
  return ipaddress.IPv6Address("::ffff:" + str(v4))


non_public_ip = st.one_of(
  non_public_v4,
  non_public_v6,
  non_public_v4.map(_mapped),
)
public_ip = st.one_of(public_v4, public_v6, public_v4.map(_mapped))


def _addrinfo(ips):
  return [
    (
      socket.AF_INET6 if ip.version == 6 else socket.AF_INET,
      socket.SOCK_STREAM,
      6,
      "",
      (str(ip), 80),
    )
    for ip in ips
  ]


# Feature: reactive-ui-api, Property 2: The address guard accepts exactly public addresses
# **Validates: Requirements 1.4, 1.5**
@settings(max_examples=200)
@given(ip=non_public_ip)
def test_non_public_addresses_rejected(ip):
  assert is_public_ip(ip) is False


# Feature: reactive-ui-api, Property 2: The address guard accepts exactly public addresses
# **Validates: Requirements 1.4, 1.5**
@settings(max_examples=200)
@given(ip=public_ip)
def test_public_addresses_accepted(ip):
  assert is_public_ip(ip) is True


# Feature: reactive-ui-api, Property 2: The address guard accepts exactly public addresses
# **Validates: Requirements 1.4, 1.5**
@settings(max_examples=200)
@given(
  public=st.lists(public_ip, max_size=3),
  bad=non_public_ip,
  data=st.data(),
)
def test_resolve_public_rejects_any_non_public(public, bad, data):
  ips = list(public)
  ips.insert(data.draw(st.integers(0, len(ips))), bad)
  with mock.patch("socket.getaddrinfo", return_value=_addrinfo(ips)):
    with pytest.raises(BlockedAddress):
      resolve_public("example.test", 80)


# Feature: reactive-ui-api, Property 2: The address guard accepts exactly public addresses
# **Validates: Requirements 1.4, 1.5**
@settings(max_examples=100)
@given(ips=st.lists(public_ip, min_size=1, max_size=4))
def test_resolve_public_accepts_all_public(ips):
  with mock.patch("socket.getaddrinfo", return_value=_addrinfo(ips)):
    result = resolve_public("example.test", 80)
  assert set(result) == {str(ip) for ip in ips}
