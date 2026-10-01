# DESIGN-1.md — Independent Expert Review (DeepSeek V4 Flash)

**Reviewer:** DeepSeek V4 Flash (acting as senior PCB designer)
**Date:** 2026-08-23
**Subject:** `pcb/v0.1/DESIGN-1.md` — per-module servo driver for the Mechanical Seven Segment Display
**Method:** Read the full design doc; independently verified the load-bearing claims against primary sources (ST DS12991 STM32G030 datasheet, STM32duino G030F6P peripheral pin map, GATEMODE GM3085E datasheet + JLC listing, Silergy AN_SY8205 app note, AOS AO3401A datasheet) and re-derived the power/connector/PWM arithmetic. I also read the two prior reviews in this folder (DEEPSEEK-V4-PRO and GLM-5.2) and reconciled against them — I agree with most of their datasheet findings and add a few they missed.

---

## Executive summary

This is a **genuinely good design document for a first PCB** — better argued than most. The architecture (12 V daisy-chain + per-module buck, RS-485 multi-drop, chain auto-enumeration, stateless per-module STM32G030F6, host-owned state) is coherent, internally consistent, and I endorse it. The power math is arithmetically correct. The two riskiest parts (SY8205FCC buck, GM3085E transceiver) are real and correctly specified.

**No show-stopper.** But there are **four bucket load-bearing justifications that do not survive a datasheet check** (all already independently confirmed, three by both prior reviewers), plus **one architectural gap neither prior review fully articulated** (the E4 "jam protection" goal is not actually met by the chosen polyfuse placement), and **one high-value mechanical/electrical detail** (the servo connector pin order) that could destroy hardware if got wrong. All of these are fixable in the schematic/BOM/firmware at zero architectural cost.

Everything below is one of: **verified correct** (with my own check), **known wrong** (with the correction), or **unsure** (with the specific action that resolves it).

---

## 1. Things I AGREE with and have VERIFIED

These are claims I independently re-derived/checked and confirm are correct.

### 1.1 The buck converter — SY8205FCC (the linchpin)
Verified against the Silergy app note. Every load-bearing number in §6.45.4 is right:
- 4.5–30 V input; 5 A continuous / 6 A peak; SOIC-8-EP; 500 kHz; V_REF = 0.6 V; RDS(on) top/bottom 70/40 mΩ; bottom-FET current limit 5 A; abs-max PVIN 33 V; thermal shutdown 160 °C; θ_JA = 36 °C/W (SO8E).
- Soft-start: `Tss = Css x 0.6 V / 10 uA`. With Css = 100 nF → 6 ms. Correct.
- Feedback divider: `Vout = 0.6 x (1 + R7/R8)`. R7 = 90 kΩ / R8 = 10 kΩ → 6.00 V. Correct.
- Thermal: at 2.5 A stall ~0.5 W x 38 °C/W ≈ 18 °C rise → ~59 °C junction. No thermal problem. Correct.
- Hot-plug: SMAJ18A clamps ~29.2 V worst case vs SY8205 abs-max 33 V → ~3.8 V headroom. Correct, and the "don't substitute a 16/18 V part" rule is right.

### 1.2 RS-485 transceiver — GM3085E
Verified: 3–5.5 V, 1 Mbps, **256 nodes (1/8 unit load)**, SOP-8, half-duplex, fail-safe. This is the 256-node number that makes the "scales past the requirement" claim real. The claim that it works at either 3.3 V or 5 V (so it does not constrain the MCU choice) is correct and is what lets the STM32G0 run at 3.3 V.

### 1.3 Power / bus arithmetic
- The 12 V daisy-chain drop table is correct: at N=10, 0.66 A/module, ~30 mΩ/hop → Σ drop ≈ 1.09 V, last module sees ~10.9 V, comfortably above the buck's ~4.5 V minimum. "Daisy-chain works at 12 V and not at 6 V" is arithmetically sound.
- 3 pins/rail at N=10 → ~2.2 A/contact vs JST-XH's real 3 A rating. Correct.
- "12 V reduces current 1.89x, not power" is correct (buck adds ~3 % loss).
- Negative-incremental-resistance check (1.76 Ω vs 0.029 Ω bus at N=10) → non-issue below ~50 modules. Correct.
- "Feed both ends to halve the worst hop" upgrade path is correct and needs no board change.

