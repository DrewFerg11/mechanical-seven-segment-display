# PCB v0.1 — Design document, revision 2

**Board:** per-module servo driver for the Mechanical Seven Segment Display
**Status:** ready for schematic capture, gated only by the checklist in §12.1.
**Date:** 2026-08-23
**Target:** KiCad 10.0.5 via `kicad-mcp`; fabricated and assembled by JLCPCB.

**This document supersedes `DESIGN-1.md`.** It is DESIGN-1's architecture with every
finding from the five-model review (`analysis/DESIGN-1-ANALYSIS-1-*.md`, aggregated in
`analysis/DESIGN-1-ANALYSIS-1-AGG.md`) and the layout-mockup review
(`design-1-layout-mockup.html`) folded in as decisions, not corrections. The full
rationale, history, and rejected alternatives live in DESIGN-1 — this document states
the current design and links back rather than re-arguing. §15 is the changelog.

The review verdict, for the record: **five independent AI reviewers unanimously ratified
the architecture** — no reviewer proposed an architectural change — and found 11 major
plus ~20 minor defects, all fixable on paper. All are fixed here.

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
| **Buck output = 5.90 V** (was 6.00) | AGG M4 | tolerance band 5.76–6.05 V stays inside the servo's 4.8–6.0 V rating and the ESP LDO's window |
| **STM32G030F6P6** module MCU | DESIGN-1 §7, T1/T1b | 3.3 V logic proven on both servos; $3 ST-Link; TSSOP-20 probeable |
| **Stateless module; ESP32 owns all state**, tables keyed by 96-bit UID | DESIGN-1 §11.1 | tuning is bus data, never a reflash; module firmware is a small stable contract |
| **Cables between neighbours** for v0.1; backplane flagged for v0.2 | DESIGN-1 §8 | survives unknown pitch and WIP enclosure |
| **Rails grip the short (35 mm) edges** | mockup review, decided by Drew 2026-08-23 | long top edge free for user connectors; one chain connector per short edge (§8) |
| **Chain = a single 5-pin JST-VH per side** (`12V·GND·A·B·ENUM`), replacing the 6-pin + 4-pin XH pair | decided 2026-08-23 after JST eVH datasheet verification | one cable type, 9 cables per display, no power-into-data misplug, no staggered columns. **Hard gate: the pre-made cable must be 16 AWG (SVH-41T contacts); 18 AWG only if T2 under-runs vendor spec** (§9.1, §12.1). XH pair remains the documented fallback. |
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
reviewers — 4.5–30 V in, 5 A out, 70/40 mΩ, 500 kHz, V_REF 0.6 V ±1.5 %, θ_JA 36 °C/W
(SO8E), 160 °C auto-recovery thermal shutdown, abs-max PVIN 33 V. Thermals: ~59 °C
junction at a sustained 2.5 A stall — no heatsink, no problem.

**Why 5.90 V, not 6.00 V (AGG M4):** V_REF ±1.5 % plus 1 % divider resistors stacks a
6.00 V target to ~6.15 V worst case — formally past the servo's 6.0 V rating and at the
ESP LDO's ceiling. At 5.90 V the band is ~5.76–6.05 V. Cost: ~1.7 % servo speed,
negligible per DESIGN-1 §2.3.

**The complete buck stage — every part named** (the review found DESIGN-1's BOM missing
parts the buck cannot run without):

| Ref | Part | Why it is not optional |
|---|---|---|
| U4 | SY8205FCC `C111875`, SOIC-8-EP | thermal vias under the pad (§12.5) |
| L1 | 6.8 µH, 6×6 mm shielded, **Isat ≥ 4 A** | the inductor, not the 5 A IC, is the stage's current ceiling; the earlier 3.3 A part had only ~12 % margin over the 2.95 A datasheet requirement at stall. Record DCR (cheap parts run 30–60 mΩ). |
| C7–C8 | 22 µF X5R 1210 ×2, **35 V** | input bank. 35 V because the TVS clamps to 29.2 V worst case — transiently past a 25 V part's rating. |
| C9–C10 | **47 µF 16 V 1206 ×2** | datasheet requires ≥47 µF at the output; 2×22 µF/10 V derated to ~half that under 6 V DC bias. A servo is a fast-stepping load — this is loop stability, not garnish. |
| **C_BS** | 100 nF, BS→LX | bootstrap — **the high-side gate driver has no supply without it; the buck never switches** |
| **EN** | tie to `+12V_LOCAL` | ~1.2 V rising threshold — **unconnected, the buck never starts and the board arrives dead** |
| **C_VCC / C_SVIN** | 1 µF each, **as bonded on the SO8E package** | verify the actual 8-pin pinout during capture — the DFN reference design has more pins than the SO8E; add what the package actually exposes, don't copy blindly |
| C_SS | 100 nF on SS | Tss ≈ 6 ms — ten modules ramp gently instead of slamming the supply |
| R7 / R8 | **88.7 kΩ / 10.0 kΩ**, 1 % | Vout = 0.6 × (1 + R7/R8) = **5.90 V** |
| C_FF | 100 pF across R7 | optional feed-forward for transient response (datasheet option) |

