# PCB v0.1 — Design document

**Board:** per-module servo driver for the Mechanical Seven Segment Display
**Status:** requirements and decisions COMPLETE. Ready for schematic capture. Nothing laid out yet.
**Date:** 2026-08-22, fully revised 2026-08-23
**Target:** KiCad 10.0.5 (installed), via `kicad-mcp`; fabricated and assembled by JLCPCB.

This is a **v0.1 proof of concept**. The goal is to get one design close enough to
correct that a 5-off order proves the architecture, not to ship a final board.

---

## 1. What this board is

One small PCB per digit module. A single off-board ESP32 holds the WiFi connection and
all application logic and drives a chain of these boards.

```
   12 V PSU ──┐
              ▼   ONE chain connector carries everything:
   ESP32 ───▶┌───────┐   3×12V · 3×GND · A · B · ENUM
   (header)  │ MOD 1 │══════╤═══════╤═══════╤═══  ... ══╤══ 120Ω term
             │ HEAD  │   ┌──┴──┐ ┌──┴──┐ ┌──┴──┐    ┌──┴──┐
             └┬─┬─┬──┘   │ MOD │ │ MOD │ │ MOD │    │ MOD │  ≥8, target 10
              │ │ └─ servo (3-pin, fed 6.0 V by THIS board's buck)
              │ └─── AS5600 breakout (5-wire cable)
              └───── nothing else. No tap wires, no external converter.

   Every board is identical. Only module 1 has the PSU + ESP32 leads fitted.
   Each board bucks 12 V → 6.0 V locally for its own servo (§6.45).
```

Each module board owns:

- a **microcontroller** running the closed-loop CR-servo control locally
- a **private I²C bus to its own AS5600** — the whole reason the MCU exists
- **servo PWM generated directly** — no PCA9685 anywhere in the system
- an **RS-485 transceiver** and an address it assigns itself by position
- a **12 V → 6.0 V synchronous buck** *on the board*, so every servo in the chain sees
  the same regulated voltage regardless of its position (§6.45)
- **pass-through power copper**, so the chain needs no separate bus (§6.1)

---

## 2. Inherited decisions — do not re-litigate

| Decision | Source | Consequence for this board |
|---|---|---|
| **Continuous-rotation servo**, not positional | HANDOFF-3 §5 (decided 2026-08-21) | No travel limit, no homing, 9→0 takes the short way. **An encoder is mandatory** — a CR servo has no absolute position sense at all. |
| **333 Hz servo frame rate** | HANDOFF-3 §2, §2.1 | PWM generator must do ≥333 Hz at ~1 µs resolution. |
| **AS5600 on the camshaft**, digits as absolute camshaft counts | PROTOTYPE-1 §0, HANDOFF-3 §1 | 10 × uint16 per module — **held on the ESP32 and pushed at boot**, not stored on the module (§11.1). |
| **Diametric magnet fitted, encoder healthy** | HANDOFF-3 §4, §8.1 | `AGC=80/128, MAG=2079`. The board doesn't need to solve the encoder. |
| **All modules move simultaneously** — hard requirement | PROTOTYPE-1 §8.1 | Peak current is N× one module. Staggering *movement* is off the table; staggering *power-on init* is still allowed. |
| **Per-module MCU** owning a private encoder bus | PROTOTYPE-1 §7.2 | AS5600's 0x36 is fixed in silicon. |
| **Fixed-width daisy chain** | PROTOTYPE-1 §7.1 | The cable between modules must not grow with module count. |
| **Encoder is in-product, not on a calibration jig** | Derived — §2.1 | Permanent encoder connector on every board. |
| **Encoder/camshaft alignment** | Your enclosure design | Solved mechanically. Not a board problem. |

### 2.1 Two questions that are now closed

**PROTOTYPE-1 §7.4 — encoder in product or on a jig?** That question assumed a
*positional* servo that knows its own shaft angle. HANDOFF-3 §5 chose CR, and a CR servo
cannot find a digit at power-up without an encoder. The jig option died with the 270°.

**No PCA9685.** Whichever MCU wins, it generates servo PWM directly from a hardware
timer. The 333 Hz finding survives unchanged — only the arithmetic moves, from a PCA9685
prescaler to a timer period register.

### 2.2 Open: which servo

You have not chosen between the **SM-S4303R** (analog, 5.1 kg·cm) and the
**SPT5525LV-360** (digital, ~26 kg·cm). **This board does not need you to decide** — both
are 4.8–6.0 V, both take a standard 3-pin lead, both run from the same firmware with
different `m`/`M` values (HANDOFF-3 §2.1, §7).

**Both were confirmed to accept a 3.3 V logic signal** — T1 on the SPT at 333 Hz and T1b
on the SM-S4303R at 200 Hz, both 2026-08-23 (§12.1). Neither is ruled out by the MCU
decision.

But it dominates the power budget by roughly **3.3×**, so §6 sizes everything for the
SPT. If you settle on the SM-S4303R, every current figure below drops by two-thirds and
the ceilings roughly double.

### 2.3 Bench findings that reshape the power argument (2026-08-23)

Two things established by direct observation, both of which change how §6 should be read:

| Finding | Consequence |
|---|---|
| **Torque is not the binding constraint.** Both CR servos drive the assembled cam without stalling at current test speeds, on a **5.1 V** rail. | The ~6 % torque gain from a regulated 6.00 V is a *nice-to-have*, not a fix. **Do not sell 12 V on torque.** |
| **The original 180° positional servos most likely failed on acceleration, not torque** — they snapped to position fast enough to **skip gear teeth**. | The critical variable is how fast the servo moves, which scales with supply voltage. This is what makes a *regulated* rail worth having (§6.45.6), and it reinforces that `M` (maxDrive) is a knob to raise carefully, not freely. |

**Net effect on the 12 V decision:** the torque argument drops out; the
power-distribution and speed-consistency arguments carry it on their own — and those were
always the stronger two.

---

## 3. Requirements

### Functional

| # | Requirement |
|---|---|
| F1 | Drive one CR servo closed-loop against one AS5600 to a commanded digit 0–9. |
| F2 | Accept "go to digit N" from a host over a chained bus, addressed individually. |
| F3 | Report status (busy / arrived / fault) and current encoder count back to the host. |
| F4 | Accept the 10-entry digit table and per-servo calibration **from the host at boot** and hold them in RAM. **The module stores nothing** — the ESP32 owns all persistent state (§11.1). |
| F5 | Allow the digit table to be captured/updated at runtime without reflashing. |
| F6 | All modules begin their move together, within a few ms. |
| F7 | Be bring-up-able standalone, with no host attached. |
| F8 | **Boards are physically identical** — no per-unit configuration at assembly. |

### Scale — the new driver

| # | Requirement |
|---|---|
| S1 | **≥ 8 modules on one chain and one power supply.** |
| S2 | Expandable meaningfully past 8 without redesigning the board. |
| S3 | **No mux, no I²C.** Addressing must not consume a shared address space that needs expanders. |
| S4 | Chain cable width constant regardless of module count. |

### Mechanical

| # | Requirement |
|---|---|
| M1 | **≤ 50 mm × 35 mm.** Target ~45 × 30 mm. |
| M2 | Servo plugs in directly — standard 3-pin 2.54 mm female lead, no adapter. |
| M3 | Encoder connects by a pluggable multi-wire cable to the AS5600 breakout. |
| M4 | **4 × M2 holes (⌀2.2 mm), centres 3.0 mm from both edges, one per corner** (§7.5.1). |
| M5 | **Slot-mounted**: 3 mm component keep-out along both long edges; all cables exit upward (§7.5.2). |

### Electrical / manufacturing

| # | Requirement |
|---|---|
| E1 | 2-layer board. |
| E2 | Every part orderable from JLCPCB with an LCSC number, SMD **or** through-hole. |
| E3 | Board arrives assembled apart from `J_PSU` and `J_ESP`, which ship as bare THT pads by choice (§9.2). **Nothing fine-pitch is ever hand-soldered.** |
| E4 | Per-module overcurrent protection so a jam trips something rather than cooking a servo. |
| E5 | Local bulk capacitance. |
| E6 | Test points on power, both buses, and the servo signal. |

> **Correction to an earlier assumption in this project:** JLCPCB *does* assemble
> through-hole parts. Evidence is in this repo — `temp/pcb/dowjames-v5.1/.../bom.csv`
> lists JST `S5B-XH-A` (`C263757`) and a 1×4 2.54 mm socket (`C2897386`), both
> catalogued by JLC as `弯插` (right-angle THT), on a board that arrived fully
> assembled. Connectors are chosen on merit, not on SMD-vs-THT.

---

## 4. Decision: inter-module bus

### 4.1 One factual correction first

The stated reason for rejecting I²C — *"can't expand past 8 without a mux"* — rests on a
misconception that PROTOTYPE-1 §7.3 already corrects:

> *"There is no 8-module limit on I²C. The 8 was the TCA9548A's channel count, not the
> bus. 7-bit addressing gives 112 usable addresses; with a per-module MCU each module
> picks its own."*

The mux was only ever needed because six **AS5600s** share one fixed address. Once each
module has its own MCU hiding its own encoder, that problem is gone and I²C would scale
to ~112 modules with no expander.

**The decision to drop I²C still stands** — just for different and better reasons: it is
single-ended, capacitance-limited to a metre or two, has no error detection beyond ACK,
and one wedged slave holding SDA low kills the entire display. Those are real, and they
matter more at 20 modules than at 6. So: no I²C. The premise was wrong; the conclusion
is right.

### 4.2 The options

| | **RS-485 multi-drop** ⭐ | UART ring | CAN | SPI |
|---|---|---|---|---|
| Wires in chain | 2 (A,B) + GND | 1 per hop + GND | 2 (H,L) + GND | 4 + CS |
| Topology | **parallel bus — all taps identical** | point-to-point hops | parallel bus | bus + per-node CS |
| Max nodes | **256** (1/8-unit-load transceiver) | latency-limited | ~110 | CS-limited |
| Parts / module | transceiver **$0.15** | none | transceiver + *CAN-capable MCU* | none |
| Broadcast "all go now" | **inherent — one frame, all hear it** | propagates hop by hop | inherent | awkward |
| One module dies | **bus unaffected** | everything downstream dies | bus unaffected | depends |
| Noise immunity | **excellent (differential)** | poor (single-ended TTL) | excellent | poor |
| Error detection | protocol-level (add CRC) | protocol-level | **hardware CRC + retransmit** | none |
| Cable length | hundreds of m | short hops only | hundreds of m | board-level only |
| Addressing | needs a scheme (see §5) | free, positional | needs a scheme | positional by CS |
| Host side | one transceiver on the ESP32 | native UART | ESP32 has TWAI built in | native |
| Proven in your repo | **adamgmakes, 45 modules** | — | — | ruled out, §7.3 |

**Recommendation: RS-485 half-duplex.**

1. **It scales past the requirement without thinking about it.** A 1/8-unit-load
   transceiver allows 256 nodes. S1 asks for 8; this gives 256 and the practical
   ceiling ends up set by power (§6), not by the bus.
2. **Simultaneous movement falls out for free (F6).** RS-485 is a parallel bus — a
   broadcast frame arrives at every module in the same bit-time. No sync wire, no
   staggering, no accumulating skew. The UART ring cannot do this; it propagates.
3. **It is the only option here where one dead module doesn't take others with it.**
   For an unattended clock that matters more than anything else in this table.
4. **Cost collapsed on inspection.** I expected ~$0.70/module. The **GM3085E**
   (`C269864`) is **3–5.5 V**, 256 nodes, 1 Mbps, ±15 kV ESD, SOP-8, **$0.117**, with
   **295 847 in stock** — cheaper than the DIP switch it replaces. Its wide supply range
   matters for §7: it works at either 3.3 V or 5 V logic, so **the transceiver does not
   constrain the MCU choice.**
5. **adamgmakes runs 45 modules on this exact bus** with an ATtiny1616 on each. That is
   the closest existing proof to what we're building.

**CAN's hidden cost is what rules it out.** The transceiver is cheap, but a CAN
*controller* is not — the cheap MCUs in §7 don't have one, so CAN forces either a
pricier MCU or an MCP2515 plus a crystal. It buys hardware CRC and retransmit that a
70 cm bus in a wooden case does not need.

**The UART ring's one genuine advantage** is free positional addressing. §5 gets that
back on RS-485 for the cost of one wire.

### 4.3 Practical RS-485 details

| Item | Decision |
|---|---|
| Termination | 120 Ω at **both physical ends only**. On-module: 2-pin header + removable shunt, silkscreened "TERM — LAST MODULE ONLY". Tool-free, no soldering. |
| Fail-safe bias | Pull-up on A, pull-down on B, **once on the host** — not per module, or they'd parallel. |
| Direction control | DE/RE tied together to one MCU pin. Simple and universal. |
| Baud | GM3085E is rated 1 Mbps. 115.2–250 kbps is ample — a digit command is a handful of bytes. |
| Protocol | Add a CRC. RS-485 gives you a clean differential wire, not a reliable message. |

### 4.4 Bus, not ring — what the chain actually is electrically

Worth being explicit, because "daisy-chained" describes the *cabling* and hides what is
really going on.

**RS-485 is a shared multi-drop bus.** `A` and `B` pass **straight through** every board,
so every module is connected to the same two wires, in parallel. You wire it
neighbour-to-neighbour because that is convenient, but electrically there is one bus and
everybody is on it.

```
              ┌── one shared pair: every module hears every frame ──┐
   ESP32 ═════╪══════╤══════════╤══════════╤══════════╤═════════════╪═══
   120R       │   ┌──┴──┐    ┌──┴──┐    ┌──┴──┐    ┌──┴──┐          │  120R
   term       │   │MOD 1│    │MOD 2│    │MOD 3│    │MOD 4│          │  term
              │   └──┬──┘    └──┬──┘    └──┬──┘    └──┬──┘          │
              │      └─ENUM──▶──┴─ENUM──▶──┴─ENUM──▶──┘             │
              │        point-to-point, does NOT pass through        │
              └────────────────────────────────────────────────────┘
```

**So the connector carries two fundamentally different kinds of signal:**

| Signal | Topology | On the board |
|---|---|---|
| `A`, `B` | **shared bus** | pass straight through, `J_DAT_IN` pin → `J_DAT_OUT` pin, plus a stub to the transceiver |
| `12V`, `GND` | shared, pass-through | same, on 3 pins each (§6.1) |
| `ENUM` | **point-to-point** | `ENUM_IN` is an MCU **input**; `ENUM_OUT` is a separate MCU **output**. Deliberately NOT connected to each other. |

That asymmetry is the whole trick: the shared bus makes every module reachable and lets
one broadcast frame move all ten digits at once, while the one non-shared wire is what
gives each module a sense of *where it is* (§5).

**Three consequences worth knowing:**

1. **Every module hears everything.** Addressing is done in the protocol, not the wiring.
   A broadcast "GO" frame is free — no round-robin, no per-module message.
2. **A dead module does not break the bus.** Its neighbours still talk to the host,
   because `A`/`B` are just copper passing through. **This is the main reason RS-485 beat
   a UART ring** (§4.2) — in a ring each module *retransmits*, so one failure cuts
   everything downstream. Note the exception: a dead module *does* break the `ENUM` chain,
   so enumeration would stop there and the host would report a shorter display. That is a
   useful diagnostic, not a silent failure.
