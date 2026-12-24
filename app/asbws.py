"""Connection with asbplayer over WebSocket: LinguaMiner commands, asbplayer records.

asbplayer (the extension) connects as a client to a local WebSocket server;
here that server is LinguaMiner, on /ws. The protocol, as implemented by
asbplayer and its Anki add-on:

- asbplayer sends the text "PING" every 10 s and waits for "PONG"; if none
  arrives, it reconnects.
- The server sends JSON-RPC 2.0 requests (get-bound-media, get-subtitles,
  seek-timestamp, mine-subtitle) and asbplayer replies with the same id.

The FastAPI routes that use it are synchronous (they run in threads), so
`call()` is blocking and hops onto the connection's asyncio loop.
"""
import asyncio
import json
import threading
import uuid


class AsbError(Exception):
    pass


class NotConnected(AsbError):
    pass


class NoAnswer(AsbError):
    """Connected, but did not answer in time."""


class _Conn:
    """An open connection: its WebSocket, the asyncio loop that serves it and a
    lock so that two sends don't get mixed."""
    __slots__ = ("ws", "loop", "lock")

    def __init__(self, ws, loop: asyncio.AbstractEventLoop):
        self.ws, self.loop, self.lock = ws, loop, asyncio.Lock()


class Hub:
    def __init__(self):
        self._conns: list[_Conn] = []      # open ones, from oldest to newest
        self._pending: dict[str, tuple[_Conn, asyncio.Future]] = {}
        self._guard = threading.Lock()

    @property
    def connected(self) -> bool:
        return bool(self._conns)

    def _current(self) -> _Conn | None:
        with self._guard:
            return self._conns[-1] if self._conns else None

    async def serve(self, ws):
        """Serves an asbplayer connection until it closes.

        Several can be open at once. The extension's one lasts; the Misc tab of
        asbplayer's settings opens another when shown (and when the URL
        changes), sends a PING and closes it. Requests go to the most recent
        one still open: if asbplayer reconnects, to the new one; if the test
        one closes, the extension's takes over again. When only the last one
        was kept, closing the test one left asbplayer marked as disconnected
        with the extension still connected."""
        await ws.accept()
        conn = _Conn(ws, asyncio.get_running_loop())
        with self._guard:
            self._conns.append(conn)
        try:
            while True:
                msg = await ws.receive_text()
                if msg == "PING":
                    await self._send(conn, "PONG")
                    continue
                try:
                    data = json.loads(msg)
                except ValueError:
                    continue
                if not isinstance(data, dict):
                    continue
                rid = data.get("id")
                if "method" in data and rid is not None:
                    # asbplayer asks the server for nothing; if it does, it is told so
                    await self._send(conn, json.dumps({
                        "jsonrpc": "2.0", "id": rid,
                        "error": {"code": -32601, "message": "Method not found"}}))
                    continue
                with self._guard:
                    item = self._pending.pop(str(rid), None) if rid is not None else None
                if item is not None and not item[1].done():
                    item[1].set_result(data)
        except Exception:                               # noqa: BLE001
            pass                                        # disconnect
        finally:
            with self._guard:
                self._conns.remove(conn)
                lost = [rid for rid, (c, _) in self._pending.items() if c is conn]
                futs = [self._pending.pop(rid)[1] for rid in lost]
            for fut in futs:
                if not fut.done():
                    fut.set_exception(NotConnected("asbplayer se desconectó"))

    @staticmethod
    async def _send(conn: _Conn, text: str):
        async with conn.lock:
            await conn.ws.send_text(text)

    async def _call(self, conn: _Conn, method: str, params: dict, timeout: float):
        rid = uuid.uuid4().hex
        fut = asyncio.get_running_loop().create_future()
        with self._guard:
            if conn not in self._conns:
                raise NotConnected("asbplayer se desconectó")
            self._pending[rid] = (conn, fut)
        try:
            await self._send(conn, json.dumps({"jsonrpc": "2.0", "id": rid,
                                               "method": method, "params": params}))
            data = await asyncio.wait_for(fut, timeout)
        finally:
            with self._guard:
                self._pending.pop(rid, None)
        if data.get("error"):
            err = data["error"]
            raise AsbError(err.get("message") if isinstance(err, dict) else str(err))
        return data.get("result")

    def call(self, method: str, params: dict | None = None, timeout: float = 5.0):
        """Request to asbplayer from a thread; returns its `result`.
        Don't call it from the asyncio loop itself (it would block)."""
        conn = self._current()
        if conn is None:
            raise NotConnected("asbplayer no está conectado")
        fut = asyncio.run_coroutine_threadsafe(
            self._call(conn, method, params or {}, timeout), conn.loop)
        try:
            return fut.result(timeout + 1)
        except TimeoutError as e:        # on 3.11+ also the asyncio and concurrent ones
            fut.cancel()
            raise NoAnswer(f"asbplayer no contestó a {method}") from e


HUB = Hub()
