# PCB v0.1 — Design document, revision 4

**Board:** per-module servo driver for the Mechanical Seven Segment Display
**Status:** **schematic verified; board laid out, routed, DRC-clean and verified by `verify.py` (16/16 checks, including an independent audit suite) on 2026-09-30.**
Fabrication files are generated in `module-board/fab/`, but **ordering is still gated by
§12.1** (T2/T3/T4/T5, enclosure STEP check, JLC rotation preview) and by the questions in
§13. See §12.6 for the exact stopping point.
**Date:** 2026-09-30 (revision 4b)
**Target:** KiCad 10.0.5; fabricated and assembled by JLCPCB.
**Layout of `pcb/v0.1/`:**
- `design/`: this document, DESIGN-1..3, the layout mockups and `analysis/`.
- `module-board/`: the KiCad project and `fab/` (the release package).
- `module-board/scripts/`: every generator and check script, including `audit/`.
- Paths written as `module-board/...` are relative to `pcb/v0.1/`.

**This document supersedes `DESIGN-3.md`.** It is DESIGN-3 plus the first layout pass
(Phase 3–5) and the schematic defects that pass found. DESIGN-3, DESIGN-2 and DESIGN-1 are
history and are not edited.

What changed in revision 4, in one line each (full list in §15.-1):

- **Two schematic defects fixed that would have killed or endangered the board:**
  - The HT7333 symbol had **VIN and VOUT swapped**. The Minos datasheet gives 1 GND,
    2 VIN (tab), 3 VOUT.
  - **Q1 was drawn backwards** (source on the input side). Its body diode would have
    passed a reversed supply straight to the board.
- **Two wrong LCSC numbers fixed:**
  - `C25804` is 10 kΩ, not 100 kΩ: R5/R9 are now `C25803`.
  - `C25744` is an 0402: R6 is now `C25804`.
- **Every BOM part now has an LCSC number.**
- **Board is 50 × 45 mm, not 50 × 35.** It went to 40 mm first, using §8.1's pre-approved
  escape hatch (the 35 mm board was about 85 % courtyard-full). Then, at Drew's request, it
  grew 5 mm more for room (revision 4b, §18).
- **Chain connectors have pin 1 (+12 V) at the bottom.** The 12 V pass-through runs as a
  back-layer band along that row, with a dedicated power zone below it.
- **D1 (both-ends feed) is no longer needed for the cable gate.** JST makes pre-crimped
  16 AWG VH leads (`ASVHSVH16K152`), and 5 of them in 2 VHR-5N housings make a 16 AWG
  chain cable with no crimping (§9.1).
- **D3 is now B5819W / SOD-123 (`C8598`, Basic).** It does the same job as the SS14 in
  half the area.