### 1.4 Reverse-polarity P-FET (Q1, AO3401A)
Verified: V_GS abs-max **±12 V**, V_DS −30 V, RDS(on) < 50 mΩ at V_GS = −10 V. On a 12 V (up to ~13.2 V) bus, pulling the gate straight to GND sits at/over the limit — so the **10 V Zener gate clamp is genuinely mandatory**, and the spec is correct. The net separation `+12V_CHAIN` vs `+12V_LOCAL`, and placing Q1/F1/TVS in the **local branch only** (not the pass-through), is the single most important schematic detail in the document and it is correct.

### 1.5 Servo PWM resolution
At 64 MHz, PSC = 3 → 16 MHz tick = 0.0625 µs/tick; 333 Hz period = 3003 µs = 48 048 ticks < 65 536 (16-bit). Resolution is emphatically not a constraint. Correct.

### 1.6 Architecture decisions I endorse
- RS-485 over I²C (the honest §4.1 correction is right — the premise was wrong, the conclusion stands).
- Chain auto-enumeration (physical position IS the address for a numeric display; deletes the DIP switch; F8 satisfied exactly).
- Stateless module with host-owned state; tables keyed by UID. Correctly neutralizes the STM32's missing-EEPROM.
- Cables for v0.1 (pitch/enclosure unknown); backplane flagged for v0.2.
- JLC populates everything except J_PSU/J_ESP (bare THT pads), because JLC assembles every board identically.
- The 3.3 V servo-signal bench gate (T1/T1b) — sound experimental method and the right way to close the "does it work at 3.3 V" question.

### 1.7 One thing the prior reviewers left open — RESOLVED: hardware USART1_DE is available
GLM (C1) and V4-Pro (3.1) both flagged the STM32G030F6 TSSOP-20 pin map as the top thing to verify. I checked the STM32duino G030F6P `PeripheralPins.c` / simplefoc pin map. It resolves cleanly:

| Function | Pin |
|---|---|
| USART1 TX/RX (RS-485) | PA9 / PA10 |
| USART1_DE (hardware driver-enable) | **PA12** (USART1 RTS) or PB3 — both bonded in TSSOP-20 |
| I2C1 SCL/SDA (encoder) | **PB6 / PB7** (not PA9/PA10) |
| USART2 TX/RX (debug) | PA2 / PA3 |
| Servo PWM (TIM1_CH1 or TIM3_CH1) | PA8 or PA6/PB4 |
| SWD | PA13 / PA14 (reserved) |
| ENUM_IN / ENUM_OUT / LED / DIR | any of PA0, PA1, PA4, PA5, PA7, PA15, PB0, PB1, PB2, PB4, PB5 |

So the allocation is **feasible and the hardware-DE advantage (doc gotcha 3) is real** — USART1_DE has a home on PA12. **The only thing that must happen is to assign I2C1 to PB6/PB7 explicitly and record the full pin map before capture** — do not let CubeMX default it to PA9/PA10 (where it collides with USART1). This is a CubeMX task, not a design risk, as long as it is done deliberately.

---

## 2. Things I know are WRONG

These are factual/technical errors. None change the architecture; all should be fixed before Gerbers.

### 2.1 The doc's own "fact-check" is wrong — the G030 has TWO I²C, not one
§7.6.5 asserts "The G030 has one I²C, two SPI and two USART" and claims a third-party AI was wrong to credit it with "multiple I2C." **Incorrect.** ST DS2424 and the STM32duino pin map both show the STM32G030 has **2x I²C (I2C1 + I2C2)**, 2x SPI, 2x USART. The third-party AI was right. Impact is negligible here (one I²C is all the board needs), but the doc is asserting a falsehood as a verified fact-check — correct it. The second I²C also gives a cleaner out for the pin conflict (I2C2 on PA11/PA12).

