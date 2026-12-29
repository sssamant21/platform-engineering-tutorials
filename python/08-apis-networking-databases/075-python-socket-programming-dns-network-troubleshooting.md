# Chapter 075 — Python Socket Programming, DNS and Network Troubleshooting

## Interpret an address

```python
from ipaddress import ip_address
print(ip_address("127.0.0.1").is_loopback)
```

Expected output is `True`.

Compare ::1. An address classification cannot tell you whether a service is listening.

The is_loopback property tests whether an address is a loopback address. ([1][doc-1])

## Read a message in pieces

A stream can return fewer bytes than you requested. This pair of connected sockets stays on your computer.

```python
from socket import socketpair

sender, receiver = socketpair()
with sender, receiver:
    sender.sendall(b"Atlas")
    sender.close()
    parts = []
    while chunk := receiver.recv(2):
        parts.append(chunk)
    print(b"".join(parts).decode())
```

Expected output

```text
Atlas
```

Try a receive size of one. The empty read signals the end of the stream. A connection that stays open needs a different rule for finding message boundaries, such as a length prefix.

[Reference for this lesson](https://docs.python.org/3.12/library/socket.html) · [Catalog project](catalog/README.md)

[Course directory](../README.md) · [Next example](../08-apis-networking-databases/076-python-database-connectivity-connection-pooling-fundamentals.md)

## Optional engineering extension

**Part 08 — APIs, Networking and Databases | Python 3.11+ | 10–14 hours**

## Objectives
Understand TCP and UDP socket lifecycles, DNS resolution, TLS handshake and certificate validation, connection and read timeouts, address families, ephemeral ports, connection failures, packet-level diagnostic reasoning and safe production incident triage. Build and test disposable local TCP/UDP services and network probes without touching production systems.

## 1. Network layers and operational context
```text
DBRE application -> getaddrinfo DNS -> TCP/UDP socket -> routing/firewall/NAT
 -> TLS (TCP only in this chapter) -> application protocol
 -> PostgreSQL 5432 / Elasticsearch 9200 / Kafka 9092 / HTTPS 443
```
Application timeouts can arise from DNS, routing, SYN retransmissions, TLS trust, upstream accept queues, socket reads or application overload. Do not infer a single root cause from a timeout alone.

## 2. TCP sockets
TCP is a reliable, ordered byte stream. A client creates `socket.socket(AF_INET, SOCK_STREAM)`, sets a finite timeout and calls `connect`. A server calls `bind`, `listen` and `accept`. TCP does not preserve message boundaries: use an explicit length prefix, delimiter or protocol framing. `sendall` sends all bytes or raises; `recv` may return fewer bytes than requested. A zero-length `recv` indicates peer shutdown of its sending side. Close sockets using context managers. Distinguish connection refused, timed out, reset, and remote close.

TCP provides a reliable ordered byte stream. ([2][doc-2]) The create_connection helper accepts a timeout when opening a TCP connection. ([3][doc-3])

## 3. UDP sockets
UDP sends datagrams without delivery, ordering or duplicate guarantees. Use `sendto` and `recvfrom`. Datagram boundaries are preserved, but large datagrams may fragment and be dropped; use conservative payload sizes. UDP health checks need an application-level acknowledgement and must tolerate packet loss. The lab uses a local echo service and never broadcasts or scans networks.

UDP transports datagrams without guaranteeing delivery. ([4][doc-4])

## 4. DNS
`socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)` resolves candidate IPv4/IPv6 addresses and protocols. A successful lookup does not prove TCP connectivity. Resolver caches, split-horizon DNS, search domains, TTLs, stale records and IPv6/IPv4 preference can affect incidents. Avoid logging sensitive hostnames or querying untrusted hosts in the lab. `getaddrinfo` may block; its duration is not necessarily governed by the subsequent socket timeout. In production, measure DNS separately and consider dual-stack connection policies.

A system resolver can consult local files or other configured sources. The lab checks the returned addresses and makes no connection to them. The TLS test checks context settings only. It cannot establish that a remote certificate is trusted or matches the requested name.

DNS resolvers send queries to name servers. ([5][doc-5])

## 5. TLS
TLS authenticates the server when the client validates its certificate chain and hostname using an approved trust store. `ssl.create_default_context()` enables verification. Wrap a connected TCP socket with `SSLContext.wrap_socket(..., server_hostname=hostname)`. Never set `CERT_NONE` or disable hostname checks as an outage workaround. mTLS additionally authenticates clients with certificates. The executable lab checks the TLS policy configuration offline; a full certificate-backed handshake is an optional extension, not an executed test.

create_default_context supplies default TLS settings for a specified purpose. ([6][doc-6]) TLS 1.3 negotiates connection parameters during the handshake. ([7][doc-7])

## 6. Timeout and retry budgets
A socket timeout is not a guaranteed end-to-end deadline across DNS, TCP, TLS and all reads. Set explicit connect/read budgets, cap response bytes and retry only operations with safe semantics. TCP reconnecting can duplicate a request whose response was lost; idempotency matters. Track retry amplification and avoid reconnect storms during outages.

A socket timeout limits blocking socket operations. ([3][doc-3])

## 7. Packet-level diagnostics
Understand the TCP three-way handshake (SYN, SYN-ACK, ACK), FIN versus RST, retransmissions, window/zero-window, MTU and packet loss. Interpret a missing SYN-ACK as a possible firewall, routing, server or network problem, not proof of any one cause. TLS handshake failures occur after TCP establishment. Use `ss -tnp`, `netstat`, `dig`/`nslookup`, `openssl s_client`, `tcpdump` or Wireshark only with authorized access and appropriate redaction. Packet captures can contain sensitive data; limit scope, duration and retention.

## 8. SRE/DBRE incident scenarios
1. PostgreSQL connection refused: inspect listener, Service endpoint, security groups and network policy.
2. Elasticsearch connect timeout: inspect routing, firewall and node pressure.
3. Kafka broker DNS resolution fails: inspect advertised listeners, resolver and private DNS.
4. TCP service sends a partial frame: client must read exact length.
5. TCP peer closes early: classify truncated response, never silently accept.
6. UDP echo reply is lost: timeout is expected and does not prove server failure.
7. DNS returns IPv6 before IPv4: verify dual-stack route support.
8. TLS certificate expires: fix certificate chain and trust, never bypass validation.
9. TLS hostname mismatch: verify endpoint/SNI and certificate SAN.
10. TCP RST under load: inspect process restarts, proxy resets and backlog.
11. Packet retransmissions increase: correlate RTT, drops, MTU and NIC counters.
12. High TIME_WAIT count: inspect connection churn and keepalive strategy.
13. Port exhaustion: inspect ephemeral range, connection pooling and NAT.
14. NetworkPolicy denies pod egress: validate Kubernetes policy and DNS separately.
15. DNS cache contains stale IP: verify TTL and service discovery propagation.
16. Load balancer idle timeout closes connections: configure keepalive and retry safely.

NetworkPolicy can restrict ingress and egress with a supporting network plugin. ([8][doc-8]) PostgreSQL reports backend state and waits through pg_stat_activity. ([9][doc-9])

## 9. Troubleshooting matrix
| Symptom | Likely domain | First checks |
|---|---|---|
| `gaierror` | DNS | Resolver, records, search domains, network DNS policy |
| `ConnectionRefusedError` | Listener/path | Service endpoints, process, port, firewall reject |
| `socket.timeout` | Path/upstream | RTT, SYN retries, accept backlog, load |
| `ConnectionResetError` | Peer/proxy | Process restarts, proxy timeouts, packet trace |
| Empty `recv` | Peer shutdown | Framing and protocol lifecycle |
| TLS verification error | Trust/SNI | Certificate chain, SAN, hostname, expiry |
| UDP no response | Loss/filtering/app | Destination, firewall, server health |
| High retransmits | Network congestion | Drops, interface errors, MTU, queue |

## 10. Production runbooks
**DNS outage:** capture sanitized resolver and `getaddrinfo` errors, compare affected pods/nodes, validate records and DNS service health, restore resolver configuration through approved change.

**TCP connect failures:** validate endpoint and listener, trace allowed network path, check Kubernetes NetworkPolicy/cloud firewall/security groups, correlate node/service load and roll back erroneous policy.

**TLS outage:** inspect chain, SAN, SNI, trust store and certificate rotation. Restore approved certificates; never disable verification.

**Packet loss/latency:** collect authorized bounded captures and interface counters, compare retransmissions and queue pressure, escalate to networking with timestamps and affected flows.

**Rollback:** revert approved network/client configuration, rerun synthetic probes and production canaries, confirm SLO recovery and record evidence.

## 11. Hands-on lab
[Chapter 075 — TCP, UDP, DNS and TLS Diagnostics SRE/DBRE Lab](labs/075-tcp-udp-dns-tls-network-troubleshooting-sre-dbre-lab.md) includes a complete Python probe library, local TCP and UDP servers, automated integration tests, fault injection, runbooks, CI template and a 100-point assessment.

## Official references and further reading

Each number links to the source for the sentence immediately before it. The examples, simulated results and operating limits are teaching choices unless explicitly attributed.

1. Python 3.12 — [ipaddress — IPv4/IPv6 manipulation library][doc-1]
2. RFC Editor — [RFC 9293: Transmission Control Protocol (TCP)][doc-2]
3. Python 3.12 — [socket — Low-level networking interface][doc-3]
4. RFC Editor — [RFC 768 · User Datagram Protocol][doc-4]
5. RFC Editor — [RFC 1035 · Domain names][doc-5]
6. Python 3.12 — [ssl — TLS/SSL wrapper for socket objects][doc-6]
7. RFC Editor — [RFC 8446 · TLS 1.3][doc-7]
8. Kubernetes — [Network Policies][doc-8]
9. PostgreSQL current — [The Cumulative Statistics System][doc-9]

### Additional reading for the chapter and lab

10. RFC Editor — [RFC 6761 · Special-use domain names][doc-10]
11. RFC Editor — [RFC 9525: Service Identity in TLS][doc-11]
12. Python 3.12 — [time — Time access and conversions][doc-12]
13. Elastic — [Stack monitoring][doc-13]
14. Apache Kafka 4.1 — [Design][doc-14]
15. Kubernetes — [Metrics For Kubernetes System Components][doc-15]
16. Python 3.12 — [struct — Interpret bytes as packed binary data][doc-16]
17. Python 3.12 — [threading — Thread-based parallelism][doc-17]
18. Python 3.12 — [unittest — Unit testing framework][doc-18]
19. Python 3.12 — [venv — Creation of virtual environments][doc-19]
20. GitHub — [Workflow syntax for GitHub Actions - GitHub Docs][doc-20]
21. GitHub — [Secure use reference - GitHub Docs][doc-21]

[doc-1]: https://docs.python.org/3.12/library/ipaddress.html
[doc-2]: https://www.rfc-editor.org/rfc/rfc9293.html
[doc-3]: https://docs.python.org/3.12/library/socket.html
[doc-4]: https://www.rfc-editor.org/rfc/rfc768.html
[doc-5]: https://www.rfc-editor.org/rfc/rfc1035.html
[doc-6]: https://docs.python.org/3.12/library/ssl.html
[doc-7]: https://www.rfc-editor.org/rfc/rfc8446.html
[doc-8]: https://kubernetes.io/docs/concepts/services-networking/network-policies/
[doc-9]: https://www.postgresql.org/docs/current/monitoring-stats.html
[doc-10]: https://www.rfc-editor.org/rfc/rfc6761.html
[doc-11]: https://www.rfc-editor.org/rfc/rfc9525.html
[doc-12]: https://docs.python.org/3.12/library/time.html
[doc-13]: https://www.elastic.co/docs/deploy-manage/monitor/stack-monitoring
[doc-14]: https://kafka.apache.org/41/design/design/
[doc-15]: https://kubernetes.io/docs/concepts/cluster-administration/system-metrics/
[doc-16]: https://docs.python.org/3.12/library/struct.html
[doc-17]: https://docs.python.org/3.12/library/threading.html
[doc-18]: https://docs.python.org/3.12/library/unittest.html
[doc-19]: https://docs.python.org/3.12/library/venv.html
[doc-20]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
[doc-21]: https://docs.github.com/en/actions/reference/security/secure-use

---

[Previous · 074](074-python-async-http-clients-concurrent-api-operations.md) · [Part 8 directory](../README.md#part-8) · [Next · 076](076-python-database-connectivity-connection-pooling-fundamentals.md)
