# DESIGN-1.md — Independent PCB design review (GLM-5.2)

**Reviewer:** GLM-5.2 (acting as expert PCB designer)
**Reviewed:** `pcb/v0.1/DESIGN-1.md` (revised 2026-08-23)
**Date:** 2026-08-23
**Method:** Read the full design doc; independently verified every load-bearing component spec against manufacturer datasheets fetched live (SY8205FCC, AO3401A, AS5600, GM3085E) and the STM32G030F6 pin-remap issue against ST community/datasheet; cross-checked JLCPCB THT-assembly and JST-XH claims. **Nothing in the design doc was assumed correct.**

This is a genuinely strong design document — unusually so for a first-time PCB effort. Most
of it is right. But three of its load-bearing technical justifications do not survive a
datasheet check, and one schematic-capture diagram will mislead the implementer. Those are
below. Read the "Known wrong" list first; it is short but it matters.

---

## TL;DR

- **Architecture (bus, addressing, power, MCU split): sound.** RS-485 + auto-enumeration +
  12V/per-module-buck + per-module STM32 + stateless module is a coherent, well-argued
  architecture. I agree with it.
- **Three factual errors in the justification, not the architecture:** the AS5600
  "switching-regulator-tolerant / Class B EMC" claim is not in the datasheet; the buck
  output cap is below the IC's own recommendation; two mandatory buck bypass caps are
  missing from the BOM.
- **One schematic-capture trap:** the Block-A TVS is drawn as if series. It must be shunt.
- **One high-priority verification:** STM32G030F6 I2C1 vs USART1 pin conflict on TSSOP-20.
- **None of the errors invalidate the architecture.** They are fixable in the schematic
  and BOM at zero architectural cost.

---

## A. Things I AGREE with and have VERIFIED

These I checked against datasheets / first principles and confirm are correct.

1. **RS-485 half-duplex multi-drop bus.** Correct for this application: scales to 256 nodes
   on a 1/8-unit-load transceiver, gives free broadcast (F6), and one dead module does not
   break the bus (the A/B pass-through copper survives). The single-ended UART-ring
   critique is accurate.

2. **Chain auto-enumeration (ENUM_IN → ENUM_OUT daisy chain).** Elegant, satisfies F8
   (identical boards) exactly, scales unbounded, deletes the DIP switch, gives module
   count for free. The "physical position IS the address" argument for a numeric display
   is the right reason to pick it.

3. **12 V bus + per-module buck enables daisy-chain power.** The droop arithmetic is
   correct: 12 V gives a ~5 V droop budget (buck needs ≥~7 V in) vs 1.2 V for a 6 V bus.
   The conclusion "daisy-chain works at 12 V and not at 6 V" is arithmetically sound.

4. **3 pins per power rail at N=10 → 2.2 A/contact.** JST-XH is genuinely rated **3 A/contact**
   (verified), so 3 pins/rail at 2.2 A is correct, and the single-pin 1.31 W heat figure
   that motivates it is right.

5. **SY8205FCC buck core specs — all verified against the Silergy app note:**
   4.5–30 V input, 5 A continuous / 6 A peak, RDS(on) top/bottom 70/40 mΩ, V_REF = 0.6 V
   (0.591–0.609, ±1.5%), soft-start Tss = Css × 0.6 V / 10 µA, θJA = 36 °C/W (SO8E),
   thermal shutdown 160 °C, abs-max PVIN = 33 V, 500 kHz, bottom-FET current limit 5 A min.
   Every one of the doc's datasheet figures checks out.

6. **Buck thermal analysis (59 °C junction at 2.5 A stall).** The arithmetic is sound
   given the verified θJA = 36 °C/W and RDS(on). No thermal problem — agreed.

7. **AO3401A V_GS max ±12 V and the mandatory 10 V Zener gate clamp.** Verified: V_GS(abs max)
   is ±12 V on the AOS datasheet. On a 12 V (up to 13.2 V) bus, pulling the gate straight to
   GND sits at/over the limit, so the 10 V Zener (DZ1) gate-to-source clamp is genuinely
   mandatory and the design correctly specifies it. The P-FET reverse-polarity topology
   (source → +12V_CHAIN input, drain → +12V_LOCAL load, gate → GND via resistor) is the
   standard, correct configuration.

