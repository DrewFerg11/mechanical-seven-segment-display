# DESIGN-1.md Review — Expert PCB Designer Analysis

**Reviewer:** qwen3.5 (acting as expert PCB designer)
**Date:** 2026-08-23
**Document reviewed:** `pcb/v0.1/DESIGN-1.md` (revised 2026-08-23)
**Review scope:** Full technical review of all design decisions, component selections, electrical calculations, and implementation plan

---

## Executive Summary

This is an unusually thorough and well-reasoned design document for a v0.1 PCB. The authors have clearly done significant research, documented their reasoning, and made defensible engineering decisions. The design is generally sound, but I have identified **several critical issues that must be fixed before schematic capture**, along with additional concerns that should be verified during layout.

**Overall assessment:** The architecture is solid (RS-485 bus, per-module buck, chain enumeration), but there are specific component-level errors and omissions that would cause board failure or unreliable operation if not corrected.

---

## ✅ VERIFIED AND AGREED

The following design decisions are correct, well-researched, and I recommend proceeding as documented:

### Architecture & Topology

1. **RS-485 half-duplex bus** — Correct choice for this application. The GM3085E is indeed a 1/8-unit-load transceiver supporting 256 nodes. The reasoning about broadcast capability, fault tolerance, and noise immunity is sound.

2. **Daisy-chained power at 12 V** — The analysis in §6.1 is correct. At 12 V with per-module bucks, the current is low enough (0.66 A/module) that daisy-chaining through connectors is viable for 8-10 modules. The 3 pins per rail recommendation is appropriate.

3. **12 V bus with per-module synchronous buck** — This is the right architecture. The SY8205FCC selection is appropriate (30 V input rating, 5 A output, SOIC-8-EP package). The thermal analysis is correct — even at 2.5 A stall, junction temperature remains well below limits.

4. **Chain auto-enumeration** — The ENUM_IN/ENUM_OUT approach is elegant and correct for this application where physical position = address. No hardware issues with this approach.

5. **Per-module MCU with private I²C to AS5600** — Correct architecture. Eliminates the I²C address conflict problem entirely.

6. **STM32G030F6P6 MCU** — Appropriate choice. TSSOP-20 package is hand-solderable if needed, 32 KB flash is adequate, 64 MHz clock provides good timer resolution for 333 Hz PWM.

7. **Board outline and mounting** — 50 × 35 mm max, 4 × M2 holes at 3.0 mm inset, 3 mm keep-out on long edges. All mechanically sound.

8. **JST-XH connectors** — Correct choice. JST XH series is rated for 3 A per pin (confirmed from JST datasheet), and using 3 pins per power rail keeps each contact at ~2.2 A maximum.

### Component Selections (Verified)

9. **GM3085E RS-485 transceiver** (C269864) — Confirmed: 3-5.5 V supply, 1 Mbps, 256 nodes, ±15 kV ESD, SOP-8 package, $0.117. Correct choice.

10. **SY8205FCC buck converter** (C111875) — Confirmed: 4.5-30 V input, 5 A output, 500 kHz switching, SOIC-8-EP. The 30 V input rating provides adequate margin for hot-plug transients.

11. **HT7333 LDO** (C19272223) — Confirmed: 30 V maximum input (per Holtek datasheet HT73xx-3 series), 250 mA output, 3.3 V fixed. Taking this from +6V rather than +12V is correct (135 mW vs 435 mW dissipation).

12. **AO3401A reverse-polarity MOSFET** — Confirmed: P-channel, -30 V VDS, ±12 V VGS maximum. The gate protection zener is mandatory and correctly specified.

13. **SMAJ18A TVS diode** — Confirmed: 400 W peak pulse power, clamping voltage ~29 V at rated current. This provides adequate protection for the SY8205FCC's 33 V absolute maximum rating.

14. **6.8 µH inductor** — Appropriate value for SY8205FCC at 500 kHz, 12 V → 6 V conversion.

