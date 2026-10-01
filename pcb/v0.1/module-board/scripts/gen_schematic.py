"""Generate m7sd-module-v0.1.kicad_sch as a fully wired, human-readable schematic.

Deterministic layout per DESIGN-4.md.  Re-run after editing this file:
    python gen_schematic.py
Symbol definitions are copied from the existing embedded lib_symbols block and the
KiCad power library; the four project power symbols (+6V, +12V_CHAIN, +12V_FUSED,
+12V_LOCAL) are derived from power:+12V and also appended to m7sd.kicad_sym.
"""
import re, uuid, io, os

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)          # module-board/: KiCad project + fab/ (scripts live in scripts/)
SCH = os.path.join(PROJ, "m7sd-module-v0.1.kicad_sch")
LIB = os.path.join(PROJ, "m7sd.kicad_sym")
POWER_LIB = r"C:/Program Files/KiCad/10.0/share/kicad/symbols/power.kicad_sym"
ROOT_UUID = "ba00ff81-1fd9-4f81-8882-6beed546b9d8"
PROJECT = "m7sd-module-v0.1"

# ----------------------------------------------------------------------------- s-expr helpers
def block_at(t, i):
    d = 0; j = i
    while True:
        c = t[j]
        if c == '(': d += 1
        elif c == ')':
            d -= 1
            if d == 0: return t[i:j + 1]
        j += 1

def lib_symbol(text, name):
    m = re.search(r'\n\t\(symbol "' + re.escape(name) + r'"\n', text)
    return block_at(text, m.start() + 2)

def uid():
    return str(uuid.uuid4())

def sym_uuid(ref):
    """Stable per-reference symbol UUID, so the PCB's footprint links survive a regeneration."""
    return str(uuid.uuid5(uuid.UUID(ROOT_UUID), "m7sd-symbol:" + ref))

def f(v):
    s = f"{v:.2f}".rstrip('0').rstrip('.')
    return s if s != "-0" else "0"

# ----------------------------------------------------------------------------- pin tables (lib coords, Y-up)
PINS = {
    "Connector_Generic:Conn_01x05": {str(i + 1): (-5.08, 5.08 - 2.54 * i) for i in range(5)},
    "Connector_Generic:Conn_01x06": {str(i + 1): (-5.08, 5.08 - 2.54 * i) for i in range(6)},
    "Connector_Generic:Conn_01x03": {"1": (-5.08, 2.54), "2": (-5.08, 0), "3": (-5.08, -2.54)},
    "Connector_Generic:Conn_01x02": {"1": (-5.08, 0), "2": (-5.08, -2.54)},
    "Connector:Screw_Terminal_01x02": {"1": (-5.08, 0), "2": (-5.08, -2.54)},
    "Device:R": {"1": (0, 3.81), "2": (0, -3.81)},
    "Device:C": {"1": (0, 3.81), "2": (0, -3.81)},
    "Device:C_Polarized": {"1": (0, 3.81), "2": (0, -3.81)},
    "Device:L": {"1": (0, 3.81), "2": (0, -3.81)},
    "Device:Polyfuse": {"1": (0, 3.81), "2": (0, -3.81)},
    "Device:FerriteBead": {"1": (0, 3.81), "2": (0, -3.81)},
    "Device:D_Zener": {"1": (-3.81, 0), "2": (3.81, 0)},      # 1 = K, 2 = A
    "Device:D_Schottky": {"1": (-3.81, 0), "2": (3.81, 0)},   # 1 = K, 2 = A
    "Device:LED": {"1": (-3.81, 0), "2": (3.81, 0)},          # 1 = K, 2 = A
    "Diode:SMAJ18A": {"1": (-3.81, 0), "2": (3.81, 0)},       # 1 = cathode (bar side)
    "Transistor_FET:AO3401A": {"1": (-5.08, 0), "2": (2.54, -5.08), "3": (2.54, 5.08)},  # G S D
    "m7sd:SY8205FCC": {"7": (-10.16, 7.62), "8": (-10.16, 5.08), "3": (-10.16, 0), "4": (-10.16, -5.08),
                       "1": (10.16, 7.62), "2": (10.16, 2.54), "5": (10.16, -2.54), "6": (10.16, -7.62),
                       "9": (0, -12.7)},
    "m7sd:HT7333_SOT89": {"2": (-7.62, 2.54), "3": (7.62, 2.54), "1": (0, -7.62)},   # 2 VIN(tab) 3 VOUT
    "MCU_ST_STM32G0:STM32G030F6Px": {
        "1": (-25.4, 2.54), "2": (-25.4, 0), "3": (-25.4, 10.16), "4": (0, 22.86), "5": (0, -22.86),
        "6": (-25.4, 15.24), "7": (25.4, 15.24), "8": (25.4, 12.7), "9": (25.4, 10.16), "10": (25.4, 7.62),
        "11": (25.4, 5.08), "12": (25.4, 2.54), "13": (25.4, 0), "14": (25.4, -2.54), "15": (25.4, -5.08),
        "16": (25.4, -7.62), "17": (25.4, -10.16), "18": (25.4, -12.7), "19": (25.4, -15.24), "20": (-25.4, 5.08)},
    "Interface_UART:MAX3485": {"1": (-10.16, 5.08), "2": (-10.16, 2.54), "3": (-10.16, 0), "4": (-10.16, -5.08),
                               "5": (0, -15.24), "6": (10.16, 7.62), "7": (10.16, 2.54), "8": (0, 15.24)},
    "Connector:TestPoint": {"1": (0, 0)},
    "power:PWR_FLAG": {"1": (0, 0)},
}
for p in ["power:GND", "power:+3V3", "m7sd:+6V", "m7sd:+12V_CHAIN", "m7sd:+12V_FUSED", "m7sd:+12V_LOCAL"]:
    PINS[p] = {"1": (0, 0)}

