"""Conexión a un nodo con firmware MeshCore (companion) por USB o Bluetooth.

La librería `meshcore` es asíncrona: aquí corre en su propio hilo con su propio
event loop. Cada pocos segundos se le piden al nodo sus datos (telemetría, batería,
contactos) y se guardan en caché; la web lee esa caché.

Ofrece lo mismo que la conexión Meshtastic del servidor:
    nodes(), info(), ping(), stop(), mode, target
"""

import asyncio
import collections
import glob
import threading
import time

POLL_SECS = 10          # cada cuánto se piden datos al nodo
IMPACT_SECS = 1         # cada cuánto se revisa el acelerómetro (alarma y gráfica)
HIST_SECS = 15 * 60     # cuánto historial de aceleración se guarda para la gráfica
CMD_TIMEOUT = 6         # segundos máximos por comando
MAX_FAILS = 3           # fallos seguidos antes de reconectar


def battery_pct(mv):
    """Porcentaje aproximado de una batería de litio a partir del voltaje (mV)."""
    if not mv:
        return None
    return max(0, min(100, round((mv - 3300) / (4150 - 3300) * 100)))


BLE_SERVICIO = "6e400001-b5a3-f393-e0a9-e50e24dcca9e"   # Nordic UART, el servicio de MeshCore por Bluetooth


def num_from_key(pubkey_hex):
    """Número de nodo a partir de los primeros 4 bytes de la llave pública."""
    return int(pubkey_hex[:8], 16)


def valid(lat, lon):
    return lat is not None and lon is not None and not (abs(lat) < 1e-6 and abs(lon) < 1e-6)



# Placas sin sensor de ambiente: la "temperatura" que reportan es la del microcontrolador (no sirve como clima).
TEMP_DEL_CHIP = ("Heltec",)
# Placas con amplificador de potencia: el ajuste del nodo es el del chip de radio, no lo que sale por la antena.
# Valores de la documentación de MeshCore (docs/faq.md, tabla de potencia): ajuste -> salida aprox. en dBm.
SALIDA_CON_AMPLIFICADOR = {"Heltec V4": {10: 22, 22: 28}}


def temp_es_del_chip(modelo):
    return any(m in (modelo or "") for m in TEMP_DEL_CHIP)


def texto_potencia(modelo, ajuste, maximo):
    """Potencia TX como la entiende una persona: con amplificador se muestra lo que sale por la antena."""
    base = f"{ajuste} dBm (máx {maximo})"
    for m, tabla in SALIDA_CON_AMPLIFICADOR.items():
        if m in (modelo or "") and ajuste is not None:
            sal = tabla.get(ajuste)
            return (f"~{sal} dBm en la antena (ajuste {ajuste} del chip, la placa amplifica)" if sal
                    else f"ajuste {ajuste} del chip; la placa amplifica, la salida real es mayor")
    return base