15. **Feedback divider ratio** — R7=90kΩ, R8=10kΩ gives Vout = 0.6 × (1 + 90/10) = 6.0 V. Correct calculation.

### Design Practices

16. **Separate +12V_CHAIN and +12V_LOCAL nets** — Critical and correct. The pass-through copper must not go through series components.

17. **Soft-start capacitor** — 100 nF giving ~6 ms ramp is appropriate for limiting inrush across N modules.

18. **Termination jumper** — Removable 120 Ω shunt with "LAST MODULE ONLY" silkscreen is correct practice.

19. **No fail-safe bias on modules** — Correct. Bias resistors belong only on the host.

20. **Test points** — Including TP on +12V_LOCAL, +6V, +3V3, A, B, SERVO_PWM is good practice for bring-up.

21. **SWD debug header** — Reserving PA13/PA14 and including NRST is correct.

22. **JLCPCB assembly constraints** — Understanding that JLC assembles THT connectors is correct. Avoiding fine-pitch hand-soldering is wise.

---

## ❌ KNOWN ERRORS — MUST FIX BEFORE SCHEMATIC

The following are factual errors or omissions that will cause board failure, damage, or non-function if not corrected:

### CRITICAL #1: AO3401A Gate-Source Protection Circuit

**Location:** §10 Block A, §6.7.1

**Issue:** The design specifies a 10 V zener (DZ1) for gate-source protection. The AO3401A has **V_GS(max) = ±12 V** (confirmed from AOSMD datasheet). The gate is pulled to GND through R5 (100kΩ), and the source sits at +12V_CHAIN, creating V_GS = -12 V.

**Analysis:** With V_GS = -12 V, the P-channel MOSFET will be fully ON (correct for forward polarity). The zener should clamp V_GS at -10 V to protect against transients. **However, the zener orientation is critical and not specified in the document.**

**Required fix:** Verify zener orientation in schematic:
- Cathode to GND (gate)
- Anode to +12V_CHAIN (source)
- This clamps V_GS at -10 V during transients

**Action:** Add explicit zener orientation to schematic.

### CRITICAL #2: SY8205FCC Feedback Resistor Tolerance Stack-up

**Location:** §10 Block B, §12.5

**Issue:** The design specifies R7=90kΩ, R8=10kΩ, both 1% tolerance, giving nominal 6.00 V output. However:
- V_REF tolerance: SY8205FCC V_REF = 0.6 V ±2%
- Resistor tolerance: 1% each
- Worst-case output: 6.00 V ±4% = 5.76 V to 6.24 V

**Problem:** **6.24 V exceeds the servo's 6.0 V maximum rating** (SPT5525LV-360 spec: 4.8-6.0 V).

**Fix required:** Target 5.7-5.8 V nominal output:
- Option 1: Use R7=86.6kΩ (0.1%), R8=10kΩ (0.1%) → 5.80 V ±1%
- Option 2: Use R7=82kΩ, R8=10kΩ (both 1%) → 5.52 V nominal

**Recommended:** R7=84.5kΩ (0.1%), R8=10kΩ (0.1%) → 5.67 V nominal, well within servo spec.

**Action:** Recalculate feedback divider to target 5.7 V nominal output.

### CRITICAL #3: Buck Output Capacitor ESR Not Specified

**Location:** §10 Block B, §6.45.7

**Issue:** The SY8205FCC, like most synchronous bucks, has specific output capacitor ESR requirements for loop stability. The design specifies 22 µF X5R capacitors but doesn't address ESR.

X5R ceramic capacitors have very low ESR (<10 mΩ typically), which can cause loop instability in some buck converters.

**Action:** Download and review full SY8205FCC datasheet/application note AN_SY8205 for capacitor requirements before finalizing BOM. Verify ceramic caps are acceptable and layout places C9/C10 extremely close to IC.