def xform(px, py, x, y, rot, mirror):
    if mirror:
        px = -px
    if rot == 0:   return (x + px, y - py)
    if rot == 90:  return (x - py, y - px)
    if rot == 180: return (x - px, y + py)
    if rot == 270: return (x + py, y + px)
    raise ValueError(rot)

# ----------------------------------------------------------------------------- schematic model
symbols, wires, labels, ncs, texts = [], [], [], [], []
pinpos = {}   # (ref, pin) -> (x, y)

def sym(ref, lib, x, y, rot=0, value="", fp="", mirror=False, props=None, dnp=False,
        ref_at=None, val_at=None, hide_ref=False, hide_val=False, justify=None):
    s = dict(ref=ref, lib=lib, x=x, y=y, rot=rot, value=value, fp=fp, mirror=mirror, props=props or {},
             dnp=dnp, ref_at=ref_at, val_at=val_at, hide_ref=hide_ref, hide_val=hide_val, justify=justify)
    symbols.append(s)
    for pn, (px, py) in PINS[lib].items():
        pinpos[(ref, pn)] = xform(px, py, x, y, rot, mirror)
    return s

def P(ref, pin):
    return pinpos[(ref, str(pin))]

def W(*pts):
    for a, b in zip(pts, pts[1:]):
        wires.append((a, b))

def L(name, pt, rot=0):
    labels.append((name, pt, rot))

def NC(pt):
    ncs.append(pt)

def T(txt, x, y, size=1.5, bold=True):
    texts.append((txt, x, y, size, bold))

def pwr(kind, x, y, rot=0):
    """Power symbol; kind in GND,+3V3,+6V,+12V_CHAIN,+12V_FUSED,+12V_LOCAL. Returns connection point."""
    lib = "power:" + kind if kind in ("GND", "+3V3") else "m7sd:" + kind
    global npwr
    npwr += 1
    if kind == "GND":
        va = (x, y + 3.81) if rot == 0 else (x, y - 3.81)
    else:
        va = (x, y - 3.81) if rot == 0 else (x, y + 3.81)
    sym(f"#PWR{npwr:02d}", lib, x, y, rot, value=kind, hide_ref=True, val_at=va)
    return (x, y)

def flag(x, y):
    global nflg
    nflg += 1
    sym(f"#FLG{nflg:02d}", "power:PWR_FLAG", x, y, 0, value="PWR_FLAG", hide_ref=True, val_at=(x, y - 5.08))
    return (x, y)

npwr = 0
nflg = 0

# passive helpers ------------------------------------------------------------
def passive_v(ref, lib, x, y, value, fp, props=None, dnp=False, side="right"):
    """vertical 2-pin: pin1 at (x, y-3.81) top, pin2 at (x, y+3.81) bottom"""
    if side == "right":
        return sym(ref, lib, x, y, 0, value, fp, props=props, dnp=dnp,
                   ref_at=(x + 2.03, y - 1.27), val_at=(x + 2.03, y + 1.27), justify="left")
    return sym(ref, lib, x, y, 0, value, fp, props=props, dnp=dnp,
               ref_at=(x - 2.03, y - 1.27), val_at=(x - 2.03, y + 1.27), justify="right")

def passive_h(ref, lib, x, y, value, fp, props=None, dnp=False, ref_at=None, val_at=None):
    """horizontal 2-pin: pin1 at (x-3.81, y) left, pin2 at (x+3.81, y) right"""
    return sym(ref, lib, x, y, 90, value, fp, props=props, dnp=dnp,
               ref_at=ref_at or (x, y - 2.54), val_at=val_at or (x, y + 2.54))

R0603 = "Resistor_SMD:R_0603_1608Metric"
C0603 = "Capacitor_SMD:C_0603_1608Metric"

# ============================================================================= BLOCK A — input & chain
T("A  INPUT & CHAIN", 20.32, 27.94)
T("12V passes straight through J1 -> J2 on copper; only the local branch F1 -> Q1 -> +12V_LOCAL is protected.", 20.32, 132.08, 1.0, False)
sym("J1", "Connector_Generic:Conn_01x05", 30.48, 45.72, mirror=True, value="J_CHAIN_IN  B5P-VH",
    fp="Connector_JST:JST_VH_B5P-VH_1x05_P3.96mm_Vertical", props={"LCSC": "C160318"},
    ref_at=(30.48, 36.83), val_at=(30.48, 54.61))
sym("J2", "Connector_Generic:Conn_01x05", 30.48, 71.12, mirror=True, value="J_CHAIN_OUT  B5P-VH",
    fp="Connector_JST:JST_VH_B5P-VH_1x05_P3.96mm_Vertical", props={"LCSC": "C160318"},
    ref_at=(30.48, 62.23), val_at=(30.48, 80.01))