- **J_PSU and J_ESP stay unpopulated** (DESIGN-3's choice, confirmed by Drew on 2026-09-29).
  Only the head board needs them, and Drew hand-solders the few THT pins. Both now have LCSC
  numbers in case that ever changes.

Revision 4b (2026-09-29/30), full list in §15.-2:

- **Board grown to 50 × 45** (5 mm inserted below the top connector strip).
- **ENUM_OUT moved from PA1 (pin 8) to PA7 (pin 14)**, so its trace no longer crosses the board.
  Firmware must use PA7.
- **R7 is 86.6 kΩ (`C23121`)**, not 88.7 kΩ. The buck gives 5.80 V nominal and 5.61–5.99 V worst
  case, inside the servo's 6.0 V rating. 88.7 kΩ gave 5.73–6.12 V.
- **The +3V3 B.Cu backbone moved up to y 10.6**, into the new strip, which freed the back layer
  for routing.
- **U4's 6 exposed-pad vias were restored** after a script bug had deleted them. `fabcheck.py`
  now guards them.
- **Silkscreen reworked:** no label on a pad, part, via or other label. The board name
  "7SegmentDisplay-v0.1 / by DrewFerg" is on both sides.
- **Verification:** `verify.py` runs ERC, DRC with schematic parity, the netlist checks, the
  silk and JLC fab-rule checks, BOM vs JLC's catalog, and an independent audit suite.
- **The Appendix is generated from the finished files**: board setup, every part's position,
  the full netlist, all hand-routed copper and all silkscreen text. It is the rebuild reference.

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
              │ │ └─ servo (3-pin, fed 5.80 V by THIS board's buck)
              │ └─── AS5600 breakout (5-wire cable)
              └───── nothing else. No tap wires, no external converter.

   Every board is identical. Only module 1 has the PSU + ESP32 leads fitted.
   Each board bucks 12 V → 5.80 V locally for its own servo (§6.2).
   J_ESP carries ENUM_HOST so the ESP can start enumeration (§5).
   ONE cable type: 9 identical 5-pin VH cables for a 10-module display.
   Board: 50 x 45 mm; chain pin 1 (+12V) at the BOTTOM of both J_CHAIN connectors.
```

Each module board owns:

- an **STM32G030F6P6** running the closed-loop CR-servo control locally (§7)
- a **private hardware-I²C bus to its own AS5600** — the whole reason the MCU exists
- **servo PWM generated directly** from a hardware timer — no PCA9685 anywhere
- a **GM3085E RS-485 transceiver** and an address it assigns itself by position (§5)
- a **12 V → 5.80 V synchronous buck** on the board, so every servo in the chain sees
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
| **Buck output = 5.80 V** (was 6.00, then 5.90) | AGG M4, §19.5 | worst-case band 5.61–5.99 V stays inside the servo's 4.8–6.0 V rating. (The 5.90 V target's band was mis-added as 5.76–6.05 V; the true worst case of 88.7 k/10 k was 5.73–6.12 V, so R7 became 86.6 k in revision 4b.) The ESP is **not** fed from this rail directly — a Schottky (D3) drops it to ~5.4 V (§9.3). |
| **STM32G030F6P6** module MCU | DESIGN-1 §7, T1/T1b | 3.3 V logic proven on both servos; $3 ST-Link; TSSOP-20 probeable |
| **Stateless module; ESP32 owns all state**, tables keyed by 96-bit UID | DESIGN-1 §11.1 | tuning is bus data, never a reflash; module firmware is a small stable contract |
| **Cables between neighbours** for v0.1; backplane flagged for v0.2 | DESIGN-1 §8 | survives unknown pitch and WIP enclosure |
| **Rails grip the short edges** (now 45 mm) | mockup review, decided by Drew 2026-08-23 | long top edge free for user connectors; one chain connector per short edge (§8) |
| **Chain = a single 5-pin JST-VH per side** (`12V·GND·A·B·ENUM`), replacing the 6-pin + 4-pin XH pair | decided 2026-08-23 after JST eVH datasheet verification | one cable type, 9 cables per display, no power-into-data misplug, no staggered columns. **Revision 4: a 16 AWG cable IS buildable without crimping** — JST's pre-crimped 16 AWG VH jumper leads (`ASVHSVH16K152`, SVH-41T-P1.1 both ends, 6") clicked into two VHR-5N housings. Single-end feed passes the JST 10 A / 16 AWG gate; both-ends feed stays available (J_PSU on every board). (D1, §9.1.) |
| **E4 = firmware stall watchdog**, polyfuse demoted to short-circuit duty | AGG M8 | a stalled servo draws ~1.3 A at the buck input — below any sensible fuse hold; only firmware can see a jam |
| JLC populates everything except `J_PSU`/`J_ESP` | DESIGN-1 §9.2 | no fine-pitch hand-soldering, ever. Confirmed 2026-09-29: Drew hand-solders these on the head board only. |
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
| M1 | **50 × 45 mm** (revision 4b). The 50 × 35 target was ~85 % courtyard-full on real KiCad footprints (the J_PSU terminal alone is 11 × 11 mm). §8.1 pre-approved ~40 mm connector edges as the escape hatch; Drew then OK'd 5 mm more for routing and rework room. Smaller remains a goal for v0.2. |
| M2 | Servo plugs in directly — standard 3-pin 2.54 mm female lead. |
| M3 | Encoder connects by a pluggable multi-wire cable to the AS5600 breakout. |
| M4 | 4 × M2 holes (⌀2.2 mm), centres 3.0 mm from both edges, one per corner, drawn as Edge.Cuts circles; ⌀4.4 mm keep-out. |
| M5 | **Slot-mounted: rails grip the two short (45 mm) edges** — 3 mm component keep-out along both. All cables exit upward. Boards are **directional** (ENUM), never intended to flip end-for-end. |

### Electrical / manufacturing

| # | Requirement |
|---|---|
| E1 | 2-layer board. |
| E2 | Every part orderable from JLCPCB with an LCSC number, SMD or THT (JLC assembles THT — proven in-repo). |
| E3 | Board arrives assembled apart from `J_PSU` and `J_ESP` (bare THT pads by choice). Nothing fine-pitch is ever hand-soldered. Revision 4: both have LCSC numbers, so populating them later is a one-flag change. |
| E4 | **Jam protection in firmware**: stall watchdog cuts PWM and reports a fault (§11). Polyfuse `F1` covers short-circuits only. |
| E5 | Local bulk capacitance **on the +6 V servo rail**, where the current steps land (§6.5). |
| E6 | Test points on `+12V_LOCAL`, `+6V`, `+3V3`, `A`, `B`, `SERVO_PWM` — **bare pads on the bottom side** (nothing to assemble; probe with the board out of its slot). |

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

### 6.2 The buck: SY8205FCC, 12 V → 5.80 V

Every SY8205FCC figure was verified against the Silergy datasheet by four independent
reviewers — 4.5–30 V in, 5 A out, 70/40 mΩ, 500 kHz, V_REF 0.6 V ±1.5 %, θ_JA 30 °C/W
(SO8E; 36 °C/W is the DFN figure — the maths below uses 36, conservative), 160 °C
auto-recovery thermal shutdown, abs-max PVIN 33 V. Thermals: ~59 °C
junction at a sustained 2.5 A stall — no heatsink, no problem.

**Why 5.80 V, not 6.00 V (AGG M4, corrected in §19.5):** V_REF ±1.5 % plus 1 % divider resistors stacks a
6.00 V target to ~6.15 V worst case — formally past the servo's 6.0 V rating and at the
ESP LDO's ceiling. Worst case adds V_REF (±1.5 %) and the divider ratio (≈ ±1.8 % for two 1 % parts), so the target must sit ~3.3 % under 6.0 V: 5.80 V gives 5.61–5.99 V. Cost: ~3.4 % servo speed,
negligible per DESIGN-1 §2.3.

**The complete buck stage — every part named** (the review found DESIGN-1's BOM missing
parts the buck cannot run without):

| Ref | Part | Why it is not optional |
|---|---|---|
| U4 | SY8205FCC `C111875`, SOIC-8-EP — **SO8E pinout (datasheet-verified 2026-09-16): 1 BS · 2 LX · 3 EN · 4 SS · 5 FB · 6 VCC · 7,8 PVIN · exposed pad GND.** No SVIN, no PG on this package. | **6 × 0.3 mm thermal vias** in the exposed pad (revision 4: KiCad's `_ThermalVias` variant uses 0.2 mm drills, below JLC's 2-layer minimum, so the plain footprint + own vias is used). EN sits across the package from PVIN; it is tied through a 7 mm B.Cu jumper that also feeds C8. |
| L1 | 6.8 µH, 6×6 mm shielded, **Isat ≥ 4 A** | the inductor, not the 5 A IC, is the stage's current ceiling; the earlier 3.3 A part had only ~12 % margin over the 2.95 A datasheet requirement at stall. Record DCR (cheap parts run 30–60 mΩ). |
| C7–C8 | 22 µF X5R 1210 ×2, **35 V** | input bank. 35 V because the TVS clamps to 29.2 V worst case — transiently past a 25 V part's rating. |
| C9–C10 | **47 µF 16 V 1206 ×2** | datasheet requires ≥47 µF at the output; 2×22 µF/10 V derated to ~half that under 6 V DC bias. A servo is a fast-stepping load — this is loop stability, not garnish. |
| **C_BS** | 100 nF, BS→LX | bootstrap — **the high-side gate driver has no supply without it; the buck never switches** |
| **EN** | tie to `+12V_LOCAL` (pin 3) | ~1.2 V rising threshold — **unconnected, the buck never starts and the board arrives dead.** EN abs-max is 33 V (same row as PVIN/LX/BS), so the direct tie is in spec — verified against the Silergy datasheet. |
| **C_VCC** | 1 µF on VCC (pin 6) to GND | internal 3.3 V LDO for the gate drivers; abs-max 4 V — **connect nothing else to it.** (Revision 2's `C_SVIN` deleted: the SO8E has no SVIN pin.) |
| C7 placement | one of C7/C8 within a few mm of pins 7–8 | datasheet requires ≥10 µF ceramic right at PVIN |
| C_SS | 100 nF on SS | Tss ≈ 6 ms — ten modules ramp gently instead of slamming the supply |
| R7 / R8 | **86.6 kΩ / 10.0 kΩ**, 1 % | Vout = 0.6 × (1 + R7/R8) = **5.80 V** (worst case 5.61–5.99 V) |
| C_FF | 100 pF across R7 | optional feed-forward for transient response (datasheet option) |

### 6.3 Input protection (local branch only)

```
J_CHAIN_IN.1 ──┬──────────── copper ──────────▶ J_CHAIN_OUT.1    (+12V_CHAIN)
J_CHAIN_IN.2 ──┼──────────── copper ──────────▶ J_CHAIN_OUT.2    (GND)
               │
               └─▶ F1 ─▶ Q1 (AO3401A) D→S ──┬──────▶ +12V_LOCAL
                        gate ─ R5 100 k ─ GND     ├─ D2 SMAJ18A — SHUNT to GND
                        DZ1 10 V: K on S, A on G  └─▶ buck (§6.2)
```

- **`+12V_CHAIN` and `+12V_LOCAL` are different nets — the single most important detail
  in the schematic.** Series parts in the pass-through would carry 6.6 A instead of
  0.66 A (all five reviewers confirmed this callout).
- **F1 is upstream of Q1** (revision 3): chain tap → F1 → Q1 drain. With F1 downstream,
  a short on `+12V_LOCAL` would pull several amps through the 4 A FET for the seconds a
  polyfuse takes to trip. Same parts, safer order; R5/DZ1 unaffected.
- **Q1** AO3401A (revision 4 — **orientation corrected**): **drain → F1** (from
  `+12V_CHAIN`), **source → `+12V_LOCAL`**, gate → GND via R5. A P-FET's body diode runs
  drain→source, so with the drain on the input it conducts only for correct polarity; when
  the chain is reversed, V_GS ≈ 0 and it blocks. DESIGN-1..3 put the *source* on the input,
  which makes the body diode conduct on a reversed supply and puts about −11 V on the board.
  D2 would then crowbar until F1 tripped. **DZ1 (10 V Zener) clamps gate–source: cathode on
  the source (`+12V_LOCAL`), anode on the gate** — mandatory: V_GS abs-max is ±12 V and the
  bus is 12 V nominal, 13.2 V on a generous supply.
- **D2 is a SHUNT clamp** — cathode to `+12V_LOCAL`, anode to GND, downstream of Q1.
  (DESIGN-1's ASCII drew it in-line; captured literally as a series part it would block
  all current — two reviewers caught it.) 29.2 V worst-case clamp vs the SY8205's 33 V
  abs-max: 3.8 V of headroom. Do not substitute a 16/18 V buck.
- **F1** polyfuse: short-circuit protection only (see §6.6). Size well above the ~1.4 A
  stall-input current so it never nuisance-trips.

### 6.4 Logic rail

HT7333-class LDO `C19272223`, fed from **+6 V** (135 mW) never from 12 V.
`C19272223` is the **Minos HT7333, 20 V in / 300 mA** per the JLC record (checked
2026-09-16) — DESIGN-2's die caveat is withdrawn. **SOT-89 pinout, from the Minos
datasheet pin table (verified 2026-09-29): 1 GND · 2 VIN (and tab) · 3 VOUT.** The project
symbol through revision 3 had VIN/VOUT swapped. That would have fed +6 V into the output
pin and left the MCU rail unpowered; it is fixed in `m7sd.kicad_sym` and in
`expected-nets.json`. **Fallback caution:** AMS1117 is SOT-223 with a different pinout
(1 GND · 2 VOUT · 3 VIN), so it is *not* a drop-in on this footprint as DESIGN-3 said. Any
substitute must be SOT-89 with the 1 GND · 2 VIN · 3 VOUT order. Caps: 1 µF in/out
(`C12`, `C13`) plus 10 µF `C6`.

### 6.5 Bulk capacitance

**C1 = 220 µF / 25 V electrolytic, 6.3 × 7.7 mm (`C2918361`), on the +6 V rail** — the
only 5 mm-can 220 µF parts at JLC are 6.3 V-rated, too close to a ~6 V rail. The servo rail is where the current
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
- buck cluster and `J_ENC` at **opposite diagonal corners**: J_ENC is top-left, U4/L1
  bottom-right, ~37 mm from J_ENC to U4 on the 50 × 45 board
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
| ENUM_OUT | **14** | **PA7** | output, R11 series. **Moved from PA1 (pin 8) in revision 4b (§18.3):** pin 14 faces R11/J2, so the net no longer crosses the board |
| Encoder DIR | 11 | PA4 | driven low at boot |
| Status LED | 12 | PA5 | |
| Spare | 3, 8, 15 | PC15, PA1, PB0-quad | still 3 spare (PA1 swapped with PA7) |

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
| Envelope | **50 × 45 mm** (revision 4b, §8.2, §18) |
| Mounting | 4 × M2, ⌀2.2 mm Edge.Cuts circles, centres 3.0 mm from both edges, ⌀4.4 mm keep-out |
| Slot | **rails grip the two short (45 mm) edges**, 3 mm keep-out each — DECIDED 2026-08-23. Long top edge is free for user connectors. |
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
- ~~Board stays at ≤50 × 35~~. **Superseded:** the board is 50 × 45 (§8.2). On a 45 mm edge,
  the span between the corner-hole keep-outs is 34.6 mm.
- Both headers in the **same rotational orientation**, pin 1 marked — the cable is
  symmetric and identical everywhere.

Floorplan anchors (see `design-2-layout-mockup.html`, the placement reference): buck
cluster bottom-center/right, `J_ENC` + filter top-left (**~32 mm diagonal separation**,
§6.7); `J_SERVO`/`J_DBG` on the free top edge; `J_ESP` vertical mid-left in the area the
old data column vacated; `J_PSU` at true screw-terminal courtyard (10.2 × 7.6 mm).
**As built (§8.2):** J_PSU is bottom-left, C1 centre-right above the buck, and the buck
bottom-right.

**History:** DESIGN-2's first revision used a 6-pin + 4-pin XH pair in staggered columns
(itself the fix for DESIGN-1's connectors-don't-fit finding). Replaced same-day by the
single VH after Drew's suggestion survived datasheet verification — see §9.1 for the
cable gauge gate and §15 for the changelog.

---

### 8.2 As laid out (revision 4b, 50 × 45)

`module-board/m7sd-module-v0.1.kicad_pcb`, generated by `gen_board.py` (pipeline in §12.6).
**All coordinates here are absolute mm on the finished board**, origin top-left, +y down, as
KiCad shows them. The Appendix has every part position (B), every hand-routed track and via
(D) and every silk label (E). The scripts (`placement.py`, `routes.py`, `zones.py`, `silk.py`)
still write in the original 40 mm frame. `geom.Y()` adds 5 mm to every y below 7.45, so any
literal coordinate in a script must go through `Y()`. A stale one in `stitch.py` once deleted
U4's pad vias (§19.7).

| Zone | Contents |
|---|---|
| Short edges | **J1 (CHAIN_IN)** at x 7.35 and **J2 (CHAIN_OUT)** at x 41.56, both rotated 90°. Pads run from y 14.58 (pin 5, ENUM) down to y 30.42 (**pin 1, +12 V, at the bottom**), 3.96 mm pitch. The VH courtyard sits between the corner-hole keep-outs. The 3 mm rail keep-out along x < 3 and x > 47 holds only these connectors. |
| Top strip, y < 7.45 | **J6 J_ENC** top-left: pins at y 4.1, pin 1 (3.3 V) at x 18.6, pin 5 (DIR) at x 8.6. The encoder-supply filter C11/C18 and FB1 are at x 22–24; DNP pull-ups R1/R2 at (24.1 / 25.75, 5.2). **J7 J_DBG** is at y 1.95, pins 1–6 at x 30.1–42.8. **J5 J_SERVO** is at y 5.6, pins 1–3 at x 30.1–35.18. R10 is beside J5 pin 3. |
| Gap strip, y 7.45–12.45 (added in 4b) | C3 (NRST) at (20, 11.8); R4 / D1 (status LED) at (38.5, 10) / (41.6, 10); the **+3V3 B.Cu backbone** along y 10.6; the board name on the front at x 11. |
| Logic zone, y 12.45–28.9 | **J4 J_ESP** at x 14.5, pin 1 (5 V) at y 24.46 up to pin 5 (ENUM) at y 14.3. **U1** is at (21.8, 20.2) and **U2** at (29.9, 20.2). The ENUM_IN divider R12 / R6 sits at (19.3 / 22.5, 14.6), and ENUM_OUT's R11 at (35.7, 14.6). R9 (DE pull-down) is at (28, 15.9), C4 at (32.4, 15.9) and C2 at (17.11, 19.5). JP1 is at x 35.5 (y 18.54 / 21.08), with R3 below it at (35.5, 23.9). The LDO U3 is at (21.3, 26.9) with C12/C13/C6, D3 at (17.1, 28.7), and the bulk cap C1 at (31.4, 28.3). **The RS-485 pair runs on B.Cu at y 25.75 (B) / 26.25 (A)**, below U1/U2. |
| +12 V band | **B.Cu pour, y 28.9–32.2, x 5.9–43**: J1.1 ↔ J2.1, with a tab (x 6.95–9.65) down to J3.1 at y 41.3. It is 3.16 mm at its narrowest (x 18), about 5 mΩ, so roughly 30 mV at 6.6 A. The router is kept off B.Cu there. |
| Power zone, y > 32.5 | **J3 J_PSU** at (8.3, 39.8), pin 1 (+12 V) on the left, wire entry toward the bottom edge. **F1** at (18.35, 35.5) taps the band through a 1.6 mm stub and 2 vias. **Q1** is at (18.35, 40.5), with DZ1, R5, and D2 at (22.2, 36.9). The **buck** is bottom-right, diagonally opposite J_ENC (~37 mm apart): **U4** at (29.5, 38.0) with **6 × 0.3 mm GND vias in its exposed pad**, C8 at (30, 33.6) and C7 at (28.5, 42.9) on PVIN, C14/C15 at x 34.5, C16 at (24.8, 37.6), the FB network R7/R8/C17 on U4's left (away from LX), **L1** at (39.3, 37.9), and C9/C10 at (44.05, 37.9) / (40, 43.4). B.Cu is solid ground here apart from two short jumpers. |

**Layer plan:**
- **F.Cu** carries all parts and most signals.
- **B.Cu** is GND plus:
  - the +12 V band;
  - the RS-485 A/B pair (0.5 mm pitch, with risers at each connector; J_ESP taps J1's A/B on
    F.Cu under J1's body);
  - the **+3V3 backbone** at y 10.6 (x 17.23–32.77), and FB1's riser at x 24.1;
  - the 1.2 mm +6 V run to J_SERVO pin 2 (y 7.35);
  - the EN/C8 jumper and the Q1-gate jumper;
  - a few router hops.
- The autorouter is given B.Cu at 4–5× the cost of F.Cu, and it is barred from the band and
  the power zone.
- Ground on both layers is tied together by a locked 0.6/0.3 mm fan-out via beside every SMD
  GND pad, plus a 2.5 mm stitching grid. Grid vias under silk labels are dropped. Any via that
  only joins floating copper is pruned.

**Hand-routed power** (locked before autorouting; exact paths in Appendix D):
- **12 V tap:** F1.1 → 1.6 mm F.Cu stub → 2 × 0.8/0.4 vias into the band.
- **+12V_FUSED:** 0.8 mm, F1 → Q1 drain.
- **+12V_LOCAL:** 0.8 mm trunk along y 41.3 from Q1's source past D2, TP1 and DZ1 to C7 (+).
  Then 0.6 mm into PVIN pin 8 and 0.4 mm to pin 7. EN (pin 3, far side of U4) and C8 (+) are
  fed by a 0.4 mm B.Cu jumper.
- **LX:** a single 1.0 mm run, U4.2 → C14.2 → L1.1.
- **+6V:** a 1.2 mm trunk from L1 to C9/C10, and up x 41.4 / x 34.1 to C1. A 1.2 mm riser at
  x 44 goes to y 7.4, then 3 × 0.8/0.4 vias and a 1.2 mm B.Cu run to J5 pin 2. A 0.6 mm branch
  west along y 30.3 / 29.6 feeds C12, the U3 tab (VIN) and D3.
- **+3V3:** U3 VOUT runs 0.4 mm to C13/C6, then up a channel at x 16 to C2/U1 VDD. A 0.5 mm
  riser at x 17.23 goes to the B.Cu backbone (y 10.6), which drops at x 32.77 to U2 VCC and C4.
  FB1 is fed by a 0.4 mm B.Cu riser at x 24.1.
- **Signal pre-routes:**
  - ENUM_IN under U1's body (x 21.3) to pin 7;
  - ENUM_OUT_RAW R11 → J2.5;
  - the RS-485 A/B pair;
  - the ENC_3V3 rows;
  - the LED_A link;
  - the Q1-gate jumper.

## 9. Connectors, cables, and the host

### 9.1 Connector table

| Ref | Function | Type | Pinout / notes |
|---|---|---|---|
| `J_CHAIN_IN` / `J_CHAIN_OUT` | **the whole chain** — power + data | **5-pin JST-VH (3.96 mm) vertical, B5P-VH** | `1 = 12V · 2 = GND · 3 = A · 4 = B · 5 = ENUM` — **pin 1 at the bottom edge side** (revision 4). Pins 1–4 pass through; `ENUM` does not (§4, §5). A/B silkscreened. Same rotational orientation on both, pin 1 marked. 10 A/contact with 16 AWG (JST eVH). |
| `J_PSU` | 12 V PSU entry — head board only | 5.0 mm 2-pos screw terminal, **KF301-5.0-2P `C474881`** (17 A) on the MKDS-1,5-2 footprint | bottom-left, wire entry toward the bottom edge; pad 1 (+12 V, left) sits on the band tab. **DNP**: hand-soldered on the head board only (§13 Q8) |
| `J_ESP` | ESP32 — head board only | **1×5** 2.54 mm, `C492404` | `ESP_5V · GND · A · B · ENUM_HOST`. **Pin 1 is `+6V` through Schottky `D3` (B5819W, `C8598`)** → ~5.4–5.5 V, inside the SuperMini LDO window (§9.3). Pin 5 ties to the ENUM_IN net (§5). Bare THT pads; placed vertically mid-left per floorplan 2 (§8.1). |
| `J_SERVO` | servo | 1×3 2.54 mm male, `C49257` | Futaba order **1 GND / 2 +5.8 V / 3 SIG** — **confirm against the actual servo lead before capture (T4)**; 100 Ω series on SIG |
| `J_ENC` | encoder | 1×5 JST-XH **vertical, B5B-XH-A `C157991`** (DESIGN-2's `C263757` is the right-angle S5B) | `3.3V · GND · SDA · SCL · DIR`. C11 filter adjacent (§12.5-H). Cable ≤20 cm, I²C 400 kHz. |
| `J_DBG` | bring-up + programming | **1×6** 2.54 mm, `C37208` | **SWDIO · SWCLK · NRST · TX · RX · GND** — NRST included for connect-under-reset (DESIGN-1 had a 5-pin header and NRST homeless) |
| `JP_TERM` | RS-485 termination | 2-pin `C492401` + shunt (buy loose, e.g. `C100114`) | 120 Ω in series with the shunt; `TERM — LAST MODULE ONLY` |

**Chain cables — ONE type for the whole display** (9 identical cables at N=10):
pre-made **5-pin JST-VH female-female, 15 cm**, symmetric, keyed.

> ### D1 resolved (revision 4): 16 AWG without crimping
> JST's pre-crimped 16 AWG VH jumper leads meet the original gate. The part is
> **`ASVHSVH16K152`**: black, 6"/152 mm, SVH-41T-P1.1 socket on both ends, about
> $0.66–0.91 each. The 12" version is `ASVHSVH16K305`. One chain cable is **5 leads clicked
> into 2 × VHR-5N housings**, with no crimp tool. Nine cables for N = 10 are 45 leads plus
> 18 housings, about $35–45. Single-end feed is then inside JST's 10 A / 16 AWG rating, and
> both-ends feed remains the path past about 15 modules.
> **Assembly caution:** every lead is black. Insert each wire straight across (pin 1 to
> pin 1) and check every cable with a meter before first power. A 12V/GND swap inside a
> cable puts reverse polarity on everything downstream (§6.1). Stock was not verified
> (DigiKey blocked the check), so confirm it at order.
>
> ### D1 (revision 3): feed from both ends, 18 AWG cables — superseded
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

Everything except `J_PSU` and `J_ESP` (plus the R1/R2 I²C pull-ups, DNP until T5), which
ship as bare pads. `J_PSU`/`J_ESP` are hand-soldered on the head board only — JLC assembles every board in an order identically, so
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
| ESP power | `J_ESP.1` = `+6V` **through Schottky D3 (B5819W)** → ~5.35–5.5 V → ESP `5V` pin | LDO window is ~3.3–6.0 V (ME6211-class, abs-max ≈6.5 V); the raw rail is now 5.61–5.99 V worst case (§19.5), and D3 keeps the ESP a further 0.3–0.45 V below the LDO's 6.0 V limit. D3 also stops USB VBUS back-feeding the head board's servo rail — but **not** the SuperMini's own LDO input, so the rule stands: **12 V destroys it. Never power via `J_ESP` with USB attached** — unplug first or use a data-only cable. Verify the fitted regulator; some clones ship 250 mA parts weak for WiFi peaks. |

A tiny host carrier PCB is a v0.2 option, not a v0.1 requirement.

---

## 10. BOM

> **KiCad reference designators** (KiCad requires refs to end in a digit; the design names
> below are carried in each part's Value field): J_CHAIN_IN = **J1**, J_CHAIN_OUT = **J2**,
> J_PSU = **J3**, J_ESP = **J4**, J_SERVO = **J5**, J_ENC = **J6**, J_DBG = **J7**,
> JP_TERM = **JP1**, C_BS = **C14**, C_SS = **C15**, C_VCC = **C16**, C_FF = **C17**,
> C11a = **C11**, C11b = **C18**. Schematic is generated by `module-board/scripts/gen_schematic.py`.


$3 setup per unique Extended part; ~$3 parts per board, of which ~$0.85 is the buck
stage. Prices/stock are the 2026-08-23 snapshot — re-verify at order.

| Ref | Part | LCSC | Type |
|---|---|---|---|
| U1 | **STM32G030F6P6TR**, TSSOP-20 | `C529330` | Extended |
| U2 | **GM3085E** RS-485, SOP-8 | `C269864` | Extended |
| U3 | **HT7333** (Minos, 20 V / 300 mA) LDO 3.3 V, SOT-89 | `C19272223` | Extended |
| U4 | **SY8205FCC** buck, SOIC-8-EP | `C111875` | Extended |
| L1 | 6.8 µH 6×6 shielded — **FNR6045S6R8MT: 3.3 A rated / 4.3 A Isat / 40 mΩ** (meets Isat ≥ 4 A with 8 % margin; 810 in stock — substitute any ≥4 A-Isat 6.8 µH, 7×7 acceptable) | `C168072` | Extended |
| Q1 | **AO3401A** P-FET, reverse-polarity ideal diode — **drain to F1, source to +12V_LOCAL** | `C15127` | Basic |
| DZ1 | **MM1Z10** 10 V Zener SOD-123 — Q1 gate clamp, **mandatory**, orientation per §6.3 | `C107591` | Extended |
| D2 | **SMAJ18A** TVS — **shunt** clamp on `+12V_LOCAL` | `C571369` | Extended |
| D1 | status LED 0603, red (KT-0603R) + R4 1 k — ~1.3 mA at 3.3 V | `C2286` / `C21190` | Basic / Basic |
| **D3** | **B5819W** Schottky, SOD-123 — `+6V` → `J_ESP.1` (§9.3) | `C8598` | Basic |
| F1 | **BSMD1812-200-33V** polyfuse, 2 A hold / 4 A trip, 33 V, 1812 — short-circuit duty only (§6.6) | `C7433877` | Extended |
| C7–C8 | 22 µF **35 V** X5R 1210 ×2 — buck input (CGA1210X5R226K350RT) | `C6120016` | Extended |
| C9–C10 | **47 µF 16 V 1206 ×2** — buck output | `C48543596` | Extended |
| **C_BS** | 100 nF — bootstrap BS→LX | `C14663` | Basic |
| **C_VCC** | 1 µF 0603 — SY8205 VCC (pin 6) to GND. No C_SVIN: SO8E has no SVIN pin. | `C15849` | Basic |
| C12 / C13 | 1 µF 0603 — LDO in / out | `C15849` | Basic |
| C_SS | 100 nF — soft-start, ~6 ms | `C14663` | Basic |
| C_FF | 100 pF C0G across R7 | `C14858` | Basic |
| C1 | **220 µF 25 V** electrolytic, 6.3 × 7.7 mm, on **+6 V** (§6.5) | `C2918361` | Extended |
| C2 / C4 / C3 | 100 nF 0603 — U1 VDD and U2 VCC decoupling, plus the NRST cap C3. (There is no C5.) | `C14663` | Basic |
| C6 | 10 µF 10 V 0603 — +3V3 bulk at the LDO output | `C19702` | Basic |
| C11a/b | 100 nF (X7R ≥16 V) + 10 µF (X5R ≥10 V) at `J_ENC`, within ~5 mm | `C14663`/`C19702` | Basic |
| FB1 | ferrite bead **600 Ω @ 100 MHz, 200 mA** (GZ1608D601TF) on the encoder 3.3 V at the connector (§6.7) — revisit after **T3** | `C1002` | Basic |
| R1–R2 | 4.7 k I²C pull-ups — fit footprints, populate only if the breakout lacks them (T5) | `C23162` | Basic |
| R3 | 120 Ω 1 % termination (behind `JP_TERM`) | `C22787` | Basic |
| R5 | 100 k — Q1 gate (**revision 4: `C25804` is 10 k**) | `C25803` | Basic |
| R6 | 10 k — ENUM_IN pull-down (schematic had `C25744`, an 0402 part) | `C25804` | Basic |
| R7 / R8 | **86.6 k / 10.0 k** 1 % — sets 5.80 V, worst case 5.61–5.99 V (§19.5; was 88.7 k `C23258`, whose worst case reached 6.12 V). No Basic 86.6 k exists. | `C23121` / `C25804` | Extended / Basic |
| **R9** | 100 k — DE/RE-net pull-down (§4) | `C25803` | Basic |
| **R11 / R12** | 1 k — series on ENUM_OUT / ENUM_IN (§5) | `C21190` | Basic |
| R10 | 100 Ω series on servo SIG | `C22775` | Basic |
| `J_CHAIN_IN/OUT` | **JST B5P-VH(LF)(SN)** 5-pin 3.96 mm vertical THT ×2 (19.74 × 10.5 mm, 10 A) — the whole chain (§9.1) | `C160318` (`C495699` = same in glass-filled PBT) | Extended |
| `J_ENC` | **JST B5B-XH-A** 1×5 2.5 mm **vertical** | `C157991` | Extended |
| `JP_TERM`, TP1–TP6 | 2-pin 2.54 mm header (`C492401`) + loose shunt; six bottom-side test pads (E6) | `C492401` | Extended / — |
| `J_SERVO` / `J_DBG` | 1×3 / 1×6 2.54 mm headers | `C49257` / `C37208` | Extended |
| `J_PSU` / `J_ESP` | KF301-5.0-2P terminal / 1×5 header — **DNP** (head board only, hand-soldered; §13 Q8) | `C474881` / `C492404` | Extended |
| Other connectors | per §9.1 — all vertical THT, all with LCSC numbers | — | — |

> **EN is a wire, not a part** — tied to `+12V_LOCAL` (§6.2). It is listed here so it
> cannot be forgotten: unconnected EN = dead board.

> Thinnest stock was L1's class at 810 units; any ≥4 A-Isat 6.8 µH in 6×6 substitutes.
> Stock figures are from the 2026-08-03 local JLC snapshot — re-verify at order.
> Extended parts added by revision 4: F1, C1, R7, J5, J7, JP1 (+J3/J4 if populated) —
> about $18–24 of setup fees per order.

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
| ~~D1~~ **resolved:** 16 AWG pre-crimped VH leads (§9.1). Single-end feed to start (Drew, 2026-09-30); both-ends feed later if needed, with no board change | cable order |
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

**Phase 3 — board setup:** JLC 2-layer rules and five net classes (Appendix A); outline
**50 × 45**; 4 × M2 Edge.Cuts holes.

**Phase 4 — placement:** mockup floorplan (§8.1) — the two `J_CHAIN` connectors first,
user connectors on the top edge, buck cluster bottom-center/right, `J_ENC` + C11 + FB1
top-left, U1/U2 between; enforce
the short-edge keep-outs. **Routing:** buck hot loop first and tight; A/B as a pair away
from SW/L1; encoder lines away from the buck; GND pour both layers + stitching; 12 V
chain pour; thermal vias (**2 × 3 = 6 × 0.3 mm**) under U4's pad. Bottom-side backplane landing pads
were not added in v0.1 (the test pads are the only bottom copper features). Trace widths per
Appendix A/D.

**Phase 5 — outputs:** T3 must be done; Gerbers/drill/BOM/CPL in JLC schema; STEP vs
enclosure; silkscreen audit (pin 1 + `12V` marking on both `J_CHAIN`, A/B, TERM,
`J_PSU` polarity, R1/R2 note); order 5.

### 12.3 Phase 2 — schematic blocks (capture in this order, ERC each)

- **A — input & protection:** §6.3 exactly. Nets `+12V_CHAIN` ≠ `+12V_LOCAL`; **F1 then
  Q1**; D2 shunt; DZ1 orientation; `J_PSU` on `+12V_CHAIN`.
- **B — buck:** §6.2's full parts table, including C_BS, EN tie, C_VCC (SO8E pinout
  1 BS · 2 LX · 3 EN · 4 SS · 5 FB · 6 VCC · 7,8 PVIN · pad GND), 47 µF outputs,
  86.6 k/10 k divider, C_SS 100 nF.
- **C — logic rail:** U3 from `+6V`, never from 12 V; C12/C13. **D3 Schottky `+6V` →
  `ESP_5V`** for `J_ESP.1`.
- **D — MCU:** decoupling per pin + 10 µF; SWD reserved; NRST → 100 nF + `J_DBG`;
  BOOT0 note per §7.2; pins per the CubeMX-locked map.
- **E — RS-485:** A/B polarity + silkscreen per §4; **DE and RE tied**, driven by PB3 +
  **R9 pull-down**; R3+`JP_TERM`; **no bias resistors on the module**.
- **F — enumeration:** `J_CHAIN_IN.5` **and `J_ESP.5` (same net)** → **R12 1 k** →
  `ENUM_IN` (PA0) with R6 pull-down; `ENUM_OUT` (**PA7**, pin 14) → **R11 1 k** → `J_CHAIN_OUT.5`;
  the two never connect to each other.
- **G — servo:** GND / +6V / SIG (order per T4), R10 series.
- **H — encoder:** `J_ENC` + C11a/b specs + FB1 at the connector; R1/R2 footprints
  (DNP); SCL/SDA = **PB8/PB9**; DIR GPIO driven low at boot.
- **I — debug/indicator:** `J_DBG` 1×6 per §9.1; D1+R4; test points (E6).

### 12.4 Bring-up order (Phase 6)

30. Power only: `+12V_LOCAL`, then **+6 V rail = 5.80 V (5.61–5.99 V worst case)**, then `+3V3`; U4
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

**2026-09-29 — layout session (revision 4)**
- **Schematic:** re-verified, and three defects fixed:
  - HT7333 VIN/VOUT;
  - Q1 orientation;
  - the R5/R9/R6 LCSC numbers.
  All nets are named (no `Net-(…)`). Symbol UUIDs are deterministic, so the board's
  footprint links survive a regeneration. ERC shows 0 errors; `netcheck.py` gives 36/36
  nets; DRC schematic parity is clean.
- **Board pipeline (all scripts in `module-board/scripts/`, run with KiCad's python):**
  1. `gen_board.py`: netlist → footprints and placement (`placement.py`) → net classes and
     JLC rules (in `.kicad_pro`) → outline, M2 holes and pours (`zones.py`) → hand-routed
     power (`routes.py`).
  2. `stitch.py --pads-only`: a locked GND fan-out via beside every SMD ground pad.
  3. `autoroute.py`: 8 Freerouting tries **in parallel** on the signal nets (B.Cu cost ×4–5,
     B.Cu keep-outs over the band and the power zone), keeping the best. Then
     `autoroute.py --finish` locks all copper and routes only what is still open.
  4. `fixups.py`: solid pad connections for the chain GND pins, BOM attributes, and removal
     of this run's duplicate stubs (listed in `fixups_data.py`).
  5. `stitch.py`: the stitching grid, then pruning of any via that only joins floating
     copper.
  6. `silk.py`: labels and board name; drops grid vias under labels. Run it once, on a board
     that has no labels yet (keep a copy of the pre-silk board).
  7. `silkcheck.py`: label vs pads, parts, outlines, vias, other labels and the edge.
  8. `outputs.py`: Gerbers, drill, JLC BOM/CPL, STEP, renders, PDFs.
  9. `fabcheck.py`: JLC's published limits, checked on the output files, including U4's 6 pad
     vias.
  10. `verify.py`: everything above plus ERC, DRC with parity, BOM vs JLC's catalog, and the
      `audit/` suite. Read-only; `build.py` ends with it.
  `gen_appendix.py` regenerates this document's Appendix from the finished files.
  `check_place.py` is a fast courtyard, rail and hole check; `fill.py` refills the zones.
- **Re-running `gen_board.py` discards the routing.** Re-run the whole chain in order, and
  expect Freerouting to vary between runs. A few nets may then need `fixups.py`.
- See the end of this document (§17) for the verification state of the delivered board.

**2026-09-30 — revision 4b close-out:** silk rework and board name, R7 → 86.6 k, U4 pad vias
restored, LX tidied to a single 1.0 mm run, `verify.py` and the Appendix added. Two outside
reviews came in (§19.6, §19.7). **Result:** `verify.py` passes 16/16 checks.

## 13. Open questions

| # | Question | Blocks | Who |
|---|---|---|---|
| 1 | Enclosure rail **depth** (3 mm assumed; edges are decided) | final `J_CHAIN` connector positions | enclosure CAD |
| 2 | Module pitch — affects cable length purchase only (15 cm suits ~70 mm) | cable order | enclosure CAD |
| 3 | T2 / T3 / T4 / T5 bench results | per §12.1 | bench |
| 4 | Which servo ships (both viable; board sized for SPT) | nothing on this board | Drew, eventually |
| 5 | `C19272223` die identity (HT7333 vs -1) | BOM lock only | order time |
| 6 | Enumeration protocol timeouts (§5) | firmware, not the board | protocol work |
| 7 | ~~D1 — both-ends feed~~ **resolved:** the chain cable is JST 16 AWG pre-crimped leads in VHR-5N housings (§9.1), accepted by Drew 2026-09-29. Both-ends feed stays optional | cable order only | done |
| 8 | ~~J_PSU / J_ESP population~~ **resolved:** they stay unpopulated, and Drew hand-solders them on the head board | — | done |
| 9 | **Board is 50 × 45.** It went to 40 via the §8.1 escape hatch, then Drew asked for the extra 5 mm ("I have room", 2026-09-29). The enclosure needs the 45 mm rail length; the STEP is in `fab/` | enclosure | Drew (confirm fit) |
| 10 | Chain connectors are pin-1-at-bottom (12 V toward the power zone). Cable is symmetric and both headers match, so nothing changes for cables; flagging because the mockup showed pin 1 at the top | nothing | Drew (ack) |
| 11 | U4's exposed pad uses 6 open 0.3 mm vias (via-in-pad). Standard for this package, but JLC can plug/fill them ("via in pad" option, extra cost) if solder wicking shows up | order option | Drew |

## 14. Risks

| Risk | Severity | Mitigation |
|---|---|---|
| Buck switching noise corrupts AS5600 readings | **high — top risk, no vendor safety net** (§6.7) | design mitigations + **T3 before Gerbers** + AGC check at bring-up step 33 |
| One bad chain contact kills everything downstream | medium — **sharpened by the single-VH-contact scheme** (no graceful degradation), offset by VH's positive-locking housing, box leaf-spring contact, and eliminating the parallel-sharing imbalance JST warns about | 16 AWG cable gate (§9.1); tapped bus (DESIGN-1 §6.2) is the escape hatch |
| Hot-plug ringing kills a regulator | medium | 30 V buck + SMAJ18A + 35 V input caps; never substitute a 16/18 V part |
| Mid-chain reverse insertion damages downstream modules | medium | keyed connectors make it unlikely; tested deliberately at step 31 |
| Auto-enumeration eats bring-up time | medium | hard-coded addresses over `J_DBG`; no board change |
| Routing density on 2 layers | **resolved** — the 50 × 45 board is routed and DRC-clean (§17) | a v0.2 shrink would need a 4-layer board or fewer head-only parts |
| Servo current above vendor spec | low-medium | T2; the 5 A buck + ≥4 A inductor absorb error |
| 12 V into the pHAT / USB + `J_ESP` together | **destructive** | standing rules in §2 |
| Firmware port outruns the board schedule | low | boards are cheap; the port is the real schedule |

---

## 15. Changelog

### 15.-1 DESIGN-4 — what changed from DESIGN-3 (layout session 2026-09-29)

**Would have damaged hardware / not worked:**
1. **HT7333 VIN/VOUT swapped in the project symbol**. The Minos datasheet pin table gives
   1 GND, 2 VIN (tab), 3 VOUT. Fixed in `m7sd.kicad_sym`, the embedded schematic library,
   `gen_schematic.py` and `expected-nets.json`.
2. **Q1 source/drain reversed**. Fixed to drain on F1 and source on +12V_LOCAL, with DZ1's
   cathode on the source (§6.3).
3. **R5/R9 carried `C25804` (10 kΩ) for 100 kΩ**, now `C25803`. **R6 carried `C25744`
   (0402)**, now `C25804`.
4. SOIC-8-EP `_ThermalVias` footprint → plain footprint + 6 × 0.3 mm vias (the 0.2 mm
   drills were below the JLC 2-layer minimum).

**Parts:**

5. Every former TBD now has an LCSC number (F1, C1, R3, R7, R8, R10, FB1, D1, DZ1, C7–C10,
   C_FF, J3, J4, J5, J7, JP1).
6. D3 is B5819W (SOD-123, `C8598`) instead of SS14 (SMA).
7. C1 is 220 µF / 25 V, 6.3 × 7.7 mm (`C2918361`), and the footprint follows.
8. The AMS1117 "drop-in fallback" claim is withdrawn: it isn't pin-compatible (§6.4).

**Board:**

9. Board size is 50 × 45 mm (§3 M1, §8.2, §18).
10. Chain pin 1 is at the bottom.
11. The B.Cu +12 V band runs along the pin-1 row.
12. The power zone is below the band, with the buck bottom-right.
13. Test points are bottom-side pads.
14. The auto-named nets are now labelled (`BUCK_LX`, `ENC_3V3`, `SERVO_SIG`, `Q1_GATE`,
    `TERM_B`, `LED_A`, `BUCK_BS/FB/SS/VCC`).
15. The chain cable now uses the JST 16 AWG pre-crimped leads (D1 resolved).


### 15.-2 Revision 4b — what changed after the first layout (2026-09-29/30)

1. Board 50 × 40 → **50 × 45**; 5 mm inserted below the top strip (`geom.py`).
2. **ENUM_OUT: PA1 (pin 8) → PA7 (pin 14).** Schematic, `expected-nets.json` and §7.1 are
   updated. Firmware: use PA7.
3. **R7 88.7 k → 86.6 k (`C23121`):** 5.80 V, worst case 5.61–5.99 V (§6.2, §19.5).
4. **+3V3 B.Cu backbone moved to y 10.6.** Before the move, the router always left NRST or
   ENC_SCL open.
5. D1/R4 (LED) and C3 (NRST) moved into the new strip.
6. **U4 exposed-pad vias restored** (6 × 0.3 mm), after a `stitch.py` keep-window bug in the
   old frame. Guarded by `fabcheck.py`.
7. LX tidied to a single 1.0 mm run; the router's parallel 0.8 mm copies were removed.
8. Footprints: U4 → `SOIC-8-1EP…EP2.514x3.2mm`; L1 → `L_Changjiang_FNR6045S` (§18.2).
9. Silkscreen reworked (§19.2). The board name "7SegmentDisplay-v0.1 / by DrewFerg" is on both
   sides, with the date `2026-09` on the back.
10. Schematic title block now references DESIGN-4.
11. Tooling:
    - parallel autorouting and `--finish`;
    - `silkcheck.py`, `fabcheck.py` and `verify.py`;
    - `gen_appendix.py`.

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

- `DESIGN-3.md` — previous revision (superseded by this document; never edited)
- `DESIGN-2.md` — revision 2 (history)
- `analysis/DESIGN-2-ANALYSIS-1-CLAUDE-FABLE.md` — the datasheet-verified review behind §15.0
- `DESIGN-1.md` — full rationale, alternatives, history
- `analysis/DESIGN-1-ANALYSIS-1-AGG.md` — aggregated five-model review; M/m numbering
- `analysis/DESIGN-1-ANALYSIS-1-{DEEPSEEK-V4-PRO, GLM-5_2, DEEPSEEK-V4-FLASH, QWEN3_5, KIMI-K3}.md`
- `design-2-layout-mockup.html` — **the placement reference** (single-VH floorplan, §8.1)
- `design-1-layout-mockup.html` — historical only (undersized XH dims, superseded claims)
- **JST pre-crimped VH leads** — `ASVHSVH16K152` (6") / `ASVHSVH16K305` (12"), 16 AWG, SVH-41T-P1.1 both ends
- **Minos HT7333 datasheet** (JLC C19272223) — SOT-89 pin table 1 GND · 2 VIN · 3 VOUT
- **JST eVH datasheet** — VH ratings (10 A @ AWG16 / 7 A @ AWG18), contacts
  (SVH-21T = 22–18 AWG, SVH-41T = 20–16 AWG), B5P-VH dimensions, parallel-branch warning:
  <https://www.jst-mfg.com/product/pdf/eng/eVH.pdf>
- SY8205FCC datasheet (Silergy) — SO8E pin table and abs-max verified 2026-09-16
- DS12991 (STM32G030) — TSSOP-20 bonded pads and AF tables verified 2026-09-16
- AS5600 datasheet (ams/Infineon)
- `temp/pcb/adamgmakes/` — 45-module ATtiny1616 + RS-485 precedent
- `temp/firmware/servo-cr/src/servo-cr.ino` — the control loop to port
- `module-board/scripts/verify.py` — one-command verification of the finished board (§12.6, §17)
- `module-board/scripts/audit/` — an independent audit suite (exact-geometry clearance and connectivity,
  a four-way netlist comparison, drill, Gerbers, BOM/CPL, orientation, design intent), written
  by a reviewing agent and run by `verify.py`
- `module-board/scripts/appendix-as-built.md` — the generated Appendix (also included below)

## 17. Verification state of the delivered board (2026-09-30)

| Check | Result | Artifact |
|---|---|---|
| DRC, error severity (JLC 2-layer rules in `.kicad_pro`) | **0 violations, 0 unconnected items, 0 footprint errors** | `module-board/fab/drc-report.txt` |
| DRC schematic parity | **0 issues** | same |
| DRC warnings | 1 × silk near the edge (J_PSU's own pin-1 arrow; JLC trims it). The 11 "silk clipped by solder mask" warnings are fixed (§19.2). The stricter `silkcheck.py` reports 0 problems. | same, and `fab/silkcheck.txt` |
| ERC | 0 errors; 1 warning, the known lib-cache note on U2's MAX3485 symbol | `module-board/fab/erc-report.txt` |
| Netlist vs `expected-nets.json` | **36/36 nets match** | `module-board/fab/netcheck.txt` |
| Placement (`check_place.py`) | 0 courtyard overlaps, 0 rail or M2 keep-out intrusions | — |
| **`verify.py` (everything, on the final files)** | **16 / 16 pass**: ERC, DRC + parity, nets, silk, JLC fab rules, BOM vs JLC catalog, fab-package freshness, and all 9 `audit/` suites | `module-board/fab/*.txt` |
| Copper (50 × 45, revision 4b) | 413 tracks (F.Cu 496 mm, B.Cu 305 mm) and 137 vias. 101 of the vias are GND: pad fan-out, grid stitching (minus the 16 under labels), and **6 in U4's exposed pad (restored 2026-09-30, §19.7; `fabcheck.py` now fails if any are missing)**. | — |
| JLC fab rules on the output files | 0 fail, 3 warn (silk only) — §19.1 | `module-board/fab/fabcheck.txt` |
| Fab outputs | Gerbers and drill (zip), JLC BOM (30 lines, every part has an LCSC number), JLC CPL (45 parts; DNP and test points excluded), STEP, top/bottom 3D renders, layer PDF, schematic PDF | `module-board/fab/` |

**Not verified, still gates before ordering (§12.1):**
- T2, T3, T4 and T5 on the bench.
- The enclosure check against the STEP, now that the board is 45 mm on the rail edges.
- JLC's placement preview for every rotation. The CPL carries corrections read off
  JLC's own preview (`scripts/jlc_cpl.py`). §19.4 lists where pin 1 must land; re-check
  after every upload.
- Chain-cable stock (§9.1).

**Layout choices worth a second look:**
- **C3 (NRST, 100 nF)** sits in the new strip above U1, on NRST's way to J_DBG. The trace
  from C3 to U1 pin 6 is long (about 26 mm and 4 vias), because it goes round U1's crowded
  left side on B.Cu. NRST is a slow, pulled-up line and the G030 has an internal NRST pull-up,
  so for v0.1 this is acceptable; move it first in v0.2.
- **U4's exposed pad** uses 6 open 0.3 mm vias (via-in-pad), which risks solder wicking.
  JLC's via-plugging option removes that risk (§13 Q11).
- **J_SERVO current path:** +6 V runs as 1.2 mm F.Cu under J2's body, then through 3 × 0.8/0.4
  vias to a 1.2 mm B.Cu run to J_SERVO pin 2. The GND return goes through the pours. This is
  sized for a 2.5 A stall.
- **The +12 V band** is 1 oz B.Cu along the pin-1 row, 3.16 mm at its narrowest (measured on the fill, at x 18; wider elsewhere). At 6.6 A single-feed
  that is about 30 mV and a rise of roughly 15 °C. 2 oz copper (P4) or the both-ends feed
  would halve it if T2 shows more current.
- **Signal routing** came from Freerouting: best of 8 tries run in parallel, B.Cu cost ×4–5.
  One follow-up pass then closed DBG_RX, the one connection it left open: with all other copper
  locked, it routed just that net. A handful of duplicate stubs are removed in `fixups_data.py`, including the parallel 0.8 mm LX copies (LX is a single 1.0 mm run). It is DRC-clean and electrically complete,
  but not hand-tidied. Expect cosmetic re-routing in KiCad if anyone edits it; after that,
  retire the scripts (as with the schematic, §12.6).

## 18. Pre-order audit and revision 4b (2026-09-29, evening)

Drew asked for two things, in order: (1) audit the design before anything else, and
(2) re-lay out with a slightly taller board.

### 18.1 MCU pin / alternate-function check (source: ST's official `STM32_open_pin_data`)

`mcu/STM32G030F6Px.xml` (TSSOP20) and `mcu/IP/GPIO-STM32G03x_gpio_v1_0_Modes.xml`, fetched
2026-09-29. Every assignment in §7.1 checks out:

| Pin | Port (bonded pad) | Function used | ST signal | AF (ST) | §7.1 says |
|---|---|---|---|---|---|
| 1 | PB8 (PB7) | I2C1_SCL | ✓ | AF6 | AF6 ✓ |
| 2 | PB9 (PC14) | I2C1_SDA | ✓ | AF6 | AF6 ✓ |
| 9 / 10 | PA2 / PA3 | USART2 TX / RX (debug) | ✓ | AF1 | AF1 ✓ |
| 13 | PA6 | TIM3_CH1 (servo PWM) | ✓ | AF1 | AF1 ✓ |
| 16 | PA9 via PA11 remap | USART1_TX (RS-485) | ✓ | AF1 | AF1 ✓ |
| 17 | PA10 via PA12 remap | USART1_RX | ✓ | AF1 | AF1 ✓ |
| 18 / 19 | PA13 / PA14 | SWDIO / SWCLK | ✓ | AF0 | reserved ✓ |
| 20 | PB3 (PB4/PB5/PB6) | USART1_DE (hardware DE) | ✓ | AF4 | AF4 ✓ |
| 7, 11, 12, 14 | PA0, PA4, PA5, PA7 | ENUM_IN, DIR, LED, ENUM_OUT (GPIO) | GPIO | — | ✓ (PA7's AFs — TIM3_CH2, TIM1_CH1N, SPI1_MOSI, TIM14/17 — are all unused) |

The KiCad symbol's pin numbering matches ST's package (1 = PB7/PB8 … 20 = PB3/PB4/PB5/PB6).

**Firmware notes that follow from the bonded pads (add to the port):**
- Leave the co-bonded ports in their reset (analog) state: PB7, PC14, PB4, PB5, PB6, PA11,
  PA12, PA15, PB0, PB1, PB2 and PA8. PB7 and PB6 carry I2C1 and USART1 alternates of their
  own, so configuring either would fight PB8/PB3 on the same pad.
- `SYSCFG_CFGR1.PA11_RMP` / `PA12_RMP` must be set before USART1 is initialised.
- **Enable PA10's internal pull-up.** /RE is tied to DE, so the GM3085E floats RO while this
  node is transmitting.

### 18.2 Datasheet pinout / land-pattern audit

| Part | Checked against | Result |
|---|---|---|
| U1 STM32G030F6P6 | ST open pin data | ✓ (above) |
| U2 GM3085E (MAX3485 symbol) | GM3085E datasheet pin table | ✓ 1 RO · 2 /RE · 3 DE · 4 DI · 5 GND · 6 A (non-inv) · 7 B · 8 VCC |
| U3 HT7333 | Minos datasheet pin table | ✓ 1 GND · 2 VIN (tab) · 3 VOUT (the swap was fixed in revision 4) |
| U4 SY8205FCC | Silergy AN_SY8205 SO8E pin table | ✓ 1 BS · 2 LX · 3 EN · 4 SS · 5 FB · 6 VCC · 7/8 PVIN · pad GND; EN abs-max 33 V; layout rule "FB network not adjacent to LX" holds (FB parts on the far side of U4 from LX) |
| U4 land pattern | AN_SY8205 recommended pad layout (exposed pad ≈ 2.55 × 3.20) | **Changed:** the footprint was `EP2.29x3mm`, now `SOIC-8-1EP…EP2.514x3.2mm`. The 6 × 0.3 mm vias are unchanged (later lost to a script bug and restored, §19.7). |
| L1 FNR6045S6R8MT | Changjiang FNR datasheet: recommended land a = 2.8 gap, b = 1.7, c = 5.7 | **Changed:** the footprint was `L_Bourns_SRN6045TA` (2.35 × 5.1 pads, 1.8 gap), now KiCad's `L_Changjiang_FNR6045S` (1.7 × 5.7 at ±2.25), which is the vendor pattern exactly |
| Q1 AO3401A | AOS datasheet (SOT-23: G1 S2 D3) | ✓ (orientation fixed in revision 4) |
| D2 SMAJ18A | KiCad `Diode:SMAJ18A` = "400 W unidirectional", cathode bar on pin 1 → D_SMA pad 1 (band) | ✓ (the A1/A2 pin names are a library convention) |
| D3 B5819W, DZ1 MM1Z10 | SOD-123: pad 1 = cathode | ✓ |
| D1 KT-0603R | LED_0603: pad 1 = K | ✓ by convention; there is no datasheet on JLC, so check the polarity mark in JLC's preview |
| C1 (C2918361) | CP_Elec_6.3x7.7: pad 1 = + | ✓ |
| J3 KF301-5.0-2P | Kefa drawing: 5.0 pitch, Ø1.0 pin, Ø1.2 hole recommended; footprint drill 1.3 | ✓. Hand-fit with the wire openings toward the bottom edge. |
| J1/J2 B5P-VH, J6 B5B-XH-A, headers | JST/KiCad standard footprints | ✓ |

Net-level sanity, re-derived: ENUM high level through R11 + R12 into R6 is 3.3 V × 10/12 =
2.75 V, above V_IH (0.7 × VDD ≈ 2.31 V). The buck ripple is ΔI ≈ 0.88 A at 6.8 µH / 500 kHz,
inside L1's 4.3 A Isat. The D2 standoff of 18 V is above the 13.2 V bus.

### 18.3 Revision 4b layout changes

- **Board 50 × 45.** 5 mm is inserted below the top connector strip (`geom.py`), and the
  M2 holes follow the corners.
- The status LED (D1 + R4) moves out of the crowded region-A cluster into the new gap above
  J2, and C3 (NRST) moves into the gap above U1. Region A keeps only the encoder filter and
  the DNP pull-ups.
- The pre-routes for LED and NRST are dropped (the router has room now). The +6 V riser under
  J2's body ends in the top strip as before.
- **ENUM_OUT moves from PA1 (pin 8) to PA7 (pin 14).** Pin 14 was spare. On the taller board,
  Freerouting still left ENUM_OUT and NRST open in 16 attempts (2–13 incomplete). ENUM_OUT started on U1's
  left side and had to cross the whole logic zone to R11/J2 on the right. Pin 14 is on the right
  side, next to R11. It is a plain GPIO either way, so firmware just changes the pin define.
  The schematic, expected-nets.json and §7.1 are updated; PA1 is now the spare.
- `autoroute.py` now launches all its Freerouting tries in parallel (8 by default) and keeps the
  best. That is the same wall-clock time as one try.
- **The +3V3 B.Cu backbone moves up into the new strip (y 10.6 absolute, was 14.81).** Before
  that, it ran directly under the R12/R6/R9/C4/R11 row. Every signal coming down from the top
  connectors then had to cross it on F.Cu, through the gaps between resistor pads. In 16 tries
  Freerouting always left NRST or ENC_SCL open. With the backbone moved, B.Cu under the row is
  free and only DBG_RX stayed open. That was closed by a pass that routed it alone against
  locked copper (§17).
- The routing pipeline is re-run end to end, so fixups_data.py is re-populated for this run.

## 19. Pre-order verification (2026-09-30)

These checks ran without hardware or JLC's order pages. The scripts are in `module-board/scripts/`,
and each writes a report to `fab/`. `build.py` now runs the silk and fab checks too.

### 19.1 Fab rules (`fabcheck.py` → `fab/fabcheck.txt`): 0 fail, 3 warn

Checked against the output files JLC receives: the drill file, the silk Gerbers and the
board geometry. Limits are from jlcpcb.com/capabilities (fetched 2026-09-30).

| Rule | JLC limit | This board |
|---|---|---|
| Drill sizes | 0.15–6.3 mm | 0.30, 0.40, 0.95, 1.00, 1.30, 1.70 mm (171 holes, all plated) |
| Hole to hole | 0.20 mm via / 0.45 mm pad | closest pair 0.40 mm edge to edge, and both are vias |
| PTH annular ring | ≥ 0.18 mm (0.25 recommended) | 0.35 mm minimum |
| Via ring | 0.15 / 0.25 mm via | 0.125 mm minimum (0.30 / 0.55 mm FB1 via) |
| Track / space | 0.10 / 0.10 mm | 0.20 mm track, 0.15 mm minimum rule clearance |
| SMD pad gap, different nets / mask dam | 0.15 / 0.10 mm | 0.183 mm (U3 pins 1–2; a bounding-box figure, so conservative) |
| Copper to edge | ≥ 0.20 mm | 0.30 mm rule |
| Silk line | ≥ 0.15 mm | Labels 0.15 mm. **WARN:** 235 strokes of 0.12 mm, from KiCad's standard footprint outlines. JLC prints them; they may just come out faint. |
| Silk text height | 1.0 mm stated minimum | **WARN:** 0.8–1.0 mm. At 1.0 mm, 26 labels collide in the dense pin rows (J_DBG, J_ENC, test points). 0.8 mm with a 0.15 mm stroke is kept on purpose. |

### 19.2 Silkscreen (`silkcheck.py` → `fab/silkcheck.txt`): 0 problems

The check is stricter than DRC. It measures each label's actual ink box against:

- pads, with a 0.15 mm gap;
- fitted part bodies (courtyards);
- footprint outlines;
- other labels;
- vias;
- the board edge.

Fixed in `silk.py`:

- **Underside:** the J_DBG pin names, the R1/R2 note and CHAIN OUT sat on pads. That is
  the 11 DRC "silk clipped by solder mask" warnings, now 0.
- **Underside:** the J_SERVO pin names, TP B and the TERM note were too close to pads.
- **Top:** the U2 reference sat on R9.
- The labels left over from the 40 mm frame are re-placed.
- Stitching-grid vias under a label are dropped (16 of them), so no label prints over a
  via.
- The U1/U2 reference stroke is now 0.15 mm (was 0.12).

The **board name** is "7SegmentDisplay-v0.1 / by DrewFerg". It is on the front, under
J_ENC, and on the back, lower right, with the date (2026-09). The one remaining DRC
item is J_PSU's own pin-1 arrow, which runs past the bottom edge. JLC trims silk outside
the board. The footprint is left unmodified, because editing it makes DRC report a
library mismatch.

### 19.3 BOM against JLC's catalog (local snapshot, stock as of Aug 2026)

All 30 BOM lines were looked up by LCSC number:

- **All 30 exist.**
- Each package matches its footprint.
- Each value and voltage matches the BOM comment.
- CPL and BOM designators agree (45 placed parts).

Voltage ratings against the rails:

| Part | Rating | Rail / stress |
|---|---|---|
| C7/C8 | 22 µF **35 V** X5R 1210 | 12 V rail; TVS clamp 29.2 V |
| C9/C10 | 47 µF 16 V X5R 1206 | 5.92 V |
| C1 | 220 µF **25 V** electrolytic | 5.92 V |
| C12/C13/C16 | 1 µF **50 V** (CL10A105KB) | ≤ 6 V |
| C6/C18 | 10 µF **10 V** (CL10A106KP) | 3.3 V only |
| C2–C4, C11, C14, C15 | 100 nF **50 V** X7R | all rails |
| FB1 | 200 mA | ~7 mA encoder |
| F1 | BSMD1812-200: 2 A hold, 4 A trip, 33 V | — |

Low stock: **L1 (FNR6045S6R8MT, 810 in stock)** is plenty for a few boards. Check it
again at order time.

### 19.4 Placement rotations (community correction table, needs JLC's preview)

The widely used JLCKicadTools / Bouni correction table lists corrections for 6 of our parts.
**Update (2026-09-30, after Drew's first upload):** JLC's actual preview was read part by part,
comparing its pink pin-1 dot with our silkscreen pin-1 mark. The corrections are now applied in the CPL by
`scripts/jlc_cpl.py`, shared with the audit:
- U1, U2, U4: +270°.
- U3, Q1: +180°.
- J5, J7, JP1 pin headers: +270°.
- Through-hole parts are placed at their pad-pattern centre (KiCad's origin is pin 1; JLC centres its model).

The table disagreed with the preview for C1 (it said 180°, the preview was already right) and
for Q1 (it said −90°, the preview needed 180°). Only the preview counts. **Re-check after every
upload** that pin 1 lands here (board viewed from the top):

| Ref | Package | CPL rot. | Table says add | Pin 1 must be |
|---|---|---|---|---|
| U1 | TSSOP-20 | 0 | 270 | top-left (dot toward J1 side, upper) |
| U2 | SOIC-8 | 0 | 270 | top-left |
| U4 | SOIC-8-EP | 180 | 270 | bottom-right |
| U3 | SOT-89 | 0 | 180 | top-left (tab = VIN, pin 2) |
| Q1 | SOT-23 | 90 | −90 | pin 1 (gate) bottom-left |
| C1 | CP_Elec 6.3×7.7 | 180 | 180 | + (pin 1) on the right |
| D1 LED | 0603 | 180 | — | cathode (pin 1) on the right |
| D2 SMAJ18A | SMA | 90 | — | cathode band at the bottom |
| D3 B5819W | SOD-123 | 270 | — | cathode band at the top |
| DZ1 | SOD-123 | 180 | — | cathode band on the right |

The through-hole connectors (J1/J2/J5/J6/J7/JP1) are keyed by their outlines. In the preview,
J1/J2's pin 1 must be at the **bottom** (the 12 V row).

### 19.5 Design math (re-derived independently)

| Item | Result | Verdict |
|---|---|---|
| **Buck output, R7/R8 = 88.7 k / 10.0 k (as first built)** | nominal **5.92 V** (not 5.90). Worst case (V_REF ±1.5 %, both 1 % resistors at opposite extremes): **5.73–6.12 V**. §6.2's "5.76–6.05 V" added the tolerances as 1.5 % + 1 %. The resistor-ratio term is actually ~1.8 % per resistor pair (0.9 × 2 %). | **Finding.** The worst case exceeds the servo's 6.0 V rating that §6.2 set out to respect. **Fix: R7 = 86.6 k (`C23121`, same UNI-ROYAL 0603WAF series)**. That gives 5.80 V nominal and 5.61–5.99 V worst case, and costs ~2 % servo speed. **APPLIED 2026-09-30** after an independent review agreed. Schematic, board field, BOM and §6.2 are updated. |
| ESP feed after D3 | ≤ 5.69 V worst case with 86.6 k (min ~5.16 V) | OK: inside the SuperMini LDO's window |
| L1 ripple / peak at a 2.5 A stall | 0.88–1.20 A p-p (13.2 V, L −20 %); peak ≤ 3.10 A | OK: Isat 4.3 A, rated 3.3 A |
| Output ripple | ~5 mV (2 × 47 µF derated to ~47 µF total) | OK |
| SY8205 loss at stall | ~0.5 W → +18 °C at 36 °C/W | OK |
| HT7333 | 12 mA idle (33 mW); ~46 mA transmitting into 2 × 120 Ω (120 mW, +15–24 °C) | OK: 300 mA part |
| Q1 AO3401A | 1.44 A → 97 mW; V_GS clamp 9.4–10.6 V vs ±12 V abs max; zener bias 32 µA | OK |
| F1 hold | 2 A at 25 °C vs 1.44 A stall draw. Polyfuse hold derates ~20 % by 60 °C (~1.6 A). | OK. Stalls are cut by the firmware watchdog (E4). |
| D2 TVS | V_RWM 18 V > 13.2 V; clamp 29.2 V < 30 V (Q1), 33 V (U4 abs max), 35 V (C7/C8) | OK |
| Traces (IPC-2221, 1 oz) | band 3.3 mm: +14 °C at 6.6 A, +17 °C at 7.2 A. 12 V local 0.8 mm: +5 °C. LX 1.0 mm: +11 °C. +6 V 1.2 mm: +8 °C at 2.5 A. | OK |
| Vias | 12 V tap: 2 × 0.4 mm = 2.2 A vs 1.44 A. Servo +6 V: 3 × 0.4 mm = 3.3 A vs 2.5 A. | OK |
| R3 termination | 33 mW of 100 mW when driven | OK |
| C17 feed-forward | zero at 17.9 kHz | OK (optional part) |
| Soft start | C15 100 nF → ~6 ms | OK |
| Status LED | ~1.3 mA | OK (dim but visible) |

Not checkable without hardware or the physical parts: T2–T5 (§12.1), the enclosure fit at 45 mm, JLC's preview, and the chain-cable stock.

### 19.6 Independent review (2026-09-30)

A second agent re-exported the netlist with kicad-cli and checked every net against this document, not
against `expected-nets.json`. It also re-ran DRC with schematic parity, re-parsed the board, and
re-derived the math.

- Q1/DZ1/D2/D3 orientation, the HT7333 and SY8205 pinouts, the band/F1 split, RS-485 polarity
  and ENUM isolation all agree.
- Its one push-back was R7, now applied.
- It also noted the schematic title block still said DESIGN-3; that is fixed.
- Its remaining points are the known pre-order gates: JLC preview rotations (§19.4), T2–T5, the
  enclosure fit and C1's height, and chain-cable stock.
- JLC's via-plugging option for U4's pad (§13 Q11) is an order-form choice.

The back-side date line is now `2026-09` (the DESIGN-4 tag was dropped at Drew's request).

### 19.7 Second independent review (2026-09-30)

A third agent re-ran ERC and DRC. It matched all 151 pin-to-net assignments between the
schematic netlist and the board, and checked the BOM and CPL. It found:

1. **U4's exposed pad had lost its 6 thermal vias. Confirmed, and fixed.**
   - Cause: `stitch.py --pads-only` deletes GND vias left from earlier runs, and spares U4's
     vias with a position window. That window was still in the 40 mm frame (y 31.5–34.5).
   - After the 5 mm shift the vias sit at y 37–39, so every revision-4b rebuild deleted them.
     §17's "6 in U4's exposed pad" was not recounted after the re-layout.
   - Fix: the window now uses `Y()`. The six locked 0.6/0.3 mm vias are restored on the
     board, and the two grid vias that had landed on the pad are removed.
   - `fabcheck.py` now FAILs if the pad has fewer than 6. The drill file in the Gerber zip
     was checked: all six are there.
   - The board name on the back moved down 0.8 mm to clear them.
2. **An older `module-board/gerber.zip` (50 × 40 mm, Drew's own export from 2026-09-29) sat
   beside the project.** It and its unzipped `gerber/` folder were **deleted on 2026-09-30** at
   Drew's request. The only release package is `module-board/fab/`
   (`m7sd-module-v0.1-gerbers.zip`, 50 × 45 mm).
3. **"About 2.3 mm of BUCK_LX is 0.8 mm": no change needed.** The pre-routed 1.0 mm LX
   trace runs unbroken from inside U4's LX pad (x 32.4) to inside L1's pad (x 37.0). The
   0.8 mm pieces are router copper running in parallel with it, plus the C14 bootstrap tie,
   so they add copper rather than narrow the path.

Via treatment: U4's pad vias are open on the pad side (the pad has a mask opening) and
tented underneath. Solder wicking into them is the known risk, and JLC's via plugging /
epoxy-fill option removes it (§13 Q11). It applies to every via and costs extra.

## Appendix — as-built specification (generated)

Generated by `module-board/scripts/gen_appendix.py` from the finished board, `.kicad_pro` and `routes.py`. It is not typed by hand, so it matches the files exactly. Coordinates are absolute mm on the 50 × 45 board, origin top-left, +y down, as KiCad shows them. The scripts' own coordinates are in the original 40 mm frame; `geom.Y()` adds 5 mm to every y below 7.45.

### A. Board setup

- **Outline:** 50 × 45 mm rectangle on Edge.Cuts. **Mounting:** 4 × ⌀2.2 mm Edge.Cuts circles at (3, 3), (47, 3), (3, 42), (47, 42).
- **Stack-up:** 2 layers, FR-4 1.6 mm, 1 oz outer copper, HASL, green mask, white silk (JLC defaults). All parts on F.Cu. Test pads TP1–TP6 are bare pads on B.Cu.
- **Rules (`.kicad_pro`):** min clearance 0.15, min track 0.15, min via ⌀0.5 / hole 0.3, via annulus 0.1, hole clearance 0.25, hole-to-hole 0.25, copper-to-edge 0.3, silk text ≥ 0.8 mm. Mask expansion 0; vias tented both sides.

| Net class | Track | Clearance | Via ⌀ / drill | Nets |
|---|---|---|---|---|
| Default | 0.25 | 0.2 | 0.6 / 0.3 | all other nets |
| Chain | 1 | 0.3 | 0.8 / 0.4 | `+12V_CHAIN` |
| Ground | 0.5 | 0.2 | 0.8 / 0.4 | `GND` |
| Power | 0.8 | 0.25 | 0.8 / 0.4 | `+12V_FUSED`, `+12V_LOCAL`, `/BUCK_LX` |
| Rail | 0.5 | 0.2 | 0.6 / 0.3 | `+6V`, `+3V3`, `/ENC_3V3`, `/ESP_5V`, `/SERVO_SIG` |

| Zone | Net | Layer | Outline (absolute) | Clearance | Min width | Pads |
|---|---|---|---|---|---|---|
| GND_TOP | `GND` | F.Cu | (0.35, 0.35) → (49.65, 0.35) → (49.65, 44.65) → (0.35, 44.65) | 0.25 | 0.2 | thermal, 0.5 mm spokes (priority 0) |
| 12V_CHAIN_BAND | `+12V_CHAIN` | B.Cu | (5.9, 28.9) → (43, 28.9) → (43, 32.2) → (9.65, 32.2) → (9.65, 41.3) → (6.95, 41.3) → (6.95, 32.2) → (5.9, 32.2) | 0.3 | 0.2 | solid (priority 2) |
| GND_BOT | `GND` | B.Cu | (0.35, 0.35) → (49.65, 0.35) → (49.65, 44.65) → (0.35, 44.65) | 0.25 | 0.2 | thermal, 0.5 mm spokes (priority 0) |

Pad overrides: J1.2, J2.2 and J3.2 (chain/PSU GND) connect **solid** to the GND pours (set in `fixups.py`); the +12V_CHAIN band connects solid to J1.1, J2.1, J3.1 and F1.1.

### B. Parts and placement

Position = footprint origin (KiCad). Rotation in degrees, CCW. DNP = on the board, not assembled (also left out of BOM/CPL). The CPL (`fab/*-cpl-jlc.csv`) has the same positions with y negated.

| Ref | Value | Footprint | LCSC | x | y | Rot | Side | Fit |
|---|---|---|---|---|---|---|---|---|
| C1 | 220u/25V | `CP_Elec_6.3x7.7` | `C2918361` | 31.4 | 28.3 | 180 | F | JLC |
| C2 | 100nF | `C_0603_1608Metric` | `C14663` | 17.11 | 19.5 | -90 | F | JLC |
| C3 | 100nF | `C_0603_1608Metric` | `C14663` | 20 | 11.8 | 0 | F | JLC |
| C4 | 100nF | `C_0603_1608Metric` | `C14663` | 32.4 | 15.9 | 180 | F | JLC |
| C6 | 10uF | `C_0603_1608Metric` | `C19702` | 14.6 | 30.9 | -90 | F | JLC |
| C7 | 22u/35V | `C_1210_3225Metric` | `C6120016` | 28.5 | 42.9 | 0 | F | JLC |
| C8 | 22u/35V | `C_1210_3225Metric` | `C6120016` | 30 | 33.6 | 180 | F | JLC |
| C9 | 47u/16V | `C_1206_3216Metric` | `C48543596` | 44.05 | 37.9 | 90 | F | JLC |
| C10 | 47u/16V | `C_1206_3216Metric` | `C48543596` | 40 | 43.4 | 180 | F | JLC |
| C11 | C11a 100nF X7R | `C_0603_1608Metric` | `C14663` | 22.45 | 1.8 | 90 | F | JLC |
| C12 | 1uF | `C_0603_1608Metric` | `C15849` | 24.9 | 26.9 | 90 | F | JLC |
| C13 | 1uF | `C_0603_1608Metric` | `C15849` | 14.6 | 27.8 | 90 | F | JLC |
| C14 | C_BS 100nF | `C_0603_1608Metric` | `C14663` | 34.5 | 39.3 | 90 | F | JLC |
| C15 | C_SS 100nF | `C_0603_1608Metric` | `C14663` | 34.5 | 36.2 | -90 | F | JLC |
| C16 | C_VCC 1uF | `C_0603_1608Metric` | `C15849` | 24.8 | 37.6 | -90 | F | JLC |
| C17 | 100p opt | `C_0603_1608Metric` | `C14858` | 24.8 | 31.4 | 0 | F | JLC |
| C18 | C11b 10uF | `C_0603_1608Metric` | `C19702` | 22.45 | 5.2 | 90 | F | JLC |
| D1 | LED red | `LED_0603_1608Metric` | `C2286` | 41.6 | 10 | 180 | F | JLC |
| D2 | SMAJ18A | `D_SMA` | `C571369` | 22.2 | 36.9 | 90 | F | JLC |
| D3 | B5819W | `D_SOD-123` | `C8598` | 17.1 | 28.7 | -90 | F | JLC |
| DZ1 | MM1Z10 10V | `D_SOD-123` | `C107591` | 18.75 | 43.75 | 180 | F | JLC |
| F1 | 2A hold 33V | `Fuse_1812_4532Metric` | `C7433877` | 18.35 | 35.5 | -90 | F | JLC |
| FB1 | 600R@100MHz | `R_0603_1608Metric` | `C1002` | 24.1 | 1.8 | -90 | F | JLC |
| J1 | J_CHAIN_IN  B5P-VH | `JST_VH_B5P-VH_1x05_P3.96mm_Vertical` | `C160318` | 7.35 | 30.42 | 90 | F | JLC |
| J2 | J_CHAIN_OUT  B5P-VH | `JST_VH_B5P-VH_1x05_P3.96mm_Vertical` | `C160318` | 41.56 | 30.42 | 90 | F | JLC |
| J3 | J_PSU  12V in (DNP) | `TerminalBlock_Phoenix_MKDS-1,5-2_1x02_P5.00mm_Horizontal` | `C474881` | 8.3 | 39.8 | 0 | F | DNP |
| J4 | J_ESP  ESP32 host (DNP) | `PinHeader_1x05_P2.54mm_Vertical` | `C492404` | 14.5 | 24.46 | 180 | F | DNP |
| J5 | J_SERVO | `PinHeader_1x03_P2.54mm_Vertical` | `C49257` | 30.1 | 5.6 | 90 | F | JLC |
| J6 | J_ENC  AS5600 B5B-XH-A | `JST_XH_B5B-XH-A_1x05_P2.50mm_Vertical` | `C157991` | 18.6 | 4.1 | 180 | F | JLC |
| J7 | J_DBG  SWD+UART | `PinHeader_1x06_P2.54mm_Vertical` | `C37208` | 30.1 | 1.95 | 90 | F | JLC |
| JP1 | JP_TERM: LAST MODULE ONLY | `PinHeader_1x02_P2.54mm_Vertical` | `C492401` | 35.5 | 21.08 | 180 | F | JLC |
| L1 | 6.8uH 4.3A | `L_Changjiang_FNR6045S` | `C168072` | 39.3 | 37.9 | 0 | F | JLC |
| Q1 | AO3401A | `SOT-23` | `C15127` | 18.35 | 40.5 | 90 | F | JLC |
| R1 | 4.7k DNP | `R_0603_1608Metric` | `C23162` | 24.1 | 5.2 | -90 | F | DNP |
| R2 | 4.7k DNP | `R_0603_1608Metric` | `C23162` | 25.75 | 5.2 | -90 | F | DNP |
| R3 | 120R | `R_0603_1608Metric` | `C22787` | 35.5 | 23.9 | 0 | F | JLC |
| R4 | 1k | `R_0603_1608Metric` | `C21190` | 38.5 | 10 | 0 | F | JLC |
| R5 | 100k | `R_0603_1608Metric` | `C25803` | 22.7 | 44.2 | 0 | F | JLC |
| R6 | 10k | `R_0603_1608Metric` | `C25804` | 22.5 | 14.6 | 0 | F | JLC |
| R7 | 86.6k 1% | `R_0603_1608Metric` | `C23121` | 24.8 | 34.5 | -90 | F | JLC |
| R8 | 10.0k 1% | `R_0603_1608Metric` | `C25804` | 26.6 | 33.7 | 90 | F | JLC |
| R9 | 100k | `R_0603_1608Metric` | `C25803` | 28 | 15.9 | 0 | F | JLC |
| R10 | 100R | `R_0603_1608Metric` | `C22775` | 38.7 | 5.45 | 0 | F | JLC |
| R11 | 1k | `R_0603_1608Metric` | `C21190` | 35.7 | 14.6 | 0 | F | JLC |
| R12 | 1k | `R_0603_1608Metric` | `C21190` | 19.3 | 14.6 | 0 | F | JLC |
| TP1 | +12V_LOCAL | `TestPoint_Pad_D1.5mm` | — | 23 | 41.3 | 180 | B | test pad |
| TP2 | +6V | `TestPoint_Pad_D1.5mm` | — | 44 | 33.9 | 180 | B | test pad |
| TP3 | +3V3 | `TestPoint_Pad_D1.5mm` | — | 18.15 | 28 | 180 | B | test pad |
| TP4 | RS485_A | `TestPoint_Pad_D1.5mm` | — | 38 | 24.8 | 180 | B | test pad |
| TP5 | RS485_B | `TestPoint_Pad_D1.5mm` | — | 37.5 | 18.54 | 180 | B | test pad |
| TP6 | SERVO_PWM | `TestPoint_Pad_D1.5mm` | — | 27 | 24 | 180 | B | test pad |
| U1 | STM32G030F6P6 | `TSSOP-20_4.4x6.5mm_P0.65mm` | `C529330` | 21.8 | 20.2 | 0 | F | JLC |
| U2 | GM3085E | `SOIC-8_3.9x4.9mm_P1.27mm` | `C269864` | 29.9 | 20.2 | 0 | F | JLC |
| U3 | HT7333 | `SOT-89-3` | `C19272223` | 21.3 | 26.9 | 0 | F | JLC |
| U4 | SY8205FCC | `SOIC-8-1EP_3.9x4.9mm_P1.27mm_EP2.514x3.2mm` | `C111875` | 29.5 | 38 | 180 | F | JLC |

### C. Netlist (every connected pin)

Read from the board's pads. It is identical to the schematic: DRC schematic parity is 0 and `audit/check_nets.py` compares four sources. Unconnected by design: U1 pins 3, 8, 15 (spare PC15, PA1, PB0-quad).

| Net | Pins |
|---|---|
| `+12V_CHAIN` | F1.1, J1.1, J2.1, J3.1 |
| `+12V_FUSED` | F1.2, Q1.3 |
| `+12V_LOCAL` | C7.1, C8.1, D2.1, DZ1.1, Q1.2, TP1.1, U4.3, U4.7, U4.8 |
| `+3V3` | C2.1, C4.1, C6.1, C13.1, FB1.2, TP3.1, U1.4, U2.8, U3.3 |
| `+6V` | C1.1, C9.1, C10.1, C12.1, C17.1, D3.2, J5.2, L1.2, R7.1, TP2.1, U3.2 |
| `/BUCK_BS` | C14.1, U4.1 |
| `/BUCK_FB` | C17.2, R7.2, R8.1, U4.5 |
| `/BUCK_LX` | C14.2, L1.1, U4.2 |
| `/BUCK_SS` | C15.1, U4.4 |
| `/BUCK_VCC` | C16.1, U4.6 |
| `/DBG_RX` | J7.5, U1.10 |
| `/DBG_TX` | J7.4, U1.9 |
| `/ENC_3V3` | C11.2, C18.2, FB1.1, J6.1, R1.1, R2.1 |
| `/ENC_DIR` | J6.5, U1.11 |
| `/ENC_SCL` | J6.4, R2.2, U1.1 |
| `/ENC_SDA` | J6.3, R1.2, U1.2 |
| `/ENUM_IN` | R6.1, R12.2, U1.7 |
| `/ENUM_IN_RAW` | J1.5, J4.5, R12.1 |
| `/ENUM_OUT` | R11.1, U1.14 |
| `/ENUM_OUT_RAW` | J2.5, R11.2 |
| `/ESP_5V` | D3.1, J4.1 |
| `GND` | C1.2, C2.2, C3.1, C4.2, C6.2, C7.2, C8.2, C9.2, C10.2, C11.1, C12.2, C13.2, C15.2, C16.2, C18.1, D1.1, D2.2, J1.2, J2.2, J3.2, J4.2, J5.1, J6.2, J7.6, R5.2, R6.2, R8.2, R9.2, U1.5, U2.5, U3.1, U4.9 |
| `/LED` | R4.1, U1.12 |
| `/LED_A` | D1.2, R4.2 |
| `/NRST` | C3.2, J7.3, U1.6 |
| `/Q1_GATE` | DZ1.2, Q1.1, R5.1 |
| `/RS485_A` | J1.3, J2.3, J4.3, R3.1, TP4.1, U2.6 |
| `/RS485_B` | J1.4, J2.4, J4.4, JP1.2, TP5.1, U2.7 |
| `/RS485_DE` | R9.1, U1.20, U2.2, U2.3 |
| `/RS485_RX` | U1.17, U2.1 |
| `/RS485_TX` | U1.16, U2.4 |
| `/SERVO_PWM` | R10.2, TP6.1, U1.13 |
| `/SERVO_SIG` | J5.3, R10.1 |
| `/SWCLK` | J7.2, U1.19 |
| `/SWDIO` | J7.1, U1.18 |
| `/TERM_B` | JP1.1, R3.2 |

### D. Hand-routed copper (locked; `routes.py`)

Placed before autorouting and locked, so the router works around it. Consecutive segments are merged into polylines. Everything else (signal nets) is Freerouting's result (§12.6), which the board file holds.

| Net | Layer | Width | Path (absolute) |
|---|---|---|---|
| `+12V_CHAIN` | F.Cu | 1.6 | (19.2, 33.3) → (19.2, 31.4) |
| `+12V_FUSED` | F.Cu | 0.8 | (18.35, 37.64) → (18.35, 39.56) |
| `+12V_LOCAL` | F.Cu | 0.8 | (19.3, 41.44) → (19.3, 41.3) → (26.6, 41.3) → (27.02, 41.72) |
| `+12V_LOCAL` | F.Cu | 0.8 | (22.2, 40) → (22.2, 41.3) |
| `+12V_LOCAL` | F.Cu | 0.5 | (20.4, 41.3) → (20.4, 43.3) |
| `+12V_LOCAL` | F.Cu | 0.6 | (27.02, 41.6) → (27.02, 39.91) |
| `+12V_LOCAL` | F.Cu | 0.4 | (26.4, 39.91) → (26.4, 38.63) |
| `+12V_LOCAL` | B.Cu | 0.4 | (26, 41.3) → (33.45, 41.3) → (33.45, 35.2) → (32.7, 34.55) |
| `+12V_LOCAL` | F.Cu | 0.3 | (33.45, 37.37) → (32.5, 37.37) |
| `+12V_LOCAL` | F.Cu | 0.4 | (32.7, 34.55) → (31.9, 34.55) |
| `/BUCK_LX` | F.Cu | 1 | (32.4, 38.63) → (37, 38.63) |
| `/BUCK_BS` | F.Cu | 0.4 | (32.4, 39.91) → (32.9, 40.08) → (34.3, 40.08) |
| `/BUCK_SS` | F.Cu | 0.3 | (32.4, 36.09) → (33.2, 36.09) → (33.8, 35.45) → (34.3, 35.45) |
| `/BUCK_VCC` | F.Cu | 0.3 | (26.3, 37.37) → (25.6, 37) → (25, 37) |
| `/BUCK_FB` | F.Cu | 0.3 | (26.6, 35.9) → (26.6, 34.7) |
| `/BUCK_FB` | F.Cu | 0.3 | (25, 35.32) → (26.6, 35.32) |
| `/BUCK_FB` | F.Cu | 0.25 | (25.57, 31.8) → (25.7, 32.3) → (25.7, 35.32) |
| `+6V` | F.Cu | 1.2 | (41.4, 39.4) → (44.05, 39.4) |
| `+6V` | F.Cu | 1.2 | (41.4, 40) → (41.4, 43.4) |
| `+6V` | F.Cu | 1.2 | (41.4, 36) → (41.4, 33.9) → (34.1, 33.9) → (34.1, 29) |
| `+6V` | F.Cu | 1.2 | (41.4, 33.9) → (44, 33.9) → (44, 7.4) |
| `+6V` | B.Cu | 1.2 | (44, 7.35) → (33.4, 7.35) → (32.64, 6.6) → (32.64, 5.6) |
| `+6V` | F.Cu | 0.6 | (34.1, 30.3) → (22.5, 30.3) → (21.8, 29.6) → (17.7, 29.6) → (17.1, 30) |
| `+6V` | F.Cu | 0.6 | (24.9, 30.3) → (24.9, 28.13) |
| `+6V` | F.Cu | 0.6 | (24.6, 27.6) → (23.3, 27.4) |
| `+6V` | F.Cu | 0.4 | (24.3, 30.3) → (24.02, 30.93) |
| `+6V` | F.Cu | 0.3 | (24.02, 31.87) → (24.02, 32.6) → (24.55, 33.28) |
| `/ESP_5V` | F.Cu | 0.5 | (17.1, 26.6) → (15.9, 25.4) → (14.5, 24.46) |
| `+3V3` | F.Cu | 0.4 | (19, 28.4) → (15.1, 28.57) → (14.6, 28.57) → (14.6, 30.12) |
| `/ENUM_OUT_RAW` | F.Cu | 0.3 | (36.52, 14.6) → (41.56, 14.58) |
| `/Q1_GATE` | F.Cu | 0.3 | (17.4, 42) → (17.1, 42.6) → (17.1, 43.4) |
| `/Q1_GATE` | F.Cu | 0.3 | (16.5, 42.7) → (17.1, 42.7) |
| `/Q1_GATE` | B.Cu | 0.3 | (16.5, 42.7) → (21.45, 42.85) |
| `/Q1_GATE` | F.Cu | 0.3 | (21.45, 42.85) → (21.88, 43.4) → (21.88, 44.2) |
| `/RS485_A` | F.Cu | 0.25 | (7.35, 22.5) → (9.2, 22.5) → (12.3, 19.4) → (14.5, 19.38) |
| `/RS485_B` | F.Cu | 0.25 | (7.35, 18.54) → (9.2, 18.54) → (10.9, 16.84) → (14.5, 16.84) |
| `/RS485_B` | B.Cu | 0.25 | (7.35, 18.54) → (10.4, 18.54) → (10.4, 25.75) → (36.8, 25.75) → (36.8, 18.54) |
| `/RS485_B` | B.Cu | 0.25 | (35.5, 18.54) → (41.56, 18.54) |
| `/RS485_B` | F.Cu | 0.25 | (33.3, 19.56) → (34.2, 19.1) → (35, 18.8) |
| `/RS485_A` | B.Cu | 0.25 | (7.35, 22.5) → (9.6, 22.5) → (9.6, 26.25) → (38, 26.25) → (38, 22.5) → (41.56, 22.5) |
| `/RS485_A` | F.Cu | 0.25 | (33.3, 20.84) → (33.9, 21.4) → (33.9, 23.2) → (34.4, 23.7) → (34.68, 23.9) → (34.68, 26.95) |
| `/RS485_A` | B.Cu | 0.25 | (34.68, 26.95) → (34.68, 26.25) |
| `+3V3` | F.Cu | 0.4 | (18.7, 28.4) → (18.15, 28.4) → (18.15, 25.9) → (16, 23.75) → (16, 19.2) → (16.9, 18.72) |
| `+3V3` | F.Cu | 0.25 | (17.4, 19) → (18.3, 19.22) |
| `+3V3` | F.Cu | 0.5 | (17.11, 18.72) → (17.23, 18.6) → (17.23, 10.6) |
| `+3V3` | B.Cu | 0.5 | (17.23, 10.6) → (32.77, 10.6) |
| `+3V3` | F.Cu | 0.5 | (32.77, 10.6) → (32.77, 17.89) → (32.38, 18.29) |
| `+3V3` | F.Cu | 0.5 | (32.77, 15.9) → (33.17, 15.9) |
| `+3V3` | F.Cu | 0.3 | (24.1, 2.62) → (24.1, 3.5) |
| `+3V3` | B.Cu | 0.4 | (24.1, 3.5) → (24.1, 10.6) |
| `/ENUM_IN` | F.Cu | 0.25 | (20.12, 14.6) → (21.68, 14.6) |
| `/ENUM_IN` | F.Cu | 0.2 | (21.3, 14.6) → (21.3, 20.8) → (20.92, 21.18) → (19.68, 21.18) |
| `/ENC_3V3` | F.Cu | 0.4 | (19.4, 4.4) → (25.75, 4.38) |
| `/ENC_3V3` | F.Cu | 0.4 | (19, 3.3) → (20.9, 1.6) → (21.4, 1.02) → (24.1, 0.97) |
| `/LED_A` | F.Cu | 0.25 | (39.32, 10) → (40.81, 10) |

| Via net | Position (absolute) | ⌀ / drill |
|---|---|---|
| `+12V_CHAIN` | (18.75, 31.4) | 0.8 / 0.4 |
| `+12V_CHAIN` | (19.65, 31.4) | 0.8 / 0.4 |
| `+12V_LOCAL` | (23, 41.3) | 0.6 / 0.3 |
| `+12V_LOCAL` | (26, 41.3) | 0.6 / 0.3 |
| `+12V_LOCAL` | (33.45, 37.37) | 0.6 / 0.3 |
| `+12V_LOCAL` | (32.7, 34.55) | 0.6 / 0.3 |
| `GND` | (28.95, 37) | 0.6 / 0.3 |
| `GND` | (28.95, 38) | 0.6 / 0.3 |
| `GND` | (28.95, 39) | 0.6 / 0.3 |
| `GND` | (30.05, 37) | 0.6 / 0.3 |
| `GND` | (30.05, 38) | 0.6 / 0.3 |
| `GND` | (30.05, 39) | 0.6 / 0.3 |
| `+6V` | (44, 33.9) | 0.8 / 0.4 |
| `+6V` | (44, 7.4) | 0.8 / 0.4 |
| `+6V` | (44, 6.6) | 0.8 / 0.4 |
| `+6V` | (43.2, 7) | 0.8 / 0.4 |
| `/Q1_GATE` | (16.5, 42.7) | 0.6 / 0.3 |
| `/Q1_GATE` | (21.45, 42.85) | 0.6 / 0.3 |
| `/RS485_A` | (34.68, 26.95) | 0.6 / 0.3 |
| `+3V3` | (18.15, 28) | 0.6 / 0.3 |
| `+3V3` | (17.23, 10.6) | 0.6 / 0.3 |
| `+3V3` | (32.77, 10.6) | 0.6 / 0.3 |
| `+3V3` | (24.1, 3.5) | 0.55 / 0.3 |

Plus: a locked 0.6/0.3 mm GND fan-out via beside every SMD GND pad (`stitch.py --pads-only`), then an unlocked 2.5 mm stitching grid wherever both layers are free GND (`stitch.py`). Grid vias under a silk label are dropped by `silk.py`.

### E. Silkscreen text

Placed by `silk.py`. Bottom text is mirrored so it reads from below. Only U1/U2 keep reference designators on silk; the rest are on the Fab layers. Stroke 0.15 mm.

| Side | Text | x | y | Height |
|---|---|---|---|---|
| top | SERVO | 42.4 | 5.45 | 0.8 |
| top | 7SegmentDisplay-v0.1 | 11 | 8.2 | 1 |
| top | by DrewFerg | 11 | 10.4 | 0.8 |
| top | U1 (ref) | 21.8 | 16 | 0.8 |
| top | TERM | 35.5 | 16.05 | 0.8 |
| top | U2 (ref) | 29.9 | 23.75 | 0.8 |
| top | IN | 5.1 | 33.9 | 0.9 |
| top | +12V | 8.3 | 33.9 | 0.8 |
| top | GND | 13.3 | 33.9 | 0.8 |
| top | OUT | 45.65 | 33.9 | 0.9 |
| bottom | DEBUG | 28.9 | 1.95 | 0.8 |
| bottom | ENCODER | 13.6 | 2.35 | 0.8 |
| bottom | DIO | 30.1 | 3.75 | 0.8 |
| bottom | CLK | 32.64 | 3.75 | 0.8 |
| bottom | RST | 35.18 | 3.75 | 0.8 |
| bottom | TX | 37.72 | 3.75 | 0.8 |
| bottom | RX | 40.26 | 3.75 | 0.8 |
| bottom | G | 42.8 | 3.75 | 0.8 |
| bottom | SERVO | 28.9 | 5.6 | 0.8 |
| bottom | DIR | 8.6 | 6.1 | 0.8 |
| bottom | SCL | 11.1 | 6.1 | 0.8 |
| bottom | SDA | 13.6 | 6.1 | 0.8 |
| bottom | G | 16.1 | 6.1 | 0.8 |
| bottom | 3V3 | 18.6 | 6.1 | 0.8 |
| bottom | G | 30.1 | 7.4 | 0.8 |
| bottom | + | 32.64 | 7.4 | 0.8 |
| bottom | S | 35.18 | 7.4 | 0.8 |
| bottom | R1/R2: fit if no I2C pull-ups | 13.6 | 7.45 | 0.8 |
| bottom | CHAIN IN | 7.35 | 12.2 | 0.8 |
| bottom | ESP | 14.5 | 12.2 | 0.8 |
| bottom | CHAIN OUT | 41.56 | 12.2 | 0.8 |
| bottom | EN | 16 | 14.3 | 0.8 |
| bottom | ENUM | 9.3 | 14.58 | 0.8 |
| bottom | ENUM | 43.25 | 14.58 | 0.8 |
| bottom | TP 485B | 37.5 | 16.79 | 0.8 |
| bottom | B | 16.8 | 16.84 | 0.8 |
| bottom | B | 9.3 | 18.54 | 0.8 |
| bottom | B | 43.25 | 18.54 | 0.8 |
| bottom | TERM JUMPER: | 34.1 | 19.2 | 0.8 |
| bottom | A | 16 | 19.38 | 0.8 |
| bottom | LAST MODULE ONLY | 34.1 | 20.4 | 0.8 |
| bottom | G | 16 | 21.92 | 0.8 |
| bottom | A | 9.3 | 22.5 | 0.8 |
| bottom | A | 43.25 | 22.5 | 0.8 |
| bottom | TP PWM | 23.2 | 24 | 0.8 |
| bottom | 5V | 16 | 24.46 | 0.8 |
| bottom | TP 485A | 33.97 | 24.8 | 0.8 |
| bottom | GND | 9.3 | 26.46 | 0.8 |
| bottom | GND | 43.25 | 26.46 | 0.8 |
| bottom | TP 3V3 | 18.15 | 29.9 | 0.8 |
| bottom | 12V | 9.3 | 30.42 | 0.8 |
| bottom | 12V | 43.25 | 30.42 | 0.8 |
| bottom | TP 6V | 44 | 35.6 | 0.8 |
| bottom | PSU 12V IN (head board) | 10.8 | 37.4 | 0.8 |
| bottom | 7SegmentDisplay-v0.1 | 36 | 40 | 1 |
| bottom | by DrewFerg | 36 | 41.6 | 0.8 |
| bottom | +12V | 8.3 | 42.3 | 0.8 |
| bottom | GND | 13.3 | 42.3 | 0.8 |
| bottom | 2026-09 | 36 | 43 | 0.8 |
| bottom | TP 12VL | 24.25 | 43.2 | 0.8 |

### F. Regenerating and verifying

From `pcb/v0.1/module-board/scripts/`:

```
python build.py            # schematic -> netcheck -> board -> route -> fixups -> stitch -> silk -> DRC/ERC -> fab -> verify
python build.py --no-route # stop after placement + hand-routed power (fast)
python verify.py           # read-only: every check on the files as they are (no rebuild)
"C:/Program Files/KiCad/10.0/bin/python.exe" gen_appendix.py   # refresh this appendix
```

A full rebuild re-runs Freerouting, whose result varies run to run. The kept board is the delivered file. After a rebuild, repopulate `fixups_data.py` from the DRC's "track has unconnected end" items, and run `autoroute.py --finish` if anything is left open. **The release package is `module-board/fab/` only.**