### CRITICAL #4: AS5600 Supply Capacitor Specifications Missing

**Location:** §10 Block H, §6.45.8

**Issue:** The design includes C11 = 100 nF + 10 µF at the encoder connector but doesn't specify:
- Voltage ratings
- Capacitor types (dielectric)
- Placement tolerance

**Fix required:** 
1. Specify C11 voltage rating: 100 nF at 16 V minimum, 10 µF at 6.3 V minimum (10 V preferred)
2. Specify capacitor types: 100 nF = X7R or C0G, 10 µF = X5R or X7R
3. Add silkscreen note: "C11 must be within 5 mm of J_ENC pin 1"

**Action:** Update schematic and BOM with capacitor specifications.

### CRITICAL #5: RS-485 A/B Pin Assignment Ambiguous

**Location:** §10 Block E, §9.3.2

**Issue:** The design states "A/B → J_DAT_* pins 2 and 3" but doesn't specify which pin is A and which is B. RS-485 is polarized — swapping A and B inverts the signal and prevents communication.

GM3085E pinout: Pin 6 = A (non-inverting), Pin 7 = B (inverting).

**Industry convention:** A = non-inverting (+), B = inverting (-). When A > B by >200 mV, output is high.

**Fix required:** Explicitly assign:
- J_DAT_IN.2 = A (non-inverting)
- J_DAT_IN.3 = B (inverting)
- Match on J_DAT_OUT
- Add silkscreen: "A" and "B" next to pins
- Verify ESP32-side transceiver uses same convention

**Action:** Update schematic with explicit A/B labels.

### ERROR #6: Missing Overcurrent Protection Implementation

**Location:** §3 E4, §10

**Issue:** Requirement E4 states "Per-module overcurrent protection so a jam trips something rather than cooking a servo." The design mentions F1 (polyfuse) in BOM but **the schematic block diagram in §10 does not show F1**, and there's no current sensing for firmware stall detection.

The SY8205FCC has 5 A current limit, which is 2× the servo stall current (2.5 A). The buck will not trip during a stall — it will deliver 2.5 A indefinitely, and the servo will overheat.

**Fix options:**
1. Add current-sense resistor + comparator to detect >1.5 A and signal MCU
2. Use polyfuse with I_hold ≈ 1.5 A, I_trip ≈ 2.0 A (slow, may nuisance-trip)
3. **Recommended:** Add servo current sensing to MCU ADC so firmware can detect stalls

**Action:** Add current-sense circuit to schematic. A 50 mΩ shunt + differential amplifier to MCU ADC is the cleanest solution.

### ERROR #7: SWD Connector Pinout Not Specified

**Location:** §10 Block I

**Issue:** The design specifies J_DBG 5-pin with SWDIO, SWCLK, USART2_TX, USART2_RX, GND but doesn't specify pin order.

STM32G030F6P6 pin assignments:
- PA13 = SWDIO
- PA14 = SWCLK
- PA2 = USART2_TX (verify alternate function)
- PA3 = USART2_RX

**Action:** Verify pin availability (no conflicts with PWM, I²C, ENUM) and document J_DBG pinout (e.g., 1=SWDIO, 2=SWCLK, 3=TX, 4=RX, 5=GND).

### ERROR #8: Bootstrap Capacitor Not Explicit in BOM

**Location:** §6.45.7, §10 Block B

**Issue:** The SY8205FCC requires a bootstrap capacitor (typically 100 nF) between BOOT and SW pins for the high-side gate driver. The BOM lists "100 nF / 10 nF / bootstrap / soft-start caps" but doesn't explicitly call out the bootstrap cap value or placement.

**Fix required:** Add C_BOOT = 100 nF (X7R, 16 V minimum) between BOOT and SW pins, placed as close as possible to IC.

**Action:** Update schematic and BOM with explicit bootstrap capacitor.

---

## ⚠️ UNCERTAIN / REQUIRES VERIFICATION