### 6.3 Input protection (local branch only)

```
J_CHAIN_IN.1 ──┬──────────── copper ──────────▶ J_CHAIN_OUT.1    (+12V_CHAIN)
J_CHAIN_IN.2 ──┼──────────── copper ──────────▶ J_CHAIN_OUT.2    (GND)
               │
               └─▶ Q1 (AO3401A) ─▶ F1 ──┬───────────▶ +12V_LOCAL
                        │ DZ1 10 V      ├─ D2 SMAJ18A — SHUNT to GND
                        │ R5 100 k      └─▶ buck (§6.2)
```

- **`+12V_CHAIN` and `+12V_LOCAL` are different nets — the single most important detail
  in the schematic.** Series parts in the pass-through would carry 6.6 A instead of
  0.66 A (all five reviewers confirmed this callout).
- **Q1** AO3401A: source → `+12V_CHAIN`, drain → `+12V_LOCAL`, gate → GND via R5.
  **DZ1 (10 V Zener) clamps gate–source — cathode at the source side** — mandatory:
  V_GS abs-max is ±12 V and the bus is 12 V nominal, 13.2 V on a generous supply.
- **D2 is a SHUNT clamp** — cathode to `+12V_LOCAL`, anode to GND, downstream of F1.
  (DESIGN-1's ASCII drew it in-line; captured literally as a series part it would block
  all current — two reviewers caught it.) 29.2 V worst-case clamp vs the SY8205's 33 V
  abs-max: 3.8 V of headroom. Do not substitute a 16/18 V buck.
- **F1** polyfuse: short-circuit protection only (see §6.6). Size well above the ~1.4 A
  stall-input current so it never nuisance-trips.

### 6.4 Logic rail

HT7333-class LDO `C19272223`, fed from **+6 V** (135 mW) never from 12 V.
**Die caveat (review):** genuine HT7333 = 12 V in / 250 mA; HT7333-1 = 30 V / 250 mA —
DESIGN-1's "20 V / 300 mA" matched neither. Either die is fine from 5.9 V; confirm which
one `C19272223` actually is at BOM lock. AMS1117-3.3 `C18723569` is the drop-in fallback.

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

### 7.1 Candidate pin map — lock in CubeMX as the FIRST act of schematic capture

USART1 and I2C1 both default to PA9/PA10 — assigned naively they collide. And on
TSSOP-20, PA9/PA10 exist only as **remaps onto the PA11/PA12 pads**, which consumes
PA12 — the default USART1_DE. Hence:

| Function | Pin (candidate) | Note |
|---|---|---|
| USART1 TX / RX (RS-485) | **PA9_R / PA10_R** | remap onto the PA11/PA12 pads |
| USART1_DE | **PB3 (AF4)** | the surviving DE home once the remap eats PA12 |
| I2C1 SCL / SDA (encoder) | **PB6 / PB7** (or PB8/PB9) | never leave on the PA9/PA10 default |
| Servo PWM | **TIM3_CH1 = PA6** | 16 MHz tick → 0.0625 µs; 48 048 ticks per 333 Hz frame |
| USART2 TX / RX (debug) | **PA2 / PA3** | `J_DBG` REPL (F7) |
| SWD | **PA13 / PA14 — reserved** | never reassign |
| ENUM_IN, ENUM_OUT, LED, encoder DIR | from PA0/PA1/PA4/PA5 + spares | |

