# Avance del proyecto

Bitácora del Sistema de Respuesta Inmediata (SRI). Fechas en hora de Monterrey (CST).

**Arquitectura actual:** los **nodos de campo** (hoy RABANITO, un Seeed T1000-E; después un nodo SRI propio con
ESP32) mandan GPS, caídas, temperatura y aceleración por LoRa en el canal privado "SRI". **FARO** (Heltec V4) es la
base fija: recibe todo y lo pasa a la PC por USB. **SRI** lo junta, grafica y procesa. Detalle en
[firmware.md](firmware.md).

| Etapa | Fecha | Resultado |
|---|---|---|
| 1. Interfaz base (Meshtastic, USB) | 5 nov | Mapa, telemetría y ping |
| 2. Bluetooth y última posición | 5-6 nov | Conexión inalámbrica; última posición guardada |
| 3. Migración a MeshCore | 9 nov | MeshCore v1.18.0 en 915 MHz |
| 4. Detector de caídas v1 | 9 nov | Firmware propio que usa el acelerómetro |
| 5. Detector v2 y calibración | 9-10 nov | Algoritmo pico - reposo, ±32 g, calibración de 6 caras |
| 6. Ruta, interfaz tipo Excel, GitHub | 10 nov | Ruta automática, eventos en CSV |
| 7. Terreno y elevación | 10-11 nov | Relieve 3D y perfil de la ruta |
| 8. Cuerpos de agua | 12 nov | Ríos y lagos en el terreno; cruces de la ruta |
| 9. Clima | 12 nov | Pronóstico y avisos en la posición del nodo |
| 10. Programa instalable | 12 nov | Paquete .deb con servicio systemd |
| 11. Sin internet | 13 nov | Paquete de región de La Huasteca |
| 12. Actualizaciones | 14 nov | Repositorio apt firmado; botón "Actualizar todo" |
| 13. Modos y Red LoRa | 15 nov | Demo en modo desarrollador; gestión de nodos |
| 14. Alertas por LoRa | 15 nov | Caídas por radio a la base (sri2) |
| 15. Ventana nativa | 15 nov | GTK + WebKit, sin navegador |
| 16. Segundo nodo: FARO | 17 nov | Heltec V4; primera alerta nodo a nodo |
| 17. Posición por LoRa | 17 nov | GPS por el canal SRI (sri3) |
| 18. Aceleración por LoRa | 17 nov | Resumen mín/máx en la gráfica (sri4) |
| 19. FARO como base | 17 nov | Identidad fija, temperatura; FARO por USB (sri5) |
| 20. Reporte cada 10 s | 17 nov | sri6; alcance medido ~250 m |
| 21. Actualización en vivo | 18 nov | Reporte binario adaptativo (sri7); pantalla de FARO |
| 22. Cualquier nodo sin reconfigurar | 19-20 nov | Conexión automática y papel del nodo (sri8) |
| 23. Placa del nodo de campo | 8 dic | Rev C: 56 × 48 mm, botón accionador, ~US$ 66 por nodo en lote de 5 |

---

## Etapas 1-3: interfaz y nodo (5-9 nov)

- Servidor Flask y página con mapa Leaflet; modo demo con nodos simulados; ping con verificación de respuesta.
- Conexión por USB y **Bluetooth** (se fijó `bleak` 1.x y Bluetooth sin PIN; detalle en [conexion.md](conexion.md)).
- Última posición GPS guardada en disco ("visto por última vez").
- Migración a **MeshCore v1.18.0**; radio cambiada de 869.6 MHz a **915 MHz** (banda permitida en México).

## Etapas 4-5: detector de caídas (9-10 nov)

- El MeshCore oficial no usa el acelerómetro del T1000-E: firmware propio que lo lee a 50 Hz.
- **Algoritmo v2:** al quedar en reposo compara el último pico con el reposo y alerta si `pico - reposo >= dif.
  mínima`. Ver [detector-de-caidas.md](detector-de-caidas.md).
- Rango a **±32 g**; calibración de 6 caras (el eje Z tenía un offset de 0.274 g). Gráfica en vivo.

## Etapas 6-9: ruta, terreno, agua y clima (10-12 nov)

- Ruta automática de la PC al nodo (la PC se ubica por redes Wi-Fi); interfaz estilo Excel
  ([interfaz.md](interfaz.md)); eventos exportables a CSV.
- Hoja **Terreno**: relieve 3D propio en canvas (AWS Terrain Tiles) y perfil de elevación de la ruta.
- Cuerpos de agua de OpenStreetMap y cuáles cruza la ruta.
- Clima de Open-Meteo con avisos (tormenta, calor, crecida si la ruta cruza ríos).

## Etapas 10-12: programa para la estación (12-14 nov)

- Paquete **.deb** (PyInstaller) con servicio systemd; guía en [instalacion.md](instalacion.md).
- **Sin internet:** paquete de región de La Huasteca y Monterrey (mapa, relieve, agua, último clima).
- **Repositorio apt firmado** en GitHub Pages: actualizaciones con `sudo apt upgrade`.

## Etapas 13-15: red LoRa y ventana (15 nov)