sym("J3", "Connector:Screw_Terminal_01x02", 30.48, 93.98, mirror=True, value="J_PSU  12V in (DNP)",
    fp="TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-2_1x02_P5.00mm_Horizontal", dnp=True, props={"LCSC": "C474881"},
    ref_at=(30.48, 88.9), val_at=(30.48, 100.33))
sym("J4", "Connector_Generic:Conn_01x05", 30.48, 116.84, mirror=True, value="J_ESP  ESP32 host (DNP)",
    fp="Connector_PinHeader_2.54mm:PinHeader_1x05_P2.54mm_Vertical", dnp=True, props={"LCSC": "C492404"},
    ref_at=(30.48, 107.95), val_at=(30.48, 125.73))

# +12V_CHAIN bus (x=63.5) and GND bus (x=68.58)
p12c = pwr("+12V_CHAIN", 63.5, 35.56)
W(p12c, (63.5, 40.64), (63.5, 93.98))
W(P("J1", 1), (63.5, 40.64), (82.55, 40.64))   # bus junction, then on to F1
W(P("J2", 1), (63.5, 66.04))
W(P("J3", 1), (63.5, 93.98))
W(P("J1", 2), (68.58, 43.18))
W((68.58, 43.18), (68.58, 114.3))
W(P("J2", 2), (68.58, 68.58))
W(P("J3", 2), (68.58, 96.52))
W(P("J4", 2), (68.58, 114.3))
gnd = pwr("GND", 68.58, 116.84); W((68.58, 114.3), gnd)
for pin, name in ((3, "RS485_A"), (4, "RS485_B"), (5, "ENUM_IN_RAW")):
    for ref in ("J1", "J4"):
        p = P(ref, pin); W(p, (40.64, p[1])); L(name, (40.64, p[1]))
for pin, name in ((3, "RS485_A"), (4, "RS485_B"), (5, "ENUM_OUT_RAW")):
    p = P("J2", pin); W(p, (40.64, p[1])); L(name, (40.64, p[1]))
p = P("J4", 1); W(p, (40.64, p[1])); L("ESP_5V", (40.64, p[1]))

# local branch: F1 -> Q1 -> +12V_LOCAL, DZ1/R5 gate clamp, D2 TVS shunt
passive_h("F1", "Device:Polyfuse", 86.36, 40.64, "2A hold 33V", "Fuse:Fuse_1812_4532Metric", props={"LCSC": "C7433877"})
sym("Q1", "Transistor_FET:AO3401A", 105.41, 43.18, 90, "AO3401A", "Package_TO_SOT_SMD:SOT-23",
    props={"LCSC": "C15127"}, ref_at=(102.87, 49.53), val_at=(100.33, 49.53))
# Q1 orientation: DRAIN (pin 3) <- F1 (input side), SOURCE (pin 2) -> +12V_LOCAL (load side).
# Body diode (drain->source) then conducts only for correct polarity; reversed, Vgs ~ 0 and it blocks.
W(P("F1", 2), P("Q1", 3))                                   # +12V_FUSED rail
sym("DZ1", "Device:D_Zener", 113.03, 44.45, 270, "MM1Z10 10V", "Diode_SMD:D_SOD-123",
    props={"LCSC": "C107591"}, ref_at=(115.57, 43.18), val_at=(115.57, 45.72), justify="left")
# DZ1 clamps V_GS: cathode on SOURCE (+12V_LOCAL), anode on gate
W(P("DZ1", 2), (113.03, 53.34), (105.41, 53.34))
W(P("Q1", 1), (105.41, 53.34))
passive_v("R5", "Device:R", 105.41, 57.15, "100k", R0603, props={"LCSC": "C25803"}, side="left")
g = pwr("GND", 105.41, 60.96); W(P("R5", 2), g)
W(P("Q1", 2), (129.54, 40.64))                              # +12V_LOCAL rail (source)
sym("D2", "Diode:SMAJ18A", 120.65, 44.45, 270, "SMAJ18A", "Diode_SMD:D_SMA",
    props={"LCSC": "C571369"}, ref_at=(123.19, 43.18), val_at=(123.19, 45.72), justify="left")
W(P("D2", 1), (120.65, 40.64))
g = pwr("GND", 120.65, 50.8); W(P("D2", 2), g)
pl = pwr("+12V_LOCAL", 129.54, 35.56); W((129.54, 40.64), pl)
pf = pwr("+12V_FUSED", 92.71, 45.72, 180); W((92.71, 40.64), pf)

# ============================================================================= BLOCK B — buck
T("B  BUCK  SY8205FCC  12V -> 5.90V", 154.94, 27.94)
T("SO8E pinout (verified): 1 BS  2 LX  3 EN  4 SS  5 FB  6 VCC  7,8 PVIN  EP GND.  EN tied to +12V_LOCAL (33 V abs-max).", 154.94, 81.28, 1.0, False)
sym("U4", "m7sd:SY8205FCC", 200.66, 55.88, 0, "SY8205FCC",
    "Package_SO:SOIC-8-1EP_3.9x4.9mm_P1.27mm_EP2.514x3.2mm", props={"LCSC": "C111875"},
    ref_at=(200.66, 41.91), val_at=(200.66, 44.45))
