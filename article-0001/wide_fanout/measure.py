"""Three local fan-out paths. None of them call AWS."""

from __future__ import annotations

import json
import queue
import socket
import threading
import time
from dataclasses import dataclass, field

from wide_fanout.protocol import (
    HMAC_KEY,
    STRUCT,
    canonical,
    http_request,
    pack_tick,
    sign,
    verify,
)


@dataclass
class PathResult:
    name: str
    ticks: int
    workers: int
    batch: int
    flush: bool
    delivered_per_worker: int
    missing_per_worker: int
    last_seq: int | None
    dupes: int
    rejects: int
    samples_ns: list[int] = field(default_factory=list)
    loop_ns: int = 0

    def as_dict(self) -> dict:
        return {
            "name": self.name,
            "ticks": self.ticks,
            "workers": self.workers,
            "batch": self.batch,
            "flush": self.flush,
            "delivered_per_worker": self.delivered_per_worker,
            "missing_per_worker": self.missing_per_worker,
            "last_seq": self.last_seq,
            "dupes": self.dupes,
            "rejects": self.rejects,
            "sample_count": len(self.samples_ns),
            "loop_ns": self.loop_ns,
        }


def _finish(name, ticks, workers, batch, flush, arrivals, born, dupes, rejects, loop_ns) -> PathResult:
    lengths = [len(row) for row in arrivals]
    if len(set(lengths)) != 1:
        raise RuntimeError(f"{name} workers disagree on delivery counts: {lengths}")
    delivered = lengths[0]
    missing = ticks - delivered
    last_seq = None
    samples: list[int] = []
    for seq in range(ticks):
        stamps = [row.get(seq) for row in arrivals]
        if any(stamp is None for stamp in stamps):
            continue
        last_seq = seq if last_seq is None else max(last_seq, seq)
        delay = max(stamps) - born[seq]
        if delay < 0:
            raise RuntimeError(f"{name} produced a negative delay for seq {seq}")
        samples.append(delay)
    if len(samples) != delivered:
        raise RuntimeError(f"{name} sample count {len(samples)} != delivered {delivered}")
    return PathResult(
        name=name,
        ticks=ticks,
        workers=workers,
        batch=batch,
        flush=flush,
        delivered_per_worker=delivered,
        missing_per_worker=missing,
        last_seq=last_seq,
        dupes=dupes,
        rejects=rejects,
        samples_ns=samples,
        loop_ns=loop_ns,
    )


def _recv_exact(sock: socket.socket, size: int) -> bytes:
    parts = []
    got = 0
    while got < size:
        chunk = sock.recv(size - got)
        if not chunk:
            raise ConnectionError(f"socket closed after {got} of {size} bytes")
        parts.append(chunk)
        got += len(chunk)
    return b"".join(parts)


def _set_nodelay(sock: socket.socket, nodelay: bool) -> None:
    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1 if nodelay else 0)


def _listen(count: int, nodelay: bool = True) -> tuple[socket.socket, list[int]]:
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    _set_nodelay(server, nodelay)
    server.bind(("127.0.0.1", 0))
    server.listen(count)
    server.settimeout(15)
    ports = []
    # One listening socket hands out `count` accepted connections.
    # The port list has one entry because every worker shares that listener.
    ports.append(server.getsockname()[1])
    return server, ports


def run_tcp(ticks: int, workers: int, nodelay: bool = True) -> PathResult:
    """TCP clients. nodelay stands in for the NLB path with Nagle off."""

    server, ports = _listen(workers, nodelay)
    name = "tcp" if nodelay else "tcp_nagle"
    arrivals: list[dict[int, int]] = [dict() for _ in range(workers)]
    dupes = 0
    lock = threading.Lock()
    ready = threading.Barrier(workers + 1)
    done = threading.Barrier(workers + 1)

    def serve(conn: socket.socket, wid: int) -> None:
        nonlocal dupes
        _set_nodelay(conn, nodelay)
        conn.settimeout(15)
        ready.wait(10)
        try:
            for _ in range(ticks):
                payload = _recv_exact(conn, STRUCT.size)
                seq, _price, _qty = STRUCT.unpack(payload)
                stamp = time.perf_counter_ns()
                row = arrivals[wid]
                if seq in row:
                    with lock:
                        dupes += 1
                row[seq] = stamp
        finally:
            conn.close()
            done.wait(10)

    def accept_all() -> list[socket.socket]:
        conns = []
        threads = []
        for wid in range(workers):
            conn, _addr = server.accept()
            conns.append(conn)
            thread = threading.Thread(target=serve, args=(conn, wid), daemon=True)
            thread.start()
            threads.append(thread)
        return threads

    accepter = threading.Thread(target=accept_all, daemon=True)
    accepter.start()
    clients = []
    try:
        for _ in range(workers):
            client = socket.create_connection(("127.0.0.1", ports[0]), timeout=15)
            _set_nodelay(client, nodelay)
            client.settimeout(15)
            clients.append(client)
        ready.wait(10)
        born: dict[int, int] = {}
        loop_start = time.perf_counter_ns()
        for seq in range(ticks):
            born[seq] = time.perf_counter_ns()
            payload = pack_tick(seq)
            for client in clients:
                client.sendall(payload)
        done.wait(30)
        loop_ns = time.perf_counter_ns() - loop_start
    finally:
        for client in clients:
            client.close()
        server.close()
    return _finish(name, ticks, workers, 1, True, arrivals, born, dupes, 0, loop_ns)


