# Circuito del nodo de campo SRI, rev C (optimizada en costo y tamaño).
# (ref, lib:símbolo, valor, footprint o None, {pin: red}, (x, y) en la hoja). Pines sin red -> sin conexión.
R0402 = 'Resistor_SMD:R_0402_1005Metric'
C0402 = 'Capacitor_SMD:C_0402_1005Metric'
C0603 = 'Capacitor_SMD:C_0603_1608Metric'
SOT23 = 'Package_TO_SOT_SMD:SOT-23'
LED = 'LED_SMD:LED_0603_1608Metric'
BTN = 'Button_Switch_SMD:SW_Push_1P1T_XKB_TS-1187A'
UFL = 'Connector_Coaxial:U.FL_Hirose_U.FL-R-SMT-1_Vertical'

def R(ref, val, a, b, at, fp=R0402): return (ref, 'Device:R', val, fp, {'1': a, '2': b}, at)
def C(ref, val, a, b, at, fp=C0402): return (ref, 'Device:C', val, fp, {'1': a, '2': b}, at)

PARTES = [
    # ---------------- USB-C, protección y carga ----------------
    ('J1', 'Connector:USB_C_Receptacle_USB2.0_16P', 'USB-C (HRO TYPE-C-31-M-12)',
     'Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12',
     {'A1': 'GND', 'A12': 'GND', 'B1': 'GND', 'B12': 'GND', 'S1': 'GND',
      'A4': 'VBUS', 'A9': 'VBUS', 'B4': 'VBUS', 'B9': 'VBUS',
      'A5': 'CC1', 'B5': 'CC2', 'A6': 'USB_DP', 'B6': 'USB_DP', 'A7': 'USB_DN', 'B7': 'USB_DN'}, (40, 60)),
    R('R1', '5.1k', 'CC1', 'GND', (70, 45)),
    R('R2', '5.1k', 'CC2', 'GND', (78, 45)),
    ('U2', 'Power_Protection:USBLC6-2SC6', 'USBLC6-2SC6', 'Package_TO_SOT_SMD:SOT-23-6',
     {'1': 'USB_DP', '6': 'USB_DP', '3': 'USB_DN', '4': 'USB_DN', '5': 'VBUS', '2': 'GND'}, (75, 75)),
    # TP4054: misma distribución de pines que el MCP73831 (CHRG/GND/BAT/VCC/PROG); 2 k = 500 mA
    ('U3', 'Battery_Management:MCP73831-2-OT', 'TP4054 (500 mA)', None,
     {'4': 'VBUS', '3': 'VBAT', '2': 'GND', '5': 'PROG', '1': 'CHG_STAT'}, (125, 50)),
    R('R3', '2k', 'PROG', 'GND', (145, 60)),
    C('C1', '4.7u', 'VBUS', 'GND', (105, 50), C0603),
    C('C2', '4.7u', 'VBAT', 'GND', (150, 45), C0603),
    R('R4', '1k', 'VBUS', 'LED_CHG', (100, 70)),
    ('D1', 'Device:LED', 'Carga (rojo)', LED, {'2': 'LED_CHG', '1': 'CHG_STAT'}, (115, 75)),
    ('J2', 'Connector_Generic:Conn_01x02', 'Pila LiPo 3.7 V', 'Connector_JST:JST_PH_S2B-PH-SM4-TB_1x02-1MP_P2.00mm_Horizontal',
     {'1': 'VBAT', '2': 'BAT_N'}, (170, 50)),
    # Protección de la celda: sobrecarga, sobredescarga y corto
    ('U9', 'Battery_Management:DW01A', 'DW01A', None,
     {'5': 'DW_VCC', '6': 'BAT_N', '1': 'DW_OD', '3': 'DW_OC', '2': 'DW_CS'}, (200, 45)),
    R('R19', '100', 'VBAT', 'DW_VCC', (190, 35)),
    C('C16', '100n', 'DW_VCC', 'BAT_N', (190, 55)),
    R('R20', '1k', 'DW_CS', 'GND', (215, 40)),
    ('Q4', 'Transistor_FET:AO3400A', 'AO3400A', SOT23, {'1': 'DW_OD', '2': 'BAT_N', '3': 'BAT_MID'}, (195, 70)),
    ('Q5', 'Transistor_FET:AO3400A', 'AO3400A', SOT23, {'1': 'DW_OC', '2': 'GND', '3': 'BAT_MID'}, (215, 70)),
    # ---------------- Camino de energía, interruptor y 3.3 V ----------------
    ('D2', 'Device:D_Schottky', 'B5819W', 'Diode_SMD:D_SOD-123', {'2': 'VBUS', '1': 'VSYS'}, (60, 110)),
    ('Q1', 'Transistor_FET:AO3401A', 'AO3401A', SOT23, {'1': 'VBUS', '3': 'VBAT', '2': 'VSYS'}, (85, 115)),
    R('R5', '100k', 'VBUS', 'GND', (50, 125)),
    ('SW1', 'Switch:SW_SPDT', 'Encendido', 'Button_Switch_SMD:SW_SPDT_PCM12',
     {'1': 'VSYS', '2': 'LDO_EN', '3': 'GND'}, (110, 110)),
    ('U4', 'Regulator_Linear:ME6211C33M5', 'ME6211C33 (3.3 V 500 mA)', None,
     {'1': 'VSYS', '2': 'GND', '3': 'LDO_EN', '5': '+3V3'}, (140, 110)),
    C('C3', '10u', 'VSYS', 'GND', (125, 125), C0603),
    C('C4', '10u', '+3V3', 'GND', (155, 125), C0603),
    C('C5', '100n', '+3V3', 'GND', (163, 125)),
    R('R6', '100k', 'VBAT', 'BAT_ADC', (185, 105)),
    R('R7', '100k', 'BAT_ADC', 'GND', (185, 120)),
    C('C6', '100n', 'BAT_ADC', 'GND', (195, 120)),
    R('R8', '100k', 'VBUS', 'VBUS_DET', (205, 105)),
    R('R9', '100k', 'VBUS_DET', 'GND', (205, 120)),
    # ---------------- ESP32-S3-MINI-1 ----------------
    # izquierda: energía, avisos y botones · abajo: sensores y GPS · derecha: LoRa
    ('U1', 'RF_Module:ESP32-S3-MINI-1', 'ESP32-S3-MINI-1-N8', None,
     dict({str(n): 'GND' for n in [1, 2, 42, 43] + list(range(46, 66))},
          **{'3': '+3V3', '45': 'EN', '4': 'BOOT',
             '5': 'BAT_ADC', '6': 'VBUS_DET', '9': 'LED_STATUS', '10': 'BTN_USER', '11': 'BTN_ACT', '12': 'BUZZER',
             '16': 'I2C_SDA', '17': 'I2C_SCL', '18': 'ACC_INT1', '19': 'ACC_INT2',
             '20': 'GPS_EN_N', '21': 'GPS_RXD', '22': 'GPS_TXD', '25': 'GPS_RST_N', '27': 'GPS_PPS',
             '23': 'USB_DN', '24': 'USB_DP',
             '31': 'LORA_MOSI', '32': 'LORA_SCK', '33': 'LORA_MISO', '34': 'LORA_RXEN', '35': 'LORA_NRST',
             '36': 'LORA_BUSY', '37': 'LORA_DIO1', '38': 'LORA_NSS'}), (90, 185)),
    R('R10', '10k', '+3V3', 'EN', (40, 165)),
    C('C7', '1u', 'EN', 'GND', (40, 180)),
    R('R11', '10k', '+3V3', 'BOOT', (40, 215)),
    # BOOT: puente para cerrar con pinzas al conectar el USB (solo para recuperar un nodo colgado).
    # El reinicio es el interruptor de encendido (SW1).
    ('JP1', 'Jumper:SolderJumper_2_Open', 'BOOT', 'Jumper:SolderJumper-2_P1.3mm_Open_RoundedPad1.0x1.5mm', {'1': 'BOOT', '2': 'GND'}, (40, 230)),
    C('C8', '10u', '+3V3', 'GND', (140, 160), C0603),
    C('C9', '100n', '+3V3', 'GND', (148, 160)),
    # ---------------- LoRa SX1262 (E22-900M22S) ----------------
    # TXEN va a DIO2 (el SX1262 conmuta el interruptor de RF al transmitir); RXEN por GPIO
    ('U5', 'SRI:E22-900M22S', 'E22-900M22S (SX1262)', None,
     dict({p: 'GND' for p in ['1', '2', '3', '4', '5', '10', '11', '12', '20', '22']},
          **{'9': '+3V3', '19': 'LORA_NSS', '18': 'LORA_SCK', '17': 'LORA_MOSI', '16': 'LORA_MISO',
             '15': 'LORA_NRST', '14': 'LORA_BUSY', '13': 'LORA_DIO1', '8': 'LORA_DIO2', '7': 'LORA_DIO2',
             '6': 'LORA_RXEN', '21': 'LORA_RF'}), (255, 60)),
    C('C10', '10u', '+3V3', 'GND', (230, 85), C0603),
    C('C11', '100n', '+3V3', 'GND', (238, 85)),
    # Red de acople en pi (C17 y C18 sin montar; R21 = 0 ohm) para ajustar la antena
    C('C17', 'NM', 'LORA_RF', 'GND', (285, 75)),
    R('R21', '0', 'LORA_RF', 'LORA_ANT', (292, 60)),
    C('C18', 'NM', 'LORA_ANT', 'GND', (299, 75)),
    ('J3', 'Connector:Conn_Coaxial', 'Antena LoRa 915 MHz (SMA)', 'SRI:SMA_BWSMA-KE-P001_EdgeMount',
     {'1': 'LORA_ANT', '2': 'GND'}, (312, 50)),
    # ---------------- GPS (Quectel L76K) ----------------
    ('U6', 'SRI:L76K', 'L76K', None,
     {'1': 'GND', '10': 'GND', '12': 'GND', '8': 'GPS_VCC', '6': '+3V3',
      '2': 'GPS_TXD', '3': 'GPS_RXD', '4': 'GPS_PPS', '9': 'GPS_RST_N', '11': 'GPS_ANT'}, (255, 140)),
    ('Q2', 'Transistor_FET:AO3401A', 'AO3401A', SOT23, {'1': 'GPS_EN_N', '2': '+3V3', '3': 'GPS_VCC'}, (210, 150)),
    R('R12', '100k', '+3V3', 'GPS_EN_N', (195, 150)),
    C('C12', '10u', 'GPS_VCC', 'GND', (220, 170), C0603),
    C('C13', '100n', 'GPS_VCC', 'GND', (228, 170)),
    ('J4', 'Connector:Conn_Coaxial', 'Antena GPS (U.FL)', UFL, {'1': 'GPS_ANT', '2': 'GND'}, (295, 130)),
    # ---------------- Sensores ----------------
    ('U7', 'SRI:QMA6100P', 'QMA6100P (±32 g)', None,
     {'3': '+3V3', '10': '+3V3', '1': 'GND', '4': 'GND', '11': 'GND', '8': 'GND', '9': 'GND',
      '2': 'I2C_SDA', '12': 'I2C_SCL', '5': 'ACC_INT1', '6': 'ACC_INT2'}, (250, 210)),
    C('C14', '100n', '+3V3', 'GND', (225, 225)),
    ('U8', 'Sensor_Temperature:TMP102xxDRL', 'TMP102', None,
     {'1': 'I2C_SCL', '6': 'I2C_SDA', '5': '+3V3', '2': 'GND', '4': 'GND'}, (315, 210)),
    C('C15', '100n', '+3V3', 'GND', (330, 225)),
    R('R13', '4.7k', '+3V3', 'I2C_SDA', (290, 190)),
    R('R14', '4.7k', '+3V3', 'I2C_SCL', (298, 190)),
    # ---------------- Avisos y botones ----------------
    ('BZ1', 'Device:Buzzer', 'MLT-8530', 'SRI:MLT-8530', {'1': 'BUZ_P', '2': 'BUZ_N'}, (340, 60)),
    R('R22', '10', 'VSYS', 'BUZ_P', (325, 45), 'Resistor_SMD:R_0603_1608Metric'),
    ('D3', 'Device:D_Schottky', 'B5819W', 'Diode_SMD:D_SOD-123', {'1': 'BUZ_P', '2': 'BUZ_N'}, (355, 60)),
    ('Q3', 'Transistor_FET:2N7002', '2N7002', SOT23, {'1': 'BUZ_G', '3': 'BUZ_N', '2': 'GND'}, (345, 85)),
    R('R15', '100', 'BUZZER', 'BUZ_G', (325, 85)),
    R('R16', '100k', 'BUZ_G', 'GND', (332, 100)),
    ('SW4', 'Switch:SW_Push', 'Aviso / cancelar', BTN, {'1': 'BTN_USER', '2': 'GND'}, (340, 140)),
    R('R17', '10k', '+3V3', 'BTN_USER', (325, 130)),
    # Botón accionador programable: en la placa (SW5) y para uno externo en la carcasa (J6)
    ('SW5', 'Switch:SW_Push', 'Accionador', BTN, {'1': 'BTN_ACT', '2': 'GND'}, (340, 175)),
    R('R23', '10k', '+3V3', 'BTN_ACT', (325, 165)),
    C('C19', '100n', 'BTN_ACT', 'GND', (355, 180)),
    R('R24', '470', 'BTN_ACT_EXT', 'BTN_ACT', (325, 195)),
    ('J6', 'Connector_Generic:Conn_01x02', 'Accionador externo', 'Connector_JST:JST_SH_SM02B-SRSS-TB_1x02-1MP_P1.00mm_Horizontal',
     {'1': 'BTN_ACT_EXT', '2': 'GND'}, (305, 195)),
    R('R18', '1k', 'LED_STATUS', 'LED_ST', (325, 240)),
    ('D4', 'Device:LED', 'Estado (verde)', LED, {'2': 'LED_ST', '1': 'GND'}, (345, 240)),
    # ---------------- Mecánica ----------------
    ('FID1', 'Mechanical:Fiducial', 'Fiducial', 'Fiducial:Fiducial_1mm_Mask2mm', {}, (360, 265)),
    ('FID2', 'Mechanical:Fiducial', 'Fiducial', 'Fiducial:Fiducial_1mm_Mask2mm', {}, (370, 265)),
    ('FID3', 'Mechanical:Fiducial', 'Fiducial', 'Fiducial:Fiducial_1mm_Mask2mm', {}, (380, 265)),
    ('H1', 'Mechanical:MountingHole', 'M2', 'MountingHole:MountingHole_2.2mm_M2', {}, (360, 280)),
    ('H2', 'Mechanical:MountingHole', 'M2', 'MountingHole:MountingHole_2.2mm_M2', {}, (370, 280)),
]

# Redes que solo alimentan entradas de energía (para el ERC)
BANDERAS = ['VBUS', 'VSYS', 'GND', 'GPS_VCC', 'BAT_N', 'DW_VCC']