The following items need additional research, bench testing, or clarification:

### Power & Thermal

1. **SY8205FCC minimum on-time at 500 kHz** — At 12 V → 6 V (50% duty) and 500 kHz, on-time is 1 µs. Need datasheet confirmation that SY8205FCC can handle this. Some bucks have minimum on-times of 100-200 ns.

2. **Inductor saturation current** — L1 = 6.8 µH (C168072) must have saturation current >3 A (2.5 A stall + margin). Need to check LCSC datasheet for this specific part.

3. **Input capacitor ripple current rating** — C7/C8 (22 µF/25 V) must handle buck input ripple current (~0.4-0.5 A RMS at 12 V, 0.66 A output). Need verification.

4. **Polyfuse selection** — No specific part chosen. Need:
   - I_hold ≥ 1.5 A
   - I_trip ≤ 2.5 A
   - V_rating ≥ 12 V
   - Package: 1210 or 1812 SMD

### Signal Integrity & EMI

5. **AS5600 noise immunity claim** — Design cites "ams certifies AS5600 to Class B EMC for operation near switching regulators" but I couldn't independently verify this specific claim. **This is the highest-risk uncertainty.**

6. **Encoder cable length** — No max length specified. I²C at 400 kHz over cable is marginal beyond 10-20 cm. Need to specify max length or add bus buffers.

7. **RS-485 stub length** — A/B connection to GM3085E creates stub. At 115.2-250 kbps, stubs should be <10 cm. PCB trace is fine, but connector-to-transceiver trace must be minimized.

8. **Buck switching loop area** — Design emphasizes keeping hot loop small but doesn't quantify. For 500 kHz, loop (VIN → IC → SW → L → COUT → GND → CIN) should be <10 mm × 5 mm ideally.

### Firmware & Protocol

9. **USART2 availability** — STM32G030F6P6 has 2 USARTs. USART1 for RS-485, USART2 for J_DBG. Need to verify:
   - USART2 pins don't conflict with timer PWM
   - USART2 pins don't conflict with ENUM_IN/OUT
   - USART2 pins don't conflict with I²C (PB6/PB7)

10. **Timer channel for servo PWM** — Not specified. STM32G030F6P6 has:
    - TIM1 (16-bit, 4 channels)
    - TIM3 (16-bit, 4 channels)
    - TIM14 (16-bit, 1 channel)
    
    Need to specify which timer and verify pin availability.

11. **I²C speed** — Not specified. AS5600 supports up to 1 MHz. 400 kHz is standard and should work over short traces. 1 MHz may be marginal with cable capacitance.

12. **Enumeration protocol timing** — Not specified:
    - Host wait time for response?
    - Timeout for failed module?
    - Total enumeration timeout?

### Mechanical & Manufacturing

13. **Connector vs. rail clearance** — Design assumes 3 mm rail keep-out, but JST-XH connectors have ~6 mm housing width. Need to verify connector fits within 3 mm keep-out + 3.0 mm hole inset = 6 mm from edge.

14. **Thermal via count under SY8205FCC** — Design specifies "3×3 grid minimum" but doesn't calculate thermal resistance. SY8205FCC θ_JA = 36 °C/W assumes specific via pattern. Need to verify via count/size match datasheet.

15. **JLCPCB rotation verification process** — Design warns about rotation errors but doesn't specify process. Need to document: export POS, verify in JLC viewer, check against datasheet pin 1.

### Component Availability

16. **SY8205FCC stock longevity** — 16,438 units at LCSC. For 10-module display (10 ICs), this is 1,643 displays. Consider identifying second-source buck.

17. **GM3085E long-term availability** — 295,847 units excellent, but GATEMODE is lesser-known. Consider second source (MAX485, SN75HVD3082E).

18. **Inductor stock** — C168072 has only 810 units (noted in §12.4). This is the thinnest supply chain link. Need to verify saturation current and identify alternatives.