pl = pwr("+12V_LOCAL", 157.48, 38.1); W(pl, (157.48, 40.64), (185.42, 40.64), (185.42, 50.8))
W((185.42, 48.26), P("U4", 7)); W((185.42, 50.8), P("U4", 8))
W((180.34, 40.64), (180.34, 55.88), P("U4", 3))            # EN tied to +12V_LOCAL
passive_v("C7", "Device:C", 162.56, 44.45, "22u/35V", "Capacitor_SMD:C_1210_3225Metric", props={"LCSC": "C6120016"})
passive_v("C8", "Device:C", 172.72, 44.45, "22u/35V", "Capacitor_SMD:C_1210_3225Metric", props={"LCSC": "C6120016"})
W(P("C7", 2), (162.56, 50.8), (172.72, 50.8))
g = pwr("GND", 172.72, 53.34); W(P("C8", 2), g)
passive_v("C15", "Device:C", 182.88, 64.77, "C_SS 100nF", C0603, props={"LCSC": "C14663"}, side="left")
W(P("C15", 1), P("U4", 4))
W(P("C15", 2), (182.88, 71.12), (287.02, 71.12))           # buck GND rail
W(P("U4", 9), (200.66, 71.12))
g = pwr("GND", 213.36, 73.66); W((213.36, 71.12), g)
passive_v("C16", "Device:C", 218.44, 67.31, "C_VCC 1uF", C0603, props={"LCSC": "C15849"})
W(P("U4", 6), P("C16", 1)); W(P("C16", 2), (218.44, 71.12))
passive_h("C14", "Device:C", 215.9, 48.26, "C_BS 100nF", C0603, props={"LCSC": "C14663"}, ref_at=(215.9, 41.91), val_at=(215.9, 44.45))
W(P("U4", 1), P("C14", 1))
W(P("C14", 2), (220.98, 48.26), (220.98, 53.34))
passive_h("L1", "Device:L", 226.06, 53.34, "6.8uH 4.3A", "Inductor_SMD:L_Changjiang_FNR6045S", props={"LCSC": "C168072"})
W(P("U4", 2), P("L1", 1))                                   # LX
W(P("L1", 2), (294.64, 53.34))                              # +6V rail
p6 = pwr("+6V", 294.64, 50.8); W((294.64, 53.34), p6)
W(P("U4", 5), (233.68, 58.42), (233.68, 62.23), (246.38, 62.23), (256.54, 62.23))   # FB node
passive_v("R7", "Device:R", 246.38, 57.15, "86.6k 1%", R0603, props={"LCSC": "C23121"})   # 5.80 V; worst case <= 6.0 V (DESIGN-4 s19.5)
passive_v("R8", "Device:R", 246.38, 67.31, "10.0k 1%", R0603, props={"LCSC": "C25804"})
W(P("R7", 2), (246.38, 62.23), P("R8", 1))
passive_v("C17", "Device:C", 256.54, 57.15, "100p opt", C0603, props={"LCSC": "C14858"})
W(P("C17", 2), (256.54, 62.23))
for ref, x, val, fp, lcsc, lib in (("C9", 266.7, "47u/16V", "Capacitor_SMD:C_1206_3216Metric", "C48543596", "Device:C"),
                                   ("C10", 276.86, "47u/16V", "Capacitor_SMD:C_1206_3216Metric", "C48543596", "Device:C"),
                                   ("C1", 287.02, "220u/25V", "Capacitor_SMD:CP_Elec_6.3x7.7", "C2918361", "Device:C_Polarized")):
    passive_v(ref, lib, x, 57.15, val, fp, props={"LCSC": lcsc} if lcsc else None)
    W(P(ref, 2), (x, 71.12))
T("LX", 212.09, 52.07, 1.0, False); T("+6V", 232.41, 52.07, 1.0, False); T("FB", 234.95, 61.98, 1.0, False)

# ============================================================================= BLOCK C — logic rail + ESP feed
T("C  LOGIC RAIL  HT7333 (+6V -> +3V3)      ESP feed: +6V -> D3 (B5819W) -> ESP_5V (~5.5V)", 154.94, 86.36)
sym("U3", "m7sd:HT7333_SOT89", 172.72, 99.06, 0, "HT7333", "Package_TO_SOT_SMD:SOT-89-3",
    props={"LCSC": "C19272223"}, ref_at=(172.72, 91.44), val_at=(172.72, 111.76))
p6 = pwr("+6V", 154.94, 93.98); W(p6, (154.94, 96.52), P("U3", 2))
passive_v("C12", "Device:C", 160.02, 100.33, "1uF", C0603, props={"LCSC": "C15849"})
W(P("C12", 2), (160.02, 109.22), (193.04, 109.22))
W(P("U3", 1), (172.72, 109.22))
g = pwr("GND", 177.8, 111.76); W((177.8, 109.22), g)
W(P("U3", 3), (198.12, 96.52))
p3 = pwr("+3V3", 198.12, 93.98); W((198.12, 96.52), p3)
passive_v("C13", "Device:C", 185.42, 100.33, "1uF", C0603, props={"LCSC": "C15849"})
passive_v("C6", "Device:C", 193.04, 100.33, "10uF", C0603, props={"LCSC": "C19702"})
W(P("C13", 2), (185.42, 109.22)); W(P("C6", 2), (193.04, 109.22))
p6 = pwr("+6V", 215.9, 93.98); W(p6, (215.9, 96.52), (218.44, 96.52))
sym("D3", "Device:D_Schottky", 222.25, 96.52, 180, "B5819W", "Diode_SMD:D_SOD-123", props={"LCSC": "C8598"},
    ref_at=(222.25, 93.98), val_at=(222.25, 99.06))
