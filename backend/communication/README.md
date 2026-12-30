# Communication: talking without a server

## The idea

Robots send UDP packets directly to each other. A packet may get lost, arrive twice or arrive late. Instead of repairing that, every message contains the complete present state, so the next message replaces a lost one.

Full explanation: [How the algorithms work](../../documentation/03-algorithms.md), section 5.

## Try it

Start `python` in the project folder and paste the lines behind `>>>`.

```python
>>> from backend.communication.codec import MsgType, Packet, PacketError, decode, encode
>>> data = encode(Packet(MsgType.STATE, "R01", 1, 7, 12.5, {"v": 1.2}), key=b"secret")
>>> decode(data, key=b"secret").sender
'R01'
>>> try:
...     decode(data, key=b"wrong")
... except PacketError as problem:
...     print(problem)
bad authentication tag
```

## How to run

In a terminal in the project's **main folder** (`edge-amr-fleet`), with the environment active: `. .venv/bin/activate`, on Windows `.venv\Scripts\activate.bat`.

| Command | What you see |
|---|---|
| `python -m pytest tests/test_communication.py` | Packets, loss, silent robots |
| `python -m pytest tests/test_distributed.py` | Real programs talk over real sockets |
| `python -m experiments.udp_latency` | How long a message takes on your computer |

## Files

| File | Purpose |
|---|---|
| `codec.py` | Packet format, checks and optional signature |
| `peers.py` | Drops old and late packets; decides who is ALIVE, SUSPECT or LOST |
| `radio.py` | Numbers outgoing packets and keeps the sending schedule |
| `udp.py` | The real network socket |

## Think about it

1. Why UDP and not TCP? Think of what TCP does after a lost packet.
2. How can a robot notice a late packet although the clocks of the robots differ?
3. Each robot informs every other. How does the traffic grow from 5 to 10 robots?