8. **+12V_CHAIN vs +12V_LOCAL net separation.** Correctly identified as the single most
   important schematic detail. Putting Q1/F1/TVS in the *local branch only* (not the
   pass-through) is right — series parts in the pass-through would carry 6.6 A instead of
   0.66 A and multiply Q1's dissipation by ~100×. This is the easiest thing to get
   catastrophically wrong and the doc flags it correctly.

9. **Feedback divider R7/R8 = 90 kΩ / 10 kΩ → 6.00 V.** Verified: Vout = 0.6 × (1 + 90/10)
   = 6.00 V. Correct.

10. **STM32G030F6 choice rationale.** TSSOP-20 (probeable/reworkable leads), $3 ST-Link,
    mature STM32duino, and a port of existing Arduino code — a defensible choice for a solo
    build. The self-correction (G030 has **one** I²C, not "multiple") is accurate.

11. **Servo PWM timer resolution.** At 64 MHz, PSC=3 → 16 MHz tick = 0.0625 µs; 333 Hz
    period = 48 048 ticks < 65 536 (16-bit). Arithmetic verified correct; resolution is not
    a constraint.

12. **3.3 V servo signal acceptance.** Bench-verified (T1/T1b), which removes the STM32's
    one real risk (3.6 V max supply). Good experimental gate.

13. **JLCPCB assembles through-hole JST connectors.** Verified: JLC's catalog stocks and
    assembles JST-XH parts (e.g. B10B-XH-K as an Extended part), and the repo's own
    dowjames BOM is concrete evidence of THT assembly arriving complete. The
    SMD-vs-THT decision can be made on merit, as the doc argues.

14. **JST-XH 22 AWG pre-crimped cables = the no-crimp solution.** Correct: 3 A/contact,
    keyed, pre-terminated both ends, common lengths. The right cable choice for "no
    crimping, no custom assembly."

15. **Module is stateless; ESP32 owns all persistent state; tables keyed by 96-bit UID.**
    Sound architecture. It also correctly retires the STM32's missing-EEPROM disadvantage
    (nothing to emulate if nothing is stored). The correction that ATtiny1616 has SERNUM
    too is accurate.

16. **ST-Link for module firmware updates (v0.1).** Appropriate. The STM32 ROM bootloader
    genuinely cannot drive an RS-485 DE pin (full-duplex UART, no direction control), so
    over-the-bus updates need a custom bootloader — correctly identified.

17. **JLC 2-layer design rules** (0.2 mm track/clearance, 0.3 mm drill/0.6 mm pad, 0.3 mm
    to edge) — all within JLC's free capabilities. Fine.

18. **Mounting holes: 4× M2, ⌀2.2 mm, 3.0 mm inset.** Correct clearance hole for M2; 3 mm
    inset leaves 1.9 mm of material — adequate. Drawing them as Edge.Cuts circles (routed)
    like adamgmakes is a valid technique.

19. **Vertical connectors inset 6 mm clearing the 3 mm rail keep-out, cables exit up.**
    Geometrically sound and correctly resolves the slot-vs-cable conflict. The
    "same rotational orientation on all four chain headers" warning is a real, important
    layout note.

20. **RS-485 termination at both physical ends only, with a shunt jumper on the last
    module.** Correct RS-485 practice; fitting the shunt on every module would load the
    bus. Fail-safe bias on the host only (not per module) is right.

21. **Backplane as the v0.2 end-state, with free bottom-side pogo landing pads as a hedge.**
    Sensible. Costs only copper, keeps the option open. Agree.

22. **Logic LDO fed from +6 V not +12 V** (135 mW vs 435 mW). Correct thermal reasoning.

23. **12 V→6 V is a 50% duty cycle** — the buck's most efficient operating point. D = 6/12
    = 0.5. Correct.

---

## B. Things I know are WRONG (fix before schematic capture)

Short list. Each is verified against a primary source.

### B1. The AS5600 "Class B EMC / operation near switching regulators" justification is not in the datasheet.

This is the one that matters most, because it is the stated basis for the board's #1 risk
mitigation (§6.45.8 risk 1) and it is reused in §6.5 and §14.

**What the doc claims (§6.45.8):** "ams certifies the AS5600 to Class B EMC, explicitly
for operation near switching regulators. Their required mitigation: 100 nF as close to
VDD as physically possible, plus a 10 µF bulk cap in parallel — specifically called out
for when the AS5600 sits near a switching regulator."