class MeshCoreSource:
    """Conexión real a un nodo MeshCore (companion USB o BLE)."""

    def __init__(self, state, track, dev_path=None, ble=None, auto=False, ble_preferido=None):
        self.state = state          # dict compartido con el servidor (conectado, error, ...)
        self.track = track          # función del servidor que agrega uptime_at / last_pos
        self.dev_path = dev_path
        self.ble = ble
        self.auto = auto            # automático: el nodo que responda por USB y, si no hay, por Bluetooth
        self.ble_preferido = ble_preferido   # en automático: probar primero este (el último que funcionó)
        self.ble_actual = None      # dirección Bluetooth en uso (fija o encontrada en automático)
        self.via = None             # por dónde quedó conectado: "USB /dev/ttyACM0" o "Bluetooth AA:BB:.."
        self.on_ble = None          # se llama con la dirección Bluetooth que funcionó (para recordarla)
        self.mc = None
        self.loop = None
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._despertar = threading.Event()   # "Actualizar": no esperar el siguiente intento de conexión
        self._pendientes = {}       # llave -> nodo escuchado por LoRa pero no agregado (modo "agregar a mano")
        self._codigo = None         # código meshcore:// de la base para compartir
        self.on_alerta_red = None   # función del servidor que recibe cada alerta SRI que llega por LoRa
        self._canal_sri = "?"       # índice del canal "SRI" en el nodo (None = no configurado, "?" = sin revisar)
        self._cache = {"self": None, "contacts": [], "device": {}, "custom": {}}
        self._pos_rx = None         # cuándo llegó la última posición GPS válida
        self._impact = None         # estado del detector de caídas (firmware v1.18.0-rabanito)
        self._puerto_ok = None      # último puerto USB donde respondió un nodo MeshCore (autodetección)
        self._nombre_id = {}        # identidad (8 hex) -> nombre del nodo de campo (de su reporte en texto)
        self.on_cambio = None       # se llama al llegar datos nuevos (para la página en vivo)
        self._pos_red = {}          # nombre -> última posición recibida por el canal "SRI" (firmware sri3)
        self._acel_red = {}         # nombre -> deque [[hora, mín g, máx g], ...] (resumen sri4 cada 4 min)
        self.on_impact = None       # función del servidor que se llama con cada evento nuevo
        self.acc_hist = collections.deque(maxlen=HIST_SECS // IMPACT_SECS)  # [t, actual, mín, máx]
        self.moves = collections.deque(maxlen=300)   # movimientos evaluados al quedar en reposo
        self.calibration = None     # "ox|oy|oz|gx|gy|gz" (milésimas); se envía al nodo al conectar
        threading.Thread(target=self._thread, daemon=True).start()

    # ---------------- datos de conexión ----------------
    @property
    def mode(self):
        return "auto" if self.auto else "ble" if self.ble else "serial"

    @property
    def target(self):
        return None if self.auto else (self.ble or self.dev_path)

    def stop(self):
        self._stop.set()
        if self.loop and self.mc:
            fut = asyncio.run_coroutine_threadsafe(self._disconnect(), self.loop)
            try:
                fut.result(5)
            except Exception:  # noqa: BLE001
                pass

    # ---------------- hilo con su event loop ----------------
    def _thread(self):
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        self.loop.run_until_complete(self._main())

    async def _disconnect(self):
        mc, self.mc = self.mc, None
        if mc:
            try:
                await asyncio.wait_for(mc.disconnect(), 5)
            except Exception:  # noqa: BLE001
                pass
        await self._ble_cleanup()

    async def _ble_cleanup(self):
        """Cierra a nivel sistema (BlueZ) un enlace Bluetooth que quedó medio abierto.

        Si el servidor se detuvo sin desconectarse, BlueZ deja el enlace abierto; mientras
        tanto el nodo no se anuncia y no se le puede volver a conectar.
        """
        import re
        dir_ble = self.ble or self.ble_actual
        if dir_ble and re.fullmatch(r"([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}", dir_ble):
            try:
                p = await asyncio.create_subprocess_exec(
                    "bluetoothctl", "disconnect", dir_ble,
                    stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
                await asyncio.wait_for(p.wait(), 8)
                await asyncio.sleep(1)
            except Exception:  # noqa: BLE001
                pass

    async def _connect(self):
        from meshcore import MeshCore
        mc = None
        if self.ble:
            await self._ble_cleanup()
            mc = await MeshCore.create_ble(self.ble, default_timeout=CMD_TIMEOUT)
            self.ble_actual, self.via = self.ble, f"Bluetooth {self.ble}"
            if self.on_ble:
                try:
                    self.on_ble(self.ble)
                except Exception:  # noqa: BLE001
                    pass
        elif self.dev_path:
            mc = await MeshCore.create_serial(self.dev_path, 115200, default_timeout=CMD_TIMEOUT)
            self.via = f"USB {self.dev_path}"
        else:
            mc = await self._usb_auto()
            if mc is None and self.auto:
                mc = await self._ble_auto()
            elif mc is None and not glob.glob("/dev/ttyACM*") + glob.glob("/dev/ttyUSB*"):
                raise FileNotFoundError("ningún puerto USB")
        if mc is None or not mc.is_connected:
            if self.auto:
                raise ConnectionError("no se encontró ningún nodo MeshCore por USB ni por Bluetooth")
            raise ConnectionError("el nodo no respondió al protocolo MeshCore")
        return mc

    async def _usb_auto(self):
        """Prueba cada puerto USB; devuelve el primero que responde como MeshCore (o None). Puede haber varios equipos
        (p. ej. FARO, la base, y RABANITO cargando, cuyo firmware Bluetooth no habla por el cable)."""
        from meshcore import MeshCore
        ports = sorted(glob.glob("/dev/ttyACM*") + glob.glob("/dev/ttyUSB*"))
        if self._puerto_ok in ports:
            ports.remove(self._puerto_ok)
            ports.insert(0, self._puerto_ok)
        for port in ports:
            try:
                mc = await asyncio.wait_for(MeshCore.create_serial(port, 115200, default_timeout=CMD_TIMEOUT), 8)
            except Exception:  # noqa: BLE001
                mc = None
            if mc is not None and mc.is_connected and mc.self_info:
                self._puerto_ok, self.via, self.ble_actual = port, f"USB {port}", None
                print(f"Nodo MeshCore encontrado en {port}", flush=True)
                return mc
            if mc is not None:
                try:
                    await mc.disconnect()
                except Exception:  # noqa: BLE001
                    pass
        return None

    async def _ble_auto(self):
        """Busca nodos MeshCore por Bluetooth (~6 s) y se conecta al último usado o al de mejor señal."""
        from bleak import BleakScanner
        from meshcore import MeshCore
        try:
            vistos = await BleakScanner.discover(timeout=6, return_adv=True, service_uuids=[BLE_SERVICIO])
        except Exception as e:  # noqa: BLE001
            print("No se pudo buscar por Bluetooth:", e, flush=True)
            return None
        lista = sorted(vistos.values(), key=lambda da: -(da[1].rssi or -999))
        dirs = [d.address for d, _ in lista]
        if self.ble_preferido in dirs:
            dirs.remove(self.ble_preferido)
            dirs.insert(0, self.ble_preferido)
        for addr in dirs:
            self.ble_actual = addr
            await self._ble_cleanup()
            try:
                mc = await asyncio.wait_for(MeshCore.create_ble(addr, default_timeout=CMD_TIMEOUT), 30)
            except Exception:  # noqa: BLE001
                mc = None
            if mc is not None and mc.is_connected:
                self.via, self.ble_preferido = f"Bluetooth {addr}", addr
                print(f"Nodo MeshCore encontrado por Bluetooth: {addr}", flush=True)
                if self.on_ble:
                    try:
                        self.on_ble(addr)
                    except Exception:  # noqa: BLE001
                        pass
                return mc
        self.ble_actual = None
        return None

    async def _cmd(self, coro):
        """Ejecuta un comando y devuelve el payload, o None si falla."""
        from meshcore import EventType
        try:
            r = await asyncio.wait_for(coro, CMD_TIMEOUT)
        except Exception:  # noqa: BLE001
            return None
        return None if r is None or r.type == EventType.ERROR else r.payload

    async def _main(self):
        fails = 0
        while not self._stop.is_set():
            if self.mc is None:
                self._despertar.clear()
                try:
                    self.mc = await asyncio.wait_for(self._connect(), 30)
                    c = self.mc.commands
                    # Al conectar: poner la hora de la PC en el nodo y leer datos fijos
                    await self._cmd(c.set_time(int(time.time())))
                    dev = await self._cmd(c.send_device_query()) or {}
                    custom = await self._cmd(c.get_custom_vars()) or {}
                    with self._lock:
                        self._cache["device"], self._cache["custom"] = dev, custom
                    from meshcore import EventType
                    self.mc.subscribe(EventType.NEW_CONTACT, self._nodo_escuchado)
                    self.mc.subscribe(EventType.CHANNEL_MSG_RECV, self._mensaje_canal)
                    self.mc.subscribe(EventType.CHANNEL_DATA_RECV, self._datos_canal)
                    await self.mc.start_auto_message_fetching()     # bajar los mensajes que llegan por LoRa
                    self._canal_sri = "?"
                    if self.calibration:   # la calibración vive en la RAM del nodo: reenviarla
                        await self._cmd(c.set_custom_var("acc_cal", self.calibration))
                    await self._poll()
                    await self._poll_impact()
                    self.state.update({"connected": True, "error": None,
                                       "connected_since": int(time.time()),
                                       "my_node": num_from_key(self.mc.self_info["public_key"])})
                    print("Conectado al nodo MeshCore", self.mc.self_info.get("name"), flush=True)
                    fails = 0
                except Exception as e:  # noqa: BLE001
                    await self._disconnect()
                    self.state["connected"] = False
                    if isinstance(e, FileNotFoundError) or "No such file" in str(e):
                        self.state["error"] = ("No hay ningún nodo conectado por USB"
                                               + (f" ({self.dev_path} no existe)" if self.dev_path else "")
                                               + ". Conecta el cable; se conecta solo.")
                    else:
                        self.state["error"] = f"No se pudo conectar: {e or type(e).__name__}"
                    print(self.state["error"], flush=True)
                    await self._sleep(5)
                    continue
            for _ in range(POLL_SECS // IMPACT_SECS):
                await self._sleep(IMPACT_SECS)
                if self.mc is None or self._stop.is_set():
                    break
                await self._poll_impact()
            if self.mc is None or self._stop.is_set():
                continue
            ok = await self._poll()
            fails = 0 if ok else fails + 1
            if fails >= MAX_FAILS or not self.mc.is_connected:
                self.state.update({"connected": False, "error": "El nodo dejó de responder; reconectando..."})
                print(self.state["error"], flush=True)
                await self._disconnect()
                fails = 0
        await self._disconnect()

    async def _sleep(self, secs):
        end = time.monotonic() + secs
        while time.monotonic() < end and not self._stop.is_set() and not self._despertar.is_set():
            await asyncio.sleep(0.5)

    async def _poll_impact(self):
        """Lee las variables del detector de caídas (solo existen en el firmware modificado)."""
        v = await self._cmd(self.mc.commands.get_custom_vars())
        if v is None:
            return
        with self._lock:
            self._cache["custom"] = v
        if "impacto" not in v:
            self._impact = {"available": False}
            return
        info = v.get("impacto_info", "")
        cur = amin = amax = None
        acel = v.get("acel", "-")
        if "|" in acel:                      # actual|mín|máx (centésimas de g)
            cur, amin, amax = (int(x) / 100 for x in acel.split("|")[:3])
        elif acel not in ("-", ""):
            cur = amin = amax = float(acel)
        if cur is not None:
            self.acc_hist.append([round(time.time(), 1), cur, amin, amax])
        imp = {"available": True, "sensor_ok": info != "sin_sensor", "active": v.get("impacto") == "1",
               "accel_g": cur,
               "threshold_g": float(v.get("umbral_g") or 0) or None,
               "reporte_s": int(v["reporte_s"]) if str(v.get("reporte_s", "")).isdigit() else None,
               "type": None, "peak_g": None, "time": None, "count": 0}
        parts = info.split("|")
        if len(parts) >= 4:      # tipo|pico|epoch|cuenta[|dif|reposo]
            tipo, pico, epoch, cuenta = parts[:4]
            imp.update({"type": tipo if tipo != "-" else None, "peak_g": int(pico) / 100,
                        "time": int(epoch) or None, "count": int(cuenta)})
            if len(parts) >= 6:
                imp.update({"diff_g": int(parts[4]) / 100, "rest_g": int(parts[5]) / 100})
        # Último movimiento evaluado al quedar en reposo (alerte o no): pico|reposo|dif|epoch
        ult = v.get("ultimo", "-").split("|")
        if len(ult) == 4:
            imp["last_move"] = {"peak_g": int(ult[0]) / 100, "rest_g": int(ult[1]) / 100,
                                "diff_g": int(ult[2]) / 100, "time": int(ult[3]) or None}
            lm = imp["last_move"]
            if lm["time"] and (not self.moves or self.moves[-1]["time"] != lm["time"]):
                self.moves.append(dict(lm, alerted=bool(imp["threshold_g"]) and lm["diff_g"] >= imp["threshold_g"]))
        prev = self._impact or {}
        if imp["active"] and imp["count"] != prev.get("count") and self.on_impact:
            self.on_impact(dict(imp))
        self._impact = imp

    def read_raw_axes(self, secs=2.0, timeout=15):
        """Promedio de cada eje SIN calibrar durante `secs` segundos (para la calibración)."""
        if self.mc is None or self.loop is None:
            return None

        async def do():
            c = self.mc.commands
            await self._cmd(c.get_self_telemetry())      # reinicia el promedio en el nodo
            await asyncio.sleep(secs)
            tel = await self._cmd(c.get_self_telemetry())
            for item in (tel or {}).get("lpp", []):
                if item.get("type") == "accelerometer" and item.get("channel") == 2:
                    v = item.get("value")
                    if isinstance(v, dict):
                        return [v.get("acc_x"), v.get("acc_y"), v.get("acc_z")]
                    if isinstance(v, (list, tuple)) and len(v) == 3:
                        return list(v)
            return None

        try:
            return asyncio.run_coroutine_threadsafe(do(), self.loop).result(timeout)
        except Exception:  # noqa: BLE001
            return None

    def accel_history(self, seconds):
        """Aceleración y movimientos de los últimos `seconds` segundos (para la gráfica)."""
        since = time.time() - seconds
        imp = self._impact or {}
        import sri_alertas
        with self._lock:                                   # resumen por LoRa de cada nodo de campo
            series = []
            for clave, h in self._acel_red.items():
                if not h:
                    continue
                p = self._pos_red.get(clave) or {}
                nombre = p.get("nombre") or clave
                series.append({"num": sri_alertas.num_campo(nombre, p.get("id")), "nodo": nombre,
                               "ultimo": h[-1][0], "puntos": [x for x in h if x[0] >= since]})
        series.sort(key=lambda x: -x["ultimo"])
        lora = series[0] if series else None              # el más reciente (si no hay nodo seleccionado)
        return {"lora": lora, "lora_todos": series,
                "samples": [x for x in list(self.acc_hist) if x[0] >= since],
                "moves": [m for m in list(self.moves) if (m["time"] or 0) >= since],
                "threshold_g": imp.get("threshold_g"),
                "available": bool(imp.get("available")) and bool(imp.get("sensor_ok"))}

    # ---------------- Red LoRa: nodos que la base (RABANITO) conoce como contactos ----------------
    async def _nodo_escuchado(self, ev):
        """Con "agregar a mano", el nodo avisa de cada nodo nuevo que escucha; queda en la lista de pendientes."""
        ct = dict(ev.payload or {})
        if ct.get("public_key"):
            ct["_escuchado"] = int(time.time())
            with self._lock:
                self._pendientes[ct["public_key"]] = ct

    async def _mensaje_canal(self, ev):
        """Mensajes de canal: si es una alerta SRI (de un nodo de campo), se avisa al servidor."""
        import sri_alertas
        p = ev.payload or {}
        pos = sri_alertas.leer_pos(p.get("text", ""))
        if pos:
            self._registrar_reporte(pos, p.get("path_len"))
            return
        a = sri_alertas.leer(p.get("text", ""))
        if a and self.on_alerta_red:
            a["saltos"] = p.get("path_len")
            try:
                self.on_alerta_red(a)
            except Exception as e:  # noqa: BLE001
                print("Error al registrar alerta SRI:", e, flush=True)
            self._avisar()

    async def _datos_canal(self, ev):
        """Datagramas binarios del canal: el reporte compacto de los nodos de campo (firmware sri7)."""
        import sri_alertas
        p = ev.payload or {}
        pos = sri_alertas.leer_binario(p.get("data_type"), p.get("payload"))
        if not pos:
            return
        with self._lock:
            pos["nombre"] = self._nombre_id.get(pos["id"]) or f"Nodo {pos['id']}"
        pos["epoch"] = -1 - pos["seq"]          # sin hora del nodo: el número de reporte sirve para no repetir
        self._registrar_reporte(pos, p.get("path_len"), binario=True)

    def _avisar(self):
        """Avisa a la página (en vivo) que llegaron datos nuevos."""
        if self.on_cambio:
            try:
                self.on_cambio()
            except Exception:  # noqa: BLE001
                pass

    def _registrar_reporte(self, pos, saltos, binario=False):
        """Guarda un reporte de un nodo de campo (texto o binario) y avisa a la página."""
        pos["saltos"], pos["recibido"] = saltos, int(time.time())
        clave = pos.get("id") or pos["nombre"]                # identidad fija si el firmware la manda (sri5)
        with self._lock:
            if pos.get("id") and not binario:                 # el texto trae el nombre: recordarlo para el binario
                self._nombre_id[pos["id"]] = pos["nombre"]
            prev = self._pos_red.get(clave)
            if binario and prev is not None:
                pos["nombre"] = prev["nombre"]
            if not binario and prev is not None and "moviendo" in prev:
                pos["moviendo"] = prev["moviendo"]           # el texto no lo trae: conservar el último
            # Nuevo = distinta "hora" que el anterior (no "mayor"): al reiniciar, el reloj del nodo se atrasa y
            # sus reportes parecerían viejos. La misma hora (o el mismo número de reporte) = mensaje repetido.
            nueva = prev is None or pos["epoch"] != prev["epoch"]
            if prev is not None and nueva:                    # cada cuánto llegan sus reportes (aprox.)
                pos["intervalo"] = max(1, pos["recibido"] - prev["recibido"])
            elif prev is not None:
                pos["intervalo"] = prev.get("intervalo")
            if nueva:
                self._pos_red[clave] = pos
            if nueva and pos.get("amax") is not None:
                h = self._acel_red.setdefault(clave, collections.deque(maxlen=1500))   # ~1 h a 3 s
                h.append([pos["recibido"], pos["amin"], pos["amax"]])   # hora de la PC (el reloj del nodo
                                                                         # puede estar mal sin GPS)
        if nueva:
            if not binario:
                print(f"Reporte por LoRa de {pos['nombre']}: {pos['lat']:.6f}, {pos['lon']:.6f}"
                      f" (GPS de hace {pos['edad']} s, acel {pos['amin']}-{pos['amax']} g)", flush=True)
            self._avisar()

    async def _buscar_canal_sri(self):
        """Índice del canal "SRI" en el nodo, y el primer lugar libre (para crearlo)."""
        c = self.mc.commands
        libre = None
        for i in range(8):
            ch = await self._cmd(c.get_channel(i))
            if ch is None:
                break
            nombre = (ch.get("channel_name") or "").strip("\x00").strip()
            if nombre == "SRI":
                return i, libre
            if not nombre and libre is None:
                libre = i
        return None, libre

    def _ejecutar(self, coro_fn, timeout=15):
        if self.mc is None or self.loop is None:
            return None, "No hay conexión con el nodo"
        try:
            return asyncio.run_coroutine_threadsafe(coro_fn(), self.loop).result(timeout), None
        except Exception as e:  # noqa: BLE001
            return None, f"El nodo no respondió ({type(e).__name__})"

    def red_info(self):
        if self.mc is None:
            return {"ok": False, "error": "No hay conexión con el nodo"}
        if self._codigo is None:
            async def exportar():
                return await self._cmd(self.mc.commands.export_contact())
            r, _ = self._ejecutar(exportar, 10)
            self._codigo = (r or {}).get("uri") if isinstance(r, dict) else None
        with self._lock:
            pend = [{"key": k, "nombre": c.get("adv_name") or k[:8],
                     "tipo": {1: "Companion", 2: "Repetidor", 3: "Sala", 4: "Sensor"}.get(c.get("type"), "?"),
                     "escuchado": c.get("_escuchado"), "lat": c.get("adv_lat") or None, "lon": c.get("adv_lon") or None}
                    for k, c in self._pendientes.items()]
        if self._canal_sri == "?":
            async def buscar():
                return await self._buscar_canal_sri()
            r, _ = self._ejecutar(buscar, 20)
            self._canal_sri = r[0] if r else "?"
        manual = (self.mc.self_info or {}).get("manual_add_contacts")
        return {"ok": True, "autoagregar": None if manual is None else not manual, "codigo": self._codigo,
                "pendientes": pend, "canal_sri": None if self._canal_sri == "?" else self._canal_sri}

    def red_cmd(self, accion, dato=None):
        c = self.mc.commands if self.mc else None

        async def releer():
            contacts = await self._cmd(c.get_contacts())
            if contacts is not None:
                with self._lock:
                    self._cache["contacts"] = list(contacts.values())

        async def hacer():
            if accion == "quitar":
                r = await self._cmd(c.remove_contact(dato))
            elif accion == "agregar":
                with self._lock:
                    ct = self._pendientes.get(dato)
                if not ct:
                    return "Ese nodo ya no está en la lista de escuchados"
                r = await self._cmd(c.add_contact({k: v for k, v in ct.items() if not k.startswith("_")}))
                if r is not None:
                    with self._lock:
                        self._pendientes.pop(dato, None)
            elif accion == "importar":
                codigo = (dato or "").strip()
                hexa = codigo.split("://", 1)[1] if "://" in codigo else codigo
                try:
                    datos = bytes.fromhex(hexa)
                except ValueError:
                    return "Código no válido: debe ser meshcore://seguido de números hexadecimales"
                r = await self._cmd(c.import_contact(datos))
            elif accion == "anunciar":
                r = await self._cmd(c.send_advert(flood=True))
            elif accion == "autoagregar":
                r = await self._cmd(c.set_manual_add_contacts(not bool(dato)))
                await self._cmd(c.send_appstart())         # vuelve a leer self_info con el ajuste nuevo
            elif accion == "canal":
                import sri_alertas
                idx, libre = await self._buscar_canal_sri()
                if idx is None:
                    idx = libre
                if idx is None:
                    return "El nodo no tiene lugares libres para canales"
                r = await self._cmd(c.set_channel(idx, sri_alertas.CANAL, sri_alertas.clave_canal(str(dato))))
                if r is not None:
                    self._canal_sri = idx
            else:
                return "Acción no válida"
            if r is None:
                return "El nodo rechazó la operación"
            await releer()
            return None

        if c is None:
            return {"ok": False, "error": "No hay conexión con el nodo"}
        error, falla = self._ejecutar(hacer)
        if falla or error:
            return {"ok": False, "error": falla or error}
        return {"ok": True}

    def refrescar(self, timeout=20):
        """Botón "Actualizar": hora de la PC al nodo y lectura completa ya. Sin conexión: reintentar de inmediato."""
        if self.loop is None:
            return {"nodo": "sin conexión"}
        if self.mc is None:
            self._despertar.set()
            return {"nodo": "reconectando"}

        async def do():
            c = self.mc.commands
            await self._cmd(c.set_time(int(time.time())))
            dev = await self._cmd(c.send_device_query())
            if dev:
                with self._lock:
                    self._cache["device"] = dev
            ok = await self._poll()
            await self._poll_impact()
            return ok

        try:
            ok = asyncio.run_coroutine_threadsafe(do(), self.loop).result(timeout)
        except Exception:  # noqa: BLE001
            ok = False
        if ok:
            self.state.update({"connected": True, "error": None})
            return {"nodo": "actualizado"}
        return {"nodo": "sin respuesta"}

    def poner_rol(self, rol):
        """Cambia el papel del nodo conectado (base / campo / repetidor); se guarda en el nodo (firmware sri8)."""
        if (self._cache.get("custom") or {}).get("rol") is None:
            return {"ok": False, "error": "El firmware del nodo no tiene papeles (necesita v1.18.0-sri8 o más nuevo)"}
        r = self.impact_cmd("rol", rol)
        if r.get("ok"):
            print(f"Papel del nodo cambiado a {rol}", flush=True)
        return r

    def impact_cmd(self, name, value, timeout=8):
        """Cambia una variable del detector (borrar alarma, umbral)."""
        if self.mc is None or self.loop is None:
            return {"ok": False, "error": "No hay conexión con el nodo"}

        async def do():
            r = await self._cmd(self.mc.commands.set_custom_var(name, str(value)))
            await self._poll_impact()
            return r

        try:
            r = asyncio.run_coroutine_threadsafe(do(), self.loop).result(timeout)
        except Exception:  # noqa: BLE001
            return {"ok": False, "error": "El nodo no respondió"}
        if r is None:
            return {"ok": False, "error": "El nodo rechazó el cambio (¿firmware sin detector?)"}
        return {"ok": True, "impact": self._impact}

    async def _poll(self):
        """Pide al nodo telemetría, estadísticas y contactos. True si respondió."""
        c = self.mc.commands
        tel = await self._cmd(c.get_self_telemetry())
        stats = await self._cmd(c.get_stats_core())
        contacts = await self._cmd(c.get_contacts())
        if tel is None and stats is None:
            return False
        await self._bajar_cola()
        await self._cmd(c.send_appstart())  # refresca self_info (nombre, coordenadas del anuncio)
        me = dict(self.mc.self_info or {})
        lat = lon = alt = None
        temps, lux, volt = [], None, None
        for item in (tel or {}).get("lpp", []):
            t, v = item.get("type"), item.get("value")
            if t == "gps" and isinstance(v, dict):
                lat, lon, alt = v.get("latitude"), v.get("longitude"), v.get("altitude")
            elif t == "temperature":
                temps.append(v)
            elif t == "illuminance":
                lux = v
            elif t == "voltage":
                volt = v
        if not valid(lat, lon) and valid(me.get("adv_lat"), me.get("adv_lon")):
            lat, lon = me["adv_lat"], me["adv_lon"]
        if valid(lat, lon):
            self._pos_rx = int(time.time())
        else:
            lat = lon = alt = None
        with self._lock:
            self._cache["self"] = {
                "info": me, "lat": lat, "lon": lon, "alt": alt, "temps": temps, "lux": lux,
                "volt": volt, "battery_mv": (stats or {}).get("battery_mv"),
                "uptime": (stats or {}).get("uptime_secs"), "seen": int(time.time()),
            }
            if contacts is not None:
                self._cache["contacts"] = list(contacts.values())
        return True

    async def _bajar_cola(self, maximo=20):
        """Respaldo de start_auto_message_fetching: la librería solo baja mensajes cuando el nodo avisa que llegó
        uno nuevo, así que lo que ya estaba en la cola (llegó mientras SRI no estaba conectado o durante una
        reconexión) se quedaba ahí. En cada consulta se pide la cola hasta vaciarla; cada mensaje lo entrega la
        suscripción (CHANNEL_MSG_RECV -> _mensaje_canal), y las alertas y posiciones repetidas se ignoran."""
        from meshcore import EventType
        for _ in range(maximo):
            try:
                r = await asyncio.wait_for(self.mc.commands.get_msg(), CMD_TIMEOUT)
            except Exception:  # noqa: BLE001
                return
            if r is None or r.type in (EventType.NO_MORE_MSGS, EventType.ERROR):
                return

    # ---------------- lo que pide la web ----------------
    def nodes(self):
        with self._lock:
            s, contacts, dev = self._cache["self"], list(self._cache["contacts"]), self._cache["device"]
            gps = (self._cache.get("custom") or {}).get("gps")
            rol = (self._cache.get("custom") or {}).get("rol")      # papel en la red (firmware sri8)
        if not s or not self.state.get("connected"):
            return []
        me = s["info"]
        mv = s["battery_mv"] or (s["volt"] * 1000 if s["volt"] else None)
        name = me.get("name") or "?"
        chip = temp_es_del_chip(dev.get("model"))
        out = [{
            "num": num_from_key(me["public_key"]), "id": me["public_key"][:12], "key": me["public_key"], "base": True,
            "long_name": name, "short_name": name[:4].upper(), "hw_model": dev.get("model"),
            "lat": s["lat"], "lon": s["lon"], "altitude": s["alt"],
            "position_time": self._pos_rx, "position_rx": self._pos_rx,
            "battery": battery_pct(mv), "voltage": round(mv / 1000, 2) if mv else None,
            "channel_util": None, "air_util_tx": None, "uptime": s["uptime"],
            "snr": None, "hops_away": 0, "last_heard": s["seen"],
            "temperature": (s["temps"][0] if s["temps"] and not chip else None), "lux": s["lux"],
            "temp_chip": (s["temps"][0] if s["temps"] and chip else None),
            "impact": self._impact,
            "gps_on": None if gps is None else gps == "1",     # False = GPS apagado en el nodo
            "rol": rol,
        }]
        for ct in contacts:
            key = ct.get("public_key", "")
            if len(key) < 8:
                continue
            lat, lon = ct.get("adv_lat"), ct.get("adv_lon")
            ok = valid(lat, lon)
            nm = ct.get("adv_name") or key[:8]
            out.append({
                "num": num_from_key(key), "id": key[:12], "key": key, "base": False,
                "long_name": nm, "short_name": nm[:4].upper(),
                "hw_model": {1: "Companion", 2: "Repetidor", 3: "Sala", 4: "Sensor"}.get(ct.get("type"), "?"),
                "lat": lat if ok else None, "lon": lon if ok else None, "altitude": None,
                "position_time": ct.get("last_advert") if ok else None,
                "position_rx": ct.get("last_advert") if ok else None,
                "battery": None, "voltage": None, "channel_util": None, "air_util_tx": None,
                "uptime": None, "snr": None,
                "hops_away": ct.get("out_path_len") if (ct.get("out_path_len") or -1) >= 0 else None,
                "last_heard": ct.get("last_advert"),
            })
        self._aplicar_pos_red(out, me.get("public_key", ""))
        return self.track(out)

    def _aplicar_pos_red(self, out, mi_llave):
        """Reportes de los nodos de campo que llegaron por el canal "SRI" (posición, batería, temperatura,
        aceleración). Se pegan al nodo con esa identidad (sri5: inicio de la llave) o, con firmware anterior,
        con ese nombre; si la base no lo tiene en sus contactos, se agrega a la lista."""
        import sri_alertas
        with self._lock:
            posiciones = [dict(x) for x in self._pos_red.values()]
        for pos in posiciones:
            num = sri_alertas.num_campo(pos["nombre"], pos.get("id"))
            if out and (out[0]["num"] == num or (not pos.get("id") and out[0]["long_name"] == pos["nombre"])):
                continue                                       # es la base misma
            n = next((x for x in out if not x["base"] and (x["num"] == num or
                      (not pos.get("id") and x["long_name"] == pos["nombre"]))), None)
            if n is None:
                nm = pos["nombre"]
                n = {"num": num, "id": pos.get("id") or "lora", "key": "",
                     "base": False, "long_name": nm, "short_name": nm[:4].upper(), "hw_model": "Nodo de campo",
                     "lat": None, "lon": None, "altitude": None, "position_time": None, "position_rx": None,
                     "battery": None, "voltage": None, "channel_util": None, "air_util_tx": None, "uptime": None,
                     "snr": None, "hops_away": None, "last_heard": None}
                out.append(n)
            n["campo"] = True                                  # nodo de campo: sus datos llegan por el canal SRI
            n["reporte_iv"] = pos.get("intervalo")
            if "moviendo" in pos:
                n["moviendo"] = pos["moviendo"]
            n["last_heard"] = max(n.get("last_heard") or 0, pos["recibido"])
            if pos.get("amax") is not None:
                n["acel_red"] = {"min": pos["amin"], "max": pos["amax"], "time": pos["recibido"]}
            if pos.get("temp") is not None:
                n["temperature"] = pos["temp"]
            if pos.get("mv"):
                n["voltage"], n["battery"] = round(pos["mv"] / 1000, 2), battery_pct(pos["mv"])
            if n.get("hops_away") is None and isinstance(pos.get("saltos"), int) and 0 <= pos["saltos"] < 64:
                n["hops_away"] = pos["saltos"]
            if not valid(pos["lat"], pos["lon"]):              # sin GPS: solo telemetría
                continue
            # hora de la posición con el reloj de la PC (al recibir) menos su edad; el reloj del nodo se pierde
            # al reiniciarlo y solo se corrige con GPS o con la app
            tomada = pos["recibido"] - pos["edad"] if (pos.get("edad") or 0) > 0 else pos["recibido"]
            if (n.get("position_time") or 0) > tomada:
                continue                                       # el anuncio trae una posición más nueva
            n.update(lat=pos["lat"], lon=pos["lon"], position_time=tomada, position_rx=pos["recibido"],
                     pos_via="lora", pos_edad=pos.get("edad"))

    def info(self):
        with self._lock:
            s, dev, custom = self._cache["self"], dict(self._cache["device"]), dict(self._cache["custom"])
        if not s or not self.state.get("connected"):
            return {"ok": False, "error": "No hay conexión con el nodo"}
        me = s["info"]
        key = me.get("public_key", "")
        gps = custom.get("gps")
        return {"ok": True, "groups": [
            ["Identificación", [
                ["Nombre", me.get("name")],
                ["Papel en la red", {"base": "Base (recibe y pasa todo a la PC)", "campo": "Nodo de campo (manda sus reportes)",
                                     "repetidor": "Repetidor (reenvía)"}.get(custom.get("rol"), custom.get("rol"))],
                ["ID (inicio de la llave)", key[:12]],
                ["Llave pública (identidad única)", key, True],
                ["Hardware", dev.get("model")],
            ]],
            ["Firmware", [
                ["Firmware", "MeshCore (companion)"],
                ["Versión", dev.get("ver")], ["Compilado", dev.get("fw_build")],
                ["Máx. contactos", dev.get("max_contacts")], ["Máx. canales", dev.get("max_channels")],
            ]],
            ["GPS y sensores", [
                ["GPS", "Encendido" if gps == "1" else "Apagado" if gps == "0" else gps],
                ["Compartir ubicación en anuncios", "Sí" if me.get("adv_loc_policy") else "No"],
                ["Temperatura del chip (no es del ambiente)" if temp_es_del_chip(dev.get("model")) else "Temperatura",
                 " / ".join(f"{t:.1f} °C" for t in s["temps"]) or None],
                ["Luz", f"{s['lux']:.0f} lux" if s["lux"] is not None else None],
                ["Batería", f"{s['battery_mv']} mV" if s["battery_mv"] else None],
            ]],
            ["Radio LoRa", [
                ["Frecuencia", f"{me.get('radio_freq')} MHz"],
                ["Ancho de banda", f"{me.get('radio_bw')} kHz"],
                ["Spreading factor", me.get("radio_sf")], ["Coding rate", f"4/{me.get('radio_cr')}"],
                ["Potencia TX", texto_potencia(dev.get("model"), me.get("tx_power"), me.get("max_tx_power"))],
            ]],
            ["Conexión", [
                ["Puerto", (self.via or "--") + (" (automático)" if self.auto or not (self.ble or self.dev_path) else "")],
                ["Contactos", len(self._cache["contacts"])],
            ]],
        ]}

    def ping(self, timeout=8):
        """Pide al nodo su información de dispositivo y mide cuánto tarda en responder."""
        if self.mc is None or self.loop is None or not self.state.get("connected"):
            return {"ok": False, "error": "No hay conexión con el nodo"}

        async def do():
            t0 = time.monotonic()
            p = await self._cmd(self.mc.commands.send_device_query())
            return p, round((time.monotonic() - t0) * 1000)

        try:
            p, ms = asyncio.run_coroutine_threadsafe(do(), self.loop).result(timeout)
        except Exception:  # noqa: BLE001
            return {"ok": False, "error": f"El nodo no respondió en {timeout} s"}
        if p is None:
            return {"ok": False, "error": "El nodo no respondió"}
        me = (self.mc.self_info or {}) if self.mc else {}
        return {"ok": True, "ms": ms, "firmware": p.get("ver"), "model": p.get("model"),
                "from": f"{me.get('name')} ({(me.get('public_key') or '')[:12]})", "from_match": True}