def run_batch(ticks: int, workers: int, batch: int, flush: bool) -> PathResult:
    """Count-based JSON batches. This stands in for Kinesis PutRecords."""

    queues: list = []
    arrivals: list[dict[int, int]] = [dict() for _ in range(workers)]
    dupes = 0
    lock = threading.Lock()
    queues = [queue.Queue() for _ in range(workers)]

    def worker(wid: int) -> None:
        nonlocal dupes
        while True:
            payload = queues[wid].get()
            if payload is None:
                return
            rows = json.loads(payload)
            stamp = time.perf_counter_ns()
            row = arrivals[wid]
            for item in rows:
                seq = item["seq"]
                if seq in row:
                    with lock:
                        dupes += 1
                row[seq] = stamp

    threads = [threading.Thread(target=worker, args=(wid,), daemon=True) for wid in range(workers)]
    for thread in threads:
        thread.start()

    born: dict[int, int] = {}
    pending: list[dict] = []

    def deliver() -> None:
        if not pending:
            return
        payload = json.dumps(pending, separators=(",", ":"), sort_keys=True).encode("ascii")
        for item_queue in queues:
            item_queue.put(payload)
        pending.clear()

    loop_start = time.perf_counter_ns()
    for seq in range(ticks):
        born[seq] = time.perf_counter_ns()
        pending.append({"px": seq, "qty": 1, "seq": seq})
        if len(pending) == batch:
            deliver()
    if flush:
        deliver()
    for item_queue in queues:
        item_queue.put(None)
    for thread in threads:
        thread.join(30)
        if thread.is_alive():
            raise TimeoutError("batch worker did not exit")
    loop_ns = time.perf_counter_ns() - loop_start
    name = "batch_flush" if flush else "batch_drop"
    return _finish(name, ticks, workers, batch, flush, arrivals, born, dupes, 0, loop_ns)


def _read_headers(sock: socket.socket, buf: bytes) -> tuple[int, bytes]:
    while b"\r\n\r\n" not in buf:
        chunk = sock.recv(4096)
        if not chunk:
            raise ConnectionError("HTTP response closed early")
        buf += chunk
    head, rest = buf.split(b"\r\n\r\n", 1)
    status_line = head.split(b"\r\n", 1)[0]
    parts = status_line.split()
    if len(parts) < 2:
        raise RuntimeError(f"bad status line {status_line!r}")
    return int(parts[1]), rest