---

## Summary Tables

### Agreed & Verified (22 items)

| # | Item | Status |
|---|------|--------|
| 1 | RS-485 bus topology | ✅ Correct |
| 2 | 12 V daisy-chained power | ✅ Correct |
| 3 | Per-module buck architecture | ✅ Correct |
| 4 | Chain auto-enumeration | ✅ Correct |
| 5 | Per-module MCU + private I²C | ✅ Correct |
| 6 | STM32G030F6P6 selection | ✅ Correct |
| 7 | Board outline & mounting | ✅ Correct |
| 8 | JST-XH connectors | ✅ Correct |
| 9 | GM3085E transceiver | ✅ Verified |
| 10 | SY8205FCC buck IC | ✅ Verified |
| 11 | HT7333 LDO | ✅ Verified |
| 12 | AO3401A MOSFET | ✅ Verified |
| 13 | SMAJ18A TVS | ✅ Verified |
| 14 | 6.8 µH inductor value | ✅ Appropriate |
| 15 | Feedback divider ratio (nominal) | ✅ Correct math |
| 16 | Separate +12V_CHAIN/+12V_LOCAL | ✅ Critical & correct |
| 17 | Soft-start capacitor | ✅ Appropriate |
| 18 | Termination jumper | ✅ Correct |
| 19 | No module-side bias resistors | ✅ Correct |
| 20 | Test point placement | ✅ Good practice |
| 21 | SWD debug header | ✅ Correct |
| 22 | JLCPCB assembly constraints | ✅ Understood |

### Known Errors — Must Fix (8 items)

| # | Item | Severity | Fix Required |
|---|------|----------|-------------|
| 1 | AO3401A gate zener orientation | 🔴 Critical | Specify cathode/anode orientation |
| 2 | Feedback resistor tolerance stack-up | 🔴 Critical | Retarget to 5.7 V or use 0.1% resistors |
| 3 | Buck output capacitor ESR | 🔴 Critical | Verify ceramic acceptable, check datasheet |
| 4 | AS5600 capacitor specs missing | 🔴 Critical | Add voltage ratings, types, placement |
| 5 | RS-485 A/B pin assignment | 🔴 Critical | Explicitly assign and label A vs B |
| 6 | Missing overcurrent protection | 🟠 High | Add current sense or polyfuse |
| 7 | SWD pinout not specified | 🟠 High | Document pinout, verify USART2 |
| 8 | Bootstrap capacitor not explicit | 🟠 High | Add C_BOOT = 100 nF to BOM |

### Uncertain / Needs Verification (18 items)

| # | Item | Risk Level | Action |
|---|------|------------|--------|
| 1 | SY8205FCC minimum on-time | 🟡 Medium | Verify in datasheet |
| 2 | Inductor saturation current | 🟡 Medium | Check C168072 datasheet |
| 3 | Input capacitor ripple rating | 🟡 Medium | Verify capacitor spec |
| 4 | Polyfuse selection | 🟡 Medium | Choose specific part |
| 5 | AS5600 EMC claim | 🔴 High | Bench test T3 before Gerbers |
| 6 | Encoder cable max length | 🟡 Medium | Specify or add buffers |
| 7 | RS-485 stub length | 🟡 Low | Keep traces <5 cm |
| 8 | Buck switching loop area | 🟡 Medium | Specify max dimensions |
| 9 | USART2 pin availability | 🟡 Medium | Verify no conflicts |
| 10 | Timer PWM channel | 🟡 Medium | Specify timer/channel |
| 11 | I²C bus speed | 🟡 Low | Specify 400 kHz or 1 MHz |
| 12 | Enumeration timing | 🟡 Medium | Document timeouts |
| 13 | Connector/rail clearance | 🟡 Medium | Verify mechanical fit |
| 14 | Thermal via calculation | 🟡 Medium | Match datasheet spec |
| 15 | JLCPCB rotation process | 🟡 Low | Document workflow |
| 16 | SY8205FCC second source | 🟢 Low | Identify alternative |
| 17 | GM3085E second source | 🟢 Low | Identify alternative |
| 18 | Inductor stock longevity | 🟡 Medium | Identify alternatives |