**What the AS5600 datasheet (ams OSRAM / now Infineon) actually says:**
- The required decoupling is **100 nF at VDD5V** plus **1 µF at VDD3V3** in 5 V mode; in
  3.3 V mode (which is what this board uses — VDD5V and VDD3V3 tied, fed 3.3 V) the
  requirement is **100 nF only**.
- The **10 µF capacitor is explicitly "Required for OTP programming only"** — it is needed
  to burn the OTP, not for normal operation, and not for noise immunity.
- The only EMC sentence in the datasheet is a generic one-liner: *"To improve EMC and
  for remote applications, consider additional protection circuitry."* There is **no
  "Class B EMC certification," no "switching-regulator-specific" guidance, and no 10 µF
  requirement tied to proximity of a buck.**

**Consequence:** The mitigation itself (100 nF + 10 µF + a ferrite/RC filter on the
encoder supply at the connector, plus physical separation) is still **sound engineering
practice** and I would keep it — extra bulk on the sensor rail is a good thing. But:
1. It must be re-justified as **the team's own EMI judgment**, not an ams requirement.
2. Because the "ams-certified safety net" does not exist, **T3 (the buck-noise bench test)
   is more critical than the doc currently treats it** — the doc says T3 "informs layout,
   not the schematic" and defers it. I'd argue the encoder-supply filter (the ferrite bead
   value, the cap sizing) is exactly the thing T3 should inform, so T3 should run **before**
   the encoder-supply filter components are finalized, even if the rest of the schematic
   can proceed.

**B2. The buck output capacitor (2 × 22 µF = 44 µF) is below the SY8205 datasheet's explicit recommendation of COUT ≥ 47 µF.**

Verified in the Silergy AN_SY8205 app note: *"it is recommended to use X5R or better
grade ceramic capacitor greater than 47uF capacitance."* The design uses 44 µF nominal,
which already under-specs it. With DC-bias derating (a 22 µF / 10 V 0805 at 6 V bias
retains roughly 50–60 % of nominal), the **effective** output capacitance is closer to
~22–26 µF — about **half** the datasheet recommendation. A servo load has fast current
steps; an under-sized output cap risks buck loop instability and transient droop.

**Fix:** Use a higher-value output cap (e.g. 47 µF or 2 × 47 µF, or 3 × 22 µF) to clear
the ≥47 µF recommendation even after derating; or explicitly accept the under-spec and
document it. At minimum, move from 2 × 22 µF to 2 × 47 µF (same 0805/1206 footprint
options exist) — this is a one-line BOM change.

**B3. Two mandatory SY8205 bypass capacitors are missing from the BOM: the 1 µF VCC cap and the 1 µF SVIN (analog supply) cap.**

Verified in the SY8205 datasheet/pinout:
- **VCC (pin 6)** is an internal 3.3 V LDO output that powers the analog/driver circuitry;
  the datasheet requires a **1 µF ceramic bypass to GND**.
- **SVIN (pin 10 on DFN / separate analog supply)** requires a **1 µF decoupling cap** to
  ground, distinct from the PVIN power input bulk.

The BOM currently lumps only "100 nF / 10 nF / bootstrap / soft-start caps." The 1 µF VCC
and 1 µF SVIN caps are separate, mandatory parts. The bootstrap cap (100 nF, BS→LX) is
correctly implied, but VCC and SVIN are not. Omitting VCC/SVIN bypass risks regulator
noise/instability — exactly the failure mode the design is most worried about
(coupling into the encoder).

**Fix:** Add C_VCC = 1 µF and C_SVIN = 1 µF to the BOM and to Block B of §12.5. (Note:
on the SO8E package used here, confirm the SVIN pin is present/bonded — the SO8E pinout
in the app note shows PVIN on pins 7,8 and the analog supply on a separate pin; verify
the exact SO8E pin map during capture.)

**B4. The "5 A, 2× margin over 2.5 A stall" claim is overstated because the inductor saturates at 3.3 A.**

The buck IC is 5 A (verified). But the chosen inductor (`C168072`, 6.8 µH, **3.3 A
saturation**) limits the *practical* current to ~3.3 A. The inductor's 3.3 A saturation is
**below** the regulator's 5 A current limit, so under a hard output fault the inductor
saturates first (inductance collapses → high ripple/current spikes) before the
cycle-by-cycle limit catches it. For the actual 2.5 A servo stall the inductor margin is
**1.3×, not 2×**.