def run_http(ticks: int, workers: int) -> PathResult:
    """HMAC plus HTTP/1.1 keep-alive. This stands in for API Gateway and Lambda."""

    server, ports = _listen(workers)
    rejects = 0
    lock = threading.Lock()
    ready = threading.Barrier(workers + 1)

    def serve(conn: socket.socket) -> None:
        nonlocal rejects
        conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        conn.settimeout(10)
        buf = b""
        ready.wait(10)
        try:
            for _ in range(ticks):
                while b"\r\n\r\n" not in buf:
                    chunk = conn.recv(4096)
                    if not chunk:
                        raise ConnectionError("HTTP request closed early")
                    buf += chunk
                head, buf = buf.split(b"\r\n\r\n", 1)
                length = 0
                signature = ""
                for line in head.split(b"\r\n")[1:]:
                    if line.lower().startswith(b"content-length:"):
                        length = int(line.split(b":", 1)[1].strip())
                    elif line.lower().startswith(b"x-lab-sig:"):
                        signature = line.split(b":", 1)[1].strip().decode("ascii")
                while len(buf) < length:
                    chunk = conn.recv(4096)
                    if not chunk:
                        raise ConnectionError("HTTP body closed early")
                    buf += chunk
                body, buf = buf[:length], buf[length:]
                ok = verify(body, signature)
                if not ok:
                    with lock:
                        rejects += 1
                status = b"204 No Content" if ok else b"401 Unauthorized"
                conn.sendall(b"HTTP/1.1 " + status + b"\r\nContent-Length: 0\r\n\r\n")
        finally:
            conn.close()

    def accept_all() -> None:
        for _ in range(workers):
            conn, _addr = server.accept()
            threading.Thread(target=serve, args=(conn,), daemon=True).start()

    threading.Thread(target=accept_all, daemon=True).start()
    clients = []
    leftovers = [b"" for _ in range(workers)]
    born: dict[int, int] = {}
    arrivals: list[dict[int, int]] = [dict() for _ in range(workers)]
    try:
        for _ in range(workers):
            client = socket.create_connection(("127.0.0.1", ports[0]), timeout=10)
            client.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            client.settimeout(10)
            clients.append(client)
        ready.wait(10)
        host = f"127.0.0.1:{ports[0]}"
        loop_start = time.perf_counter_ns()
        for seq in range(ticks):
            born[seq] = time.perf_counter_ns()
            body = canonical(seq)
            signature = sign(body)
            request = http_request(body, signature, host)
            for client in clients:
                client.sendall(request)
            stamp = None
            for index, client in enumerate(clients):
                status, leftovers[index] = _read_headers(client, leftovers[index])
                stamp = time.perf_counter_ns()
                if status != 204:
                    raise RuntimeError(f"HTTP worker {index} returned {status} for seq {seq}")
            if stamp is None:
                raise RuntimeError("HTTP fan-out had no workers")
            for row in arrivals:
                row[seq] = stamp
        loop_ns = time.perf_counter_ns() - loop_start
    finally:
        for client in clients:
            client.close()
        server.close()
    if HMAC_KEY == b"":
        raise RuntimeError("empty HMAC key")
    return _finish("http_hmac", ticks, workers, 1, True, arrivals, born, 0, rejects, loop_ns)


def run_http_rejects(workers: int = 8) -> dict:
    """One bad signature on each worker. The server must answer 401."""

    server, ports = _listen(workers, True)
    ready = threading.Barrier(workers + 1)
    statuses: list[int] = []
    lock = threading.Lock()

    def serve(conn: socket.socket) -> None:
        conn.settimeout(10)
        buf = b""
        ready.wait(10)
        try:
            while b"\r\n\r\n" not in buf:
                chunk = conn.recv(4096)
                if not chunk:
                    raise ConnectionError("HTTP request closed early")
                buf += chunk
            head, buf = buf.split(b"\r\n\r\n", 1)
            length = 0
            signature = ""
            for line in head.split(b"\r\n")[1:]:
                if line.lower().startswith(b"content-length:"):
                    length = int(line.split(b":", 1)[1].strip())
                elif line.lower().startswith(b"x-lab-sig:"):
                    signature = line.split(b":", 1)[1].strip().decode("ascii")
            while len(buf) < length:
                chunk = conn.recv(4096)
                if not chunk:
                    raise ConnectionError("HTTP body closed early")
                buf += chunk
            body = buf[:length]
            ok = verify(body, signature)
            status = b"204 No Content" if ok else b"401 Unauthorized"
            code = 204 if ok else 401
            with lock:
                statuses.append(code)
            conn.sendall(b"HTTP/1.1 " + status + b"\r\nContent-Length: 0\r\n\r\n")
        finally:
            conn.close()

    def accept_all() -> None:
        for _ in range(workers):
            conn, _addr = server.accept()
            threading.Thread(target=serve, args=(conn,), daemon=True).start()

    threading.Thread(target=accept_all, daemon=True).start()
    clients = []
    try:
        for _ in range(workers):
            client = socket.create_connection(("127.0.0.1", ports[0]), timeout=10)
            client.settimeout(10)
            clients.append(client)
        ready.wait(10)
        host = f"127.0.0.1:{ports[0]}"
        body = canonical(1)
        bad = sign(canonical(0))
        request = http_request(body, bad, host)
        for client in clients:
            client.sendall(request)
        for client in clients:
            status, _rest = _read_headers(client, b"")
            if status != 401:
                raise RuntimeError(f"bad signature returned {status}")
    finally:
        for client in clients:
            client.close()
        server.close()
    if statuses.count(401) != workers:
        raise RuntimeError(f"expected {workers} rejects, saw {statuses}")
    return {"attempts": workers, "rejects": workers, "status": 401}