- Hoja **Red LoRa**: agregar, quitar y elegir nodos; canal privado "SRI" configurado con una frase común.
- Firmware **sri2**: el nodo manda sus caídas por el canal SRI (3 veces); SRI las muestra, suena y las guarda.
- Ventana nativa **GTK + WebKit** (`sri-ventana`), sin Chromium.

## Etapa 16: segundo nodo, FARO (17 nov)

- Heltec V4 (ESP32-S3 + SX1262), plataforma elegida para el nodo SRI propio. MeshCore compilado para él.
- Primer enlace LoRa: FARO mandó una alerta de prueba y RABANITO la recibió (0 saltos).

## Etapas 17-18: posición y aceleración por LoRa (17 nov)

- **sri3:** el nodo de campo manda su posición por el canal SRI. **sri4:** agrega mín/máx de aceleración y la edad
  del GPS; SRI los dibuja en la Gráfica.
- Primera prueba al aire libre sin recepción: **FARO no tenía la antena conectada.** Con antena, funciona.
- SRI ahora baja la cola de mensajes del nodo en cada consulta (antes se quedaban atorados tras reconectar).

## Etapa 19: FARO como base (17 nov)

- **sri5:** cada mensaje lleva la identidad fija del nodo (`i` + 8 hex) y la temperatura; ya no salen nodos repetidos.
- El reloj del nodo se pierde al reiniciar: SRI usa la **hora de llegada**.
- FARO pasa a firmware **USB**; SRI prueba cada puerto hasta encontrar el que responde como MeshCore.

## Etapa 20: reporte cada 10 s y alcance (17 nov)

- Reportar cada segundo saturaría el canal (~0.65 s de aire por reporte): **sri6** reporta cada 10 s (ajustable).
- **Caminata:** con FARO bajo techo y edificios de por medio, alcance de **~250 m**.

## Etapa 21: actualización en vivo (18 nov)

- **SRI 0.6.7:** la página se actualiza en cuanto llega un dato (Server-Sent Events).
- **sri7:** reporte **binario de 25 bytes** (~0.3 s de aire), **adaptativo**: cada 3 s en movimiento, 30 s quieto;
  uno en texto cada 60 s con el nombre. Probado con RABANITO.
- **Pantalla de FARO:** lista los nodos de campo que escucha y se enciende con una caída; siempre encendida.

## Etapa 22: probar cualquier nodo sin reconfigurar (19-20 nov)

- **Conexión automática:** SRI prueba los puertos USB y luego busca por Bluetooth. La pestaña Bluetooth tiene botón
  **Conectar** por nodo.
- **Papel del nodo** en la hoja Red LoRa: **Base / Nodo de campo / Repetidor**, guardado en el nodo (**sri8**).
- **Falla:** un desbordamiento de un byte al leer el papel guardado colgó a RABANITO al arrancar. Corregido en
  `firmware/RABANITO-meshcore-v1.18.0-sri8-ble.uf2`; falta cargarlo.
- **Recuperar un T1000-E colgado:** dejar que se descargue la pila; ya apagado, mantener el botón y conectar el
  cable hasta que aparezca la unidad `T1000-E`, y copiar el `.uf2`. Si no entra, programador SWD.

## Etapa 23: placa del nodo de campo (8 dic)

- Diseño en KiCad 9 del nodo de campo propio: ESP32-S3, LoRa RFM95W 915 MHz, GPS MAX-M10S, acelerómetro
  (±32 g), TMP102, carga por USB-C y pila LiPo. Placa de 75 × 55 mm, 4 capas, ruteada con Freerouting.
- Rev B: antena LoRa por SMA de borde (media onda, ~17 cm) con red de acople, protección de pila DW01A, acelerómetro
  QMA6100P (el de RABANITO), logo SRI y fiduciales. ERC y DRC sin errores.
- Rev C (optimización): LoRa E22-900M22S (SX1262, como FARO), GPS L76K, ESP32-S3-MINI-1, botón accionador
  programable con conector para uno externo, todo por una cara. 56 × 48 mm (35 % menos) y US$ 20 de piezas por placa
  (69 % menos); lote de 5 nodos ensamblados ~US$ 330. ERC y DRC sin errores. Detalle, pines y pendientes en
  [hardware/nodo-campo](../hardware/nodo-campo/README.md).

---

## Resultados de las pruebas del detector (hasta el 10 nov)

Caídas y golpes manuales del nodo solo (sirven para calibrar, no como validación con personas):

| Tipo | Eventos | Pico promedio | Pico mínimo | Pico máximo |
|---|---|---|---|---|
| Caída | 14 | 12.08 g | 5.37 g | 23.96 g |
| Golpe | 21 | 16.12 g | 2.59 g | 37.78 g |
| **Total** | **35** | | | |

Diferencia pico - reposo (algoritmo v2): promedio **14.93 g**, máxima **36.78 g**.

## Pendientes

- Recuperar RABANITO y cargarle sri8 corregido; probar reinicio con papel guardado. Cargar sri8 en FARO.
- Medir alcance con FARO en alto o en una ventana.
- Ajustar el detector para **caídas de personas** y probar con portador humano.
- Guardar dif. mínima y calibración en la memoria del nodo.
- Nodo de campo propio: revisar la placa rev A, fabricarla y hacer la variante de firmware con sus pines.