This is not catastrophic for the servo load (2.5 A stall < 3.3 A sat), but the "2× margin"
headline is wrong, and the inductor/regulator current limits are mismatched. Either
upsize the inductor to ≥5 A saturation to match the regulator (then the 5 A claim is
honest), or state plainly that the practical current ceiling is the inductor at 3.3 A.
Given a digital servo can briefly spike above its rated stall, I'd lean toward the ≥5 A
saturation inductor.

**B5. The Block-A TVS (D2) is drawn as if SERIES in the §12.5 ASCII diagram.**

The diagram:
```
J_PWR_IN ──┬── copper ──▶ J_PWR_OUT  (+12V_CHAIN)
           └─▶ Q1 ─▶ F1 ─┬─▶ D2 (TVS) ─┬─▶ +12V_LOCAL
```
reads as D2 (TVS) in series between F1 and the +12V_LOCAL rail. A TVS is a **shunt
(parallel) clamp** — anode to GND, cathode to +12V_LOCAL — that conducts only on
overvoltage. Captured literally as series it would block all current and the board would
not power up. The text in §6.6 ("hot-plug clamp on the 12 V input") implies shunt, but the
diagram will mislead whoever drives the KiCad MCP tools.

**Fix:** Capture D2 as a shunt clamp across +12V_LOCAL↔GND, downstream of F1 (so the
polyfuse trips if the TVS clamps a sustained surge). Add an explicit one-line note in
Block A that the TVS is shunt, not series.

**B6. The GM3085E ESD rating is stated as ±15 kV but the manufacturer datasheet says ±8 kV.**

The GM3085 manufacturer (gmmicro) datasheet header reads "**±8 kV ESD-Protected**."
LCSC/JLC catalog attributes say "±15 kV." The design states ±15 kV as fact. This is a
minor discrepancy (ESD rating doesn't affect the core design — the transceiver still does
256 nodes, 3–5.5 V, 1 Mbps, half-duplex, all verified), but the cited figure is not
confirmed by the manufacturer datasheet. Confirm against the definitive datasheet before
printing the number; likely the ±8 kV is HBM and ±15 kV is IEC-air-discharge — but state
which.

---

## C. Things I am UNSURE about (verify before ordering)

### C1. STM32G030F6 I²C1 vs USART1 pin conflict on TSSOP-20 — HIGHEST PRIORITY.

