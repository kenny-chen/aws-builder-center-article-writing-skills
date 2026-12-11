#!/usr/bin/env bash
# Synthetic tick-to-trade micro-benchmark (user space, no exchange connectivity).
# Run on the strategy host. Feed handler must expose TCP line protocol on PORT_FEED.
set -euo pipefail

PORT_FEED="${PORT_FEED:-5000}"
PORT_ACK="${PORT_ACK:-5001}"
ITERATIONS="${ITERATIONS:-100000}"
STACK_LABEL="${STACK_LABEL:-unknown}"

if ! command -v python3 >/dev/null; then
  echo "python3 required" >&2
  exit 1
fi

python3 - <<'PY' "$PORT_FEED" "$PORT_ACK" "$ITERATIONS" "$STACK_LABEL"
import socket, time, statistics, sys

port_feed, port_ack, iterations, stack = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
samples_ns = []

def percentile(data, p):
    data = sorted(data)
    k = (len(data) - 1) * p / 100.0
    f = int(k)
    c = min(f + 1, len(data) - 1)
    return data[f] + (data[c] - data[f]) * (k - f)

feed = socket.create_connection(("127.0.0.1", port_feed), timeout=2)
feed.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
ack = socket.create_connection(("127.0.0.1", port_ack), timeout=2)
ack.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

for i in range(iterations):
    t0 = time.perf_counter_ns()
    feed.sendall(b"TICK\n")
    feed.recv(64)
    # mock strategy work (fixed cost)
    _ = sum(range(20))
    ack.sendall(b"ORDER\n")
    ack.recv(32)
    t1 = time.perf_counter_ns()
    samples_ns.append(t1 - t0)

feed.close()
ack.close()
micros = [x / 1000.0 for x in samples_ns]
print(f"stack={stack} iterations={iterations}")
print(f"median_us={statistics.median(micros):.2f}")
print(f"p90_us={percentile(micros, 90):.2f}")
print(f"p99_us={percentile(micros, 99):.2f}")
print(f"max_us={max(micros):.2f}")
PY