Several pads on this package are multi-bonded; **CubeMX is the referee** — validate,
then record the final map here before drawing the schematic. If hardware DE truly has no
home, fall back deliberately to GPIO-DE (§4).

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
| `J_ESP` | ESP32 — head board only | **1×5** 2.54 mm | `5.9V · GND · A · B · ENUM_HOST`. Pin 5 ties to the ENUM_IN net (§5). Bare THT pads; placed vertically mid-left per floorplan 2 (§8.1). |
| `J_SERVO` | servo | 1×3 2.54 mm male | Futaba order GND / +5.9 V / SIG — **confirm against the actual servo lead before capture (T4)**; 100 Ω series on SIG |
| `J_ENC` | encoder | 1×5 JST-XH vertical | `3.3V · GND · SDA · SCL · DIR`. C11 filter adjacent (§12.5-H). Cable ≤20 cm, I²C 400 kHz. |
| `J_DBG` | bring-up + programming | **1×6** 2.54 mm | **SWDIO · SWCLK · NRST · TX · RX · GND** — NRST included for connect-under-reset (DESIGN-1 had a 5-pin header and NRST homeless) |
| `JP_TERM` | RS-485 termination | 2-pin + shunt | 120 Ω in series with the shunt; `TERM — LAST MODULE ONLY` |

**Chain cables — ONE type for the whole display** (9 identical cables at N=10):
pre-made **5-pin JST-VH female-female, 15 cm**, symmetric, keyed.

> ### ⚠ HARD GATE before committing the footprint (verified against JST eVH, 2026-08-23)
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
| ESP power | `J_ESP.1` = 5.9 V from the head board's buck → ESP `5V` pin | window is ~3.3–6 V (ME6211-class LDO, abs-max ≈6.5 V). **12 V destroys it. Never power via `J_ESP` with USB attached** (VBUS ties to the 5V pin) — unplug first or use a data-only cable. Verify the fitted regulator; some clones ship 250 mA parts weak for WiFi peaks. |

A tiny host carrier PCB is a v0.2 option, not a v0.1 requirement.

---

## 10. BOM

$3 setup per unique Extended part; ~$3 parts per board, of which ~$0.85 is the buck
stage. Prices/stock are the 2026-08-23 snapshot — re-verify at order.

| Ref | Part | LCSC | Type |
|---|---|---|---|
| U1 | **STM32G030F6P6TR**, TSSOP-20 | `C529330` | Extended |
| U2 | **GM3085E** RS-485, SOP-8 | `C269864` | Extended |
| U3 | **HT7333-class** LDO 3.3 V, SOT-89 — confirm die (12 V vs 30 V variant), §6.4 | `C19272223` | Extended |
| U4 | **SY8205FCC** buck, SOIC-8-EP | `C111875` | Extended |
| L1 | 6.8 µH 6×6 shielded, **Isat ≥ 4 A**, DCR recorded | `C168072`-class substitute | Extended |
| Q1 | **AO3401A** P-FET, reverse-polarity ideal diode | `C15127` | Basic |
| DZ1 | 10 V Zener SOD-123 — Q1 gate clamp, **mandatory**, orientation per §6.3 | TBD | Extended |
| D2 | **SMAJ18A** TVS — **shunt** clamp on `+12V_LOCAL` | `C571369` | Extended |
| D1 | status LED 0603 + R4 1 k | TBD / `C21190` | Ext / Basic |
| F1 | polyfuse — short-circuit duty only (§6.6), hold well above 1.4 A | TBD | Extended |
| C7–C8 | 22 µF **35 V** X5R 1210 ×2 — buck input | TBD | Extended |
| C9–C10 | **47 µF 16 V 1206 ×2** — buck output | TBD | Extended |
| **C_BS** | 100 nF — bootstrap BS→LX | `C14663` | Basic |
| **C_VCC / C_SVIN** | 1 µF — as bonded on SO8E, verify pinout | TBD | Basic |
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
| **R9** | 100 k — DE-net pull-down (§4) | `C25804` | Basic |
| R10 | 100 Ω series on servo SIG | TBD | Basic |
| `J_CHAIN_IN/OUT` | **B5P-VH** 5-pin 3.96 mm vertical THT ×2 (19.74 × 10.5 mm) — the whole chain (§9.1) | TBD (generic VH plentiful on LCSC) | Extended |
| Other connectors | per §9.1 (`J_ENC` = `C263757`-class vertical; confirm all TBD parts are vertical + PCBA-stocked) | — | — |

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
| **CubeMX pin map validated and recorded in §7.1** | first act of schematic capture — the one item that can force a schematic-level change |
| **5-pin VH cable at 16 AWG (SVH-41T contacts) confirmed buyable pre-made** | before committing the `J_CHAIN` footprint — the §9.1 hard gate. No cable → fall back to the XH pair. |
| **T2 — servo current, metered** through a real digit change | before buying cable/PSU and locking F1; also underwrites the inductor margin |
| **T3 — buck noise vs AS5600** (bench buck module next to the encoder while a servo runs) | **before finalizing FB1/C11 values, and always before Gerbers.** Promoted: with no vendor EMC certification (§6.7), T3 is the only evidence. |
| **T4 — servo lead order** confirmed against the actual servo | before capture locks `J_SERVO` pin order |
| **T5 — breakout pull-up rail** pulls to supplied 3.3 V | before deciding R1/R2 population |
| ST-Link ordered | with the boards — nothing flashes without it |
| STEP export vs enclosure CAD; rail depth confirmed (3 mm assumed) | before ordering |
| Part rotations in JLC's PCBA preview | before paying — the most common assembly error |

