# Phase 4: Peer-to-Peer Communication

## 1. What this phase delivers

Robots exchange packets directly, reject stale ones and notice when a peer goes silent, returns or restarts. The same
agent runs over a simulated network in one process, or as **one operating-system process per robot over real UDP**.
Robots know about each other now, but do not coordinate their movement yet.

## 2. Packet format

One MessagePack array per UDP datagram, at most 1,400 bytes so it is never fragmented:

    [version, type, sender, boot, sequence, sent_at, body]  + optional 16-byte HMAC

`boot` rises at every restart. A packet is dropped if it is malformed, has an old boot or sequence number, or arrives
more than 0.5 s later than normal for that sender.

**Delay without synchronized clocks.** Robot clocks differ by an unknown offset c. The receiver computes
`receive time − send time = c + delay` for each packet and remembers the smallest value seen. Subtracting that minimum
removes c and leaves the extra delay. This is tested with clocks 5,000 s apart.

## 3. Link states

| State | Silence | Meaning |
|---|---|---|
| ALIVE | up to 1 s | Normal |
| SUSPECT | 1 to 3 s | Do not expect answers; data still used |
| LOST | over 3 s | Data is history. The robot may be dead or merely out of contact |

## 4. File by file

| File | Purpose and details |
|---|---|
| `backend/communication/codec.py` | Encodes, authenticates and strictly validates packets. Garbage raises `PacketError`, never anything else (tested with random bytes) |
| `backend/communication/peers.py` | `PeerTable`: newest message of each type per peer, staleness rules, link states and counters |
| `backend/communication/radio.py` | The robot's sending side: sequence numbers and timing of periodic messages |
| `backend/communication/udp.py` | Real sockets. One copy goes straight to each peer, with no broker. An unreachable peer cannot disturb the others |
| `backend/communication/__init__.py` | Package description only |
| `backend/simulation/network.py` | Simulated radio: loss, bursts, delay, dead zones, partitions, radio failure, traffic counters |
| `backend/simulation/fleet.py` | Deterministic runner for whole fleets. Agents receive bytes and return bytes |
| `backend/simulation/server.py` | Real-time world. Starts one process per robot and plays the robots' bodies. Peer packets do not pass through it |
| `backend/simulation/faults.py` (changed) | Seven network faults added |
| `backend/hal/remote.py` | `RemoteDriver`: a robot body reached over UDP, with the frame and command format |
| `backend/agents/node.py` | The program a robot computer runs. Learns the address of any robot that sends it a valid packet |
| `backend/agents/agent.py` (changed) | `step(frame, inbox)` returns a command and packets. Publishes STATE at 10 Hz. Shield gives full gap to peers known to be moving away |
| `backend/agents/decision_log.py` (changed) | Rules for lost and regained contact |
| `backend/core/config.py`, `configs/default.yaml` (changed) | `communication` settings, and `network` conditions that robots cannot see |
| `backend/main.py` (changed) | `distributed` command |
| `tests/test_communication.py` | Packet, staleness, loss-model and socket tests |
| `tests/test_distributed.py` | Partition, restart, and a test with three real processes in which one is killed |
| `experiments/udp_latency.py` | Round-trip time between two processes |

## 5. Loss model

With mean burst length 1, packets are lost independently. Otherwise the Gilbert-Elliott model is used: a link is good, or
in a burst that loses everything. For average loss p and mean burst length L, the switching probabilities per packet are

    P(burst ends) = 1/L        P(burst starts) = p / (L (1 − p))

A test checks both the loss rate and the burst length over 60,000 packets.

## 6. Known limits

- On one computer, radio problems in distributed mode are imitated: each agent process discards packets the simulated
  radio would have lost. Delay is not imitated there.
- UDP latency was measured on loopback, which says nothing about Wi-Fi.
- HMAC proves a packet came from someone with the shared key. It does not hide the content, and a recorded packet could
  be replayed to a robot that has restarted.

## 7. How to run

```bash
python -m backend.main distributed --robots 3 --seconds 10
pytest tests/test_distributed.py
```

## 8. Viva questions

**Why UDP and not TCP?** State is sent 10 times a second. Resending an old position is useless, and TCP would hold back
newer data while doing it.

**How do you know it is not centralized?** Each robot is a separate process. A test kills one and the others continue.
The server only simulates bodies and never sees robot-to-robot packets.

**Can a robot tell a dead peer from a silent one?** Not from messages alone. That is why LOST means "unknown", and why
later phases treat such a robot's location with caution.
