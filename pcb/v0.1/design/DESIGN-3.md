# PCB v0.1 — Design document, revision 3

**Board:** per-module servo driver for the Mechanical Seven Segment Display
**Status:** **schematic COMPLETE and verified (2026-09-16)**; board layout (Phase 3) not started.
See §12.6 for the exact stopping point. Gerbers gated by §12.1.
**Date:** 2026-09-16
**Target:** KiCad 10.0.5 via `kicad-mcp`; fabricated and assembled by JLCPCB.

**This document supersedes `DESIGN-2.md`.** It is DESIGN-2 with the datasheet-verified
findings of `analysis/DESIGN-2-ANALYSIS-1-CLAUDE-FABLE.md` folded in (§15.0 lists them).
DESIGN-2 is DESIGN-1's architecture plus the five-model review
(`analysis/DESIGN-1-ANALYSIS-1-AGG.md`); DESIGN-1 holds the full rationale, history and
rejected alternatives. Neither earlier document is edited — they are history.

What changed in revision 3, in one line each: the STM32 pin map had a **bonded-pad
collision** (PB3 and PB6 are the same TSSOP-20 pin) and is fixed; the SY8205 SO8E has
**no SVIN pin** and its real pinout is now recorded; EN-to-12 V is datasheet-confirmed
safe; three LCSC numbers corrected/filled; RE tied to DE; series protection on ENUM;
F1 moved upstream of Q1; Schottky in the ESP feed; and the chain is planned as
**fed from both ends** so 18 AWG VH cables pass the current gate (§9.1, D1 — proposed,
awaiting Drew's confirmation).

---

## 1. What this board is

One small PCB per digit module. A single off-board ESP32 holds the WiFi connection and
all application logic and drives a chain of these boards.

```
   12 V PSU ──┐
              ▼   ONE 5-pin VH connector per gap carries everything:
   ESP32 ───▶┌───────┐   12V · GND · A · B · ENUM
   (J_ESP,   │ MOD 1 │══════╤═══════╤═══════╤═══  ... ══╤══ 120Ω term
    5 wires) │ HEAD  │   ┌──┴──┐ ┌──┴──┐ ┌──┴──┐    ┌──┴──┐
             └┬─┬─┬──┘   │ MOD │ │ MOD │ │ MOD │    │ MOD │  ≥8, target 10
              │ │ └─ servo (3-pin, fed 5.90 V by THIS board's buck)
              │ └─── AS5600 breakout (5-wire cable)
              └───── nothing else. No tap wires, no external converter.

   Every board is identical. Only module 1 has the PSU + ESP32 leads fitted.
   Each board bucks 12 V → 5.90 V locally for its own servo (§6.2).
   J_ESP carries ENUM_HOST so the ESP can start enumeration (§5).
   ONE cable type: 9 identical 5-pin VH cables for a 10-module display.
```

Each module board owns:

- an **STM32G030F6P6** running the closed-loop CR-servo control locally (§7)
- a **private hardware-I²C bus to its own AS5600** — the whole reason the MCU exists
- **servo PWM generated directly** from a hardware timer — no PCA9685 anywhere
- a **GM3085E RS-485 transceiver** and an address it assigns itself by position (§5)
- a **12 V → 5.90 V synchronous buck** on the board, so every servo in the chain sees
  the same regulated voltage regardless of position (§6.2)
- **pass-through power copper**, so the chain needs no separate bus (§6.1)
- **a firmware stall watchdog** as the jam protection — not a fuse (§6.6, §11)

---

## 2. Settled decisions — do not re-litigate

Rationale in the cited DESIGN-1 sections; review provenance in the AGG file.

| Decision | Where argued | One-line consequence |
|---|---|---|
| Continuous-rotation servo; encoder mandatory | HANDOFF-3 §5 | no homing, no travel limit; AS5600 on the camshaft |
| 333 Hz servo frame rate | HANDOFF-3 §2 | timer must do ≥333 Hz at ~1 µs resolution (it does 0.0625 µs — §7) |
| All modules move simultaneously | PROTOTYPE-1 §8.1 | peak current is N× one module; power-on init may stagger, movement may not |
| **RS-485 half-duplex multi-drop bus** | DESIGN-1 §4 | broadcast "GO" is free; one dead module doesn't take the bus down; 256-node ceiling |
| **Chain auto-enumeration** for addressing | DESIGN-1 §5 | boards identical (F8); physical position IS the address; host learns module count |
| **12 V bus + per-module buck** | DESIGN-1 §6.45, confirmed by Drew | daisy-chained power becomes viable; commodity 12 V supply; regulated rail at every servo |
| **Buck output = 5.90 V** (was 6.00) | AGG M4 | tolerance band 5.76–6.05 V stays inside the servo's 4.8–6.0 V rating. The ESP is **not** fed from this rail directly — a Schottky (D3) drops it to ~5.6 V (§9.3), since 6.05 V is above the SuperMini LDO's 6.0 V recommended maximum. |
| **STM32G030F6P6** module MCU | DESIGN-1 §7, T1/T1b | 3.3 V logic proven on both servos; $3 ST-Link; TSSOP-20 probeable |
| **Stateless module; ESP32 owns all state**, tables keyed by 96-bit UID | DESIGN-1 §11.1 | tuning is bus data, never a reflash; module firmware is a small stable contract |
| **Cables between neighbours** for v0.1; backplane flagged for v0.2 | DESIGN-1 §8 | survives unknown pitch and WIP enclosure |
| **Rails grip the short (35 mm) edges** | mockup review, decided by Drew 2026-08-23 | long top edge free for user connectors; one chain connector per short edge (§8) |
| **Chain = a single 5-pin JST-VH per side** (`12V·GND·A·B·ENUM`), replacing the 6-pin + 4-pin XH pair | decided 2026-08-23 after JST eVH datasheet verification | one cable type, 9 cables per display, no power-into-data misplug, no staggered columns. **Revision 3: no pre-made 16 AWG VH cable exists on the market, so the plan is to feed 12 V from BOTH ends of the chain** (worst hop ≈ 3.6 A, inside VH's 7 A / 18 AWG rating) — `J_PSU` exists on every board, populate it on head **and tail**. Needs no board change. 18 AWG cables are commodity. XH pair remains the documented fallback. (D1, §9.1, §13.) |
| **E4 = firmware stall watchdog**, polyfuse demoted to short-circuit duty | AGG M8 | a stalled servo draws ~1.3 A at the buck input — below any sensible fuse hold; only firmware can see a jam |
| JLC populates everything except `J_PSU`/`J_ESP` | DESIGN-1 §9.2 | no fine-pitch hand-soldering, ever |
| Both servos (SPT5525LV-360 / SM-S4303R) remain viable; board sized for the SPT | DESIGN-1 §2.2 | 1.2 A rated / 2.5 A stall (vendor figures — T2 meters them) |

**Two standing safety rules** (DESIGN-1 §6.7, AGG M3): never feed 12 V into the Servo
pHAT's USB-C, and **never power the ESP32 from `J_ESP` while a USB cable is attached**
(the SuperMini ties VBUS straight to its 5V pin — it would back-feed the PC).

---

## 3. Requirements

### Functional

| # | Requirement |
|---|---|
| F1 | Drive one CR servo closed-loop against one AS5600 to a commanded digit 0–9. |
| F2 | Accept "go to digit N" from a host over a chained bus, addressed individually. |
| F3 | Report status (busy / arrived / **stalled**) and current encoder count back to the host. |
| F4 | Accept the 10-entry digit table and per-servo calibration from the host at boot; hold in RAM. **The module stores nothing.** |
| F5 | Allow the digit table to be captured/updated at runtime without reflashing. |
| F6 | All modules begin their move together, within a few ms (RS-485 broadcast). |
| F7 | Be bring-up-able standalone, with no host attached (debug UART REPL). |
| F8 | **Boards are physically identical** — no per-unit configuration at assembly. |

### Scale

| # | Requirement |
|---|---|
| S1 | ≥ 8 modules on one chain and one supply; target 10. |
| S2 | Expandable meaningfully past 8 without redesigning the board: ~15 modules on the 16 AWG VH chain single-fed, ~30 fed from both ends (§6.1); the tapped bus (DESIGN-1 §6.2) reaches ~70 if it ever matters. |
| S3 | No mux, no I²C on the chain; addressing consumes no shared address space. |
| S4 | Chain cable width constant regardless of module count. |

### Mechanical

| # | Requirement |
|---|---|
| M1 | **≤ 50 × 35 mm.** Smaller is an explicit goal; floorplan 2 shows 56 % utilisation at full size, so some shrink is plausible in layout. |
| M2 | Servo plugs in directly — standard 3-pin 2.54 mm female lead. |
| M3 | Encoder connects by a pluggable multi-wire cable to the AS5600 breakout. |
| M4 | 4 × M2 holes (⌀2.2 mm), centres 3.0 mm from both edges, one per corner, drawn as Edge.Cuts circles; ⌀4.4 mm keep-out. |
| M5 | **Slot-mounted: rails grip the two short (35 mm) edges** — 3 mm component keep-out along both. All cables exit upward. Boards are **directional** (ENUM), never intended to flip end-for-end. |

### Electrical / manufacturing

| # | Requirement |
|---|---|
| E1 | 2-layer board. |
| E2 | Every part orderable from JLCPCB with an LCSC number, SMD or THT (JLC assembles THT — proven in-repo). |
| E3 | Board arrives assembled apart from `J_PSU` and `J_ESP` (bare THT pads by choice). Nothing fine-pitch is ever hand-soldered. |
| E4 | **Jam protection in firmware**: stall watchdog cuts PWM and reports a fault (§11). Polyfuse `F1` covers short-circuits only. |
| E5 | Local bulk capacitance **on the +6 V servo rail**, where the current steps land (§6.5). |
| E6 | Test points on `+12V_LOCAL`, `+6V`, `+3V3`, `A`, `B`, `SERVO_PWM`. |

---

## 4. Inter-module bus — RS-485, practical spec

Selection rationale: DESIGN-1 §4 (vs I²C, UART ring, CAN, SPI). Verified by all five
reviewers. What capture needs to know:

| Item | Decision |
|---|---|
| Transceiver | **GM3085E** `C269864` — 3–5.5 V, 1 Mbps, 256 nodes (1/8 UL), SOP-8, half-duplex, **±8 kV ESD** (vendor figure; JLC's ±15 kV is the looser catalog claim) |
| Topology | `A`/`B` pass **straight through** every board (`J_CHAIN_IN` → `J_CHAIN_OUT`) with a short stub to the transceiver. One shared bus; every module hears every frame. |
| **A/B polarity — explicit** | `J_CHAIN_*.3` = **A** (GM3085E pin 6, non-inverting), `J_CHAIN_*.4` = **B** (pin 7, inverting). Mark A/B on the silkscreen; match the host end. Swapped A/B = dead bus. |
| Direction control | **Hardware `USART1_DE`** on **PB3** (§7 pin map) — asserts before the start bit, releases after the stop bit, programmable guard time. GPIO-DE is the documented fallback. |
| DE idle safety | **`R9` 100 kΩ pull-down on the DE net** — every MCU floats its pins in reset, and boot (when enumeration runs) is exactly when the bus must be quiet. |
| **RE (receiver enable)** | **Tied to the DE net** (GM3085E pin 2 ↔ pin 3). Idle = DE low / RE low = driver off, receiver on — R9 guarantees this state through reset. One MCU pin drives both. |
| Termination | 120 Ω at the **two physical ends only**: host side (§9.4) and last module's `JP_TERM` shunt. Silkscreen: `TERM — LAST MODULE ONLY`. |
| Fail-safe bias | Once, **on the host only** (§9.4). Never on modules — they'd parallel. |
| Baud | 115.2–250 kbps (transceiver good to 1 Mbps). HSI16 ±1 % is ample; if comms ever look marginal, drop baud before adding a crystal. |
| Protocol | Add a CRC. RS-485 is a clean differential wire, not a reliable message. |

The `ENUM` wire (pin 5 of the chain connector) is the one **non**-shared signal:
`ENUM_IN` is an MCU input, `ENUM_OUT` a separate MCU output, deliberately not connected
to each other.
A dead module therefore breaks *enumeration* downstream (a useful diagnostic) but never
the A/B bus itself.

---

## 5. Addressing — chain auto-enumeration

Each board has `ENUM_IN` and `ENUM_OUT`, wired neighbour-to-neighbour through pin 5 of
the chain connector. **The host starts the chain via `ENUM_HOST` — pin 5 of `J_ESP` — which ties
to the same net as `J_CHAIN_IN.5` (ENUM_IN)** on every board; on non-head boards `J_ESP`
is unpopulated, so the left neighbour drives that net instead. Boards stay identical.

1. At boot every module is unaddressed and holds `ENUM_OUT` inactive.
2. Host asserts `ENUM_HOST`, then broadcasts *"unaddressed module with ENUM_IN asserted:
   you are address N."*
3. Exactly one module qualifies. It takes N, reports its 96-bit UID, then asserts its
   own `ENUM_OUT`.
4. Repeat with N+1 until nobody answers — the host now knows the module count and has a
   UID→address map for pushing per-cam calibration tables (§11).

> **Why `ENUM_HOST` exists:** DESIGN-1's `J_ESP` was 1×4 with no ENUM line, so nothing
> could ever drive module 1's ENUM_IN and enumeration could never start — found by one
> reviewer of five (KIMI), verified. One extra pin on a hand-soldered connector fixes it.

**Timing to define during protocol work** (flagged by review): per-address response
timeout, retry count, and a whole-chain timeout so a broken ENUM wire reports "short
display" instead of hanging.

**Series protection (revision 3):** `R11` 1 kΩ in series with `ENUM_OUT` at
`J_CHAIN_OUT.5`, and `R12` 1 kΩ in series with `ENUM_IN` ahead of `R6`. When a
downstream board is plugged in with its 3.3 V not yet up, the upstream `ENUM_OUT` would
otherwise drive current into an unpowered STM32 through its clamp diode. ENUM is a
static level, so 1 kΩ costs nothing.

**Fallback** if enumeration eats bring-up time: hard-code addresses over the debug UART
per board. No board change — `J_DBG` is there anyway (F7).

---

## 6. Power

### 6.1 Distribution: 12 V daisy chain

Full arithmetic in DESIGN-1 §6.1–6.4 (verified independently by all five reviewers).
The load-bearing numbers at N=10, SPT servo, 30 mΩ/hop:

| | Value |
|---|---|
| Per-module bus current | 0.66 A (1.89× less than a 6 V bus) |
| First-hop current | 6.6 A steady on **one VH contact per rail** (10 A rated with 16 AWG — §9.1); worst realistic transient ≈ **7.2 A** (nine running + one stalled) |
| Total drop to last module | 1.09 V against a 5.00 V budget (buck needs ≥ ~7 V in) |
| Supply | 12 V @ ~7 A — a commodity brick |
| Pass-through copper | pour; 6.6 A needs ~4 mm at 1 oz if it were a trace |

Upgrade path that needs no board change: feed the PSU into **both ends** — halves the
worst hop (3.3 A steady), cuts the drop roughly 2–4× (the full ×4 only under ideal
symmetry), and takes the ceiling from ~15 modules (16 AWG single-feed) to ~30.

**Why one big contact instead of the old 3 paralleled XH pins:** JST's own VH datasheet
warns *"Do not branch in parallel current which exceeds the rated current — current
imbalance or other problems may occur."* The 3×3 A XH scheme was exactly that; a single
contact rated above the whole load eliminates the sharing problem the manufacturer
names. The cost: no graceful degradation — one bad contact drops everything downstream
at once (see §14).

**Caveat (review):** a *mid-chain* module plugged in backwards protects itself (Q1) but
propagates reverse polarity down the pass-through copper to everything downstream. That
is inherent to daisy-chained power; bring-up tests it deliberately (§12.6).

### 6.2 The buck: SY8205FCC, 12 V → 5.90 V

Every SY8205FCC figure was verified against the Silergy datasheet by four independent
reviewers — 4.5–30 V in, 5 A out, 70/40 mΩ, 500 kHz, V_REF 0.6 V ±1.5 %, θ_JA 30 °C/W
(SO8E; 36 °C/W is the DFN figure — the maths below uses 36, conservative), 160 °C
auto-recovery thermal shutdown, abs-max PVIN 33 V. Thermals: ~59 °C
junction at a sustained 2.5 A stall — no heatsink, no problem.

**Why 5.90 V, not 6.00 V (AGG M4):** V_REF ±1.5 % plus 1 % divider resistors stacks a
6.00 V target to ~6.15 V worst case — formally past the servo's 6.0 V rating and at the
ESP LDO's ceiling. At 5.90 V the band is ~5.76–6.05 V. Cost: ~1.7 % servo speed,
negligible per DESIGN-1 §2.3.

**The complete buck stage — every part named** (the review found DESIGN-1's BOM missing
parts the buck cannot run without):

| Ref | Part | Why it is not optional |
|---|---|---|
| U4 | SY8205FCC `C111875`, SOIC-8-EP — **SO8E pinout (datasheet-verified 2026-09-16): 1 BS · 2 LX · 3 EN · 4 SS · 5 FB · 6 VCC · 7,8 PVIN · exposed pad GND.** No SVIN, no PG on this package. | thermal vias under the pad (§12.5) |
| L1 | 6.8 µH, 6×6 mm shielded, **Isat ≥ 4 A** | the inductor, not the 5 A IC, is the stage's current ceiling; the earlier 3.3 A part had only ~12 % margin over the 2.95 A datasheet requirement at stall. Record DCR (cheap parts run 30–60 mΩ). |
| C7–C8 | 22 µF X5R 1210 ×2, **35 V** | input bank. 35 V because the TVS clamps to 29.2 V worst case — transiently past a 25 V part's rating. |
| C9–C10 | **47 µF 16 V 1206 ×2** | datasheet requires ≥47 µF at the output; 2×22 µF/10 V derated to ~half that under 6 V DC bias. A servo is a fast-stepping load — this is loop stability, not garnish. |
| **C_BS** | 100 nF, BS→LX | bootstrap — **the high-side gate driver has no supply without it; the buck never switches** |
| **EN** | tie to `+12V_LOCAL` (pin 3) | ~1.2 V rising threshold — **unconnected, the buck never starts and the board arrives dead.** EN abs-max is 33 V (same row as PVIN/LX/BS), so the direct tie is in spec — verified against the Silergy datasheet. |
| **C_VCC** | 1 µF on VCC (pin 6) to GND | internal 3.3 V LDO for the gate drivers; abs-max 4 V — **connect nothing else to it.** (Revision 2's `C_SVIN` deleted: the SO8E has no SVIN pin.) |
| C7 placement | one of C7/C8 within a few mm of pins 7–8 | datasheet requires ≥10 µF ceramic right at PVIN |
| C_SS | 100 nF on SS | Tss ≈ 6 ms — ten modules ramp gently instead of slamming the supply |
| R7 / R8 | **88.7 kΩ / 10.0 kΩ**, 1 % | Vout = 0.6 × (1 + R7/R8) = **5.90 V** |
| C_FF | 100 pF across R7 | optional feed-forward for transient response (datasheet option) |

### 6.3 Input protection (local branch only)

```
J_CHAIN_IN.1 ──┬──────────── copper ──────────▶ J_CHAIN_OUT.1    (+12V_CHAIN)
J_CHAIN_IN.2 ──┼──────────── copper ──────────▶ J_CHAIN_OUT.2    (GND)
               │
               └─▶ F1 ─▶ Q1 (AO3401A) ──┬───────────▶ +12V_LOCAL
                             │ DZ1 10 V  ├─ D2 SMAJ18A — SHUNT to GND
                             │ R5 100 k  └─▶ buck (§6.2)
```

- **`+12V_CHAIN` and `+12V_LOCAL` are different nets — the single most important detail
  in the schematic.** Series parts in the pass-through would carry 6.6 A instead of
  0.66 A (all five reviewers confirmed this callout).
- **F1 is upstream of Q1** (revision 3): chain tap → F1 → Q1 source. With F1 downstream,
  a short on `+12V_LOCAL` would pull several amps through the 4 A FET for the seconds a
  polyfuse takes to trip. Same parts, safer order; R5/DZ1 unaffected.
- **Q1** AO3401A: source → F1 (from `+12V_CHAIN`), drain → `+12V_LOCAL`, gate → GND via R5.
  **DZ1 (10 V Zener) clamps gate–source — cathode at the source side** — mandatory:
  V_GS abs-max is ±12 V and the bus is 12 V nominal, 13.2 V on a generous supply.
- **D2 is a SHUNT clamp** — cathode to `+12V_LOCAL`, anode to GND, downstream of Q1.
  (DESIGN-1's ASCII drew it in-line; captured literally as a series part it would block
  all current — two reviewers caught it.) 29.2 V worst-case clamp vs the SY8205's 33 V
  abs-max: 3.8 V of headroom. Do not substitute a 16/18 V buck.
- **F1** polyfuse: short-circuit protection only (see §6.6). Size well above the ~1.4 A
  stall-input current so it never nuisance-trips.

### 6.4 Logic rail

HT7333-class LDO `C19272223`, fed from **+6 V** (135 mW) never from 12 V.
`C19272223` is the **Minos HT7333, 20 V in / 300 mA** per the JLC record (checked
2026-09-16) — DESIGN-2's die caveat is withdrawn. AMS1117-3.3 `C18723569` is the drop-in
fallback. 1 µF ceramic on both input and output (`C12`, `C13`).

### 6.5 Bulk capacitance

**C1 ≈ 220 µF electrolytic on the +6 V rail** — the servo rail is where the current
steps land; the buck's input bank plus the TVS covers the 12 V side. (DESIGN-1 put
470–1000 µF on the 12 V input with an inverted rationale — electrolytics are the
ms-scale reservoir, MLCCs the µs-scale.) Confirm can height against the slot clearance.

### 6.6 Jam protection — why it is firmware (E4)

Trace a jammed servo: it stalls at 2.5 A on the **6 V side** = 15 W, so the buck input
draws only ~1.3 A at 12 V — **below** any sensible polyfuse hold. The buck's 5 A limit
never trips (2.5 A load) and its thermal shutdown never engages (59 °C). **A sustained
jam cooks the servo indefinitely and no hardware trips.** Two reviewers found this
independently; the constant-power behavior of the buck is precisely what defeats an
input-side fuse.

The module MCU already watches the encoder, so E4 is a **stall watchdog** (§11):
encoder static while commanded to move for >N ms → PWM to neutral, latch and report the
fault (F3). Zero parts. Hardware current sensing was considered and rejected as
redundant with the encoder.

### 6.7 The AS5600 / buck-noise risk — stated honestly

DESIGN-1 justified this mitigation with an ams "Class B EMC certification for operation
near switching regulators." **Three independent datasheet reads found no such
certification** — the datasheet requires 100 nF at VDD, the 10 µF is for OTP programming
only, and the only EMC language is one generic sentence. The mitigation stands on **our
own engineering judgment, with T3 as the only evidence** (§12.1 — promoted to a hard
gate):

- 100 nF + 10 µF at the sensor VDD (`C11a/b`, specs in §12.5 Block H)
- ferrite bead or RC filter on the encoder supply **at the board connector** — the cable
  is an antenna, so filter where it leaves the board, not only at the sensor
- buck cluster and `J_ENC` at **opposite diagonal corners** (the mockup already does
  this — ~32 mm separation, the most a 50×35 board offers)
- tight switching hot loop, routed first (§12.5)

---

## 7. Module MCU — STM32G030F6P6

Selection rationale and the full field survey: DESIGN-1 §7 (T1/T1b closed the 3.3 V
question on the bench; both servos passed). Corrected facts from review: the G030 has
**two** I²C (DESIGN-1's "fact-check" claiming one was itself wrong), and the job uses
**~14 of 17 GPIO**, not ~11 — it fits with 3 spare, but capture should know the real
number.

### 7.1 Pin map — datasheet-verified against the TSSOP-20 bonded pads (2026-09-16)

**The TSSOP-20 has only 17 GPIO pads and several are multi-bonded** (DS12991):

| TSSOP-20 pin | Bonded port pins |
|---|---|
| 1 | **PB7 / PB8** |
| 2 | **PB9 / PC14-OSC32_IN** |
| 3 | PC15-OSC32_OUT |
| 15 | PB0 / PB1 / PB2 / PA8 |
| 16 / 17 | PA11 [PA9] / PA12 [PA10] (SYSCFG remap) |
| 19 | PA15 / PA14-BOOT0 |
| 20 | **PB3 / PB4 / PB5 / PB6** |

DESIGN-2's candidate map put `USART1_DE` on PB3 and I2C1 on PB6/PB7 — **PB3 and PB6 are
the same pin**, and PB7/PB8 are another single pin, so "PB6/PB7 or PB8/PB9" were never
interchangeable. Corrected map (every AF checked in the DS12991 AF tables):

| Function | Pad | Signal | Note |
|---|---|---|---|
| RS-485 TX / RX | 16 / 17 | **PA9_R / PA10_R** (USART1, AF1) | firmware must set `SYSCFG_CFGR1.PA11_RMP/PA12_RMP` **before** USART1 init |
| RS-485 DE (+RE) | 20 | **PB3** (USART1_RTS_DE, AF4) | R9 pull-down; drives DE and RE together (§4) |
| Encoder SCL / SDA | 1 / 2 | **PB8 / PB9** (I2C1, AF6) | distinct pads; never PB6/PB7 |
| Servo PWM | 13 | **PA6** (TIM3_CH1, AF1) | 16 MHz tick → 0.0625 µs; 48 048 ticks per 333 Hz frame |
| Debug TX / RX | 9 / 10 | **PA2 / PA3** (USART2, AF1) | `J_DBG` REPL (F7) |
| SWDIO / SWCLK | 18 / 19 | **PA13 / PA14** | reserved, never reassign |
| ENUM_IN | 7 | PA0 | input, R12 series + R6 pull-down |
| ENUM_OUT | 8 | PA1 | output, R11 series |
| Encoder DIR | 11 | PA4 | driven low at boot |
| Status LED | 12 | PA5 | |
| Spare | 3, 14, 15 | PC15, PA7, PB0-quad | 3 spare, as DESIGN-2 counted |

Alternative that also checks out if CubeMX objects: RS-485 on USART2 (PA2/PA3, DE =
**PA1 AF1**), debug on USART1 **PB6/PB7** (AF0, pins 20/1), encoder on **I2C2 =
PA11/PA12** (AF6, pins 16/17, no remap). CubeMX still confirms the final map before
firmware; the schematic is drawn to the table above.

### 7.2 Package gotchas

1. **PA13/PA14 are SWD.** Remapping them bricks reprogramming. Leave them alone.
2. **Pin remap pads** (PA11/PA9, PA12/PA10) — CubeMX shows this correctly; a datasheet
   skim does not.
3. **BOOT0 shares the PA14/SWCLK pin.** Default option bytes (`nBOOT_SEL = 1`) ignore it
   at reset — that is why no strap appears on the schematic, and why the option bytes
   must never be changed to honour BOOT0.
4. **The ROM bootloader cannot drive RS-485 DE** (full-duplex UART only), so field
   updates are ST-Link on `J_DBG` for v0.1; a custom bootloader is a later option.

---

## 8. Mechanical

| | Decision |
|---|---|
| Envelope | **≤ 50 × 35 mm**; floorplan 2 shows 56 % utilisation at full size — shrink in layout if routing allows |
| Mounting | 4 × M2, ⌀2.2 mm Edge.Cuts circles, centres 3.0 mm from both edges, ⌀4.4 mm keep-out |
| Slot | **rails grip the two short (35 mm) edges**, 3 mm keep-out each — DECIDED 2026-08-23. Long top edge is free for user connectors. |
| Cables | all connectors vertical; every cable exits upward, clear of the rails |
| Directionality | boards are **not** end-for-end reversible — ENUM makes IN and OUT different |

### 8.1 Chain-connector placement — one 5-pin VH per side

**One connector per short edge** (JST eVH datasheet dimensions, verified 2026-08-23):
the B5P-VH header body is **19.74 × 10.5 mm**, and the mating VHR-5N housing is the
same 19.74 mm length — **no plug overhang**, unlike XH. Centered in the 24.6 mm span
between corner-hole keep-outs it clears by **2.4 mm per end**. The staggered-column
scheme that the XH pair required is gone entirely.

Board consequences:
- Column depth 10.5 mm per side (vs the XH pair's ~14.2 mm of columns + gap) — the
  middle band **gains ~7 mm of routing width**.
- Board stays at ≤50 × 35 with **no growth**; ~40 mm connector edges remain the escape
  hatch if routing gets tight.
- Both headers in the **same rotational orientation**, pin 1 marked — the cable is
  symmetric and identical everywhere.

Floorplan anchors (see `design-2-layout-mockup.html`, the placement reference): buck
cluster bottom-center/right, `J_ENC` + filter top-left (**~32 mm diagonal separation**,
§6.7); `J_SERVO`/`J_DBG` on the free top edge; `J_ESP` vertical mid-left in the area the
old data column vacated; `J_PSU` at true screw-terminal courtyard (10.2 × 7.6 mm)
bottom-center; C1 bottom-right.

**History:** DESIGN-2's first revision used a 6-pin + 4-pin XH pair in staggered columns
(itself the fix for DESIGN-1's connectors-don't-fit finding). Replaced same-day by the
single VH after Drew's suggestion survived datasheet verification — see §9.1 for the
cable gauge gate and §15 for the changelog.

---

## 9. Connectors, cables, and the host

### 9.1 Connector table

| Ref | Function | Type | Pinout / notes |
|---|---|---|---|
| `J_CHAIN_IN` / `J_CHAIN_OUT` | **the whole chain** — power + data | **5-pin JST-VH (3.96 mm) vertical, B5P-VH** | `1 = 12V · 2 = GND · 3 = A · 4 = B · 5 = ENUM`. Pins 1–4 pass through; `ENUM` does not (§4, §5). A/B silkscreened. Same rotational orientation on both, pin 1 marked. 10 A/contact with 16 AWG (JST eVH). |
| `J_PSU` | 12 V PSU entry — head board only | 5.08 mm 2-pos screw-terminal **footprint** | bare THT pads, not populated by JLC; pads generous enough for 18 AWG direct |
| `J_ESP` | ESP32 — head board only | **1×5** 2.54 mm | `ESP_5V · GND · A · B · ENUM_HOST`. **Pin 1 is `+6V` through Schottky `D3` (SS14, `C2480`)** → ~5.6 V, inside the SuperMini LDO window (§9.3). Pin 5 ties to the ENUM_IN net (§5). Bare THT pads; placed vertically mid-left per floorplan 2 (§8.1). |
| `J_SERVO` | servo | 1×3 2.54 mm male | Futaba order GND / +5.9 V / SIG — **confirm against the actual servo lead before capture (T4)**; 100 Ω series on SIG |
| `J_ENC` | encoder | 1×5 JST-XH **vertical, B5B-XH-A `C157991`** (DESIGN-2's `C263757` is the right-angle S5B) | `3.3V · GND · SDA · SCL · DIR`. C11 filter adjacent (§12.5-H). Cable ≤20 cm, I²C 400 kHz. |
| `J_DBG` | bring-up + programming | **1×6** 2.54 mm | **SWDIO · SWCLK · NRST · TX · RX · GND** — NRST included for connect-under-reset (DESIGN-1 had a 5-pin header and NRST homeless) |
| `JP_TERM` | RS-485 termination | 2-pin + shunt | 120 Ω in series with the shunt; `TERM — LAST MODULE ONLY` |

**Chain cables — ONE type for the whole display** (9 identical cables at N=10):
pre-made **5-pin JST-VH female-female, 15 cm**, symmetric, keyed.

> ### D1 (revision 3): feed from both ends, 18 AWG cables — proposed 2026-09-16, awaiting Drew
> A search on 2026-09-16 found **no pre-made 5-pin VH female-female cable at 16 AWG**;
> every listing is 18–22 AWG (SVH-21T contacts). Rather than hunt or crimp, **feed 12 V
> into both `J_PSU`s — head board and tail board.** Worst hop drops from 6.6/7.2 A to
> ~3.3/3.6 A, inside JST's 7 A rating for 18 AWG. No board change: `J_PSU` is on
> `+12V_CHAIN` on every board and is simply populated on two of them. Cost is one more
> hand-soldered screw terminal and a second PSU lead. The original gate is kept below
> for the record.
>
> ### ⚠ Original hard gate (DESIGN-2, verified against JST eVH, 2026-08-23)
> JST publishes exactly two current ratings, each tied to a wire gauge:
> **10 A only with AWG #16** (standard header) and **7 A only with AWG #18** (shrouded
> header). **20/22 AWG has no published rating at all.** Our first hop is 6.6 A steady
> and ≈7.2 A with one servo stalled — which *exceeds* the 7 A/18 AWG point. Therefore:
> the pre-made cable must be **16 AWG, which means SVH-41T-P1.1 contacts** (the common
> SVH-21T contact only accepts 22–18 AWG — check the listing's contact/gauge spec, not
> just the housing). 18 AWG is acceptable only if T2 measures the servos meaningfully
> below vendor spec, or with both-ends feeding (3.6 A worst hop). **If no ≥16 AWG
> pre-made cable can be sourced, fall back to the 6-pin + 4-pin XH staggered-column
> scheme** (summarized in §8.1's history note and §15 item 8; XH cable details in
> DESIGN-1 §9.3, stagger geometry in the AGG's M2 resolution).

**Other cables** (unchanged): encoder = 5-pin JST-XH (2.50 mm) pigtail cut in half for
the breakout end; ESP = the `J_ESP` harness (§9.3). No crimping anywhere. IDC ribbon
stays rejected on current.

### 9.2 What JLC populates

Everything except `J_PSU` and `J_ESP`, which ship as bare THT pads and are hand-soldered
on the head board only — JLC assembles every board in an order identically, so
head-only parts must ship bare. A board without them is a fully functional non-head
module.

### 9.3 The host side of the bus — now owned by this section

The ESP32-C3 SuperMini has no RS-485 hardware; the review found the host-side parts
mentioned in DESIGN-1 but owned by no BOM. For v0.1 this is jumper-wired, no soldering:

| Item | Part | Note |
|---|---|---|
| Transceiver | ready-made **3.3 V RS-485 breakout (MAX3485-class)** with pin headers, or a second GM3085E | ⚠ the common blue MAX485 modules are **5 V** parts — use a 3.3 V one |
| Wiring | ESP TX → DI, RX → RO, one GPIO → DE+RE | bit-banged DE is fine at the host, which always initiates |
| Fail-safe bias | ~560–680 Ω: A → 3.3 V, B → GND | once, **here only** — never on modules |
| Termination | 120 Ω across A/B at the host end | the other end is the last module's `JP_TERM` |
| `ENUM_HOST` | one ESP GPIO → `J_ESP.5` | starts enumeration (§5) |
| ESP power | `J_ESP.1` = `+6V` **through Schottky D3** → ~5.6 V → ESP `5V` pin | LDO window is ~3.3–6.0 V (ME6211-class, abs-max ≈6.5 V); the raw 5.76–6.05 V band tops out **above** 6.0 V, hence D3. D3 also stops USB VBUS back-feeding the head board's servo rail — but **not** the SuperMini's own LDO input, so the rule stands: **12 V destroys it. Never power via `J_ESP` with USB attached** — unplug first or use a data-only cable. Verify the fitted regulator; some clones ship 250 mA parts weak for WiFi peaks. |

A tiny host carrier PCB is a v0.2 option, not a v0.1 requirement.

---

## 10. BOM

> **KiCad reference designators** (KiCad requires refs to end in a digit; the design names
> below are carried in each part's Value field): J_CHAIN_IN = **J1**, J_CHAIN_OUT = **J2**,
> J_PSU = **J3**, J_ESP = **J4**, J_SERVO = **J5**, J_ENC = **J6**, J_DBG = **J7**,
> JP_TERM = **JP1**, C_BS = **C14**, C_SS = **C15**, C_VCC = **C16**, C_FF = **C17**,
> C11a = **C11**, C11b = **C18**. Schematic is generated by `module-board/gen_schematic.py`.


$3 setup per unique Extended part; ~$3 parts per board, of which ~$0.85 is the buck
stage. Prices/stock are the 2026-08-23 snapshot — re-verify at order.

| Ref | Part | LCSC | Type |
|---|---|---|---|
| U1 | **STM32G030F6P6TR**, TSSOP-20 | `C529330` | Extended |
| U2 | **GM3085E** RS-485, SOP-8 | `C269864` | Extended |
| U3 | **HT7333** (Minos, 20 V / 300 mA) LDO 3.3 V, SOT-89 | `C19272223` | Extended |
| U4 | **SY8205FCC** buck, SOIC-8-EP | `C111875` | Extended |
| L1 | 6.8 µH 6×6 shielded — **FNR6045S6R8MT: 3.3 A rated / 4.3 A Isat / 40 mΩ** (meets Isat ≥ 4 A with 8 % margin; 810 in stock — substitute any ≥4 A-Isat 6.8 µH, 7×7 acceptable) | `C168072` | Extended |
| Q1 | **AO3401A** P-FET, reverse-polarity ideal diode | `C15127` | Basic |
| DZ1 | 10 V Zener SOD-123 — Q1 gate clamp, **mandatory**, orientation per §6.3 | TBD | Extended |
| D2 | **SMAJ18A** TVS — **shunt** clamp on `+12V_LOCAL` | `C571369` | Extended |
| D1 | status LED 0603 + R4 1 k | TBD / `C21190` | Ext / Basic |
| **D3** | **SS14** Schottky, SMA — `+6V` → `J_ESP.1` (§9.3) | `C2480` | Basic |
| F1 | polyfuse — short-circuit duty only (§6.6), hold well above 1.4 A | TBD | Extended |
| C7–C8 | 22 µF **35 V** X5R 1210 ×2 — buck input | TBD | Extended |
| C9–C10 | **47 µF 16 V 1206 ×2** — buck output | TBD | Extended |
| **C_BS** | 100 nF — bootstrap BS→LX | `C14663` | Basic |
| **C_VCC** | 1 µF 0603 — SY8205 VCC (pin 6) to GND. No C_SVIN: SO8E has no SVIN pin. | `C15849` | Basic |
| C12 / C13 | 1 µF 0603 — LDO in / out | `C15849` | Basic |
| C_SS | 100 nF — soft-start, ~6 ms | `C14663` | Basic |
| C_FF | 100 pF across R7 — optional | TBD | Basic |
| C1 | ~220 µF electrolytic on **+6 V** (§6.5) | TBD | Extended |
| C2–C5 | 100 nF 0603 decoupling | `C14663` | Basic |
| C6 | 10 µF 0603 | `C19702` | Basic |
| C11a/b | 100 nF (X7R ≥16 V) + 10 µF (X5R ≥10 V) at `J_ENC`, within ~5 mm | `C14663`/`C19702` | Basic |
| FB1 | ferrite bead (or RC) on the encoder 3.3 V at the connector (§6.7) — values informed by **T3** | TBD | Basic |
| R1–R2 | 4.7 k I²C pull-ups — fit footprints, populate only if the breakout lacks them (T5) | `C23162` | Basic |
| R3 | 120 Ω termination (behind `JP_TERM`) | TBD | Basic |
| R5 | 100 k — Q1 gate | `C25804` | Basic |
| R6 | 10 k — ENUM_IN pull-down | `C25804` | Basic |
| R7 / R8 | **88.7 k / 10.0 k** 1 % — sets 5.90 V | TBD | Basic |
| **R9** | 100 k — DE/RE-net pull-down (§4) | `C25804` | Basic |
| **R11 / R12** | 1 k — series on ENUM_OUT / ENUM_IN (§5) | `C21190` | Basic |
| R10 | 100 Ω series on servo SIG | TBD | Basic |
| `J_CHAIN_IN/OUT` | **JST B5P-VH(LF)(SN)** 5-pin 3.96 mm vertical THT ×2 (19.74 × 10.5 mm, 10 A) — the whole chain (§9.1) | `C160318` (`C495699` = same in glass-filled PBT) | Extended |
| `J_ENC` | **JST B5B-XH-A** 1×5 2.5 mm **vertical** | `C157991` | Extended |
| `JP_TERM`, TP1–TP6 | 2-pin 2.54 mm header + shunt; six test points (E6) | generic | Basic / — |
| Other connectors | per §9.1 (confirm all TBD parts are vertical + PCBA-stocked) | — | — |

> **EN is a wire, not a part** — tied to `+12V_LOCAL` (§6.2). It is listed here so it
> cannot be forgotten: unconnected EN = dead board.

> Thinnest stock was L1's class at 810 units; any ≥4 A-Isat 6.8 µH in 6×6 substitutes.

---

## 11. Firmware split

**ESP32 (off-board):** WiFi, NTP/MQTT, decides the number, enumerates the chain
(`ENUM_HOST` + broadcast protocol, §5), pushes per-UID digit tables and tuning at boot,
broadcasts "GO". Owns **all** persistent state; keep it backed up off-device.

**Module MCU** — the `servo-cr.ino` loop ported, plus:

| Concern | Implementation |
|---|---|
| AS5600 | hardware I²C (I2C1, §7.1); bit-bang stays as fallback |
| Servo PWM | TIM3 compare register; µs core unchanged |
| RS-485 | USART1 + hardware DE, frame handling, CRC |
| Enumeration | state machine per §5 |
| **Stall watchdog (E4)** | encoder static while commanded to move for >N ms → PWM to neutral, latch + report fault. The only jam protection that can work (§6.6). |
| REPL | USART2 on `J_DBG` — standalone bring-up and the address-hard-coding fallback (F7) |
| Persistent state | **none** — everything pushed from the host at boot, keyed by the 96-bit UID |

Every tunable is a bus-settable parameter, never a compiled constant. Carry forward the
known tuning as *host-pushed defaults*: SPT @ 333 Hz — `m135 M250 t10`; SM-S4303R @
200 Hz — `m100 M250 t10`; `minDrive` never transfers between servos; `n` scatters ±15 µs
run-to-run; `k` is unusable on this cam (detent) — gate nothing on it.

---

## 12. Implementation plan

### 12.1 Gate check before money or Gerbers

| Gate | When |
|---|---|
| **Pin map** — §7.1 is now datasheet-verified against the bonded pads; CubeMX confirms before firmware | schematic is drawn to §7.1 |
| **D1 — both-ends feed confirmed by Drew** (else: the 16 AWG cable hunt or the XH fallback) | before Gerbers; the board is identical either way |
| **T2 — servo current, metered** through a real digit change | before buying cable/PSU and locking F1; also underwrites the inductor margin |
| **T3 — buck noise vs AS5600** (bench buck module next to the encoder while a servo runs) | **before finalizing FB1/C11 values, and always before Gerbers.** Promoted: with no vendor EMC certification (§6.7), T3 is the only evidence. |
| **T4 — servo lead order** confirmed against the actual servo | before capture locks `J_SERVO` pin order |
| **T5 — breakout pull-up rail** pulls to supplied 3.3 V | before deciding R1/R2 population |
| ST-Link ordered | with the boards — nothing flashes without it |
| STEP export vs enclosure CAD; rail depth confirmed (3 mm assumed) | before ordering |
| Part rotations in JLC's PCBA preview | before paying — the most common assembly error |

### 12.2 Phases

Work in `pcb/v0.1/module-board/` via `kicad-mcp`. **Project name:
`m7sd-module-v0.1`** (`.kicad_pro/.kicad_sch/.kicad_pcb`); schematic sheet title
"M7SD Module Board v0.1". Tool names reconciled against the installed server 2026-09-16.

**Phase 1 — skeleton:** project, schematic, JLC part DB; resolve every BOM TBD,
recording stock.

**Phase 3 — board setup:** JLC 2-layer rules (0.2 mm track/clearance, 0.3/0.6 via,
0.3 mm to edge); outline 45×30 → grow only if needed; 4 × M2 Edge.Cuts holes.

**Phase 4 — placement:** mockup floorplan (§8.1) — the two `J_CHAIN` connectors first,
user connectors on the top edge, buck cluster bottom-center/right, `J_ENC` + C11 + FB1
top-left, U1/U2 between; enforce
the short-edge keep-outs. **Routing:** buck hot loop first and tight; A/B as a pair away
from SW/L1; encoder lines away from the buck; GND pour both layers + stitching; 12 V
chain pour; thermal vias (≥3×3) under U4's pad; bottom-side backplane landing pads
(free v0.2 hedge). Trace widths per DESIGN-1 §12.7 table.

**Phase 5 — outputs:** T3 must be done; Gerbers/drill/BOM/CPL in JLC schema; STEP vs
enclosure; silkscreen audit (pin 1 + `12V` marking on both `J_CHAIN`, A/B, TERM,
`J_PSU` polarity, R1/R2 note); order 5.

### 12.3 Phase 2 — schematic blocks (capture in this order, ERC each)

- **A — input & protection:** §6.3 exactly. Nets `+12V_CHAIN` ≠ `+12V_LOCAL`; **F1 then
  Q1**; D2 shunt; DZ1 orientation; `J_PSU` on `+12V_CHAIN`.
- **B — buck:** §6.2's full parts table, including C_BS, EN tie, C_VCC (SO8E pinout
  1 BS · 2 LX · 3 EN · 4 SS · 5 FB · 6 VCC · 7,8 PVIN · pad GND), 47 µF outputs,
  88.7 k/10 k divider, C_SS 100 nF.
- **C — logic rail:** U3 from `+6V`, never from 12 V; C12/C13. **D3 Schottky `+6V` →
  `ESP_5V`** for `J_ESP.1`.
- **D — MCU:** decoupling per pin + 10 µF; SWD reserved; NRST → 100 nF + `J_DBG`;
  BOOT0 note per §7.2; pins per the CubeMX-locked map.
- **E — RS-485:** A/B polarity + silkscreen per §4; **DE and RE tied**, driven by PB3 +
  **R9 pull-down**; R3+`JP_TERM`; **no bias resistors on the module**.
- **F — enumeration:** `J_CHAIN_IN.5` **and `J_ESP.5` (same net)** → **R12 1 k** →
  `ENUM_IN` (PA0) with R6 pull-down; `ENUM_OUT` (PA1) → **R11 1 k** → `J_CHAIN_OUT.5`;
  the two never connect to each other.
- **G — servo:** GND / +6V / SIG (order per T4), R10 series.
- **H — encoder:** `J_ENC` + C11a/b specs + FB1 at the connector; R1/R2 footprints
  (DNP); SCL/SDA = **PB8/PB9**; DIR GPIO driven low at boot.
- **I — debug/indicator:** `J_DBG` 1×6 per §9.1; D1+R4; test points (E6).

### 12.4 Bring-up order (Phase 6)

30. Power only: `+12V_LOCAL`, then **+6 V rail = 5.90 ± 0.06 V**, then `+3V3`; U4
    temperature under dummy load.
31. Reverse-polarity: head board backwards (Q1 blocks) **and a mid-chain backwards
    insertion** — know the downstream failure mode before it happens in the case (§6.1).
32. Blink over SWD.
33. AS5600 over I²C — **AGC ≈ 128 expected**; a big difference means supply filtering
    is wrong (this is T3's in-situ confirmation).
34. Servo PWM open loop (reproduce T1's probe), then closed loop with §11 defaults.
35. **Stall watchdog test:** hold the cam, command a move, confirm PWM cuts and the
    fault reports (E4 acceptance test).
36. Two modules on RS-485 — enumeration from `ENUM_HOST`, then broadcast GO.
37. Full chain; measure far-end droop against §6.1.

---

### 12.6 Progress log

**2026-09-16 (end of day) - where things stand**
- `module-board/m7sd-module-v0.1.kicad_sch` is a fully wired single sheet, ERC clean
  (0 errors; 1 cosmetic lib-cache warning on U2's MAX3485 symbol). PDF beside it.
- Netlist exported with kicad-cli matches `module-board/expected-nets.json` exactly (39 nets).
- **The schematic is generated** by `module-board/gen_schematic.py`. To change it, edit the
  script and re-run `python gen_schematic.py`, then `python netcheck` equivalent (kicad-cli
  netlist vs expected-nets.json). Hand edits in KiCad will be overwritten by the next run;
  if you switch to editing in KiCad, retire the script.
- Project-local library `module-board/m7sd.kicad_sym` holds SY8205FCC (SO8E), HT7333
  (SOT-89) and the four power symbols (+6V, +12V_CHAIN, +12V_FUSED, +12V_LOCAL).
- KiCad refdes map (J1..J7, JP1, C14..C18) is at the top of §10.
- Known cosmetic nits, not fixed: DZ1 label overlaps its body; R7 / C17 value texts touch;
  §H title crowds J5's value text.
- BOM parts still without an LCSC number: F1, C1, R3, R7, R8, R10, FB1, D1.
- **Next:** Phase 3 (board outline 45x30 grow-to-50x35, JLC 2-layer rules, 4 x M2 holes),
  then Phase 4 placement per `design-2-layout-mockup.html`. The schematic does not change
  with layout.
- **Still Drew's call:** D1 (feed 12 V from both ends so 18 AWG VH cables pass the gate).

## 13. Open questions

| # | Question | Blocks | Who |
|---|---|---|---|
| 1 | Enclosure rail **depth** (3 mm assumed; edges are decided) | final `J_CHAIN` connector positions | enclosure CAD |
| 2 | Module pitch — affects cable length purchase only (15 cm suits ~70 mm) | cable order | enclosure CAD |
| 3 | T2 / T3 / T4 / T5 bench results | per §12.1 | bench |
| 4 | Which servo ships (both viable; board sized for SPT) | nothing on this board | Drew, eventually |
| 5 | `C19272223` die identity (HT7333 vs -1) | BOM lock only | order time |
| 6 | Enumeration protocol timeouts (§5) | firmware, not the board | protocol work |
| 7 | **D1 — both-ends feed** (replaces the 16 AWG cable hunt; §9.1) | Gerbers / cable order only — board identical either way | Drew |

## 14. Risks

| Risk | Severity | Mitigation |
|---|---|---|
| Buck switching noise corrupts AS5600 readings | **high — top risk, no vendor safety net** (§6.7) | design mitigations + **T3 before Gerbers** + AGC check at bring-up step 33 |
| One bad chain contact kills everything downstream | medium — **sharpened by the single-VH-contact scheme** (no graceful degradation), offset by VH's positive-locking housing, box leaf-spring contact, and eliminating the parallel-sharing imbalance JST warns about | 16 AWG cable gate (§9.1); tapped bus (DESIGN-1 §6.2) is the escape hatch |
| Hot-plug ringing kills a regulator | medium | 30 V buck + SMAJ18A + 35 V input caps; never substitute a 16/18 V part |
| Mid-chain reverse insertion damages downstream modules | medium | keyed connectors make it unlikely; tested deliberately at step 31 |
| Auto-enumeration eats bring-up time | medium | hard-coded addresses over `J_DBG`; no board change |
| Routing density on 2 layers at ≤50×35 | medium — effort, not correctness | full envelope available; 40 mm growth is the escape hatch |
| Servo current above vendor spec | low-medium | T2; the 5 A buck + ≥4 A inductor absorb error |
| 12 V into the pHAT / USB + `J_ESP` together | **destructive** | standing rules in §2 |
| Firmware port outruns the board schedule | low | boards are cheap; the port is the real schedule |

---

## 15. Changelog

### 15.0 DESIGN-3 — what changed from DESIGN-2 (source: `analysis/DESIGN-2-ANALYSIS-1-CLAUDE-FABLE.md`)

**Would not have wired as drawn:**
1. **Pin map** (F1): PB3 and PB6 are one TSSOP-20 pad, PB7/PB8 another. I2C1 moved to
   **PB8/PB9**; full bonded-pad table and a verified alternative recorded in §7.1.
2. **SY8205 SO8E pinout** (F2): no SVIN pin — `C_SVIN` deleted; pinout recorded;
   EN-to-12 V confirmed in spec (33 V abs-max); θ_JA corrected to 30 °C/W.

**Parts:**
3. `J_ENC` `C263757` was right-angle → **`C157991`** vertical (F3).
4. `J_CHAIN` filled: **`C160318`** B5P-VH (F4). L1 `C168072` confirmed 4.3 A Isat (F5).
5. HT7333 die caveat withdrawn — the listing is Minos 20 V / 300 mA (F6).
6. **RE tied to DE** — previously unspecified (F7).

**Protection:**
7. **R11/R12 1 kΩ** series on ENUM_OUT/ENUM_IN (P1).
8. **F1 moved upstream of Q1** (P2).
9. **D3 SS14 Schottky** in the `J_ESP.1` feed — 6.05 V worst case was above the
   SuperMini LDO window, contrary to DESIGN-2 §2's claim (P3).

**Plan:**
10. **D1 — feed from both ends** proposed; 16 AWG pre-made VH cables do not exist. Not
    yet confirmed by Drew (§9.1, §13).
11. Schematic capture started in `module-board/m7sd-module-v0.1` (§12.2). 2 oz copper
    noted as optional for layout (P4).

### 15.1 DESIGN-2 — what changed from DESIGN-1, and why

Every change traces to `analysis/DESIGN-1-ANALYSIS-1-AGG.md` (M/m numbers) or the
2026-08-23 mockup review. DESIGN-1 remains the record of the original reasoning.

**Functional / would-not-have-worked:**
1. `J_ESP` 1×4 → **1×5 with `ENUM_HOST`**; enumeration previously could not start (M1).
2. Buck support parts added — **C_BS bootstrap, EN tie, C_VCC/C_SVIN** (M6); output caps
   2×22 µF/10 V → **2×47 µF/16 V** (M7). As drawn before, the buck never switched.
3. **E4 reimplemented as a firmware stall watchdog** — the polyfuse physically cannot
   trip on a jam (M8).
4. **Host-side RS-485 hardware specified** (§9.3) — previously owned by nothing (M10).

**Would-have-damaged-hardware:**
5. ESP32 power rules corrected — 5V-pin window is 3.3–6 V, **12 V destroys it**, USB
   back-feed rule added (M3).
6. Buck retargeted **6.00 → 5.90 V** — the tolerance band exceeded the servo's rating
   and the ESP LDO's ceiling (M4).
7. TVS captured as a **shunt** (DESIGN-1's diagram read as series = dead board) (m1);
   DZ1 orientation stated (m3); input caps to 35 V (m8).

**Layout-blocking:**
8. **Rails grip the short edges** (decided) and chain connectors moved to **staggered
   columns** — real XH bodies (17.4/12.4 mm) never fit DESIGN-1's single-edge plan (M2);
   board stays ≤50×35, no growth needed.
   **Superseded same-day (Drew's proposal, JST-datasheet-verified): the XH pair is
   replaced by a single 5-pin VH per side** (`12V·GND·A·B·ENUM`) — one cable type,
   9 cables per display, no misplug class, no stagger, ~7 mm more mid-board routing
   width, and it retires JST's own warning against parallel-branched contacts. Gated on
   sourcing a 16 AWG (SVH-41T) pre-made cable; XH pair is the fallback (§8.1, §9.1).

**Honesty / correctness of claims:**
9. AS5600 "Class B EMC certification" removed — it does not exist; T3 promoted to a
   hard gate (M5).
10. Inductor is the true current ceiling — spec raised to **Isat ≥ 4 A** (M11).
11. Pin plan corrected: **two** I²C on the G030 (the doc's own "fact-check" was wrong),
    ~14/17 pins used, PA9/PA10 conflict resolved via named candidate map, DE = PB3,
    BOOT0 = PA14 documented; CubeMX promoted to the first act of capture (M9, m6, m9, m16).
12. Minor corrections batch: GM3085E ESD ±8 kV vendor figure (m11); HT7333 die variants
    (m10); XH pitch 2.50 mm (m12); bulk-cap rationale un-inverted and C1 moved to +6 V
    (m13); "both-ends feed quarters the drop" softened to 2–4× (m14); mid-chain
    reverse-insertion caveat + bring-up test (m15); A/B polarity made explicit (m2);
    DE-net pull-down R9 added (m4); `J_DBG` grown to 1×6 with NRST (m5); C11 specs and
    encoder-cable limits stated (m7, m19); boards documented as directional — the
    mockup's "end-for-end" claim was wrong.

## 16. References

- `DESIGN-2.md` — previous revision (superseded by this document; never edited)
- `analysis/DESIGN-2-ANALYSIS-1-CLAUDE-FABLE.md` — the datasheet-verified review behind §15.0
- `DESIGN-1.md` — full rationale, alternatives, history
- `analysis/DESIGN-1-ANALYSIS-1-AGG.md` — aggregated five-model review; M/m numbering
- `analysis/DESIGN-1-ANALYSIS-1-{DEEPSEEK-V4-PRO, GLM-5_2, DEEPSEEK-V4-FLASH, QWEN3_5, KIMI-K3}.md`
- `design-2-layout-mockup.html` — **the placement reference** (single-VH floorplan, §8.1)
- `design-1-layout-mockup.html` — historical only (undersized XH dims, superseded claims)
- **JST eVH datasheet** — VH ratings (10 A @ AWG16 / 7 A @ AWG18), contacts
  (SVH-21T = 22–18 AWG, SVH-41T = 20–16 AWG), B5P-VH dimensions, parallel-branch warning:
  <https://www.jst-mfg.com/product/pdf/eng/eVH.pdf>
- SY8205FCC datasheet (Silergy) — SO8E pin table and abs-max verified 2026-09-16
- DS12991 (STM32G030) — TSSOP-20 bonded pads and AF tables verified 2026-09-16
- AS5600 datasheet (ams/Infineon)
- `temp/pcb/adamgmakes/` — 45-module ATtiny1616 + RS-485 precedent
- `temp/firmware/servo-cr/src/servo-cr.ino` — the control loop to port