W(P("D3", 1), (231.14, 96.52)); L("ESP_5V", (231.14, 96.52))

# ============================================================================= BLOCK D — MCU
T("D  MCU  STM32G030F6P6", 45.72, 142.24)
T("TSSOP-20 bonded pads: 1 = PB7/PB8   2 = PB9/PC14   20 = PB3/PB4/PB5/PB6   16/17 = PA9/PA10 via SYSCFG remap", 45.72, 219.71, 1.0, False)
sym("U1", "MCU_ST_STM32G0:STM32G030F6Px", 96.52, 185.42, 0, "STM32G030F6P6",
    "Package_SO:TSSOP-20_4.4x6.5mm_P0.65mm", props={"LCSC": "C529330"},
    ref_at=(99.06, 158.75), val_at=(99.06, 161.29), justify="left")
W(P("U1", 4), (96.52, 152.4), (55.88, 152.4))
p3 = pwr("+3V3", 96.52, 149.86); W((96.52, 152.4), p3)
passive_v("C2", "Device:C", 55.88, 156.21, "100nF", C0603, props={"LCSC": "C14663"})
g = pwr("GND", 55.88, 162.56); W(P("C2", 2), g)
g = pwr("GND", 96.52, 210.82); W(P("U1", 5), g)
# NRST with C3 to GND
W(P("U1", 6), (58.42, 170.18)); L("NRST", (58.42, 170.18), 180)
passive_v("C3", "Device:C", 66.04, 166.37, "100nF", C0603, props={"LCSC": "C14663"})
g = pwr("GND", 66.04, 160.02, 180); W(P("C3", 1), g)
for pin, name in ((20, "RS485_DE"), (1, "ENC_SCL"), (2, "ENC_SDA")):
    p = P("U1", pin); W(p, (60.96, p[1])); L(name, (60.96, p[1]), 180)
# ENUM_OUT is on PA7 (pin 14, revision 4b): it faces R11/J2, so the net no longer crosses the board.
for pin, name in ((7, "ENUM_IN"), (14, "ENUM_OUT"), (9, "DBG_TX"), (10, "DBG_RX"), (11, "ENC_DIR"),
                  (12, "LED"), (13, "SERVO_PWM"), (16, "RS485_TX"), (17, "RS485_RX"), (18, "SWDIO"), (19, "SWCLK")):
    p = P("U1", pin); W(p, (132.08, p[1])); L(name, (132.08, p[1]))
for pin in (3, 8, 15):
    NC(P("U1", pin))

# ============================================================================= BLOCK E — RS-485
T("E  RS-485  GM3085E", 167.64, 142.24)
T("MAX3485 pinout. DE and RE tied; R9 holds DE low through reset. Bias resistors live on the host only.", 167.64, 198.12, 1.0, False)
sym("U2", "Interface_UART:MAX3485", 200.66, 172.72, 0, "GM3085E", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
    props={"LCSC": "C269864"}, ref_at=(203.2, 158.75), val_at=(203.2, 161.29), justify="left")
W(P("U2", 8), (200.66, 152.4), (190.5, 152.4))
p3 = pwr("+3V3", 200.66, 149.86); W((200.66, 152.4), p3)
passive_v("C4", "Device:C", 190.5, 156.21, "100nF", C0603, props={"LCSC": "C14663"})
g = pwr("GND", 190.5, 162.56); W(P("C4", 2), g)
W(P("U2", 1), (177.8, 167.64)); L("RS485_RX", (177.8, 167.64), 180)
W(P("U2", 3), (172.72, 172.72)); L("RS485_DE", (172.72, 172.72), 180)
W(P("U2", 2), (185.42, 170.18), (185.42, 172.72))
passive_v("R9", "Device:R", 175.26, 176.53, "100k", R0603, props={"LCSC": "C25803"}, side="left")
g = pwr("GND", 175.26, 182.88); W(P("R9", 2), g)
W(P("U2", 4), (187.96, 177.8)); L("RS485_TX", (187.96, 177.8), 180)
g = pwr("GND", 200.66, 190.5); W(P("U2", 5), g)
W(P("U2", 6), (241.3, 165.1)); L("RS485_A", (226.06, 165.1))
passive_v("R3", "Device:R", 241.3, 168.91, "120R", R0603, props={"LCSC": "C22787"})
sym("JP1", "Connector_Generic:Conn_01x02", 251.46, 175.26, 0, "JP_TERM: LAST MODULE ONLY",
    "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical", props={"LCSC": "C492401"}, ref_at=(254, 173.99), val_at=(254, 178.05), justify="left")
W(P("R3", 2), (241.3, 175.26), P("JP1", 1))
W(P("U2", 7), (236.22, 170.18), (236.22, 177.8), P("JP1", 2)); L("RS485_B", (226.06, 170.18))