3. **Termination goes at the two physical ends only** — the host and the last module.
   Fitting the shunt on every module would load the bus into uselessness.

---

## 5. Decision: addressing

I²C is gone, so an address is now purely a protocol number — nothing constrains it to a
shared 7-bit space. That opens up the option that was previously too clever.

| | **Chain auto-enumeration** ⭐ | DIP switch | Programmed at flash time |
|---|---|---|---|
| Extra parts | none (1 wire, 2 GPIO) | switch **$0.52** + 4 pins | none |
| Boards identical (F8) | **yes** | yes | **no** — each unit differs |
| Address matches physical position | **yes, automatically** | only if set correctly by hand | only if tracked by hand |
| Swap a module | **just works** | must re-set the switch | must reflash |
| Host learns module count | **yes, free** | no | no |
| Max modules | unlimited | 16 (4-way) | unlimited |
| Effort | protocol work | trivial | trivial |
| Solderless (your constraint) | yes | yes | yes |

**Recommendation: chain auto-enumeration.**

Each board has `ENUM_IN` and `ENUM_OUT`, wired neighbour-to-neighbour. The host drives
the first module's `ENUM_IN`.

1. At boot every module is unaddressed and holds `ENUM_OUT` inactive.
2. Host broadcasts *"unaddressed module with ENUM_IN asserted: you are address N."*
3. Exactly one module qualifies. It takes N, then asserts its own `ENUM_OUT`.
4. Repeat with N+1 until nobody answers — the host now also knows how many modules exist.

Why this is the right answer *here specifically*: **for a numeric display, physical
position IS the address.** The leftmost module must be the most significant digit. With a
DIP switch that correspondence is maintained by hand and silently breaks when someone
swaps a module; with enumeration it is structural. It also satisfies F8 exactly, deletes
the most expensive passive on the board, and hands you module-count detection for free.

**Solder jumpers are ruled out regardless** — you don't solder and JLC won't bridge them
at assembly.

**The cost:** it is the only decision in this document that is protocol work rather than
a part choice, and there is nothing on the bench to test it against yet. If it turns into
a time sink during bring-up, the fallback is to hard-code addresses over the debug UART
per board — no board change needed, since the debug header is there anyway (F7).

---

## 6. Decision: power — and how far this actually scales

You asked how far past 8 we can reasonably go. The answer is set almost entirely by
**supply current**, and the servo choice moves it by 2.5×. §6.45 revisits the 12 V
question in full and reverses the earlier recommendation.

> ### ⚠ Where the current figures come from — UPDATED
>
> **The SPT5525LV-360 now has vendor figures** (found 2026-08-23, §6.45.2):
> **50 mA idle / 1.2 A rated / 2.5 A stall**, 4.8–6.0 V. Every table below uses
> **1.25 A** per module (1.2 A servo + 50 mA logic) for the SPT. This replaces the
> earlier 1.5 A guess, which was ~25 % pessimistic.
>
> **The SM-S4303R is still an estimate** — 0.45 A, class-typical for its size and
> torque, not from a datasheet.
>
> **Neither is a bench measurement**, and vendor servo figures are optimistic by
> convention. The stall figure in particular deserves a meter: it sets the regulator's
> current limit and the fuse. Servo current is a property of the servo and the cam load,
> both of which are on the bench today — a PCB would measure the identical number.
> Meter in series through a digit change; record peak and duration.

### 6.0 Why this does not block ordering v0.1

You asked whether we should build boards first to get real numbers. **Yes — and the
current measurement is not a reason to wait**, for two reasons:

1. **A board would not tell us anything new about servo current.** It's set by the servo
   and the cam, both of which are on your bench now.
2. **The board can be made current-agnostic for pennies.** The only parts the number
   touches are the power connector and the fuse. Specifying the *larger* connector costs
   about $0.15, and the fuse is a footprint that can ship as a 0 Ω link. So v0.1 is
   designed for the worst case (SPT servo, 1.25 A running / 2.5 A stalled) and simply
   doesn't care if the real number turns out to be a fraction of that. With the 12 V
   buck of §6.45 the board becomes *more* current-agnostic, not less: the regulator's
   5 A limit and 160 °C shutdown absorb whatever the servo actually does.

What genuinely *does* gate the board is mechanical — and **that is now settled too**
(§7.5): 50 × 35 mm max, 4 × M2 holes at 3.0 mm inset, 3 mm rail keep-out on both long
edges. Everything else is over-spec'd cheaply and refined in v0.2.

### 6.1 Power topology: daisy-chain vs tapped bus — REVISED

**This section previously stated a hard rule that power must never pass through a
module. That rule was derived for a 6 V bus and the 12 V decision in §6.45 overturns
it.** Daisy-chained power — PSU into module 1, every other module fed by its neighbour,
exactly the topology you want — **works at 12 V and does not work at 6 V.**

Drop to the last module, daisy-chained through 2.54 mm connectors (~30 mΩ per hop for
the V+/GND pair):

| N | **12 V + buck** | | 6 V direct | | First-hop current (12 V) |
|---|---|---|---|---|---|
| 6 | 0.42 V | ✅ | 0.79 V | ✅ | 4.0 A |
| **8** | **0.71 V** | ✅ | 1.35 V | ✗ | 5.3 A |
| **10** | **1.09 V** | ✅ | 2.06 V | ✗ | 6.6 A |
| 12 | 1.54 V | ✅ | 2.92 V | ✗ | 7.9 A |
| 16 | 2.69 V | ✅ | 5.10 V | ✗ | 10.6 A |
| 20 | 4.16 V | ✅ | 7.88 V | ✗ | 13.2 A |
| 24 | 5.94 V | ✗ | 11.25 V | ✗ | 15.8 A |

*(budgets: 12 V bus → 5.00 V before the buck loses regulation; 6 V bus → 1.20 V before
the servo drops below its 4.8 V minimum)*

**This is the single most practical consequence of going to 12 V.** It is not about wire
gauge or module ceilings — it is that **the one-connector-chain architecture becomes
possible.** No separate fat power bus, no tap wires, no external anything: one cable
between neighbours carrying power and data, and a single PSU entry on the head board.

#### What daisy-chaining costs, stated honestly

1. **Every board carries the whole chain's current, not just its own.** The head board
   passes 6.6 A at N=10. That is a copper question, and it is easily met: **2.0 mm of
   2 oz copper (or 4.0 mm of 1 oz) carries 6.6 A at a 10 °C rise** per IPC-2221. A poured
   plane makes it a non-issue. Size the power copper on *every* board for N × 0.66 A,
   since all boards are identical.
2. **The connector, not the copper, is the binding constraint.** A 2.54 mm contact is
   rated ~3 A, so the power rails need parallel pins:

   | N | First-hop current | Pins per rail @ 3 A | Heat in that connector |
   |---|---|---|---|
   | 8 | 5.3 A | 2 | 0.42 W |
   | **10** | **6.6 A** | **3** | **0.44 W** |
   | 12 | 7.9 A | 3 | 0.63 W |
   | 16 | 10.6 A | 4 | 0.84 W |

   At N=10 with a single pin per rail the connector would burn **1.31 W** — that is the
   part that gets hot and eventually fails. With three pins per rail it drops to 0.44 W
   spread across three contacts. **Use 3 pins for V+ and 3 for GND.**
3. **One bad contact kills everything downstream.** A tapped bus degrades gracefully; a
   daisy chain does not. This is the real robustness cost, and it is why §14 lists
   connector quality as a risk.

#### The free upgrade path

Because both ends of the chain are electrically identical, **feeding the PSU into both
the first *and* last module halves the first-hop current and quarters the voltage drop**
— with no board change at all. That takes the ceiling from ~20 modules to ~40. Worth
knowing about; not worth doing at 10.

#### Recommendation

**Daisy-chained power on a single chain connector, 12 V, 3 pins per rail.** It is what
you asked for, it is simpler to build, and the 12 V decision is what makes it viable.
The tapped bus stays documented above as the fallback if the display ever grows past
~20 modules or if connector reliability becomes a problem in practice.

### 6.2 Fallback topology: the tapped bus

**Not the recommended topology** — §6.1 recommends daisy-chaining, which is what you
asked for and what 12 V makes possible. This section is kept because a tapped bus is the
escape hatch if the display ever outgrows the daisy chain (past ~20 modules) or if
connector reliability disappoints.

Maximum modules before the furthest one browns out, continuous bus, 70 mm pitch:

| Servo | Bus | 18 AWG | 16 AWG | 14 AWG |
|---|---|---|---|---|
| SM-S4303R | 6 V direct | 39 | 50 | 63 |
| SPT5525LV | 6 V direct | **25** | **31** | **40** |
| SM-S4303R | 12 V + buck | 114 | 144 | 182 |
| SPT5525LV | 12 V + buck | **71** | **90** | **113** |

*(injecting at both ends roughly doubles every figure)*

### 6.3 The actual ceiling is the power supply

| N | SM-S4303R @ 6 V | SPT @ 6 V | SPT @ 12 V + buck |
|---|---|---|---|
| **8** | 4.0 A / 24 W | **10.0 A / 60 W** | **5.3 A / 63 W** |
| **10** | 5.0 A / 30 W | **12.5 A / 75 W** | **6.6 A / 79 W** |
| 12 | 6.0 A / 36 W | 15.0 A / 90 W | 7.9 A / 95 W |
| 16 | 8.0 A / 48 W | 20.0 A / 120 W | 10.6 A / 127 W |
| 20 | 10.0 A / 60 W | 25.0 A / 150 W | 13.2 A / 158 W |
| 24 | 12.0 A / 72 W | 30.0 A / 180 W | 15.8 A / 190 W |
| 30 | 15.0 A / 90 W | 37.5 A / 225 W | 19.8 A / 238 W |

Note that **12 V does not reduce power** — it increases it very slightly, through buck
losses of ~3 %. What it buys is **1.89× less current**, plus regulation (§6.45.6).

### 6.35 At your actual target of 8–10, the wiring is easy

The tables above were sized for 24+. Your stated target is **minimum 8, ideally 10**, and
at that scale the whole problem relaxes. Droop to the furthest module, continuous tapped
bus, 70 mm pitch:

| N | Servo | 20 AWG | 18 AWG | 16 AWG | 14 AWG |
|---|---|---|---|---|---|
| **8** | SM-S4303R | 0.084 V | 0.053 V | 0.033 V | 0.021 V |
| **8** | SPT5525LV | 0.210 V | 0.132 V | 0.083 V | 0.052 V |
| **10** | SM-S4303R | 0.128 V | 0.081 V | 0.051 V | 0.032 V |
| **10** | SPT5525LV | **0.320 V** | **0.202 V** | 0.127 V | 0.080 V |
| 12 | SPT5525LV | 0.454 V | 0.286 V | 0.180 V | 0.113 V |
| 16 | SPT5525LV | 0.792 V | 0.499 V | 0.313 V | 0.197 V |
| 20 | SPT5525LV | **1.223 V ✗** | 0.770 V | 0.484 V | 0.305 V |

*(budget: 5.5 V supply → 0.70 V; 6.0 V supply → 1.20 V)*

**At the 8–10 target every cell passes, on every gauge, including 20 AWG.** At 10 modules
with the heavy servo on 18 AWG the drop is 0.20 V against a 1.20 V budget — six times the
margin. The supply still has to deliver 12.5 A, but the *wiring* is a non-problem at this
size. Note what this does **not** say: the servos still see 5.68–6.00 V depending on
position, which is the argument §6.45.6 makes for regulating on the board.

### 6.4 The answer to "how far can we go?"

| Modules | SM-S4303R | SPT5525LV-360 |
|---|---|---|
| **8** (requirement) | trivial — 4.0 A, a phone charger's worth | easy — 10.0 A on 6 V, or **5.3 A on 12 V** |
| **10** (target) | trivial — 5.0 A | easy — 12.5 A on 6 V, or **6.6 A on 12 V** |
| **16** | easy — 8 A | comfortable — 20 A, needs 16 AWG and a real supply |
| **25** | comfortable — 12 A | **practical ceiling** on 6 V direct — 31 A |
| **40–70** | fine | needs 12 V + per-module buck (§6.45) |

**Headline:** with the light servo this design reaches ~39 modules on 6 V / 18 AWG
without changing anything. With the heavy servo, **~25 is the practical ceiling on a 6 V
bus**; a 12 V bus with a buck on each board takes that to **~71**. §6.45 argues the 12 V
path is worth taking even at 10 modules, for reasons other than the ceiling.

None of these ceilings are set by the bus (256 nodes), the addressing (unlimited), or the
board. They are set by how much current one supply and one pair of wires can carry — and
by the servo current — now a vendor figure (§6.45.2), still not a bench measurement.

### 6.45 Can the bus be 12 V, with the board stepping it down? — **YES**

> **To be unambiguous: this is a circuit *on our PCB*, not an external module.**
> One 5 × 4 mm IC, one 6 × 6 mm inductor and four capacitors, placed and soldered by JLC
> alongside the MCU and the transceiver. **No external UBEC, no in-line brick, nothing
> between the board and the servo.** The UBEC below is cited only as proof that
> "servo fed from a switching buck" is ordinary engineering — it is not a part to buy.

**Short answer: yes, it works, it is cheap, and it is precisely how the RC industry
already powers servos of this class.** I researched this properly rather than reasoning
from the earlier answer, and the earlier answer was too narrow: it addressed *"12 V
**without** a switching regulator"*, which really is impossible. **Your question is
different, and the answer to it is yes.**

#### 6.45.1 The existence proof

This is not a novel architecture that needs proving out. It is the most common way
servos are powered anywhere in the world:

| Evidence | What it shows |
|---|---|
| **HobbyWing UBEC-3A** — a stock RC part: **5.5–26 V in → 5 V or 6 V @ 3 A out**, switching, 43 × 17 × 7 mm, metal shield + integrated filter, reverse-polarity protection | Exactly our requirement (12 V in, 6 V out, ≥3 A), already a commodity product |
| **The SPT vendor's own recommendation for the SPT5525LV-360 is "3 A BEC and above"** | A BEC *is* a buck converter. **The manufacturer of your servo recommends powering it from a switching step-down.** |
| Every 3S–6S RC plane, heli and rover ever built | Servos are fed from a buck off an 11.1–22.2 V pack as standard practice |

If the worry was that a servo would misbehave on switched power, that concern is
retired. Servos have their own internal drive electronics and a large input capacitor;
they are one of the least ripple-sensitive loads on the board.

> **A likely source of the objection:** "buck converter" often means those blue
> LM2596 / MP1584 modules with a trimmer pot — bulky, needing adjustment, easy to
> mis-set, and a known source of flaky projects. That is a fair thing to dislike.
> What is proposed here is a different object: **one 5 × 4 mm IC, one inductor and four
> capacitors, soldered by JLC, with the output voltage fixed permanently by two
> resistors.** Nothing to adjust, nothing to knock out of tune.

#### 6.45.2 New — real current numbers for your servo

Manufacturer specification for the **SPT5525LV-360**, which replaces my previous
class-typical guesses:

| | Value |
|---|---|
| Quiescent / idle | **50 mA** |
| **Rated (running) current** | **1.2 A** |
| **Stall ("blocking") current** | **2.5 A** |
| Voltage | 4.8–6.0 V |