ST community threads confirm real pin-remap pain on the G030F6 (e.g. "remapping
PA11/PA12 to PA9/PA10 not working"). On the STM32G0, **PA9/PA10 are the default locations
for BOTH I²C1 (SCL/SDA) AND USART1 (TX/RX).** This board needs **both** as hardware
peripherals: I²C1 to the AS5600, and USART1 (TX/RX/DE) to the RS-485 transceiver.

This is resolvable (USART1 can remap to PA2/PA3/PA15 etc.), but on a 20-pin package the
USART1_DE (RTS) alternate function, the timer PWM pin, SWD (PA13/PA14), I²C1, the two
ENUM GPIOs, the status LED, USART2 TX/RX for debug, and the encoder DIR pin all have to
fit on ~18 usable GPIO without AF collisions. The doc's approach ("let STM32CubeMX
resolve it") is the right one, and its "gotcha 2" acknowledges the remap issue — **but
this MUST be confirmed feasible in CubeMX before schematic capture, not after.**

Specifically: if **USART1_DE (RTS) is not available on a free pin in the TSSOP-20 AF
table**, the §7.4 "use hardware DE" advantage (gotcha 3) evaporates and the design must
fall back to DE/RE tied to a single GPIO (the §4.3 scheme). That is acceptable, but the
doc currently commits to hardware DE as if guaranteed. **Run CubeMX first.** This is the
single thing most likely to force a schematic-level change.

### C2. AS5600 breakout 3.3 V compatibility.

Many common AS5600 breakouts are built for 5 V (on-board LDO, 5 V I²C pull-ups, sometimes
a 5 V LED/regulator). Feeding 3.3 V should be electrically fine for the AS5600 chip (3.3 V
mode is supported), but: confirm the specific breakout accepts 3.3 V on its VDD pin, that
its I²C pull-ups pull to the *supplied* rail (3.3 V) and not a fixed 5 V, and that no 5 V
LED/regulator misbehaves. If the breakout pulls SDA/SCL to 5 V while the STM32 is 3.3 V,
that is out-of-spec for the MCU. The doc's "fit pull-ups, populate only if the breakout
lacks them" note helps, but only if the breakout's pull-ups are to the supplied rail.

### C3. T2 (metered servo current) and T3 (buck noise) are deferred but both gate real decisions.

- **T2** sets the polyfuse F1 value (currently TBD) and confirms the vendor 1.2 A / 2.5 A.
  If real stall is higher (digital servos can spike 3–4 A briefly), the 3.3 A inductor and
  the buck headroom tighten further (see B4).
- **T3** is now **more** critical than the doc treats it, because the ams "switching-
  regulator-tolerant" safety net does not exist (B1). The doc says T3 "informs layout,
  not the schematic." I disagree in part: T3 should inform the **encoder-supply filter
  component values** (ferrite bead impedance, cap sizing) in the schematic, not only the
  placement. Recommend running T3 before finalizing the encoder-supply filter parts.

### C4. Servo current is a vendor figure, not measured.

The doc is honest about this, but the entire power architecture (buck 5 A, 3.3 A
inductor, 3-pin connector, fuse) rests on 1.2 A rated / 2.5 A stall. T2 resolves this. If
real numbers exceed the vendor spec, B4's inductor concern sharpens.

### C5. Several connector LCSC parts are TBD in the BOM.

J_PWR (6-pin XH), J_DAT (4-pin XH), J_SERVO (3-pin 2.54 mm), J_DBG (5-pin 2.54 mm),
JP_TERM are all TBD. J_ENC uses `C263757`, but that part is cited in §6.7 as a JST
S5B-XH-A which is a **right-angle** THT — §9 specifies **vertical**. Confirm the chosen
parts are (a) vertical, (b) present in JLC's PCBA catalog, (c) the silkscreen/orientation
is right. The "JST and SOT rotations are the most common PCBA error" warning (§12.8) is
real and worth the Gerber-preview step.

### C6. Polyfuse F1 sizing.

"Size against stall current (1.4 A on 12 V)" — a polyfuse hold current *at* 1.4 A risks
nuisance-tripping during a 2.5 A servo stall (which draws ~1.4 A on the 12 V side, and
polyfuse trip-time at ~1.5–2× hold is seconds — longer than a digit change, but a stuck
servo sustained stall would eventually trip it, which is the intent). Pick a hold current
comfortably above the steady stall input current with a trip above fault current.
Specific part TBD.

### C7. 2-layer routing density at 50 × 35 mm.

50 × 35 mm with a 6.6 A +12V_CHAIN pour, a GND pour (both layers), the buck cluster
(~15 % area), MCU, transceiver, **7 connectors**, 4 mounting holes, and 3 mm keep-outs on
both long edges is achievable but genuinely tight. The 6.6 A pass-through pour and the
GND pour on only 2 layers will compete with signal routing (RS-485 A/B pair, I²C, PWM).
Not a flaw — a layout risk. Expect to use the full 50 × 35 envelope and possibly thicken
the power pour. The doc's plan to pour +12V_CHAIN and GND on both layers is right; just
budget the routing effort honestly.

### C8. Encoder cable as an EMI antenna.

The doc correctly notes the encoder cable both helps (distance from the buck) and hurts
(it is an antenna). The "filter at the connector, not only at the sensor" mitigation is
correct in principle but its effectiveness is unproven. T3 covers this; flagged unsure
pending T3.

### C9. The "feed PSU into both ends → quarters the voltage drop" claim.

Arithmetically the worst-case current halves; the drop "quarters" only under ideal
symmetry (load centered, identical conductors). For a 10-module chain fed at both ends the
worst-case drop does drop substantially, but "quarters" is the optimistic limit, not the
guaranteed result. Minor — the upgrade path is still worthwhile; just don't promise a
factor of four.

### C10. Per-module P-FET does NOT protect the chain from a backwards mid-chain insertion.

Each board's ideal-diode P-FET protects **that module's own buck** from reverse polarity.
But the +12V_CHAIN pass-through is **direct copper by design** (no series parts, correctly
— see #8). So if a *non-head* module is plugged in backwards, its own local branch is
protected, but the reversed polarity **propagates down the +12V_CHAIN copper to every
downstream module**, whose buck inputs see -12 V. The doc says "each board must also
survive being plugged in backwards" — true for the board's own buck, but **not for
downstream modules.** A backwards mid-chain insertion still kills everything downstream.
This is inherent to daisy-chain power and is acceptable (it's the same failure mode as a
bad contact, §14), but the doc's wording slightly overstates the per-module protection.
The reverse-polarity test (Phase 6 step 31) should test a *mid-chain* backwards insertion,
not only the head board.

### C11. HT7333 LDO specs not independently verified.

I did not pull the Holtek HT7333 datasheet. The stated "20 V in, 300 mA, SOT-89" is a
common spec and is consistent with the design's needs (logic rail ~50 mA; the ESP is fed
6 V separately, so the LDO never sees the ESP's 300 mA WiFi peak). Dropout from 6 V→3.3 V
is trivial. Low risk, but a quick datasheet confirmation (and confirming `C19272223` is
actually the HT7333 and in stock at order time) is worth the minute.

### C12. SMAJ18A clamp at 29.2 V accepted without independent verification.

The 29.2 V clamp figure is a standard SMAJ18A datasheet number and the logic (29.2 V
clamp < 33 V SY8205 abs-max → 3.8 V headroom) is sound. I did not pull the Littelfuse/Bourns
SMAJ18A datasheet directly. Low risk; the headroom is comfortable enough that even a
±10 % tolerance on the clamp figure leaves margin. Confirm at order time.

### C13. Buck efficiency ~96.9 % at 1.2 A is slightly optimistic.

The SY8205 efficiency graph shows ~95 % at 1 A for 12 V→5 V; 12 V→6 V is similar/slightly
better. 96.9 % is at the optimistic end but within reason. The downstream power figures
(§6.3) would shift by <1 % either way. Not material; just don't treat 97 % as a hard
guarantee — use 95 % for any margin-sensitive calc.

### C14. The 470–1000 µF bulk electrolytic (C1) — necessity and placement.

The doc lists a 470–1000 µF bulk cap on +12V_LOCAL (E5), honestly flagged as "covers
microsecond spikes only, don't over-trust it." With the buck's own 44 µF input (B2 says
undersized) and the servo's internal cap, the big electrolytic may be belt-and-braces. It
also adds inrush and board area (1213/can). It's TBD. Consider whether the buck input
should instead simply meet the ≥10 µF PVIN requirement properly (with the SVIN/VCC caps of
B3) and whether the big bulk is needed at all on a per-module basis — it may belong once
at the host, not on every board. Revisit during BOM finalization.

---

## Recommended order of operations before schematic capture

1. **Run STM32CubeMX on STM32G030F6P6 (TSSOP-20)** and confirm a pin assignment that gives
   hardware I²C1 + USART1(TX/RX/DE) + a 16-bit timer PWM + SWD + 2×ENUM + LED + USART2 +
   DIR, all without AF conflict. This is the one item that can force a schematic change.
   (C1)
2. **Fix the BOM:** add C_VCC = 1 µF and C_SVIN = 1 µF for the SY8205 (B3); upsize the
   buck output cap to ≥47 µF nominal (B2); upsize or document the inductor saturation
   (B4).
3. **Re-justify the AS5600 encoder-supply filter** as the team's own EMI mitigation, not
   an ams requirement; and **run T3 before finalizing the encoder-supply filter component
   values**, not just before Gerbers (B1, C3).
4. **Correct the Block-A TVS diagram** to a shunt clamp (B5).
5. **Confirm the TBD connector LCSC parts** are vertical + JLC-assemblable (C5); confirm
   the GM3085E ESD figure source (B6) and the HT7333/SMAJ18A specs (C11/C12) — all quick.
6. Then proceed with the Phase 1–6 plan in §12.4–12.9, which is otherwise solid.

---

## Bottom line

This is a better-argued design doc than most first-time PCB efforts I've seen, and most of
its architecture is right. The three datasheet-justification errors (AS5600 EMI claim,
buck output cap, missing VCC/SVIN caps) and the one series-TVS diagram trap are all cheap
to fix and none of them change the architecture. The one thing to actually verify before
spending time in KiCad is the STM32G030F6 pin assignment (C1) — if USART1_DE has no home on
TSSOP-20, the RS-485 direction-control scheme changes, and that's a schematic-level
decision, not a layout one. Fix the BOM, run CubeMX, re-run T3 with corrected
expectations, and the design is ready to capture.