# ============================================================================= BLOCK F — enumeration
T("F  ENUMERATION   ENUM_IN_RAW = J_CHAIN_IN.5 and J_ESP.5;  ENUM_OUT_RAW = J_CHAIN_OUT.5", 167.64, 203.2)
passive_h("R12", "Device:R", 180.34, 213.36, "1k", R0603, props={"LCSC": "C21190"})
W((170.18, 213.36), P("R12", 1)); L("ENUM_IN_RAW", (170.18, 213.36), 180)
W(P("R12", 2), (195.58, 213.36)); L("ENUM_IN", (195.58, 213.36))
passive_v("R6", "Device:R", 190.5, 217.17, "10k", R0603, props={"LCSC": "C25804"})
g = pwr("GND", 190.5, 223.52); W(P("R6", 2), g)
passive_h("R11", "Device:R", 180.34, 231.14, "1k", R0603, props={"LCSC": "C21190"})
W((170.18, 231.14), P("R11", 1)); L("ENUM_OUT", (170.18, 231.14), 180)
W(P("R11", 2), (195.58, 231.14)); L("ENUM_OUT_RAW", (195.58, 231.14))

# ============================================================================= BLOCK G — servo
T("G  SERVO  (GND / +6V / SIG — confirm lead order, T4)", 20.32, 241.3)
sym("J5", "Connector_Generic:Conn_01x03", 30.48, 254, mirror=True, value="J_SERVO",
    fp="Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical", props={"LCSC": "C49257"}, ref_at=(30.48, 247.65), val_at=(30.48, 260.35))
g = pwr("GND", 38.1, 246.38, 180); W(P("J5", 1), (38.1, 251.46), g)
p6 = pwr("+6V", 43.18, 248.92); W(P("J5", 2), (43.18, 254), p6)
passive_h("R10", "Device:R", 49.53, 256.54, "100R", R0603, props={"LCSC": "C22775"})
W(P("J5", 3), P("R10", 1))
W(P("R10", 2), (58.42, 256.54)); L("SERVO_PWM", (58.42, 256.54))

# ============================================================================= BLOCK H — encoder
T("H  ENCODER  AS5600 breakout   FB1 + C11a/b filter at the connector; R1/R2 DNP unless breakout lacks pull-ups (T5)", 20.32, 261.62)
sym("J6", "Connector_Generic:Conn_01x05", 30.48, 289.56, mirror=True, value="J_ENC  AS5600 B5B-XH-A",
    fp="Connector_JST:JST_XH_B5B-XH-A_1x05_P2.50mm_Vertical", props={"LCSC": "C157991"},
    ref_at=(30.48, 280.67), val_at=(30.48, 298.45))
W(P("J6", 1), (38.1, 284.48), (38.1, 279.4), (78.74, 279.4))          # ENC_3V3 rail
passive_v("C11", "Device:C", 45.72, 275.59, "C11a 100nF X7R", C0603, props={"LCSC": "C14663"}, side="left")
passive_v("C18", "Device:C", 53.34, 275.59, "C11b 10uF", C0603, props={"LCSC": "C19702"})
W(P("C11", 1), (53.34, 271.78))
g = pwr("GND", 49.53, 269.24, 180); W((49.53, 271.78), g)
passive_v("R1", "Device:R", 60.96, 283.21, "4.7k DNP", R0603, props={"LCSC": "C23162"}, dnp=True)
passive_v("R2", "Device:R", 73.66, 283.21, "4.7k DNP", R0603, props={"LCSC": "C23162"}, dnp=True)
W(P("R1", 2), (60.96, 289.56)); L("ENC_SDA", (60.96, 289.56))
W(P("R2", 2), (73.66, 289.56)); L("ENC_SCL", (73.66, 289.56))
passive_h("FB1", "Device:FerriteBead", 82.55, 279.4, "600R@100MHz", R0603, props={"LCSC": "C1002"})
p3 = pwr("+3V3", 91.44, 276.86); W(P("FB1", 2), (91.44, 279.4), p3)
g = pwr("GND", 55.88, 281.94); W(P("J6", 2), (40.64, 287.02), (40.64, 281.94), g)
for pin, name in ((3, "ENC_SDA"), (4, "ENC_SCL"), (5, "ENC_DIR")):
    p = P("J6", pin); W(p, (38.1, p[1])); L(name, (38.1, p[1]))
T("ENC_3V3", 66.04, 278.13, 1.0, False)

# ============================================================================= BLOCK I — debug / LED / test points
T("I  DEBUG / LED / TEST POINTS", 154.94, 241.3)
sym("J7", "Connector_Generic:Conn_01x06", 167.64, 254, mirror=True, value="J_DBG  SWD+UART",
    fp="Connector_PinHeader_2.54mm:PinHeader_1x06_P2.54mm_Vertical", props={"LCSC": "C37208"}, ref_at=(167.64, 245.11), val_at=(167.64, 270.51))
for pin, name in ((1, "SWDIO"), (2, "SWCLK"), (3, "NRST"), (4, "DBG_TX"), (5, "DBG_RX")):
    p = P("J7", pin); W(p, (177.8, p[1])); L(name, (177.8, p[1]))
g = pwr("GND", 177.8, 264.16); W(P("J7", 6), (177.8, 261.62), g)
passive_h("R4", "Device:R", 212.09, 251.46, "1k", R0603, props={"LCSC": "C21190"})
W((203.2, 251.46), P("R4", 1)); L("LED", (203.2, 251.46), 180)
sym("D1", "Device:LED", 222.25, 251.46, 180, "LED red", "LED_SMD:LED_0603_1608Metric", props={"LCSC": "C2286"},
    ref_at=(222.25, 248.92), val_at=(222.25, 254))