These are vendor figures, not bench measurements — but they are far better than an
estimate, and every table in §6 now uses them. My earlier 1.5 A working figure was ~25 %
pessimistic; the 2.5 A stall figure is new, and it is what the regulator must survive.

#### 6.45.3 The one method that genuinely cannot work

| Method | Loss per module @ 1.2 A | @ 2.5 A stall | Verdict |
|---|---|---|---|
| **Synchronous buck** | **~0.23 W** | ~0.76 W | **works — see below** |
| Linear regulator (LDO) | (12−6) × 1.2 = **7.2 W** | **15 W** | **impossible** — a heatsinked TO-220, ten times over, on a 50 × 35 mm board |
| No regulation | — | — | 12 V into a 6 V servo destroys it |

So the original claim survives in its narrow form: **12 V with no switching regulator is
not possible.** With one, it is easy.

#### 6.45.4 The part that does it

Searched against the live JLCPCB catalogue. The obvious cheap candidates fail on voltage
rating, and one part is clearly correct:

| Part | LCSC | Vin | Iout | Package | Price | Stock | Verdict |
|---|---|---|---|---|---|---|---|
| **SY8205FCC** (Silergy) | `C111875` | **4.5–30 V** | **5 A** | SOIC-8-EP | **$0.438** | 16 438 | ⭐ **the right part** |
| MT2492 | `C89358` | 4.5–**16 V** | 2 A | SOT-23-6 | $0.046 | 345 078 | rejected — 16 V is too close to a 12 V bus (see hot-plug below), and SOT-23-6 has ~5× the thermal resistance |
| SY8120IABC | `C479076` | 4.2–**18 V** | 2 A | SOT-23-6 | $0.095 | 146 876 | rejected — same two problems, less severely |
| TPS54331DDAR | `C90761` | 3.5–28 V | 3 A | SOIC-8-EP | $0.421 | 47 961 | non-synchronous — needs an external Schottky, lower efficiency |
| MP1584EN | `C15051` | 4.5–28 V | 3 A | SOIC-8-EP | $2.93 | 10 000 | works, 7× the price |

**SY8205FCC datasheet figures** (read from the datasheet, not assumed):

| Parameter | Value | Why it matters here |
|---|---|---|
| Input range | 4.5–**30 V** | 2.5× headroom over a 12 V bus |
| Output current | 5 A | vs 2.5 A servo stall — **2× margin** |
| RDS(on) top / bottom | **70 / 40 mΩ** | sets the losses below |
| Bottom-FET current limit | **5 A min** | a stalled servo does *not* trip it |
| θ_JA (SO8E) | **36 °C/W** | very good — exposed pad |
| Switching frequency | 500 kHz | small inductor |
| Soft-start | **externally programmable** (Tss = Css × 0.6 V / 10 µA) | lets us stagger inrush across N modules |
| Protection | over-current limit, **thermal shutdown at 160 °C with auto-recovery** | a jammed cam shuts that module's regulator down and recovers, instead of cooking the servo |

#### 6.45.5 Thermals — the question that usually kills this idea

12 V → 6 V is a **50 % duty cycle**, the most comfortable operating point a buck has.
Computed from the datasheet RDS(on), 500 kHz, θ_JA = 36 °C/W, 40 °C ambient inside an
enclosure:

| Servo state | I_out | IC dissipation | Junction rise | T_j | Efficiency |
|---|---|---|---|---|---|
| idle | 0.05 A | 0.02 W | 0.8 °C | 41 °C | — |
| **running (rated)** | **1.2 A** | **0.17 W** | **6.2 °C** | **46 °C** | **96.9 %** |
| **stalled** | **2.5 A** | **0.51 W** | **18.5 °C** | **59 °C** | 95.2 % |
| beyond spec | 3.0 A | 0.70 W | 25.0 °C | 65 °C | 94.5 % |

**Even permanently stalled, the junction sits at 59 °C against a 125 °C limit.** There is
no thermal problem, no heatsink, and no thermal reason to hesitate. Efficiency is ~97 %,
better than the 90 % I had been assuming — which makes every 12 V figure in §6 slightly
better than previously stated.

#### 6.45.6 What 12 V actually buys

Per-module bus current drops from **1.25 A to 0.66 A — 1.89×**. But the current is the
lesser prize. The real one is regulation:

| | 6 V bus, no regulator | **12 V bus + per-module buck** |
|---|---|---|
| Bus current per module | 1.25 A | **0.66 A** |
| Bus current, 10 modules | 12.5 A | **6.6 A** |
| **Droop budget** | 1.20 V | **5.00 V** (buck needs ≥ ~7 V in) |
| Voltage at the servo | **varies with position in the chain** | **6.00 V at every module, always** |
| Max modules, 18 AWG | 25 | **71** |
| Max modules, 20 AWG | 19 | **55** |
| Supply needed at N=10 | 6 V @ 12.5 A | **12 V @ 6.6 A** |
| Supply sourcing | 6 V is **not** a standard switcher rail | **12 V is the most common rail there is** |
| One module stalling | drags the bus down for **everyone** | **contained** — its own buck absorbs it |

Three of those rows matter more than the current saving:

1. **Supply sourcing.** This is the strongest *present-day* argument, and it applies at
   N=10, not just at scale. A 12 V / 8–10 A brick is a $15 commodity. A genuine 6 V /
   12.5 A supply is an RC-hobby speciality item, and the fallback (a 5 V supply trimmed
   up to 5.5 V) costs servo torque — which this mechanism does not have to spare.
2. **Every module sees exactly 6.00 V — and it is *speed*, not torque, that this
   protects.** Bench testing has since shown torque is not the binding constraint (§2.3):
   both CR servos drive the cam without stalling, and the original 180° servos failed by
   **snapping to position fast enough to skip gear teeth**. So the thing worth holding
   constant along the chain is how fast a servo moves for a given pulse width — and that
   is directly proportional to supply voltage. On a 6 V bus at N=10 / 20 AWG the last
   module sits at 5.68 V and therefore runs measurably slower than the first, so `m`/`M`
   tuning found on one module would not transfer to the next. With a buck per module the
   spread is **zero**. Given that acceleration is the variable that has actually broken
   this mechanism before, holding it constant is the more valuable half of the argument.
   (The torque spread is real too, but small — see §2.3.)
3. **Fault containment.** A servo hitting a jam pulls 2.5 A. On a shared 6 V bus that is
   everyone's problem. Behind a buck it is one module's problem, and that buck's current
   limit and thermal shutdown handle it locally.

#### 6.45.7 What it costs

| Item | LCSC | Unit |
|---|---|---|
| SY8205FCC buck IC | `C111875` | $0.4377 |
| 6.8 µH 3.3 A shielded inductor, 6 × 6 mm | `C168072` | $0.0718 |
| 22 µF 25 V X5R 1210 input cap × 2 | `C2918488` | $0.1600 |
| 22 µF 10 V 0805 output cap × 2 | — | $0.0200 |
| 100 nF / 10 nF / bootstrap / soft-start caps | — | $0.0100 |
| Feedback divider, 2 × 0402 1 % | — | $0.0040 |
| SMAJ18A TVS, hot-plug clamp | `C571369` | $0.0407 |
| **Total per module** | | **$0.74** |
| **Total for a 10-module display** | | **$7.45** |

Board area for the whole stage is roughly **20 × 13 mm ≈ 260 mm²**, about **15 %** of a
50 × 35 mm board. That is the genuine cost — not the money.

#### 6.45.8 The four real risks, honestly

| # | Risk | Severity | Mitigation |
|---|---|---|---|
| 1 | **Switching noise reaching the AS5600.** A 500 kHz switching node on the same board as the cable to a Hall-effect angle sensor. | **The one to take seriously** | ams certifies the AS5600 to **Class B EMC, explicitly for operation near switching regulators**. Their required mitigation: **100 nF as close to VDD as physically possible, plus a 10 µF bulk cap in parallel — specifically called out for when the AS5600 sits near a switching regulator.** Add a ferrite bead or RC filter on the encoder supply at the connector; put the encoder connector at the opposite end of the board from the buck; keep the switching loop tight. Our encoder is on a **cable**, which helps (distance) and hurts (the cable is an antenna) — so filter at the connector, not only at the sensor. |
| 2 | **Hot-plug ringing.** Plugging a module into a live 12 V bus forms an LC tank from bus inductance and the input cap; it can ring to ~2× the bus voltage, i.e. ~24 V. | Kills a 16 V or 18 V part instantly | Exactly why the **30 V** SY8205 is specified and the $0.046 MT2492 is not, plus an SMAJ18A TVS (`C571369`, $0.041). **Margin checked:** the TVS clamps at 29.2 V worst case; the SY8205's absolute-maximum PVIN is **33 V** — so the pairing has 3.8 V of headroom even at the TVS's full 13.7 A surge rating. Cost of the fix: $0.04. |
| 3 | **N more switching supplies = N more things to fail.** | Moderate | Real and unavoidable. Offset by the failure being contained to one digit rather than the bus, and by thermal shutdown with auto-recovery. |
| 4 | **Constant-power load = negative incremental resistance.** Bucks draw *more* current as the bus sags, which can in principle oscillate against bus inductance. | **Not a problem here — checked** | \|R_neg\| = V²/P. At N=10: 1.76 Ω against 0.029 Ω of 18 AWG bus — **60× margin**. At N=20, 15×. At N=40, 4×. Only becomes interesting past ~50 modules. |

Inrush is a non-issue: soft-start is programmable with one capacitor, so all N regulators
ramp over ~5–10 ms instead of slamming the supply.

#### 6.45.9 Two variants that also work

- **One buck per *group* of 2–4 modules.** A middle path: 12 V bus with a small local
  6 V island shared by a few neighbours. Cuts the regulator count 3–4× and keeps most of
  the sourcing benefit, but gives up per-module regulation and fault containment, and
  needs a second board type. Worth knowing about; not worth building.
- **24 V instead of 12 V.** Halves the current again, and 6/24 = 25 % duty is still well
  inside the SY8205's min-on-time. But it doubles switching loss, is a less common brick,
  and buys nothing needed below ~50 modules. **12 V is the right choice.**

#### 6.45.10 Verdict

**It is possible, it is cheap, and on the evidence I now think it is the better
architecture — including at the target of 10 modules.**

Bucks had been ruled out, so this is a call to make rather than one to assume. What
changed the recommendation is not the scaling argument (a 6 V bus reaches 25 modules on
18 AWG, well past the target) but three things that bite immediately:

1. The servo's own manufacturer recommends a BEC — a buck — as its power source.
2. **12 V is easy to buy at 7 A; 6 V at 12.5 A is not.**
3. Every module sees an identical, regulated 6.00 V, so tuning transfers between modules.

Against that: $7.45, 15 % of the board area, and one genuine EMI risk with a documented
$0.04 mitigation.

**The counter-argument, stated fairly:** v0.1 exists to prove the *architecture* —
RS-485, auto-enumeration, closed-loop servo control against a private encoder. Adding a
switching supply beside a magnetic sensor introduces a failure mode that could confound
those tests, on a board that cannot be reworked by hand. If v0.1 should answer as few
questions as possible, 6 V direct is the conservative choice and it comfortably meets
every stated requirement.

**Recommendation: 12 V + per-module buck, with encoder-supply filtering treated as a
first-class layout requirement rather than an afterthought.** See §6.5 for the updated
rail table.

### 6.5 Rail decision

Revised after the §6.45 research. All figures now use the SPT vendor spec (1.2 A rated,
2.5 A stall) and the measured-from-datasheet buck efficiency of ~97 %.

| | **12 V + per-module buck** ⭐ | 6 V direct | 5 V direct |
|---|---|---|---|
| Regulator per module | **buck, $0.74 all-in** | logic LDO only (~50 mA) | logic LDO only |
| Board area cost | **~20 × 13 mm ≈ 15 % of the board** | negligible | negligible |
| Droop budget | **5.00 V** | 1.20 V | 0.20 V |
| Voltage at each servo | **regulated 6.00 V, every module** | falls along the chain | falls along the chain |
| Servo **speed** consistency (§2.3) | **identical on every module** | drifts along the chain | drifts along the chain |
| Servo torque | max, uniform | max at the head only | −6 % — real but not decisive |
| Ceiling with SPT, 18 AWG | **71** | 25 | ~17 |
| Supply at N = 10 | **12 V @ 6.6 A — commodity** | 6 V @ 12.5 A — RC-hobby speciality | 5 V @ 12.5 A — commodity, but torque cost |
| Stalled module | **contained by its own buck** | drags the whole bus | drags the whole bus |
| EMI near the encoder cable | **500 kHz switching node — real, mitigable** | none | none |
| Parts that can fail per module | +1 regulator | — | — |

> ### ✅ DECIDED 2026-08-23: 12 V bus + per-module buck
> Confirmed by Drew — *"I still would like 12 V for overall power distribution."*
> The rail question is closed. What remains open is layout execution, chiefly the
> encoder-supply filtering of §6.45.8.

**Recommendation: 12 V + per-module buck.**

Changed from the previous recommendation of 6 V direct, on the strength of the evidence
in §6.45 — chiefly that the servo vendor recommends a BEC, that 12 V at 7 A is a
commodity supply while 6 V at 12.5 A is not, and that per-module regulation makes servo
tuning transfer between modules instead of drifting along the chain. Thermals turned out
to be a non-issue (59 °C junction at full stall) and the cost is $7.45 for a ten-module
display.

**5 V direct is rejected outright** — on the droop budget, not on torque. 0.20 V of
headroom is uncomfortably tight for a bus that has to survive a 2.5 A stall transient.
(The ~6 % torque it also gives up is real but, per §2.3, not decisive — torque is not the
binding constraint on this mechanism.)

**6 V direct remains a legitimate fallback**, and is the right answer if v0.1 should
answer as few questions as possible: it meets every stated requirement (25 modules on
18 AWG against a target of 10) and removes the one genuine EMI risk. The cost of taking
it is a v0.2 respin if the display ever grows past ~25, plus living with a non-standard
supply rail.

**The EMI risk is the thing to design against, not the thing to avoid the architecture
over.** ams certifies the AS5600 for operation near switching regulators; the mitigation
is 100 nF + 10 µF at the sensor's VDD, a filter on the encoder supply at the board
connector, and physical separation between the buck and the encoder connector. Treat all
three as layout requirements, not optional extras.

### 6.6 On-board power parts

| Part | Purpose | Note |
|---|---|---|
| **Buck, 12 V → 6.0 V** — SY8205FCC `C111875` + 6.8 µH `C168072` + caps | servo rail | §6.45.4. 5 A part, 2.5 A worst-case load. Output fixed by a 1 % divider — nothing adjustable. |
| **TVS, SMAJ18A** `C571369` | hot-plug clamp on the 12 V input | §6.45.8 risk 2. Non-optional on a 12 V bus. Clamps at 29.2 V against the SY8205's 33 V absolute max. |
| **Logic LDO** — note the input rail | MCU, transceiver, encoder | ~50 mA. **A 6 V-max LDO such as the ME6211 `C82942` has zero margin from a 6.0 V rail** — use a higher-rated part: **HT7333** `C19272223` (20 V in, 300 mA, SOT-89, $0.048) or AMS1117-3.3 `C18723569` (15 V in, $0.039). Dissipation from 6 V: 2.7 V × 50 mA = **135 mW**. Trivial. |
| Encoder supply filter | ferrite bead or RC + 10 µF at the encoder connector | §6.45.8 risk 1. **A layout requirement, not an optional extra.** |
| Polyfuse | E4 | Size against the *stall* current (2.5 A on 6 V, 1.4 A on 12 V), not the rated current. |
| Bulk cap 470–1000 µF | E5 | Covers microsecond spikes **only**. It cannot cover tens of ms of acceleration current — that needs farads. Don't over-trust it. |
| Reverse polarity | **P-FET ideal diode, per module** | §6.7.4. At one module's 0.66 A a P-FET costs 23 mW against a Schottky's 260 mW. Per-module, not once at the supply, because each board must also survive being plugged in backwards. |