### 2.2 The AS5600 "Class B EMC / operation near switching regulators" justification does not exist
§6.45.8 and §14 cite "ams certifies the AS5600 to Class B EMC ... 10 µF bulk cap in parallel — specifically called out for when the AS5600 sits near a switching regulator." Two independent reviewers read the full ams/Infineon AS5600 datasheet and found **no such certification and no such switching-regulator mitigation**. The datasheet:
- requires **100 nF at VDD5V (and 1 µF at VDD3V3 in 5 V mode; in 3.3 V mode just 100 nF)**;
- the **10 µF cap is explicitly "required for OTP programming only"**, not for switching noise;
- the only EMC line is the generic "consider additional protection circuitry."

Consequence: the mitigation itself (decouple, filter the encoder supply at the connector, buck opposite the encoder, tight loop) is still **correct engineering and should stay** — but it must be justified as your own EMI judgment, not an ams requirement. This raises **T3 (buck-noise bench test) from "informs layout" to "should also size the encoder-supply filter components," and should run before those filter values are finalised**, not just before Gerbers.

### 2.3 Buck output capacitance is under the datasheet recommendation
§10 lists 2 × 22 µF = 44 µF nominal. The SY8205 app note recommends **COUT ≥ 47 µF**. Worse, a 22 µF/10 V/0805 ceramic derates heavily at 6 V bias (real ~50–60 %), so effective output capacitance is ~22–26 µF — about half the recommendation. A servo has fast current steps; under-sized COUT risks loop instability / transient droop. **Fix:** land ≥47 µF after derating — e.g. 2 × 47 µF (16 V) in 1206/1210, or 3 × 22 µF (16 V).

### 2.4 The SY8205FCC BOM is missing two mandatory passives and the EN connection
- **C_VCC = 1 µF** (internal 3.3 V LDO output bypass) and **C_SVIN = 1 µF** (analog supply decouple) are separate, mandatory parts. The BOM only says "100 nF / 10 nF / bootstrap / soft-start caps." Without VCC/SVIN bypass the regulator risks noise/instability — exactly the failure the board is most worried about. **Add them as named designators.**
- **The EN pin is never addressed.** SY8637 has an EN pin (~1.2 V rising threshold); it must be tied to +12V_LOCAL (or a divider) or the buck powers up dead. One line, but a guaranteed "dead on first power" if omitted.

### 2.5 The inductor's 3.3 A rating caps the "5 A current-agnostic" story
The IC is 5 A, but the specified 6.8 µH / **3.3 A** inductor saturates first. For the real 2.5 A stall this is fine (~1.2x margin), but the doc repeatedly sells "5 A current-agnostic" as if the IC limit were the ceiling. Either state plainly that the practical ceiling is the inductor at ~3.3 A (sized for the 2.5 A stall), or up-spec the inductor to ≥5 A saturation. This isn't a failure for the load in scope — it's an honesty fix.

### 2.6 Pin count is understated (it is ~14 used, not ~11)
Counting the actual allocation (PWM 1, I2C 2, DIR 1, USART1 TX/RX 2, DE 1, ENUM_IN/OUT 2, LED 1, SWD 2, debug USART2 2) = **14 pins** on a 17-GPIO part → 3 spare. It fits, but the capture must not assume a spare that does not exist. State the real number.

### 2.7 E4 is NOT met by the chosen polyfuse — this is the biggest gap in the design
This one is my own finding (neither prior agent fully articulated it). Requirement E4: *"Per-module overcurrent protection so a jam trips something rather than cooking a servo."*