W(P("R4", 2), P("D1", 2))
g = pwr("GND", 231.14, 254); W(P("D1", 1), (231.14, 251.46), g)
tps = (("TP1", 160.02, "+12V_LOCAL"), ("TP2", 172.72, "+6V"), ("TP3", 185.42, "+3V3"),
       ("TP4", 198.12, "RS485_A"), ("TP5", 210.82, "RS485_B"), ("TP6", 223.52, "SERVO_PWM"))
for ref, x, net in tps:
    sym(ref, "Connector:TestPoint", x, 284.48, 0, net, "TestPoint:TestPoint_Pad_D1.5mm",
        ref_at=(x, 278.13), hide_val=True)
    if net in ("+12V_LOCAL", "+6V", "+3V3"):
        q = pwr(net, x, 287.02, 180); W((x, 284.48), q)
    else:
        W((x, 284.48), (x, 289.56)); L(net, (x, 289.56))

# ============================================================================= names for otherwise auto-named nets
# (so the PCB, net classes and reviews see BUCK_LX etc. instead of Net-(U4-LX))
for name, ref, pin in (("BUCK_LX", "L1", 1), ("BUCK_BS", "C14", 1), ("BUCK_FB", "R8", 1),
                       ("BUCK_SS", "C15", 1), ("BUCK_VCC", "C16", 1), ("ENC_3V3", "FB1", 1),
                       ("SERVO_SIG", "R10", 1), ("Q1_GATE", "R5", 1), ("TERM_B", "R3", 2),
                       ("LED_A", "D1", 2)):
    L(name, P(ref, pin))

# ============================================================================= power flags
T("PWR_FLAG", 243.84, 231.14, 1.2, False)
for x, net in ((243.84, "+12V_CHAIN"), (256.54, "+12V_FUSED"), (269.24, "+12V_LOCAL"), (281.94, "+6V"), (294.64, "GND")):
    fl = flag(x, 238.76)
    q = pwr(net, x, 241.3, 0 if net == "GND" else 180)
    W(fl, q)

# ============================================================================= header note
T("M7SD Module Board v0.1  —  per DESIGN-4.md (review: analysis/DESIGN-2-ANALYSIS-1-CLAUDE-FABLE.md)", 20.32, 17.78, 2.0)
T("Single sheet. Power symbols = global rails; net labels are sheet-local. J_PSU / J_ESP ship unpopulated (head board only). Pin map per DESIGN-4 §7.1.", 20.32, 21.59, 1.2, False)

# ============================================================================= junctions (auto)
def on_segment(p, a, b):
    (x, y), (x1, y1), (x2, y2) = p, a, b
    if abs(x1 - x2) < 1e-6:       # vertical
        return abs(x - x1) < 1e-6 and min(y1, y2) + 1e-6 < y < max(y1, y2) - 1e-6
    if abs(y1 - y2) < 1e-6:       # horizontal
        return abs(y - y1) < 1e-6 and min(x1, x2) + 1e-6 < x < max(x1, x2) - 1e-6
    return False

def key(p): return (round(p[0], 2), round(p[1], 2))
ends = {}
for a, b in wires:
    for p in (a, b):
        ends[key(p)] = ends.get(key(p), 0) + 1
for (ref, pn), p in pinpos.items():
    ends[key(p)] = ends.get(key(p), 0) + 1
junctions = set()
for p, n in ends.items():
    interior = sum(1 for a, b in wires if on_segment(p, a, b))
    if n + interior >= 3 or (interior >= 1 and n >= 1):
        junctions.add(p)

# ============================================================================= emit
def prop(name, value, at, hide=False, justify=None, size=1.27, angle=0):
    j = f"\n\t\t\t\t(justify {justify})" if justify else ""
    h = "\n\t\t\t(hide yes)" if hide else ""
    return (f'\n\t\t(property "{name}" "{value}"\n\t\t\t(at {f(at[0])} {f(at[1])} {angle}){h}\n\t\t\t(show_name no)'
            f'\n\t\t\t(do_not_autoplace no)\n\t\t\t(effects\n\t\t\t\t(font\n\t\t\t\t\t(size {size} {size})\n\t\t\t\t){j}\n\t\t\t)\n\t\t)')

def emit_symbol(s):
    x, y = s["x"], s["y"]
    mirror = "\n\t\t(mirror y)" if s["mirror"] else ""
    ra = s["ref_at"] or (x, y - 2.54)
    va = s["val_at"] or (x, y + 2.54)
    out = (f'\n\t(symbol\n\t\t(lib_id "{s["lib"]}")\n\t\t(at {f(x)} {f(y)} {s["rot"]}){mirror}\n\t\t(unit 1)\n\t\t(body_style 1)'
           f'\n\t\t(exclude_from_sim no)\n\t\t(in_bom {"no" if s["lib"] == "Connector:TestPoint" else "yes"})\n\t\t(on_board yes)\n\t\t(in_pos_files yes)\n\t\t(dnp {"yes" if s["dnp"] else "no"})'
           f'\n\t\t(uuid "{sym_uuid(s["ref"])}")')
    ang = 90 if s["rot"] in (90, 270) else 0
    out += prop("Reference", s["ref"], ra, hide=s["hide_ref"], justify=s["justify"], angle=ang)
    out += prop("Value", s["value"], va, hide=s["hide_val"], justify=s["justify"], angle=ang)
    out += prop("Footprint", s["fp"], (x, y), hide=True)
    out += prop("Datasheet", "", (x, y), hide=True)
    for k, v in s["props"].items():
        out += prop(k, v, (x, y), hide=True)
    for pn in PINS[s["lib"]]:
        out += f'\n\t\t(pin "{pn}"\n\t\t\t(uuid "{uid()}")\n\t\t)'
    out += (f'\n\t\t(instances\n\t\t\t(project "{PROJECT}"\n\t\t\t\t(path "/{ROOT_UUID}"\n\t\t\t\t\t(reference "{s["ref"]}")'
            f'\n\t\t\t\t\t(unit 1)\n\t\t\t\t)\n\t\t\t)\n\t\t)\n\t)')
    return out