### 12.2 Phases

Work in `pcb/v0.1/module-board/` via `kicad-mcp` (reconcile tool names against the
installed server first — flagged by review).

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

- **A — input & protection:** §6.3 exactly. Nets `+12V_CHAIN` ≠ `+12V_LOCAL`; D2 shunt;
  DZ1 orientation; `J_PSU` on `+12V_CHAIN`.
- **B — buck:** §6.2's full parts table, including C_BS, EN tie, C_VCC/C_SVIN
  per-SO8E, 47 µF outputs, 88.7 k/10 k divider, C_SS 100 nF.
- **C — logic rail:** U3 from `+6V`, never from 12 V.
- **D — MCU:** decoupling per pin + 10 µF; SWD reserved; NRST → 100 nF + `J_DBG`;
  BOOT0 note per §7.2; pins per the CubeMX-locked map.
- **E — RS-485:** A/B polarity + silkscreen per §4; DE = PB3 + **R9 pull-down**;
  R3+`JP_TERM`; **no bias resistors on the module**.
- **F — enumeration:** `ENUM_IN` ← `J_CHAIN_IN.5` **and `J_ESP.5` (same net)** + R6
  pull-down; `ENUM_OUT` → `J_CHAIN_OUT.5`; the two never connect to each other.
- **G — servo:** GND / +6V / SIG (order per T4), R10 series.
- **H — encoder:** `J_ENC` + C11a/b specs + FB1 at the connector; R1/R2 footprints;
  DIR GPIO driven low at boot.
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

## 13. Open questions

| # | Question | Blocks | Who |
|---|---|---|---|
| 1 | Enclosure rail **depth** (3 mm assumed; edges are decided) | final `J_CHAIN` connector positions | enclosure CAD |
| 2 | Module pitch — affects cable length purchase only (15 cm suits ~70 mm) | cable order | enclosure CAD |
| 3 | T2 / T3 / T4 / T5 bench results | per §12.1 | bench |
| 4 | Which servo ships (both viable; board sized for SPT) | nothing on this board | Drew, eventually |
| 5 | `C19272223` die identity (HT7333 vs -1) | BOM lock only | order time |
| 6 | Enumeration protocol timeouts (§5) | firmware, not the board | protocol work |
| 7 | **16 AWG pre-made 5-pin VH cable sourced** (§9.1 hard gate) | `J_CHAIN` footprint commit | shopping, before capture ends |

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

## 15. Changelog — what DESIGN-2 changed from DESIGN-1, and why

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

- `DESIGN-1.md` — full rationale, alternatives, history (superseded by this document)
- `analysis/DESIGN-1-ANALYSIS-1-AGG.md` — aggregated five-model review; M/m numbering
- `analysis/DESIGN-1-ANALYSIS-1-{DEEPSEEK-V4-PRO, GLM-5_2, DEEPSEEK-V4-FLASH, QWEN3_5, KIMI-K3}.md`
- `design-2-layout-mockup.html` — **the placement reference** (single-VH floorplan, §8.1)
- `design-1-layout-mockup.html` — historical only (undersized XH dims, superseded claims)
- **JST eVH datasheet** — VH ratings (10 A @ AWG16 / 7 A @ AWG18), contacts
  (SVH-21T = 22–18 AWG, SVH-41T = 20–16 AWG), B5P-VH dimensions, parallel-branch warning:
  <https://www.jst-mfg.com/product/pdf/eng/eVH.pdf>
- SY8205FCC datasheet (Silergy); AS5600 datasheet (ams/Infineon); DS12991 (STM32G030)
- `temp/pcb/adamgmakes/` — 45-module ATtiny1616 + RS-485 precedent
- `temp/firmware/servo-cr/src/servo-cr.ino` — the control loop to port