---

### 6.7 What the SparkFun Servo pHAT actually does — and what to take from it

Worth settling because it is the one piece of powered hardware on the bench today, and
because the recollection of how it is powered turned out not to match the schematic.

**Source: the actual Eagle schematic**, `sparkfun/Pi_Servo_Hat` → `Hardware/Pi_Servo_pHAT.sch`,
parsed part by part (174 parts, 89 after removing test points, fiducials and passives).

#### 6.7.1 The complete list of active parts on the pHAT

| Ref | Part | Function |
|---|---|---|
| U1 | **PCA9685** | 16-channel PWM generator |
| U2 | SN74LVC1G32 | single OR gate (serial routing) |
| U3 | CH340C | USB-to-serial |
| Q2, Q5, Q7, Q9, Q12 | **DMG2305UX** P-channel MOSFET, 20 V / 4.2 A / 52 mΩ | **ideal-diode power-path switches** |
| Q3, Q6, Q8, Q10 | dual PNP (SOT-363) | gate drive for the above |
| Q11 | dual NPN | gate drive |
| Q1, Q4 | 2N7002 | level shifting |
| F2 | **PPTC fuse, 16 V / 2.5 A hold, 5 A trip** | over-current protection |
| C5 | 100 µF electrolytic | servo rail bulk |
| J20 / J19 / J21 / J1 | USB-C / Qwiic / RVR / Pi 40-pin | connectors |
| JP2 / JP3 / JP4 | FUSE BP, I2C, PI ISO | solder jumpers |

#### 6.7.2 ⚠ There is no voltage regulator on the pHAT. None. Not a buck, not an LDO.

The power nets in the schematic are `USB-5V`, `SERVO`, `PI-5V` and `RVR-5V`. The `3.3V`
net comes **in from the Pi** through the 40-pin header — the pHAT *consumes* 3.3 V, it
does not make it.

**The pHAT is a 5 V power *router*, not a converter.** Those five P-channel MOSFETs form
ideal-diode OR-ing between the USB-C input, the RVR input and the Pi, so power can come
from whichever source is present without back-feeding the others. USB-C 5 V passes
**straight through** to the servo rail and to the Pi.

#### 6.7.3 What this means for the prototype

#### The apparent contradiction, and its resolution

The bench PSU **is** a 12 V-capable supply, and the pHAT **has** been running from it.
Both statements are true, and the servos have still only ever seen 5.1 V. Here is why.