# lib_symbols: reuse the embedded block, add power symbols
old = io.open(SCH, encoding="utf-8").read()
libblk = block_at(old, old.find("\n\t(lib_symbols") + 2)
plib = io.open(POWER_LIB, encoding="utf-8").read()
extra = ""
have = set(re.findall(r'\n\t\t\(symbol "([^"]+)"', libblk))
def prefixed(blk, prefix, name):
    return blk.replace(f'(symbol "{name}"', f'(symbol "{prefix}:{name}"', 1)
for name in ("GND", "+3V3"):
    if f"power:{name}" not in have:
        extra += "\n\t\t" + prefixed(lib_symbol(plib, name), "power", name).replace("\n\t", "\n\t\t")
base12 = lib_symbol(plib, "+12V")
custom_lib = ""
for name in ("+6V", "+12V_CHAIN", "+12V_FUSED", "+12V_LOCAL"):
    blk = base12.replace("+12V", name)
    custom_lib += "\n\t" + blk
    if f"m7sd:{name}" not in have:
        extra += "\n\t\t" + prefixed(blk, "m7sd", name).replace("\n\t", "\n\t\t")
libblk = libblk[:-len("\n\t)")] + extra + "\n\t)" if libblk.endswith("\n\t)") else libblk[:-1] + extra + "\n\t)"

# append custom power symbols to m7sd.kicad_sym if missing
lib = io.open(LIB, encoding="utf-8").read()
if '(symbol "+6V"' not in lib:
    lib = lib.rstrip()
    assert lib.endswith(")")
    lib = lib[:-1] + custom_lib + "\n)\n"
    io.open(LIB, "w", encoding="utf-8").write(lib)

out = io.StringIO()
out.write('(kicad_sch\n\t(version 20260101)\n\t(generator "eeschema")\n\t(generator_version "10.0")\n')
out.write(f'\t(uuid "{ROOT_UUID}")\n\t(paper "User" 330 340)\n')
out.write('\t(title_block\n\t\t(title "M7SD Module Board v0.1")\n\t\t(date "2026-09-16")\n\t\t(rev "0.1")\n'
          '\t\t(company "Mechanical Seven Segment Display")\n\t\t(comment 1 "Per DESIGN-4.md; generated by gen_schematic.py")\n\t)\n')
out.write("\t" + libblk + "\n")
for p in sorted(junctions):
    out.write(f'\t(junction\n\t\t(at {f(p[0])} {f(p[1])})\n\t\t(diameter 0)\n\t\t(color 0 0 0 0)\n\t\t(uuid "{uid()}")\n\t)\n')
for p in ncs:
    out.write(f'\t(no_connect\n\t\t(at {f(p[0])} {f(p[1])})\n\t\t(uuid "{uid()}")\n\t)\n')
for a, b in wires:
    out.write(f'\t(wire\n\t\t(pts\n\t\t\t(xy {f(a[0])} {f(a[1])}) (xy {f(b[0])} {f(b[1])})\n\t\t)\n\t\t(stroke\n\t\t\t(width 0)\n\t\t\t(type default)\n\t\t)\n\t\t(uuid "{uid()}")\n\t)\n')
for txt, x, y, size, bold in texts:
    b = " bold" if bold else ""
    out.write(f'\t(text "{txt}"\n\t\t(exclude_from_sim no)\n\t\t(at {f(x)} {f(y)} 0)\n\t\t(effects\n\t\t\t(font\n\t\t\t\t(size {size} {size}){b}\n\t\t\t)\n\t\t\t(justify left bottom)\n\t\t)\n\t\t(uuid "{uid()}")\n\t)\n')
for name, p, rot in labels:
    j = "right bottom" if rot == 180 else "left bottom"
    out.write(f'\t(label "{name}"\n\t\t(at {f(p[0])} {f(p[1])} {rot})\n\t\t(effects\n\t\t\t(font\n\t\t\t\t(size 1.27 1.27)\n\t\t\t)\n\t\t\t(justify {j})\n\t\t)\n\t\t(uuid "{uid()}")\n\t)\n')
for s in symbols:
    out.write(emit_symbol(s) + "\n")
out.write('\t(sheet_instances\n\t\t(path "/"\n\t\t\t(page "1")\n\t\t)\n\t)\n\t(embedded_fonts no)\n)\n')
io.open(SCH, "w", encoding="utf-8").write(out.getvalue())
print(f"wrote {SCH}: {len(symbols)} symbols, {len(wires)} wires, {len(labels)} labels, {len(junctions)} junctions, {len(ncs)} NC")
