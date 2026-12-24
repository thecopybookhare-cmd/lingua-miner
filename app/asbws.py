"""Conexión con asbplayer por WebSocket: LinguaMiner manda, asbplayer graba.

asbplayer (la extensión) se conecta como cliente a un servidor WebSocket
local; aquí ese servidor es LinguaMiner, en /ws. El protocolo, tal como lo
implementan asbplayer y su complemento de Anki:

- asbplayer manda el texto «PING» cada 10 s y espera «PONG»; si no llega,
  reconecta.
- El servidor manda peticiones JSON-RPC 2.0 (get-bound-media, get-subtitles,
  seek-timestamp, mine-subtitle) y asbplayer contesta con el mismo id.

Las rutas de FastAPI que lo usan son síncronas (corren en hilos), así que
`call()` es bloqueante y salta al bucle de asyncio de la conexión.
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
    """Conectado, pero no contestó a tiempo."""


class _Conn:
    """Una conexión abierta: su WebSocket, el bucle de asyncio que la atiende
    y un cerrojo para que dos envíos no se mezclen."""
    __slots__ = ("ws", "loop", "lock")

    def __init__(self, ws, loop: asyncio.AbstractEventLoop):
        self.ws, self.loop, self.lock = ws, loop, asyncio.Lock()


class Hub:
    def __init__(self):
        self._conns: list[_Conn] = []      # abiertas, de la más vieja a la más nueva
        self._pending: dict[str, tuple[_Conn, asyncio.Future]] = {}
        self._guard = threading.Lock()

    @property
    def connected(self) -> bool:
        return bool(self._conns)

    def _current(self) -> _Conn | None:
        with self._guard:
            return self._conns[-1] if self._conns else None

    async def serve(self, ws):
        """Atiende una conexión de asbplayer hasta que se cierre.

        Puede haber varias abiertas a la vez. La de la extensión dura; la
        pestaña Misc de los ajustes de asbplayer abre otra al mostrarse (y al
        cambiar la URL), manda un PING y la cierra. Las peticiones van a la
        más reciente que siga abierta: si asbplayer reconecta, a la nueva; si
        se cierra la de prueba, vuelve la de la extensión. Cuando solo se
        guardaba la última, cerrar la de prueba dejaba a asbplayer por
        desconectado con la extensión todavía conectada."""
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
                    # asbplayer no pide nada al servidor; si lo hace, se le dice
                    await self._send(conn, json.dumps({
                        "jsonrpc": "2.0", "id": rid,
                        "error": {"code": -32601, "message": "Method not found"}}))
                    continue
                with self._guard:
                    item = self._pending.pop(str(rid), None) if rid is not None else None
                if item is not None and not item[1].done():
                    item[1].set_result(data)
        except Exception:                               # noqa: BLE001
            pass                                        # desconexión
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
        """Petición a asbplayer desde un hilo; devuelve su `result`.
        No llamar desde el propio bucle de asyncio (se bloquearía)."""
        conn = self._current()
        if conn is None:
            raise NotConnected("asbplayer no está conectado")
        fut = asyncio.run_coroutine_threadsafe(
            self._call(conn, method, params or {}, timeout), conn.loop)
        try:
            return fut.result(timeout + 1)
        except TimeoutError as e:        # en 3.11+ también el de asyncio y concurrent
            fut.cancel()
            raise NoAnswer(f"asbplayer no contestó a {method}") from e


HUB = Hub()