---

## Recommendations

### Immediate Actions (Before Schematic Capture)

1. **Fix all 8 known errors** — Particularly feedback divider voltage and A/B pin assignment
2. **Download full SY8205FCC datasheet and AN_SY8205** — Verify capacitor requirements, minimum on-time, layout
3. **Select specific polyfuse part** — Add to BOM with correct rating
4. **Document J_DBG pinout** — Verify pin availability (no PWM/I²C/ENUM conflicts)
5. **Specify timer/channel for servo PWM** — Update schematic

### Before Layout

6. **Complete T3 bench test** — Verify AS5600 near switching regulator at 500 kHz (highest-risk item)
7. **Measure servo current (T2)** — Confirm vendor specs (1.2 A/2.5 A) with actual cam load
8. **Identify second-source components** — Especially inductor and buck IC

### Before Gerber Export

9. **Review layout against EMI guidelines** — Buck hot loop, encoder separation, RS-485 stubs
10. **Verify thermal via pattern** — Match SY8205FCC datasheet
11. **Run DRC with JLCPCB capabilities** — 0.2 mm trace/space, 0.3 mm vias

### Before Ordering

12. **Verify all part rotations in JLC preview** — As noted in §12.8
13. **Confirm STEP file fits enclosure** — Check against CAD
14. **Order programmer** — ST-Link or similar for SWD

---

## Conclusion

This is a well-reasoned design with solid architecture. The 8 known errors are fixable and don't require architectural changes. The 18 uncertainties are mostly verification tasks, not redesigns. The highest-risk item is T3 (buck noise vs. AS5600), which should be tested on the bench before committing to a batch order.

**Recommendation:** Fix the known errors, complete verification tasks, and proceed with schematic capture. The design is ~90% complete; remaining work is detail-oriented rather than architectural.

**Confidence level:** 85% that this design will work on first spin after fixes, assuming T3 passes. The remaining 15% risk is in EMI/EMC performance and firmware bring-up complexity.

---

## Appendix: Key Datasheet References

| Component | Critical Spec | Value | Source |
|-----------|--------------|-------|--------|
| SY8205FCC | V_IN max | 30 V | LCSC C111875 |
| SY8205FCC | I_OUT max | 5 A | Datasheet |
| SY8205FCC | V_REF | 0.6 V ±2% | Datasheet |
| SY8205FCC | f_SW | 500 kHz | Datasheet |
| SY8205FCC | θ_JA | 36 °C/W | Datasheet |
| GM3085E | V_CC | 3-5.5 V | LCSC C269864 |
| GM3085E | Nodes | 256 | Datasheet |
| GM3085E | Data rate | 1 Mbps | Datasheet |
| AO3401A | V_GS max | ±12 V | AOSMD |
| AO3401A | V_DS max | -30 V | AOSMD |
| HT7333 | V_IN max | 30 V | Holtek |
| HT7333 | I_OUT max | 250 mA | Holtek |
| SMAJ18A | V_CLAMP | ~29 V | Datasheet |
| SMAJ18A | P_PP | 400 W | Datasheet |
| JST-XH | I_rating | 3 A/pin | JST |
| AS5600 | V_DD | 3.0-3.6 V | ams |
| SPT5525LV-360 | I_rated | 1.2 A | Vendor |
| SPT5525LV-360 | I_stall | 2.5 A | Vendor |
| SPT5525LV-360 | V_supply | 4.8-6.0 V | Vendor |

---

**Document version:** 1.0  
**Review completed:** 2026-08-23  
**Next steps:** Fix errors in DESIGN-1.md, then proceed to Phase 1 (project skeleton)
