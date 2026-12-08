# Nodo de campo SRI — placa (rev C)

Placa propia del **nodo de campo**: el equipo que lleva la persona y manda por LoRa, en el canal "SRI", su GPS,
las caídas, la temperatura y la aceleración a la base (FARO). Reemplaza al T1000-E (RABANITO) con el mismo papel.

- Proyecto KiCad 9: [nodo-campo.kicad_pro](nodo-campo.kicad_pro) (esquemático y placa).
- Esquemático en PDF: [docs/esquematico.pdf](docs/esquematico.pdf). Vistas: [arriba](docs/placa-arriba.png),
  [abajo](docs/placa-abajo.png).
- Fabricación: [fabricacion/](fabricacion/) (Gerber + barrenos en zip, lista de materiales y posiciones).

## Requisitos y cómo se cumplen

| Requisito del nodo de campo | Solución en la placa (rev C) |
|---|---|
| Procesador con Bluetooth para configurarlo desde SRI | ESP32-S3-MINI-1-N8 (U1), USB nativo para flashear |
| LoRa 915 MHz compatible con FARO y MeshCore | Ebyte E22-900M22S (SX1262, el chip de FARO; U5) por SPI; SMA hembra de borde hacia arriba (J3) para antena de media onda (~17 cm), con red de acople en pi (R21, C17, C18 sin montar) |
| Posición GPS | Quectel L76K (U6) por UART, antena U.FL (J4); alimentación cortable (Q2) para ahorrar pila |
| Detector de caídas ±32 g (mismo rango que el algoritmo v2) | QST QMA6100P (U7), el mismo de RABANITO, por I2C (0x12) con 2 interrupciones |
| Temperatura | TMP102 (U8) |
| Pila y carga por USB-C | LiPo 1 celda, sugerida 2000 mAh 103450 (J2, JST PH), cargador TP4054 a 500 mA (U3), LED de carga (D1) |
| Pila segura | Protección DW01A (U9) con 2 MOSFET AO3400A (Q4, Q5) en el negativo: sobrecarga, sobredescarga y corto |
| Funciona con o sin USB | Camino de energía: diodo Schottky (D2) desde USB y MOSFET P (Q1) desde la pila |
| Apagado y reinicio | Interruptor deslizable (SW1) al habilitador del regulador ME6211 3.3 V (U4) |
| Medir pila y saber si hay USB | Divisores a ADC (R6/R7 y R8/R9) |
| Avisar a la persona | Zumbador magnético MLT-8530 (BZ1) con MOSFET (Q3), LED de estado (D4), botón de aviso/cancelar (SW4) |
| **Botón accionador programable** | SW5 en la placa y J6 (JST SH 2 pines) para un botón externo en la carcasa, en el GPIO 7 (puede despertar al ESP32) |
| Protección del USB | USBLC6-2SC6 (U2); CC1/CC2 a 5.1 k |
| Recuperación | Puente BOOT (JP1) que se cierra con pinzas al conectar el USB |

## Placa

- Rev C: **56 × 48 mm** (rev B: 75 × 55), **4 capas** (1.6 mm): arriba señales, In1 tierra, In2 3.3 V, abajo
  señales. Todas las piezas por arriba (ensamble de una cara); abajo solo el logo SRI y el nombre.
- Pistas de 0.2 mm (energía 0.4 mm, RF 0.35 mm); vías de 0.6/0.3 mm; holgura mínima 0.15 mm.
- La antena del ESP32 queda al borde superior sin cobre debajo; el SMA de la antena LoRa sale hacia arriba junto a
  ella, y el U.FL del GPS queda junto al L76K.
- Huellas propias en `SRI.pretty` (E22-900M22S, L76K, MLT-8530 y SMA de borde) y símbolos en `sri.kicad_sym`,
  con medidas de la biblioteca oficial JLCEDA/EasyEDA (https://lceda.cn/, https://easyeda.com).
- Revisiones: ERC **0 errores, 0 avisos**; DRC **0 errores, 0 sin conectar** y coincide con el esquemático. Quedan
  5 avisos informativos: KiCad 9.0.2 marca U1 y J4 como distintas a su biblioteca porque recorta a 4 capas la zona de
  exclusión de la antena (pasa igual con la huella intacta), y el contorno de serigrafía del ESP32 toca el borde
  superior porque el módulo va al ras, como pide Espressif.
- Ruteo: 872 tramos y 139 vías; In2 lleva algunas pistas y el relleno de 3.3 V alrededor de ellas.

## Pines del ESP32-S3 (para el firmware)

| GPIO | Señal | GPIO | Señal |
|---|---|---|---|
| 36 | LoRa SCK | 12 | I2C SDA (QMA6100P 0x12, TMP102 0x48) |
| 37 | LoRa MISO | 13 | I2C SCL |
| 35 | LoRa MOSI | 14 | QMA6100P INT1 |
| 42 | LoRa NSS | 15 | QMA6100P INT2 |
| 39 | LoRa NRST | 17 | ESP TX → GPS RX |
| 40 | LoRa BUSY | 18 | GPS TX → ESP RX |
| 41 | LoRa DIO1 | 16 | GPS encendido (activo en bajo) |
| 38 | LoRa RXEN (TXEN = DIO2) | 21 | GPS RESET_N |
| 1 | Pila (ADC, ÷2) | 47 | GPS 1PPS |
| 2 | USB presente (÷2) | 8 | Zumbador (2.7 kHz) |
| 5 | LED de estado | 6 | Botón aviso (activo en bajo) |
| 7 | **Botón accionador** (activo en bajo) | 0 | BOOT (JP1) |

## Por revisar antes de mandar a fabricar

1. **Firmware:** MeshCore ya tiene variantes ESP32-S3 + SX1262 (como FARO); falta la variante "sri-campo" con estos
   pines, `SX126X_DIO2_AS_RF_SWITCH` y RXEN en el GPIO 38. El detector y el driver del QMA6100P de RABANITO se usan
   tal cual.
2. **Antena LoRa:** elegir la de ~17 cm con SMA macho (no RP-SMA) y medirla con un NanoVNA para decidir si C17/C18
   llevan valor.
3. **Impedancia:** confirmar con el apilado del fabricante (JLC04161H-7628) que 0.35 mm da 50 Ω.
4. **Huellas propias:** revisar en la vista 3D de JLCPCB que E22, L76K, MLT-8530 y SMA caen bien antes de pagar.
5. **Caja:** ubicar USB-C, SMA, interruptor, botones, LEDs y el conector del accionador según la carcasa.

## Costo estimado

Rev C: **US$ 20 en piezas por placa** (rev B: US$ 65.60) y US$ 24.50 de antenas y pila; el lote de 5 nodos
ensamblados por JLCPCB sale en ~US$ 330 (~US$ 66 por nodo; rev B ~US$ 112). Precios de JLCPCB/LCSC del 8 dic 2026,
por pieza y con número de parte, en [fabricacion/costo-estimado.csv](fabricacion/costo-estimado.csv).

## Regenerar

El diseño completo está en [scripts/diseno.py](scripts/diseno.py) (piezas, redes y posición en la placa en
`hacer_pcb.py`). Para volver a generar esquemático, placa ruteada y revisiones:

```bash
FREEROUTING=/ruta/freerouting-2.1.0.jar hardware/nodo-campo/scripts/regenerar.sh
```

Usa KiCad 9 (`kicad-cli` y `pcbnew` de Python) y Freerouting 2.1.0 (Java 21). El ruteo automático cambia un poco
en cada corrida.