**The PSU** ([RasTech B0CLV6WB4L](https://www.amazon.com/dp/B0CLV6WB4L)) is a **27 W GaN
USB-C Power Delivery charger sold as a Raspberry Pi 5 adapter**. Its headline rating is
**5.1 V / 5 A**. The 9 V / 12 V / 15 V profiles it also advertises are **PD-negotiated
options**, not a switch or a selector. A USB-C PD source outputs **5 V by default** and
moves to a higher profile *only when the sink explicitly requests one* over the CC lines.

**The pHAT cannot make that request.** From the schematic nets:

```
NET CC1:  J20.CC1  →  R11.2      R11.1 → GND     (5.1 kΩ)
NET CC2:  J20.CC2  →  R10.2      R10.1 → GND     (5.1 kΩ)
```

Two **5.1 kΩ pulldowns to ground on CC1 and CC2** — the textbook `Rd` resistors that
declare "I am a plain USB-C sink, give me default USB power." And there is **no PD
controller IC anywhere on the board**: the only ICs are the PCA9685, the CH340C and an
OR gate. **No PD PHY means no negotiation is physically possible.**

**So the supply offers up to 15 V, the pHAT asks for nothing, and the supply delivers
5.1 V. Every time.** The 12 V on the label has never reached a servo.

| Belief | What the schematic says |
|---|---|
| "the 12 V PSU powers the servos directly" | The PSU is a **PD charger defaulting to 5.1 V**; the pHAT's 5.1 kΩ CC pulldowns can only ever request default power. **Servos have seen 5.1 V.** |
| "it steps down to 5 V / 3.3 V to power a Raspberry Pi" | It passes **5.1 V** to the Pi unchanged. The **Pi's own on-board regulators** make 3.3 V — which is where that memory most likely comes from. |
| "it has no external parts" | Correct — but only because it never converts anything. |

#### Three consequences

1. **There is no step-down circuit on the pHAT to leverage.** The answer to "does it use
   something we could use?" is no — because it does not do the job at all.
2. **The bench has been running at 5.1 V, and 12 V is genuinely new territory** rather
   than something the prototype has already proven.
3. **But the torque cost of that has been small — much smaller than a linear model
   suggests.** The SPT's own two data points are **24 kg·cm @ 4.8 V and 26 kg·cm @ 6.0 V**
   — a 25 % voltage increase buying only **8.3 %** more torque. Interpolating, 5.1 V gives
   ~24.5 kg·cm, so **moving the bench to a regulated 6.00 V is worth roughly 6 % torque,
   not the ~15 % a naive linear scaling would predict.** Worth having; not a fix for a
   torque problem.

> **⚠ Correction — an earlier inference here was wrong.** I previously argued from the
> pHAT's 2.5 A PPTC that six modules could not have moved simultaneously. **They did** —
> Drew has run all six original MG995 servos at once, confirmed by direct observation.
> Two mistakes: I applied the *SPT's* 1.2 A rated figure to MG995s, which are smaller
> servos, and I treated a polyfuse hold current as a hard cutoff.
>
> The corrected arithmetic: an **MG995 draws ~10 mA idle and 170–400 mA running under
> light load** (up to 1.2 A stalled). Six of them turning a cam is **~2.1 A — under the
> 2.5 A hold current.** It fits, with nothing to spare. And a PPTC's "hold" is a
> *hold-indefinitely* rating, not a trip threshold; brief bursts above it pass, because
> trip time at 2× hold is seconds, far longer than a digit change.
>
> **This also explains the observation that it "ran, but not smoothly or fast"** — six
> servos sitting right at the fuse's hold current, on a 5.1 V rail, with everything
> sagging together. Exactly what running at the limit looks like.
>
> `JP2` (FUSE BP) is a normally-open jumper, so the fuse is active unless bridged.

> **⚠ Do not put 12 V into the pHAT's USB-C connector.** The board would partly survive
> it — the fuse is rated 16 V and the P-FETs 20 V — but **12 V would land directly on the
> servo rail and on `PI-5V`**, destroying any connected servo and any connected Pi.
> Please confirm what is actually plugged into the bench supply before the next run.

#### 6.7.4 The one thing genuinely worth stealing

**The P-channel MOSFET ideal-diode power path** (DMG2305UX, 20 V / 4.2 A / 52 mΩ).

This is a better reverse-polarity protection scheme than the series Schottky the BOM
currently implies. A diode costs ~0.4 V and, at 6.6 A on the head board, **2.6 W**. The
same job through a 52 mΩ P-FET costs 6.6² × 0.052 = **2.3 W** — no better at that
current, so on the head board it needs a lower-RDS(on) part; but at a single module's
0.66 A it is 23 mW versus 260 mW for a diode, an order of magnitude better.

**Adopt it**: one P-FET in the V+ path, source to the incoming rail, gate pulled to GND
through a resistor and clamped by a Zener. Reverse polarity simply does not conduct. It
also protects against a module being plugged in backwards. Note the pHAT's `FUSE BP`
solder jumper as a precedent for making protection bypassable during bring-up — we
should not copy that, since JLC will not bridge solder jumpers for us.

#### 6.7.5 The PCA9685 still does not come with us

Unchanged from §2.1 — the module MCU generates servo PWM directly on a hardware timer.
The pHAT's role in this project ends when the first module board works.

---

## 7. Decision: module MCU

Re-derived from what this board actually has to do, with no carry-over assumptions.

### 7.1 What the job needs

| Resource | Needed | Why |
|---|---|---|
| GPIO | **~10** | see allocation below |
| UART | 1 | RS-485 |
| I²C master | 1 | AS5600 — **hardware, because RS-485 freed the peripheral** |
| 16-bit timer w/ compare output | 1 | servo PWM, 333 Hz at ~1 µs |
| NVM | **none** | the ESP32 owns all persistent state and pushes it at boot (§11.1) |
| Flash | ≥8–10 KB | control loop + RS-485 protocol + enumeration |
| RAM | ~1 KB | |
| Programmer | must be buyable | you own none of them |

Note what dropped out versus the I²C plan: **auto-enumeration deleted the 4 DIP pins**,
and **RS-485 freed the hardware I²C for the encoder**, so the bit-banged AS5600 driver is
no longer forced. Requirements are now modest enough that MCU choice is genuinely open.

### 7.2 The shortlist

**ESP32-C3 is dropped** — you're right that it's overkill: $3.24 and an unused WiFi radio
on every board, when the whole point is that the ESP32 lives off-board and does the
networking once. **CH32V003 is dropped** too: $0.29 is attractive but it costs a full
firmware rewrite in the WCH SDK, and at 10 modules the saving is $7.

That leaves the two you're weighing.

> **Superseded in part by §7.6.** This shortlist was drawn up while 5 V capability was
> still required and the module was still expected to hold state. Both constraints are
> now gone, so §7.6 re-runs the survey across the whole field — including PY32F003 and
> CH32V003 with real JLC pricing — and reaches the same conclusion for better reasons.

### 7.3 ATtiny1616 vs STM32G030F6 — the deep comparison

| | **ATtiny1616-MNR** | **STM32G030F6P6** |
|---|---|---|
| LCSC | `C507118` | `C529330` |
| Price | $1.00 | **$0.80** |
| JLC stock | 4 532 | **14 821** |
| Package | VQFN-20 3×3 (also SOIC-20) | **TSSOP-20** |
| Core | 8-bit AVR @ 20 MHz | **32-bit Cortex-M0+ @ 64 MHz** |
| Flash | 16 KB | **32 KB** |
| SRAM | 2 KB | **8 KB** |
| **Supply range** | **1.8 – 5.5 V** | **2.0 – 3.6 V** ⚠ |
| NVM for calibration | **256 B true EEPROM**, byte-writable, 100 k cycles | none — **flash emulation**, 2 KB page erase, 10 k cycles |
| Servo PWM | TCA0, 0.4 µs/tick | TIM1/TIM3, **0.125 µs/tick** |
| I²C / UART | 1 / 1 — exactly enough | 2 / 2 — spare of each |
| DMA | no | yes, 5 channels |
| Programmer | UPDI dongle **~$10** | ST-Link clone **~$3** |
| Arduino core | megaTinyCore (mature) | STM32duino (mature) |
| Precedent in your repo | **adamgmakes, ATtiny1616 + RS-485, ×45 modules** | none |
| Ecosystem for people rebuilding your project | niche — UPDI is unusual | **ubiquitous — everyone has an ST-Link** |

Three of those rows actually decide it. The rest is noise, because both chips are
massively over-specified for one servo loop.

> ### ✅ RESOLVED 2026-08-23 — T1 passed. **The servo accepts a 3.3 V signal.**
>
> Bench result, driving the servo signal directly from ESP32-C3 `GPIO 10` via LEDC at
> 333 Hz, 12-bit — the same quantisation the PCA9685 was using, so the logic level was
> the only variable:
>
> | | 3.3 V (LEDC on GPIO) | 5 V (PCA9685) |
> |---|---|---|
> | All ten digits landing | **yes** | yes |
> | Direction coherence | correct | correct |
> | Deadband from `n` | ±85 … ±95 µs | ±115 µs (earlier run) |
> | `k` burst at `m200` | 0 counts | **0 counts — identical** |
> | `g` stall reports | +30 … +86 counts | **+68 … +86 — identical** |
>
> **The two builds behave the same.** The `k`=0 and the stall messages appear at *both*
> voltages, so they are a property of the cam detent and the loop tolerance, not of the
> signal (see §12.2). The deadband spread across runs — 85, 95, 115 — is measurement
> scatter of roughly ±15 µs; no trend should be read into it, and neither should the
> 1555 → 1495 neutral difference.
>
> **Consequence: the STM32G030F6's 3.3 V ceiling is no longer a risk, and it is the
> choice.** See the recommendation at the end of this section.

#### ⚠ The supply range is the real fork

**The STM32G0 tops out at 3.6 V. It cannot run at 5 V.** That cascades:

| | ATtiny @ 5 V | STM32 @ 3.3 V |
|---|---|---|
| Servo signal level | **5 V — same as the pHAT drives today** | **3.3 V — never tested on your servo** |
| AS5600 supply | 5 V (AGC full-scale 255) | 3.3 V — **matches your bench exactly** (AGC 128) |
| RS-485 transceiver | GM3085E, 3–5.5 V ✓ | GM3085E, 3–5.5 V ✓ — **neutral** |

I expected the transceiver to punish the 3.3 V option. It doesn't: the **GM3085E**
(`C269864`) spans 3–5.5 V for $0.117, so it works either way. That removes what would
have been the STM32's biggest hidden cost.

So the fork narrows to one honest unknown: **will the servo accept a 3.3 V logic signal?**
Every bench run so far has driven it through the Servo pHAT, whose level shifters present
5 V. Most hobby servos threshold around 0.5 × Vcc — at a 6 V rail that's 3.0 V, so 3.3 V
would just clear it — but "just clears it" is not a design margin, and the SPT is a
digital servo whose input stage isn't documented.

> ### ✅ That test was run on 2026-08-23. Both servos passed.
>
> Full results in §12.1 (T1, T1b) and in the banner above. The 3.3 V ceiling is no longer
> a risk, so every row in the table above that favours the STM32 now applies without
> qualification.

#### The other two rows that matter

**Flash headroom — a genuine ATtiny risk.** `servo-cr.ino` is a REPL-heavy sketch: `S`
health check, `k` burst measurement, `Y` probe, `T` table dump, plus all their format
strings. On AVR, `printf` and string constants are expensive. Add the RS-485 protocol and
the enumeration state machine and **16 KB could bind.** It's manageable — trim the module
REPL to what standalone bring-up actually needs (§11) and let the ESP32 host the rich
diagnostics — but it's real work the STM32's 32 KB simply doesn't require.

#### What "no EEPROM, flash emulation instead" actually means

The one place the ATtiny is genuinely better, so it is worth stating plainly rather than
waving at.

| | ATtiny1616 | STM32G030F6 |
|---|---|---|
| Non-volatile store | **256 B of real EEPROM** | none — program flash only |
| Write granularity | one byte | **erase a whole 2 KB page, then write** |
| Endurance | ~100 000 cycles | ~10 000 cycles |
| During a write | CPU carries on | **CPU stalls** |

"EEPROM emulation" is a library that hides that difference: it reserves a couple of flash
pages, appends each new record rather than overwriting, and compacts to the other page
when full — so wear is spread and it *looks* like byte-addressable storage. ST ships
X-CUBE-EEPROM; STM32duino ships an `EEPROM.h` shim over the same idea.

**Why it is a small problem here:** what we persist is the digit table (10 × uint16) plus
a dozen calibration ints — **about 60 bytes** — and it is written only when a module is
calibrated or a digit re-captured. That is a handful of writes per module across its
entire life, not one per move. Against ~10 000 cycles, the headroom is enormous.

**Verdict: real work, negligible risk.** Budget an afternoon for the storage layer and
move on. If the design ever needed frequent writes — a move counter, say — this would
flip the decision, so don't add one casually.

#### Recommendation — ✅ DECIDED: STM32G030F6

The test ran and both servos passed, so the one thing that favoured the ATtiny is gone.
See §7.6 for the full field survey and §7.6.5 for the final head-to-head.

**Order a $3 ST-Link (or any CMSIS-DAP clone) with the boards.** Nothing can be flashed
without it, and it is the single cheapest item on the critical path.

### 7.4 Pin allocation — STM32G030F6P6, TSSOP-20

**17 GPIO available, ~11 used.** Assign the *peripherals* here; let **STM32CubeMX**
resolve the physical pin numbers during schematic capture rather than transcribing a
pinout by hand — it validates alternate-function conflicts automatically, which is
exactly the class of mistake that is expensive to find after fabrication.

| Function | Peripheral | Notes |
|---|---|---|
| **Servo PWM** | `TIM1_CH1` or `TIM3_CH1` | 333 Hz, ≥12-bit. See the resolution check below. |
| **Encoder I²C** | `I2C1` SDA/SCL | hardware I²C — RS-485 freed the peripheral |
| Encoder `DIR` | any GPIO, driven low at boot | mirrors `AS5600_DIR_PIN` in the bench firmware |
| **RS-485** | `USART1` TX/RX | |
| **RS-485 direction** | `USART1_DE` | **use the hardware Driver-Enable output**, not a bit-banged GPIO — see below |
| `ENUM_IN` | GPIO input, pull-down | §5 |
| `ENUM_OUT` | GPIO output | §5 |
| Status LED | GPIO output | |
| **Debug & programming** | `SWDIO` = **PA13**, `SWCLK` = **PA14** | reserved — do not reuse |
| Debug serial | `USART2` TX/RX → `J_DBG` | standalone bring-up REPL (**F7**) |

#### Three STM32G0 gotchas to check during capture

1. **PA13/PA14 are SWD.** They can be remapped to GPIO, and doing so **bricks your ability
   to reprogram the board** without a boot-pin dance. Leave them alone.
2. **Pin remap on 20-pin packages.** On the G030F6 several pads are shared —
   `PA11`/`PA12` and `PA9`/`PA10` are selected by a remap bit rather than being separate
   pins. CubeMX shows this correctly; a bare datasheet skim does not.
3. **`USART1_DE` is real hardware.** The STM32G0 USART can drive the transceiver's DE pin
   itself, asserting before the start bit and releasing after the stop bit, with a
   programmable guard time. That removes the classic RS-485 bug — releasing the driver
   one bit too early and truncating the last byte. **Use it.** It is strictly better than
   the "DE/RE tied to one GPIO" line in §4.3, which stays valid as a fallback.

#### Servo PWM resolution check

At 64 MHz with `PSC = 3` the timer ticks at 16 MHz — **0.0625 µs/tick**. A 333 Hz period
is 3003 µs = **48 048 ticks**, comfortably inside 16 bits.

| | µs per step | vs the PCA9685 |
|---|---|---|
| PCA9685 @ 333 Hz | 0.733 | baseline |
| **STM32 TIM @ 16 MHz** | **0.0625** | **11.7× finer** |
| LEDC on the C3 (the T1 rig) | 0.183 | 4× finer |

Resolution is emphatically not a constraint. Note that §12.2 shows the mechanism's real
floor is the **cam detent**, not the timer — so do not expect finer steps to improve
landing accuracy.

### 7.5 Mechanical envelope — DECIDED 2026-08-23

Drew is designing the enclosure around the board rather than the reverse, so these are
targets we set, not constraints we inherit.

| | Decision |
|---|---|
| Max envelope | **50 mm × 35 mm.** Smaller is better and is an explicit goal — every mm saved is enclosure freedom. |
| Mounting | **4 holes, one per corner.** "Probably won't use them, but nice to have." |
| Hole spec | **4 × M2, ⌀2.2 mm, 3.0 mm inset** — §7.5.1 |
| Retention | **Vertical slot**: the board slides down into a rail on each long edge. |

### 7.5.1 Mounting holes — DECIDED

> **⚠ Correction.** I previously said Adam's board had no mounting holes. **It has four.**
> They are drawn as **Edge.Cuts circles** — routed, not drilled — which is why they appear
> in neither the NPTH drill file nor the footprint list. Drew was right; I looked in the
> wrong place.

**Adam's actual spec**, read from `SplitFlapDriverATtiny1616V4.kicad_pcb`:

```
board  X 120–150, Y 80–140            (30 × 60 mm)
holes  (123, 83)  (147, 83)
       (123,137)  (147,137)           ⌀3.00 mm
                                       => 3.0 mm from every edge, all four corners
```

**Ours (Drew's call — M2 rather than Adam's ⌀3.0 mm):**

| | Value |
|---|---|
| Screw | **M2** |
| Hole | **⌀2.2 mm**, drawn as Edge.Cuts circles (same technique as Adam's) |
| Position | **centre 3.0 mm from both edges**, all four corners |
| Keep-out | 4.4 mm diameter, no copper or components |

3.0 mm inset leaves 1.9 mm of material outboard of an M2 hole — comfortable. It also puts
the holes *inside* the rail keep-out zone of §7.5.2, so they cost no usable board area.

### 7.5.2 The slot constraint — corrected

> **⚠ I over-stated this.** I said side-edge connectors collided with the rails and
> proposed moving them to the top. **Drew's counter is correct:** a connector set back
> from the edge clears the rails completely.

The real rule is narrower than "no connectors near the sides". It is:

| Rule | Why |
|---|---|
| No components in the outer **3 mm** of each long edge | that strip is what the rail grips |
| Nothing protrudes **beyond** the board outline | or the board will not enter the slot |
| **Cables must exit upward, not sideways** | a cable ejected sideways runs straight into the rail |

**That third rule is the whole thing, and it is satisfied by part choice, not placement.**
A **vertical** connector inset ~6 mm from the edge sends its cable straight up, clear of
everything. Only a **right-angle** connector mounted at the edge — ejecting its cable
horizontally — actually conflicts.

**Decision: vertical chain connectors on the left and right edges, inset 6 mm.**

```
        ├─3mm─┤                              ├─3mm─┤
        ┌─────┬──────────────────────────────┬─────┐
   rail │/////│  ┌──────┐          ┌──────┐  │/////│ rail
   zone │/////│  │ IN   │          │ OUT  │  │/////│ zone
        │/////│  └──┬───┘          └──┬───┘  │/////│
        └─────┴─────┼─────────────────┼──────┴─────┘
                    │ cable exits UP  │
                    ▼ over the divider ▼
```

This is better than putting both connectors on the top edge, because it keeps the wiring
natural — left connector to the left neighbour, right to the right — instead of looping
every cable across the board.

**Assembly order works out:** seat the board in its slot first, then plug the cables in
from above. Nothing has to be threaded.

**One thing to confirm when the enclosure firms up:** the rail depth. 3 mm per side is my
assumption; if the rails are deeper, the keep-out grows and the usable width shrinks from
35 mm accordingly.

### 7.6 MCU survey, re-run at 3.3 V — 2026-08-23

Re-opened deliberately, because the earlier shortlist was drawn up when 5 V capability was
still a live requirement and when the module was expected to hold state. **Both of those
constraints are now gone** (T1/T1b, §11.1), so the field is genuinely wider and worth
re-checking rather than defending the earlier answer.

### 7.6.1 What the job actually needs

The module's whole contract, after §11.1 moved all state and all features to the ESP32:

| Need | Size of the ask |
|---|---|
| I²C to one AS5600 | 1 peripheral, or bit-banged |
| USART for RS-485 + a DE pin | 1 peripheral + 1 GPIO |
| One PWM output, 333 Hz, ≥12-bit | any 16-bit timer |
| `ENUM_IN`, `ENUM_OUT`, status LED | 3 GPIO |
| Debug/programming | SWD, UPDI or SDI |
| **Total GPIO** | **~10** |
| **Flash** | **~8–10 KB** — no REPL, no storage layer, no features |
| **RAM** | ~1 KB |

**This is a small job.** Every candidate below can do it. So the decision is not about
capability — it is about **cost, toolchain and risk**.

### 7.6.2 The field, priced against JLC on 2026-08-23

| MCU | LCSC | Package | Flash / RAM | Core | $ | Stock | Programmer |
|---|---|---|---|---|---|---|---|
| **STM32G030F6P6** ⭐ | `C529330` | TSSOP-20 | 32 K / 8 K | M0+ 64 MHz | **0.80** | 14 821 | $3 ST-Link |
| ATtiny1616-MNR | `C507118` | **QFN-20-EP** | 16 K / 2 K | AVR 20 MHz | 1.00 | 4 532 | **$10 UPDI** |
| **PY32F003F18P6** | `C5379864` | TSSOP-20 | 64 K / 8 K † | M0+ 32 MHz | **0.31** | 24 266 | $3 ST-Link |
| PY32F003F16U6 | `C3018714` | QFN-20-EP | **32 K** ‡ | M0+ 32 MHz | 0.28 | 8 483 | $3 ST-Link |
| **CH32V003F4P6** | `C5187096` | TSSOP-20 | 16 K / 2 K | RISC-V 48 MHz | **0.29** | 10 810 | $4 WCH-LinkE |
| STM32C011F6P6 | `C5456198` | TSSOP-20 | 32 K / 6 K | M0+ 48 MHz | 0.89 | 6 032 | $3 ST-Link |
| ESP32-C3-MINI-1 | `C2934569` | module | 4 M / 400 K | RV 160 MHz | 3.24 | — | USB |

† Puya's numbering makes `F18` the 64 KB part; JLC's record does not state it explicitly.
‡ JLC explicitly lists `C3018714` as "32KB FLASH", which is the confirmed data point.

**Cost across a ten-module display:** STM32G030 **$8.04** · PY32F003 **$3.05** ·
CH32V003 **$2.86** · ATtiny1616 **$10.04**.
The entire spread is **about $7** — against boards + assembly + setup fees of $55–90.

### 7.6.3 Why the cheap parts do not win

They are genuinely good silicon, and on a spreadsheet PY32F003 looks unbeatable: **twice
the STM32's flash for 38 % of the price, in the same TSSOP-20, with more stock.**

The problem is not the chip, it is what surrounds it:

| | STM32G030 | PY32F003 | CH32V003 |
|---|---|---|---|
| Arduino core | **STM32duino — mature, actively maintained** | community, thin | varies; `ch32v003fun` is excellent but bare-metal C |
| Porting `servo-cr.ino` | `Wire` + `Serial` + one timer call | mostly works, expect gaps | **a rewrite**, not a port |
| RAM for Arduino overhead | 8 KB, ample | 8 KB, ample | **2 KB — tight** |
| Docs | vast, English | thin, much of it Chinese | good community, small |
| If something is subtly wrong | thousands of people have hit it before you | you are early | you are early |

**That last row is the decision.** This is a solo build. The module firmware is a *port of
existing working Arduino code*, and the thing that costs real time is not $0.50 per chip —
it is an evening lost to a peripheral that behaves differently from its datasheet with no
one to ask.

**$7 across the whole display does not buy that risk down. It is not close.**

### 7.6.4 Where the cheap parts WOULD win

Worth stating so this can be revisited honestly:

- **A larger run.** At 50+ modules, PY32F003 saves $25+ and the toolchain investment
  amortises. Revisit at v0.2 if the display grows.
- **If the firmware were written from scratch anyway.** The port is what makes STM32duino
  valuable; a bare-metal rewrite erases that advantage, and `ch32v003fun` is genuinely
  pleasant to work in.
- **If flash ever became the constraint** — PY32F003F18's 64 KB is the most headroom on
  the list, at the lowest price.

### 7.6.5 So: STM32G030F6 or ATtiny1616?

With the cheap parts set aside, this is closer than §7.3 made it sound, because **both
have mature Arduino cores** (STM32duino and megaTinyCore, each genuinely good).

| | STM32G030F6 | ATtiny1616 |
|---|---|---|
| Price | **$0.80** | $1.00 |
| Stock | **14 821** | 4 532 |
| Programmer | **$3 ST-Link**, useful elsewhere | **$10 UPDI**, single-purpose, **not owned** |
| Package | **TSSOP-20 — leads visible and probeable** | QFN-20-EP — pads hidden under the body |
| Flash / RAM | **32 K / 8 K** | 16 K / 2 K |
| Arduino core | STM32duino | megaTinyCore |
| Unique ID | 96-bit | 10-byte `SERNUM` — **both have one** |
| **Precedent** | none in this project | **adamgmakes: 45 modules on RS-485** |

**Recommendation stays STM32G030F6**, on two practical grounds rather than capability:
the **$3 ST-Link** (vs a $10 single-purpose dongle Drew does not own) and **TSSOP-20**,
whose leads can be probed and reworked on a first board where something will be wrong.

**But the ATtiny remains fully defensible** on the strength of that precedent, and the
switch is cheap to make while this is still a schematic. What it costs: $2 more across ten
modules, a $10 programmer, and a package you cannot inspect.

> **Correcting a misconception:** the downside noted earlier about adamgmakes' design was
> that **his single 4-pin chain carries motor power** — fine for a 28BYJ-48's ~250 mA,
> not for our servo's 1.2 A. That is a **power** limitation, not an ATtiny limitation, and
> §6.1 already solved it by moving to 12 V. **There is no known downside to the
> ATtiny1616 itself**, and his architecture — per-module MCU, RS-485, auto-addressing —
> is exactly what this design copies.

> **Fact-check of a third-party summary (2026-08-23):** a generative-AI comparison Drew
> checked this against was broadly accurate, with one error — it credits the STM32G030
> with "multiple I2C". The G030 has **one** I²C, two SPI and two USART. Ample for this
> board (I²C to the encoder, one USART to RS-485), but the claim is wrong.

---

## 8. Chain physical form — DECIDED: cables

> **This section was rewritten 2026-08-23.** It previously described a 4-pin chain
> carrying data only, with power on a separate tap bus. **Both of those are obsolete** —
> §6.1 moved power onto the chain, and §9.3 settled the connectors. What follows is the
> current decision.

| | **Cables between neighbours** ⭐ | Direct board-to-board headers | PCB backplane + pogo pins |
|---|---|---|---|
| Locks module pitch | **no** | **yes — board width must equal the pitch** | yes, permanently |
| Mating direction | any | **horizontal — conflicts with the slot** (§7.5.2) | **vertical — matches the slot** |
| Cables in a 10-module display | 18 | **0** | **0** |
| Remove one module | ✅ | ✗ unplugs the whole row from there | ✅ best |
| Power capacity | 3 × 22 AWG contacts | 3 contacts, same | ✅ **best** — 2 oz pour, 10 A+ |
| Extra fabrication | none | none | ✗ a second, long PCB |
| Suits a work-in-progress enclosure | **yes** | no | no |
| Precedent | dowjames v5.1 | dowjames v5.1 | **adamgmakes** (572 × 24 mm) |

**Decision: cables for v0.1.** Two reasons, both about *timing* rather than merit:

1. **The module pitch is still unknown.** Cables are the only option that does not need
   it. Both alternatives freeze the pitch into copper before the mechanism has.
2. **The enclosure is a work in progress.** A direct board-to-board header mates
   sideways, which the slide-down slot of §7.5.2 cannot accommodate at all.

Full connector and cable specification is in **§9.3**; the board-to-board analysis,
including why the dowjames parts *would* handle 12 V perfectly well, is in **§9.3.7**.

**Flagged for v0.2: the backplane is probably the right end state.** It mates vertically,
which is exactly how the slots work, removes all 18 cables, and gives the power bus real
copper. Revisit once pitch and enclosure are fixed.

> **Free hedge worth taking:** put bare copper **landing pads on the bottom** of the board
> matching a plausible backplane layout. They cost nothing but copper, need no parts, and
> keep the pogo-pin approach available in v0.2.

---

## 9. Connectors

| Ref | Function | Type | Why |
|---|---|---|---|
| `J_PWR_IN` / `J_PWR_OUT` | chain power | **6-pin JST-XH, vertical** | `12V×3 · GND×3` — 3 contacts per rail, 2.2 A each at N=10 (§9.3). Inset 6 mm from the side edge. |
| `J_DAT_IN` / `J_DAT_OUT` | chain data | **4-pin JST-XH, vertical** | `GND · A · B · ENUM`. `A`/`B` pass straight through; `ENUM_IN` and `ENUM_OUT` do **not** (§4.4). |
| `J_PSU` | **12 V PSU entry — head board only** | 2-pos screw terminal, 5.08 mm | **THT pads only — NOT populated by JLC.** See §9.2. |
| `J_ESP` | **ESP32 — head board only** | 1×4 2.54 mm | `6.0V · GND · A · B`. **THT pads only — NOT populated by JLC.** See §9.1, §9.2. |
| `J_SERVO` | servo | 1×3 2.54 mm male header | **M2** — servo lead plugs straight on. Futaba order: GND / +6 V / SIG. **+6 V comes from this board's own buck.** |
| `J_ENC` | encoder | 1×5 JST-XH, **vertical** (`C263757`) | **3.3 V**, GND, SDA, SCL, DIR. 3.3 V because the MCU is the STM32 — this also matches the bench exactly (AGC full-scale 128). |
| `J_DBG` | bring-up + programming | 1×5 2.54 mm — **SWDIO, SWCLK, TX, RX, GND** | **F7** and §11.2. SWD, not UPDI — the MCU is the STM32G030F6. |
| `JP_TERM` | RS-485 termination | 2-pin + shunt | fit on the last module only |

### 9.1 Powering the ESP32 — no extra hardware needed

You asked whether the ESP needs something special. **It does not — the buck we are
already fitting for the servo also feeds it, at exactly the right voltage.**

The ESP32-C3 SuperMini's `5V` pin feeds an on-board LDO and accepts roughly **5–12 V**,
with the commonly-given advice being to *keep it near 6–7 V* so the LDO does not cook.
**Our servo rail is a regulated 6.00 V** — the middle of that recommendation.

| Route | Verdict |
|---|---|
| **6.0 V from the head board's buck → ESP `5V` pin** ⭐ | **Zero extra parts.** In the ideal range. The buck is a 5 A part supplying a 1.2 A servo, so an extra ~0.3 A is nothing. |
| 12 V straight to the ESP `5V` pin | Works, but its little LDO burns (12 − 3.3) × 0.3 = **2.6 W**. Don't. |
| A second buck just for the ESP | Unnecessary — costs board area on all ten boards to serve one. |
| 3.3 V from our logic LDO | Rejected: the ESP peaks near 300 mA on WiFi and would overheat a SOT-89 LDO. |

**So `J_ESP` carries `6.0V · GND · A · B`** — power and the RS-485 pair, four wires, on
the head board only. During development a USB cable to the ESP works alongside this;
if you ever power it both ways at once, fit the P-FET of §6.7.4 in the `6.0V` leg so the
two supplies cannot fight.

**Encoder cable:** a ready-made 5-wire JST-XH 2.5 mm pigtail pair, cut to length, is the
standard part and widely sold — matching what you asked for. If your breakout ties DIR
itself, that pin becomes a no-connect and a 4-wire cable works.

### 9.2 What JLC populates, and what you solder

**Decision (Drew, 2026-08-23): JLC populates everything small; the two head-board-only
connectors ship as bare through-holes and get soldered by hand.**

This is the right split, and it is better than it first looks:

| | Populated by JLC | Bare THT pads, hand-soldered |
|---|---|---|
| Parts | MCU, buck, transceiver, LDO, all passives, `J_PWR_IN`/`J_PWR_OUT`/`J_DAT_IN`/`J_DAT_OUT`/`J_SERVO`/`J_ENC`/`J_DBG` | **`J_PSU`, `J_ESP`** |
| Why | fine-pitch, QFN/SOIC, 0402s — exactly the work worth paying to avoid ([[drew_no_solder_no_breadboard]]) | large, forgiving, and only ever needed on **one board out of ten** |

**Three reasons this is strictly better than having JLC fit them:**

1. **JLC assembles every board in an order identically.** There is no "populate this one
   only" option, so fitting `J_PSU` would put a 12 V screw terminal on all ten boards —
   nine of them useless and one of them a chance to plug the PSU into the wrong module.
2. **It saves two unique Extended parts** — $6 of setup fees, plus placement cost.
3. **A bare pad accepts whatever you want later**: screw terminal, JST, or wires soldered
   straight through. The footprint should therefore be drawn to accept a **5.08 mm screw
   terminal** *and* plain wire, with pads generous enough for 18 AWG.

Everything else stays machine-placed. **No fine-pitch part is ever hand-soldered**, and a
board with `J_PSU`/`J_ESP` unpopulated is fully functional as a non-head module.

---

### 9.3 Cables — all pre-made, nothing crimped

Requirement (Drew, 2026-08-23): **no crimping, no custom cable assembly.** Everything must
be a buyable, pre-terminated part. That is achievable for every connection on the board,
but it rules out the option I would otherwise have picked.

### 9.3.1 ✗ IDC ribbon is out — the current kills it

A 2×5 IDC ribbon would have been ideal: one keyed cable per gap, pre-made everywhere,
impossible to plug in backwards. **But ribbon is 28 AWG, rated 1 A per wire.**

The first hop of the chain carries **6.6 A** at ten modules (§6.1). At 1 A per conductor
that needs **seven wires per rail** — fourteen conductors for power alone, before any
data. A 2×10 ribbon to carry what a 6-pin connector does properly. Dead end.

### 9.3.2 ⭐ JST-XH, 22 AWG, pre-crimped both ends

This is the part that meets every requirement:

| | |
|---|---|
| Sold as | "JST-XH 2.54 mm pre-crimped cable", 2–12 pin, both ends terminated |
| Wire | **22 AWG silicone** — 40× the copper of ribbon |
| Contact rating | **3 A per contact** |
| Lengths | 10 / 15 / 20 / 50 / 100 cm off the shelf |
| Keyed | yes — cannot be inserted backwards |
| Crimping | **none.** Housings ship pre-loaded. |

### 9.3.3 The scheme: two cables per gap

| Cable | Pins | Carries | Current at N=10 | Width |
|---|---|---|---|---|
| **Power** | **6-pin XH** | 3 × 12 V, 3 × GND | **2.2 A/contact** vs 3 A rated ✓ | 15 mm |
| **Data** | **4-pin XH** | GND, A, B, ENUM | mA | 10 mm |

**Why two connectors rather than one 10-pin:** a 10-pin XH is 25 mm plus housing, and the
board edge it lives on is only 35 mm tall — 29 mm after the rail keep-out (§7.5.2), with
mounting holes at both ends of it. Two smaller connectors fit with room to spare and let
power and data be routed apart. 4-pin and 6-pin are also the two most commonly stocked
pre-made sizes.

**All four chain headers are the same part — male vertical XH — and every chain cable is
identical**, female-to-female. No handedness, one spare fits anywhere.

> ⚠ **Layout note:** because the cable is symmetric and the headers are identical,
> `J_PWR_IN`/`J_PWR_OUT` and `J_DAT_IN`/`J_DAT_OUT` must each be placed in the **same
> rotational orientation**, or pin 1 meets pin 6. Mark pin 1 clearly on the silkscreen on
> all four.

### 9.3.4 Length

Path per gap = pitch − 12 mm (both connectors inset 6 mm), plus the rise up and over the
divider between slots. At a 70 mm pitch that is roughly 58 mm across plus ~40 mm of
up-and-over ≈ **100 mm**.

**Buy 150 mm (15 cm).** It is the most commonly stocked pre-made length *and* the right
size with slack for dressing. 100 mm would just reach with nothing spare.

### 9.3.5 Every cable in the system

| Connection | Cable | Pre-made? |
|---|---|---|
| Chain power, per gap | 6-pin JST-XH, 15 cm | ✅ off the shelf |
| Chain data, per gap | 4-pin JST-XH, 15 cm | ✅ off the shelf |
| **Encoder** → AS5600 breakout | **5-pin JST-XH**, cut to length | ✅ — exactly what was asked for at the start |
| **Servo** | none needed | ✅ the servo's own 3-pin lead plugs onto the header |
| ESP32 → head board | 4-pin JST-XH | ✅ off the shelf |
| PSU → head board | bare 18 AWG into a screw terminal | ✅ no connector at all |
| Programming | ST-Link flying leads or a 4-pin XH | ✅ |

**Nothing on this board requires a crimp tool.** The only hand-soldering is `J_PSU` and
`J_ESP`, which Drew opted into (§9.2).

> **The encoder cable is the one exception worth flagging:** the AS5600 breakout end has
> to be soldered, since breakouts ship with bare pads. A pre-made 5-pin XH cable cut in
> half gives a keyed board end and five tinned leads for the sensor — which is the
> arrangement Drew originally described wanting.

### 9.3.6 If the display grows past ~13 modules

6.6 A over three contacts is comfortable; at 13 modules it reaches 2.9 A/contact and the
6-pin XH is at its rating. Two ways out, neither needing a board change:

- **Feed the PSU into both ends of the chain** — halves the worst hop instantly.
- Move the power cable to **JST-VH (3.96 mm, 10 A/contact)** — also sold pre-made.

### 9.3.7 Could we plug boards directly into each other, dowjames-style?

Asked 2026-08-23. Worth a proper answer because it would remove every chain cable.

**The dowjames parts, looked up:**

| | Part | LCSC | Rating |
|---|---|---|---|
| `NEXT` | PM254-1-04-W-8.5, 1×4 right-angle **socket** | `C2897386` | **3 A/contact** |
| `PREV` | HX PZ2.54-1×4P, 1×4 right-angle **header** | `C32713263` | — |

**Voltage: a complete non-issue.** 2.54 mm headers are rated for hundreds of volts;
creepage at that pitch is not remotely challenged by 12 V. **What limits these is current,
not voltage** — and at **3 A/contact they are exactly as good as JST-XH.**

**Current: needs more pins, same as everything else.** 6.6 A on the first hop over 3 A
contacts means 3 contacts per rail, so dowjames' 1×4 becomes a **1×10 or 2×5**. That is
not a problem in itself — it is the same arithmetic as §9.3.3.

#### The actual blocker is mechanical, and it is the slot

| | Direct board-to-board |
|---|---|
| Mating direction | **horizontal**, along the row |
| Slot insertion direction | **vertical**, board slides down |

**Those are perpendicular.** A board cannot descend into a slot and simultaneously mate a
connector that engages sideways. dowjames' modules are assembled by sliding boards
together in a row, which is a different enclosure concept from a slide-down rack.

**And a second constraint:** right-angle headers mate across only a few mm, so
**the board width has to equal the module pitch**, minus a little. At a 70 mm pitch that
means a ~65 mm board — against the ≤50 mm target, with "smaller is better" on top.

**Two further costs worth knowing:** removing one module means unplugging the entire row
from that point outward, and any tolerance stack-up across ten rigidly-mated boards fights
the connectors rather than being absorbed by a cable.

#### The option this raises instead — a backplane

adamgmakes solves the same problem a third way: a **bus board** (572.65 × 24 mm,
4-conductor) that every module plugs into with pogo pins. Applied here that would be
genuinely attractive, because **its mating direction is vertical — which is exactly how
Drew's slots work.** A module descends into its slot and engages the backplane at the
bottom, like a rack card.

| | Cables (§9.3.3) ⭐ | Direct board-to-board | Backplane |
|---|---|---|---|
| Mating vs slide-down slot | irrelevant — flexible | ✗ **conflicts** | ✅ **matches** |
| Board width tied to pitch | no | ✗ **yes** | no |
| Cables in a 10-module display | 18 | **0** | **0** |
| Remove one module | ✅ | ✗ unplugs the row | ✅ |
| Power capacity | 3 contacts of 22 AWG | 3 contacts | ✅ **best** — 2 oz pour, trivially 10 A+ |
| Extra PCB | no | no | ✗ second board to design + order |
| Survives an unknown pitch | ✅ **yes** | ✗ no | ✗ length fixes module count |

**Decision for v0.1: stay with cables.** The pitch is still unknown and the enclosure is a
work in progress, and cables are the only option that does not care about either. If the
pitch changes, buy different cables; if the enclosure changes, nothing changes.

**Flagged for v0.2: the backplane is probably the right end state.** It fits the slot
design, removes all 18 cables, and gives the power bus proper copper instead of 22 AWG.
Revisit once the enclosure and pitch are fixed.

---

## 10. Preliminary BOM

Verified against JLC's catalog. **$3 setup fee per unique Extended part** — at 5-off that
dominates the parts cost.

| Ref | Part | LCSC | Type | $ | Stock |
|---|---|---|---|---|---|
| **U1** | **STM32G030F6P6TR** — Cortex-M0+, 32 KB/8 KB, TSSOP-20 | `C529330` | Extended | **0.80** | 14 821 |
| U2 | **GM3085E** RS-485, 3–5.5 V, 256 nodes, 1 Mbps, SOP-8 | `C269864` | Extended | 0.12 | 295 847 |
| U3 | **HT7333** LDO 3.3 V, 20 V in, 300 mA, SOT-89 | `C19272223` | Extended | 0.05 | 8 702 |
| U4 | **SY8205FCC** buck 12 V → 6.0 V, 5 A, 4.5–30 V, SOIC-8-EP | `C111875` | Extended | 0.44 | 16 438 |
| L1 | 6.8 µH 3.3 A shielded inductor, 6 × 6 mm | `C168072` | Extended | 0.07 | 810 |
| **Q1** | **AO3401A** P-FET, 30 V, 47 mΩ, SOT-23 — reverse-polarity ideal diode | `C15127` | **Basic** | 0.07 | **715 902** |
| D2 | **SMAJ18A** TVS — hot-plug clamp (§6.45.8) | `C571369` | Extended | 0.04 | 4 992 |
| **DZ1** | 10 V Zener, SOD-123 — **gate clamp for Q1, mandatory** (see below) | TBD | Extended | ~0.02 | — |
| C7–C8 | 22 µF 25 V X5R 1210 — buck input | `C2918488` | Extended | 0.16 | 9 156 |
| C9–C10 | 22 µF 10 V 0805 — buck output | TBD | Extended | ~0.02 | — |
| C11 | 100 nF + 10 µF at the **encoder connector** — §6.45.8 risk 1 | `C14663`/`C19702` | **Basic** | 0.007 | — |
| C1 | 470–1000 µF bulk electrolytic, 16 V | TBD | Extended | ~0.10 | — |
| C2–C5 | 100 nF 0603 decoupling | `C14663` | **Basic** | 0.002 | 81 M |
| C6 | 10 µF 0603 | `C19702` | **Basic** | 0.005 | 28 M |
| R1–R2 | 4.7 kΩ 0603, I²C pull-ups (encoder) | `C23162` | **Basic** | 0.001 | 9 M |
| R3 | 120 Ω 0603, RS-485 termination | TBD | **Basic** | 0.001 | — |
| R4 | 1 kΩ 0603, LED series | `C21190` | **Basic** | 0.001 | 15 M |
| R5–R6 | 10 kΩ 0603, ENUM pull-down + Q1 gate | `C25804` | **Basic** | 0.001 | 37 M |
| R7–R8 | 0402 1 %, buck feedback divider (sets 6.00 V) | TBD | **Basic** | 0.002 | — |
| D1 | Status LED 0603 | TBD | Extended | ~0.02 | — |
| F1 | Polyfuse, **local branch only** — see below | TBD | Extended | ~0.05 | — |
| `J_PWR_IN/OUT` | 6-pin JST-XH vertical ×2 | TBD | Extended | ~0.20 | — |
| `J_DAT_IN/OUT` | 4-pin JST-XH vertical ×2 | TBD | Extended | ~0.16 | — |
| `J_SERVO` | 1×3 2.54 mm male header | TBD | Extended | ~0.04 | — |
| `J_ENC` | 1×5 JST-XH vertical | `C263757` | Extended | ~0.10 | — |
| `J_DBG` | 1×5 2.54 mm header | TBD | Extended | ~0.05 | — |
| `JP_TERM` | 2-pin header + shunt | TBD | Extended | ~0.04 | — |
| `J_PSU`, `J_ESP` | **bare THT pads — not populated** (§9.2) | — | — | 0.00 | — |

#### Two BOM notes that are easy to get wrong

**1. `Q1` needs a gate clamp — this is not optional.** The AO3401A's V_GS maximum is
**±12 V**, and the bus is 12 V nominal (13.2 V on a generous supply). Pulling the gate
straight to ground would sit the device at or beyond its limit. Use the standard
arrangement: a series gate resistor (≈100 kΩ) with a **10 V Zener** gate-to-source.

**2. `Q1` and `F1` belong in the LOCAL branch, not the pass-through.** This matters:

```
J_PWR_IN ──┬─────────── copper ───────────▶ J_PWR_OUT      (pass-through: NO series parts)
           │
           └─▶ Q1 (P-FET) ─▶ F1 ─▶ TVS ─▶ buck ─▶ 6.0 V    (local branch only)
```

Put them in series with the pass-through and they carry the **entire chain current**
(6.6 A at N=10) instead of this module's **0.66 A** — which would multiply Q1's
dissipation by 100× and make §6.7.4's arithmetic wrong. Size both for the local branch:
0.66 A running, 1.4 A if this module's servo stalls.

**Parts cost per board: ~$2.70**, of which **$0.74 is the buck stage** (§6.45.7). Rough
cost at 5-off, PCB + assembly + setup fees: **$55–90 total**, still mostly setup fees —
the buck adds five unique Extended parts, so it costs more in $3 setup fees ($15) than in
silicon ($4.15) on a first small run. That ratio inverts immediately at 10-off and beyond.

Two things auto-enumeration and RS-485 did to this BOM versus the I²C plan: the **$0.52
DIP switch is gone**, and the transceiver that replaced it costs **$0.12**. The bus got
more capable and the board got slightly cheaper.

> **Thinnest-stocked part is now `L1` at 810 units** — ample for any run planned here,
> but re-check at order time. Any 6.8 µH shielded inductor rated ≥3 A saturation in a
> 6 × 6 mm footprint substitutes directly.

> **Encoder pull-ups:** most AS5600 breakouts already have them. Fit the footprints,
> populate only if the breakout doesn't. Mark it on the silkscreen.

---

## 11. Firmware split

**ESP32 (off-board):** WiFi, NTP/MQTT, decides the number, enumerates the chain at boot,
sends per-module digit targets, then broadcasts one "GO" frame.

**Module MCU:** the closed loop from `servo-cr.ino`, ported.

| `servo-cr.ino` today | On the module MCU |
|---|---|
| Bit-banged AS5600 driver | **can now use hardware I²C** — RS-485 freed the peripheral. Bit-bang code stays as a fallback. |
| `driveRaw` in µs; `usToCounts()` at the PCA9685 boundary | µs core unchanged; boundary becomes a **TIM compare register write** |
| PCA9685 prescaler `round(25e6/(4096·Hz))−1` | **TIM1 or TIM3 ARR/PSC from 64 MHz.** Same meaning, different arithmetic — see §7.4. |
| — | **already proven**: the LEDC path in `esp32-c3-supermini-333-gpio` is the same idea on a different timer, and it drove both servos correctly (§12.1) |
| Serial REPL (`n`,`k`,`m`,`M`,`t`,`c0`–`c9`,`S`,`T`) | keep on USART2 via `J_DBG` — this is how a module is calibrated standalone (**F7**) |
| NVS (`Preferences`) | **nothing — see §11.1.** The ESP32 owns all persistent state. |
| — | **new:** RS-485 frame handling + CRC |
| — | **new:** enumeration state machine (§5) |

**Carry forward the known tuning** (HANDOFF-3 §7): on the SPT at 333 Hz — `m135`, `M250`,
`t10`. On the SM-S4303R at 200 Hz — `m100`, `M250`, `t10`. `minDrive` is the one that does
**not** transfer between servos; it is set relative to a per-servo deadband.

**But treat all of these as defaults to be pushed from the host, not constants** (§11.1) —
and note that `n` scatters by about ±15 µs run to run (§12.1), so none of these numbers is
precise to better than that. **`k` has now been run and is unusable on this cam** (§12.2);
do not gate anything on it.

### 11.1 Who owns the state — and why the module should be stateless

Drew's plan is that **the ESP32 firmware is the one that gets updated**: flashed from a
web tool over WebSerial, new features released over time. That is exactly the shape this
architecture already assumes, and it works — but it raises a fair question: the module
MCU has firmware too, and updating *that* is not web-tool easy.

The answer is to **push all state up to the ESP32 and keep the module's contract tiny.**

| | Lives on | Why |
|---|---|---|
| WiFi, NTP/MQTT, clock modes, animations, effects, everything a user sees | **ESP32** | this is the part that changes; web-flashable, no hardware access needed |
| Digit table (10 × uint16 camshaft counts) | **ESP32**, pushed at boot | per-*cam*, not per-position — see UID note below |
| Tuning: `neutral`, `deadband`, `minDrive`, `maxDrive`, `tol`, `pulseMs` | **ESP32**, pushed at boot | **the thing most likely to change**; making it data means tuning never needs a reflash |
| Its own address | **nowhere** | re-derived by enumeration every boot (§5) |
| Closed loop, encoder I/O, PWM generation, RS-485 framing | module MCU | a small, stable contract |

**The design rule: every tunable is a bus-settable parameter, never a compiled constant.**
That is what keeps module firmware stable. Everything we spent this week discovering —
`tol`, `minDrive`, neutral, the detent behaviour — becomes a value the ESP32 sends, not a
rebuild. The module firmware then only changes when the *protocol* or the *control
algorithm* changes, which should be rare after bring-up.

**Keying tables to the module, not the position.** A digit table is a property of that
module's cam stack, so it must travel with the board if modules are ever rearranged.
Every STM32 carries a **96-bit unique device ID in ROM** — the module reports it during
enumeration, and the ESP32 stores tables keyed by UID. Swap two modules and each still
gets its own table.

> **Correction (2026-08-23):** an earlier draft claimed this was an advantage over the
> ATtiny1616. It is not — the tinyAVR 1-series signature row carries a 10-byte `SERNUM`
> that serves the same purpose. **Both parts can do this.** Treat UID-keyed storage as an
> architecture decision, not an argument for either MCU.

**Consequence for §7.3: the STM32's missing EEPROM stops mattering.** If the module holds
no persistent state, there is nothing to emulate — no flash pages, no wear levelling, no
storage layer to write. The one real advantage the ATtiny1616 had is designed away.

**The cost, stated honestly:** modules cannot move until the ESP32 has enumerated them and
pushed their config. That is a few hundred bytes over RS-485 — milliseconds — and a module
has no reason to move without a command anyway. And if the ESP32 is lost, so are the
calibration tables: keep them backed up off-device, which is easy since it is the
WiFi-connected part.

### 11.2 Updating module firmware — the honest position

Rare, but not never. Three routes, in the order they should be reached for:

| Route | Cost | Verdict |
|---|---|---|
| **ST-Link on `J_DBG`** | $3 programmer, plug into each board | ⭐ **fine for v0.1.** `J_DBG` is on every board, no soldering, and at ten modules this is minutes of work on a rare event. |
| **Custom bootloader over RS-485** | real firmware work | The right answer eventually. Needs writing, because — see below — ST's ROM bootloader cannot do it. |
| ST's built-in ROM bootloader over the bus | free | ✗ **Does not work here.** The STM32 ROM bootloader speaks full-duplex UART and **has no way to drive the transceiver's DE pin**, so it cannot share a half-duplex RS-485 bus. Confirmed limitation, not an oversight. A custom bootloader, or an auto-direction transceiver, is required. |

For v0.1, take the ST-Link route and design §11.1 so it is almost never needed.

---

## 12. KiCad implementation plan

Work in `pcb/v0.1/module-board/`, driven through `kicad-mcp` against **KiCad 10.0.5**.
Tool names below are the `kicad-mcp` tools to call.

### 12.1 Bench test queue — run these before committing to Gerbers

Ordered by what they unblock. **None of these require the PCB to exist.**

| # | Test | Unblocks | Cost | Status |
|---|---|---|---|---|
| **T1** | ~~3.3 V servo signal — **SPT5525LV @ 333 Hz**~~ | ~~ATtiny1616 vs STM32G030F6~~ | free | ✅ **PASSED 2026-08-23 → STM32G030F6.** Behaviour identical at 3.3 V and 5 V. Diagram: `temp/docs/servo-3v3-signal-test.html`; env `esp32-c3-supermini-333-gpio` |
| **T1b** | ~~3.3 V servo signal — SM-S4303R @ 200 Hz~~ | ~~which servo stays viable~~ | free | ✅ **PASSED 2026-08-23.** Deadband **±55 µs — an exact match** to the 5 V baseline; neutral 1495 vs 1505, dir +1, `m100` — all matching. `k`=0 and `g` stalls identical in character to the SPT, i.e. the detent (§12.2), not the signal. **Both servos accept 3.3 V; neither is ruled out.** |
| **T2** | **Servo current, metered.** One SPT servo, one meter in series, through a real digit change. Record peak and duration. | Confirms the vendor's 1.2 A / 2.5 A; sizes the fuse and the chain connector | free | should do |
| **T3** | **Buck noise vs AS5600.** Put a switching buck module next to the AS5600 and watch encoder readings while a servo runs. | **The #1 risk on the board** (§6.45.8). A 12 V→5 V module is fine — the point is switching noise, not the output voltage. | uses a module already owned | ⏸ **DEFERRED by Drew 2026-08-23.** Does not block the schematic; it informs *layout*. Must happen before Gerbers are sent. |

**T3 note:** Drew has an oversized 12 V→5 V module and possibly a dead cheap one. Either
works. If the AS5600 stays clean beside an unshielded hobby buck module, it will be fine
beside a properly laid-out one on our board. If it does *not*, we learn that now rather
than after ordering ten boards.

**Explicitly NOT needed:** running two closed-loop modules simultaneously. That would
need two encoders and a second servo, and it answers nothing the board depends on —
per-module current is a single-servo measurement (T2) and N modules is arithmetic from
there. **And no I²C mux is needed, ever**: each module board owns a private bus to its own
AS5600, which is the entire reason the per-module MCU exists (§1). The mux problem was
retired by the architecture.

### 12.2 Two things T1 turned up that are NOT PCB problems

Both showed up identically at 3.3 V and 5 V, so neither blocks the board. Recording them
so they are not re-diagnosed later.

**1. `k` cannot measure burst size on this mechanism.** It nudges for `pulseMs` (4 ms at
333 Hz), waits 300 ms *"to let it coast and the detent settle"*, then measures. On this
cam the detent pulls the camshaft back to where it started inside that 300 ms, so the
result is 0 counts regardless of drive strength — confirmed at `m125`, `m160` and `m200`.
**Raising `minDrive` cannot fix this**; the burst has to outrun the detent, or the
measurement has to happen before the settle. Treat `k` as unusable here until the method
changes.

**2. `g` reports stalls on moves that visually land perfectly.** The loop gives up ~50–85
counts out and the detent finishes the job mechanically. Errors are consistently signed
because `g` always cycles in one direction. Raising `tol` from 10 to 60 did not clear
them — the reported errors grew to +79…+86 — so the loop's approach planning is involved,
not just the acceptance window. The firmware's own guidance applies: *"the detent centres
the last few counts mechanically — check the DISPLAY, not the error."*

**Why neither matters for v0.1:** the board's job is to generate the pulse and read the
encoder. Both are proven. Loop tuning is firmware work that can happen on the bench or on
the first assembled module, and the per-module MCU means it can be re-tuned per module
without touching hardware.

### 12.3 Gate check — what must be true before starting

| Gate | Status |
|---|---|
| Bus, addressing, power rail, topology, MCU all decided | ✅ §4, §5, §6, §7 |
| Mechanical envelope + mounting holes | ✅ §7.5 |
| Connector and cable scheme | ✅ §9.3 |
| State ownership (module is stateless) | ✅ §11.1 |
| **T3 — buck noise vs AS5600** | ⏸ **not required to start; required before Phase 8** |
| ST-Link ordered | ⬜ order alongside the boards |

**Nothing blocks Phase 1.**

---

### 12.4 Phase 1 — project skeleton

1. `create_project` → `pcb/v0.1/module-board/module-board.kicad_pro`
2. `create_schematic`
3. `download_jlcpcb_database` if not already local, so `get_jlcpcb_part` works offline.
4. Resolve every `TBD` in §10 with `search_jlcpcb_parts` / `get_jlcpcb_part`.
   **Record stock at the moment of selection** — `L1` was the thinnest at 810 units.

---

### 12.5 Phase 2 — schematic capture, block by block

Capture in this order. Each block is self-contained and can be ERC'd as it lands.

#### Block A — power input and protection

```
J_PWR_IN.1-3 ──┬──────────────── copper ──────────────▶ J_PWR_OUT.1-3   (+12V_CHAIN)
J_PWR_IN.4-6 ──┼──────────────── copper ──────────────▶ J_PWR_OUT.4-6   (GND)
               │
               └─▶ Q1 (AO3401A) ─▶ F1 ─┬─▶ D2 (TVS) ─┬─▶ +12V_LOCAL
                        │ DZ1 10V       │              └─▶ C1 bulk
                        │ R5 100k       └─ (both to GND)
```

- **`+12V_CHAIN` and `+12V_LOCAL` are different nets.** This is the single most important
  detail in the schematic — see §10's BOM notes. Series parts in the pass-through would
  carry 6.6 A instead of 0.66 A.
- `Q1` source → `+12V_CHAIN`, drain → `+12V_LOCAL`, gate → R5 to GND **with DZ1 clamping
  gate-source at 10 V**. Mandatory: V_GS(max) is ±12 V and the bus is 12 V.
- `J_PSU` lands on `+12V_CHAIN` / GND as bare THT pads (§9.2).

#### Block B — buck, 12 V → 6.0 V

- `U4` SY8205FCC per its datasheet reference design.
- `C7`,`C8` (22 µF/25 V) **as close to VIN/GND as physically possible** — this is the hot
  loop; keep its area minimal.
- `L1` 6.8 µH from SW to `+6V`.
- `C9`,`C10` on `+6V`.
- `R7`/`R8` feedback divider → **6.00 V**. With V_REF = 0.6 V: `Vout = 0.6 × (1 + R7/R8)`,
  so R7/R8 = 9.0 → e.g. **R7 = 90 kΩ, R8 = 10 kΩ**, both 1 %.
- `C_SS` on the SS pin: `Tss = Css × 0.6 V / 10 µA`. **10 nF ≈ 0.6 ms**; 100 nF ≈ 6 ms.
  Use 100 nF so ten modules ramp gently rather than slamming the supply.

#### Block C — logic rail

- `U3` HT7333: `+6V` in → `+3V3` out. 2.7 V × ~50 mA = 135 mW, trivial in SOT-89.
- **Take it from `+6V`, not `+12V_LOCAL`** — from 12 V it would burn 435 mW.

#### Block D — MCU

- `U1` STM32G030F6P6, `+3V3`, 100 nF per supply pin plus one 10 µF bulk.
- **Reserve PA13/PA14 for SWD.** Do not assign them anything.
- `NRST` → 100 nF to GND, plus a pad on `J_DBG`.
- `BOOT0` handling per the datasheet; leave the option-byte default.
- Run **STM32CubeMX** alongside capture to validate every alternate-function assignment
  (§7.4).

#### Block E — RS-485

- `U2` GM3085E on `+3V3`. `A`/`B` → `J_DAT_*` pins 2 and 3, **passing straight through**
  from IN to OUT with a stub to the transceiver (§4.4).
- `DE` and `RE` tied together → the `USART1_DE` pin (§7.4 gotcha 3).
- `R3` 120 Ω across A/B **in series with `JP_TERM`**, so the shunt selects it.
  Silkscreen: `TERM — LAST MODULE ONLY`.
- **No fail-safe bias resistors on the module** — those go once on the host (§4.3).

#### Block F — enumeration

- `ENUM_IN` ← `J_DAT_IN.4`, with `R6` 10 k pull-down.
- `ENUM_OUT` → `J_DAT_OUT.4`, plain GPIO push-pull.
- ⚠ **These two must NOT be connected to each other.** Everything else on the data
  connector passes through; this one does not (§4.4).

#### Block G — servo

- `J_SERVO`: pin 1 GND, pin 2 `+6V`, pin 3 `SERVO_PWM` ← the timer output.
- Futaba pin order. A series 100 Ω on the signal is cheap insurance against ringing.

#### Block H — encoder

- `J_ENC` 5-pin: `+3V3`, GND, SDA, SCL, DIR.
- `R1`,`R2` 4.7 k pull-ups to `+3V3` — **fit the footprints, populate only if the breakout
  lacks them**; most have them. Note it on the silkscreen.
- **`C11` = 100 nF + 10 µF at the connector.** This is the §6.45.8 risk-1 mitigation and
  it is a schematic obligation, not a layout afterthought.

#### Block I — debug and indicator

- `J_DBG` 5-pin: SWDIO, SWCLK, USART2_TX, USART2_RX, GND.
- `D1` + `R4` 1 k on a spare GPIO.
- Test points on `+12V_LOCAL`, `+6V`, `+3V3`, `A`, `B`, `SERVO_PWM` (**E6**).

#### Then

5. `annotate_schematic`
6. `run_erc` → iterate to **zero errors**. Warnings must each be justified.

---

### 12.6 Phase 3 — footprints and board setup

7. Assign footprints; verify each against its datasheet with `get_footprint_info`.
   - `U1` → `Package_SO:TSSOP-20_4.4x6.5mm_P0.65mm`
   - `U4` → `Package_SO:SOIC-8-1EP_3.9x4.9mm_P1.27mm` (**exposed pad — needs thermal vias**)
   - `Q1` → `Package_TO_SOT_SMD:SOT-23`
   - `U3` → `Package_TO_SOT_SMD:SOT-89-3`
   - `L1` → 6 × 6 mm shielded inductor
   - JST-XH verticals → `Connector_JST:JST_XH_B*B-XH-A_1x0*_P2.50mm_Vertical`
8. `create_board_from_schematic`
9. `set_design_rules` — **JLCPCB 2-layer, 1 oz:**

   | Rule | Value |
   |---|---|
   | Min track / clearance | **0.2 mm** (JLC allows 0.127; 0.2 is free margin) |
   | Via | **0.3 mm drill / 0.6 mm pad** |
   | Min annular ring | 0.13 mm |
   | Copper to board edge | **0.3 mm** |
   | Silkscreen to pad | 0.15 mm |

10. `add_board_outline` — start at **45 × 30 mm** and only grow toward 50 × 35 if needed.
11. `add_mounting_hole` ×4 — **⌀2.2 mm, centres 3.0 mm from both edges** (§7.5.1).

---

### 12.7 Phase 4 — placement, then routing

**Placement order — mechanically constrained parts first:**

12. `J_PWR_IN`/`J_DAT_IN` on the left edge, `J_PWR_OUT`/`J_DAT_OUT` on the right,
    **inset 6 mm**, all four in the **same rotational orientation** (§9.3.3).
13. `J_SERVO`, `J_ENC`, `J_DBG`, `JP_TERM` on the top edge, cables exiting upward.
14. **Enforce the 3 mm rail keep-out** on both long edges — `check_placement_clearance`.
15. **Then the thermal/EMI constraint that drives everything else:**
    - `U4`+`L1`+`C7`/`C8` as one tight cluster at **one end** of the board.
    - `J_ENC` and `C11` at the **opposite end** (§6.45.8 risk 1).
    - `U1` and `U2` in between.

**Routing:**

16. Trace widths, computed for **1 oz** copper at a 10 °C rise (IPC-2221):

    | Net | Current | Width |
    |---|---|---|
    | `+12V_CHAIN` pass-through | **6.6 A** | **4.0 mm, or a pour** ← use a pour |
    | `GND` | 6.6 A | **pour, both layers** |
    | `+6V` to the servo | 2.5 A stall | **1.5 mm** |
    | `+12V_LOCAL` | 1.4 A stall | 0.6 mm |
    | `+3V3` | 50 mA | 0.3 mm |
    | Signals, `A`/`B` | mA | 0.25 mm |

17. Route the **buck hot loop first** — VIN → U4 → SW → L1 → C_OUT → GND back to C_IN.
    Minimise the enclosed area. This is the dominant EMI source on the board.
18. Route `A`/`B` as a **tight pair**, away from `SW` and `L1`.
19. Route the encoder lines away from the buck; keep `C11` adjacent to `J_ENC`.
20. `add_copper_pour` GND on both layers; `add_gnd_stitching_vias`.
21. **Thermal vias under `U4`'s exposed pad** — a 3×3 grid of 0.3 mm vias minimum.
22. Bottom-side backplane landing pads (§8 hedge) — copper only, no parts.
23. `run_drc` → **zero errors.**

---

### 12.8 Phase 5 — outputs and ordering

24. ⚠ **Run T3 first** (§12.1). It is the last gate before spending money, and its
    outcome could move `J_ENC` or add a filter.
25. `export_gerbers`, `export_drill` (**Excellon, separate PTH/NPTH**)
26. `export_bom` and `export_pos` — then **reformat to JLCPCB's PCBA schema**:
    BOM needs `Comment, Designator, Footprint, LCSC`; CPL needs
    `Designator, Mid X, Mid Y, Layer, Rotation`.
27. `export_3d` (STEP) → check against the enclosure CAD **before ordering**.
28. `get_board_2d_view` and read the silkscreen: pin-1 marks on all four chain
    connectors, `TERM — LAST MODULE ONLY`, polarity on `J_PSU`, and the
    populate-if-needed note on `R1`/`R2`.
29. Order **5** (JLC minimum) with PCBA, **top side only**.
    ⚠ **Verify part rotations in JLC's preview** — JST and SOT rotations are the
    single most common PCBA error, and JLC's reference frame differs from KiCad's.

---

### 12.9 Phase 6 — bring-up order

30. **Power only.** No MCU firmware. Confirm `+12V_LOCAL`, then `+6V` = 6.00 ± 0.05 V,
    then `+3V3`. Check `U4` temperature under a dummy load.
31. **Reverse-polarity test** on a scrap board — `Q1` should simply not conduct.
32. Flash a blink over SWD. Proves the MCU, its clock and the programmer.
33. Encoder over I²C — read the AS5600 angle. **Compare AGC against the bench (128 at
    3.3 V)**; a big difference means the supply filtering is wrong.
34. Servo PWM open-loop — reproduce the T1 `u1800` / `u1200` probe.
35. Closed loop on one module, using the tuning from §11.
36. **Two modules on RS-485** — enumeration, then a broadcast GO.
37. Scale to the full chain and measure the droop at the far end against §6.1.

---

---

## 13. Open questions

Almost everything that was open on 2026-08-22 closed during the 2026-08-23 session.

### Still open

| # | Question | Blocks | Who |
|---|---|---|---|
| 1 | **Rail depth of the enclosure slot.** 3 mm per side is assumed; deeper rails shrink the usable width below 35 mm. | final outline, connector inset | enclosure CAD |
| 2 | **Module pitch.** Only affects which *cable length* to buy — 15 cm suits ~70 mm (§9.3.4). **Does not block the board.** | cable order | enclosure CAD |
| 3 | **T3 — buck switching noise vs the AS5600.** Deferred by choice. Informs layout, not the schematic. | layout, **must precede Gerbers** | bench |
| 4 | **T2 — servo current metered.** Confirms the vendor's 1.2 A / 2.5 A. Board is over-spec'd either way (§6.0). | fuse value, cable gauge confidence | bench, anytime |
| 5 | Which servo — SM-S4303R or SPT5525LV-360. **Both passed at 3.3 V** (§12.1); the board is sized for the heavier one. | nothing on this board | you, eventually |
| 6 | Camshaft torque, unmeasured since Handoff 2. **Downgraded** — §2.3 shows torque is not the binding constraint. | nothing | bench, low priority |

### Closed during this session

| Was | Answer |
|---|---|
| ~~Does the servo accept a 3.3 V logic signal?~~ | ✅ **Yes** — both servos, T1 and T1b (§12.1) |
| ~~ATtiny1616 or STM32G030F6?~~ | ✅ **STM32G030F6** (§7.6) |
| ~~Can the bus be 12 V with on-board step-down?~~ | ✅ **Yes, and it is the decision** (§6.45, §6.5) |
| ~~Tapped power bus or daisy-chain?~~ | ✅ **Daisy-chain** — 12 V is what makes it viable (§6.1) |
| ~~Enclosure envelope and mounting holes~~ | ✅ 50 × 35 mm max, 4 × M2 at 3.0 mm inset (§7.5) |
| ~~Is the AS5600 breakout 5 V-safe?~~ | ✅ **Moot** — the logic rail is 3.3 V, matching the bench exactly |
| ~~Target module count~~ | ✅ min 8, target 10 |
| ~~Chain connector type~~ | ✅ JST-XH, pre-made cables, 6-pin power + 4-pin data (§9.3) |
| ~~Where does persistent state live?~~ | ✅ **On the ESP32**; the module is stateless (§11.1) |

---

## 14. Risks

| Risk | Severity | Mitigation |
|---|---|---|
| Servo current far above vendor spec | medium — **downgraded**; vendor figures now known (1.2 A / 2.5 A stall), and the buck's 5 A limit absorbs error | T2 (§12.1), any time before buying cable and a supply |
| **Buck switching noise corrupts AS5600 readings** | **high — the new top risk** | §6.45.8 risk 1: 100 nF + 10 µF at the sensor VDD, filter on the encoder supply at the connector, buck and encoder connector at opposite ends of the board, tight switching loop. **Verify on the first board before committing to a batch.** |
| Hot-plug ringing kills a regulator | medium | 30 V part + 18 V TVS (§6.45.8 risk 2); do not substitute a 16/18 V buck |
| **One bad chain contact kills every module downstream** | medium — inherent to daisy-chaining | 3 pins per power rail (§6.1) keeps each below 2.2 A and 0.44 W; use locking connectors; the tapped bus of §6.2 is the escape hatch |
| **12 V accidentally applied to the Servo pHAT** | **high — destroys servos and any attached Pi** | §6.7.3. Currently *impossible* by accident: the pHAT's 5.1 kΩ CC pulldowns can only request 5 V from a PD source. It becomes possible the moment a non-PD 12 V supply (barrel jack, bench supply, PD trigger board) is wired to that rail. **Never do that.** |
| Auto-enumeration protocol eats bring-up time | medium | fall back to hard-coded addresses over `J_DBG`; no board change |
| ~~6 V bus runs out at the module count you want~~ | **resolved** | 12 V + buck reaches ~71 on 18 AWG (§6.2); no longer a v0.2 concern |
| Board doesn't fit the enclosure | **low — downgraded**; envelope and mounting are decided (§7.5) and Drew is designing the enclosure around the board | confirm rail depth (§13 Q1); check the STEP export against the CAD before ordering (§12.8) |
| Programmer doesn't arrive / doesn't work | low | order early — nothing can be flashed without it |
| RS-485 needs termination tuning on a short bus | low | shunt jumper makes it experimental, not fixed |
| Firmware port outruns the board schedule | low | boards are cheap; the port is the real schedule |

---

## 15. References

- `temp/HANDOFF-3.md` — CR decision, 333 Hz, tuning, magnet resolution
- `temp/PROTOTYPE-1.md` §7–8 — multi-module architecture, power architecture
- `temp/pcb/adamgmakes/` — **ATtiny1616 + RS-485 across 45 modules**; the closest precedent
- **SY8205FCC datasheet** (Silergy) — RDS(on), θ_JA, current limit, abs-max, soft-start:
  <https://www.lcsc.com/product-detail/C111875.html>
- **SPT5525LV-360 vendor specification** — 50 mA / 1.2 A / 2.5 A, 4.8–6.0 V:
  <https://reacherbrushless.com/product/product-10-163.html>
- **HobbyWing UBEC-3A** — the existence proof: 5.5–26 V → 5/6 V @ 3 A switching, for servos:
  <https://www.hobbywing.com/en/products/ubec-3a-2-6s99>
- **ams AS5600** — Class B EMC near switching regulators; 100 nF + 10 µF at VDD
- `temp/pcb/dowjames-v5.1/` — chain geometry, 35 × 35 mm outline, JLC THT assembly proof
- `temp/firmware/servo-cr/src/servo-cr.ino` — the control loop to port