The polyfuse F1 is placed on the **+12V_LOCAL branch, before the buck**. Trace a jammed servo:
- Servo jams → stalls at ~2.5 A **on the 6 V output side** of the buck.
- That is 2.5 A × 6 V = 15 W; the buck input (12 V side) draws only ~1.3 A.
- F1 is sized for ~1.4 A hold (per the doc's own "size against 1.4 A on 12 V"). A 1.3 A continuous draw is **below hold** → F1 never trips.
- The buck's 5 A current limit is **above** the 2.5 A stall → doesn't trip.
- The buck's 160 °C thermal shutdown never engages (at 2.5 A output the IC dissipates only ~0.5 W → 59 °C).

**So a sustained jam runs the servo at stall current indefinitely, and nothing trips.** The polyfuse on the buck input cannot protect against a stalled servo because the buck's constant-power behavior caps its input current just below the fuse's hold. This is the correct interpretation of the doc's own arithmetic — E4 is not implemented.

**The reliable fix is firmware, not a fuse:** the module MCU already reads the encoder and runs a closed loop — it can run a **stall watchdog** (encoder count not changing while command != 0 for > N ms → cut PWM / command neutral / report fault, which F3 already wants). That is the "trips something" E4 actually needs. The polyfuse should be relegated to short-circuit/fault protection only (which is genuinely what it does well), and E4 should be re-written as a firmware responsibility. This is cheap, uses hardware already on the board, and is the one fix in this list that actually changes firmware behavior, not just a capacitor value.

### 2.8 The Block-A TVS is drawn as if SERIES
The §12.5 ASCII:
```
J_PWR_IN ──┬── copper ──▶ J_PWR_OUT
           └─▶ Q1 ─▶ F1 ─┬─▶ D2 (TVS) ─┬─▶ +12V_LOCAL
```
reads as D2 in series. A TVS is a **shunt** clamp (anode to GND, cathode to +12V_LOCAL). Captured literally as series it blocks all current and the board won't power. Add a one-line "D2 is a shunt clamp across +12V_LOCAL↔GND" note in Block A.

---

## 3. Things I am UNSURE about — verify before ordering

### 3.1 Servo connector pin order (GND/+6 V/SIG) — HIGH value to confirm
The doc specifies "Futaba order: GND / +6 V / SIG." Servo 3-pin order varies by vendor and orientation, and **getting +6 V and GND swapped destroys a servo instantly.** You must confirm the actual lead order of the SPT5525LV-360 / SM-S4303R you will use — easiest via the wire colours (red = +V, black/brown = GND, orange/yellow = signal) and a continuity check — and set the PCB header pin order and silkscreen from that, not from the word "Futaba." This is cheap to check now and expensive (fried servo) if wrong.

### 3.2 The host-side RS-485 transceiver is not specified
The doc says "one transceiver on the ESP32" and J_ESP carries differential A/B. But the ESP32-C3 SuperMini is a dev board with no RS-485 transceiver onboard — it drives 3.3 V TTL UART, not differential. The host ESP therefore needs its **own** RS-485 transceiver (a second GM3085E on a small board, or between the ESP and J_ESP), and that part/topology is nowhere in the BOM or the power/wiring section. Confirm how the host transceiver is realised before the ESP-side cable is specified.

### 3.3 The exact ESP32-C3 SuperMini 5 V pin regulator
The doc says "5 V pin feeds an on-board LDO and accepts roughly 5–12 V, keep near 6–7 V." The SuperMini's exact LDO varies by board revision (ME2711/AMS1117-style). 6.0 V is in the safe range for all of them, and (6−3.3) × ~0.3 A ≈ 0.8 W during WiFi is fine for a SOT-89/223. I do not believe this is a risk, but the LDO max-input and the P-FET "both supplies at once" hedge (feeding 6 V + USB simultaneously) should be confirmed against the specific board you own.

### 3.4 AS5600 breakout 3.3 V behaviour
Most AS5600 breakouts are built for 5 V. Feeding 3.3 V is electrically fine for the chip (3.3 V mode, VDD5V+VDD3V3 tied), and the bench already runs at 3.3 V with AGC 128. But confirm the specific breakout pulls its I²C pull-ups to the *supplied* 3.3 V rail (not a fixed 5 V), or the SDA/SCL highs exceed the STM32's 3.3 V tolerance. The "fit the pull-up footprints, populate only if the breakout lacks them" note only works if the breakout's pull-ups are to the supplied rail.

### 3.5 T2 (metered servo current) sets F1, the inductor, and the connector margin
All of 2.5 A stall / 3.3 A inductor / 3-pin connector / polyfuse ultimately rest on the vendor's 1.2 A / 2.5 A, which is not measured. Run T2 before finalising the fuse and cable gauge. If real stall is higher, the inductor margin (1.2x) and the buck headroom tighten further.

### 3.6 JST-XH pitch is 2.5 mm, not 2.54 mm
Minor, but §9.3.2 writes "JST-XH 2.54 mm" twice. XH is **2.5 mm** pitch. Use the right number in the BOM and the right footprint class (the KiCad JST-XH footprints are 2.50 mm). It doesn't change the board, but it will confuse cable-ordering and footprint selection.

### 3.7 Buck input caps rated 25 V vs the TVS clamp
The 22 µF input caps are 25 V. The SMAJ18A clamps to ~29.2 V worst case on a surge. A 25 V cap transiently at ~29 V (even briefly) is out of rating. The typical ring to ~24 V is within 25 V, so this is marginal rather than broken, but 35 V input caps would remove the question entirely.

### 3.8 Routing density on 2 layers
50 × 35 mm with the 6.6 A +12V_CHAIN pour, both GND pours, the buck cluster, 7 connectors, 4 holes, and 3 mm keep-outs on both long edges is achievable but genuinely tight. Plan on the full 50 × 35 envelope and a real GND/12 V pour strategy; budget layout time honestly. This is a layout risk, not a design error.

### 3.9 Parallel connector contacts don't share perfectly
3 × 22 AWG contacts in parallel at ~2.2 A average each is fine, but paralleled contacts don't guarantee equal sharing — a slight asymmetry can push one contact higher. At 2.2 A vs 3 A rated there is margin, but don't treat the average as the worst-case per-contact current. At N > 13 (§9.3.6) the both-ends feed or VH upgrade is the right call.

### 3.10 "Feed both ends quarters the drop"
The drop only "quarters" under ideal load symmetry; in practice it halves the worst-hop current and reduces drop substantially, but "quarter" is the optimistic limit. Minor — the path is still worth keeping; just don't promise ×4.

---

## 4. Recommended fixes, in priority order

1. **Re-define E4 as a firmware stall-watchdog** (encoder count static + command != 0 for N ms → cut PWM to neutral / report fault). This is the one real gap in the design's protection story. (§2.7)
2. **Add the buck pass:** the 1 µF VCC cap, 1 µF SVIN cap, bootstrap 100 nF BS-LX, and tie EN to +12V_LOCAL. (2.4)
3. **Bump COUT to ≥47 µF after derating** (e.g. 2 × 47 µF / 16 V in 1206). (2.3)
4. **Re-justify the encoder-supply filter as your own EMI mitigation**, not "ams requires it", and run T3 before finalising its component values. (2.2)
5. **Fix the Block-A TVS to a shunt clamp** and note it. (2.8)
6. **Correct the I²C peripheral count** in §7.6.5 (it is two, not one). (2.1)
7. **Lock the pin map in CubeMX** (I2C1 → PB6/PB7, USART1_DE → PA12, and capture it in the doc) rather than leaving it to chance. (1.7)
8. **State the practical current ceiling as the inductor at ~3.3 A**, not the 5 A IC. (2.5)
9. **Verify the servo lead order** against the actual servo and set the header + silkscreen to match. (3.1)
10. **Specify the host-side RS-485 transceiver.** (3.2)
11. Correct "JST-XH 2.54 mm" → 2.5 mm. (3.6)

---

## 5. Bottom line

Proceed with the architecture and Phase 1. The bus, addressing, power topology, and MCU split are right, and the riskiest parts check out. Before Gerbers: fix the buck-stage gaps (2.3, 2.4), correct the two factual errors (2.1, 2.2), fix the TVS diagram (2.8), and — the one genuinely new finding here — **resolve E4 with a firmware stall-watchdog rather than a polyfuse that cannot trip on a jammed servo** (2.7). Do the CubeMX pin-map confirmation (1.7) and the servo-lead pinout check (3.1) before committing to the schematic, and you are in very good shape.
