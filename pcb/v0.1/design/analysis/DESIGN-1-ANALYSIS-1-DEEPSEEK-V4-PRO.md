# DESIGN-1.md — Independent Expert Review (DeepSeek V4 Pro)

**Reviewer:** DeepSeek V4 Pro (acting as senior PCB designer)
**Date:** 2026-08-23
**Subject:** `pcb/v0.1/DESIGN-1.md` — per-module servo driver for the Mechanical Seven Segment Display
**Method:** Read the full 2041-line design doc, then independently verified the load-bearing
component claims against primary datasheets (Silergy SY8205FCC, GATEMODE GM3085E,
ST STM32G030x6/x8 DS12991, ams/Infineon AS5600, AOS AO3401A) and the STM32duino
peripheral pin map. Nothing in the doc was taken on faith.

---

## 0. Summary

The design is **fundamentally sound and unusually well-reasoned for a first PCB**. The
architecture (12 V daisy-chain + per-module buck, RS-485 multi-drop, chain
auto-enumeration, stateless module with an STM32G030F6) is coherent, the power math is
correct, and the two riskiest component claims — the SY8205FCC buck and the GM3085E
transceiver — **both check out against their datasheets**. The single most important
decision (12 V + buck) survives scrutiny: the part is real, the thermals are genuinely a
non-issue, and the hot-plug TVS margin is correctly computed.

I found **no show-stopper**. I found **one factual error the doc itself asserts as a
"fact-check"** (the I²C peripheral count), **one overstated safety claim** (the AS5600
"Class B EMC certification" that does not appear in the datasheet), and a cluster of
**schematic-capture gaps** in the buck stage (missing bootstrap/VCC/SVIN caps, unaddressed
EN pin, undersized output capacitance, an inductor whose 3.3 A rating quietly caps the
"5 A current-agnostic" claim). None of these block Phase 1; all of them must be fixed
before Gerbers.

---

## 1. Things I agree with and have verified

### 1.1 The buck converter — SY8205FCC (the linchpin of the whole 12 V decision)

Verified against the Silergy `AN_SY8205` datasheet. **Every load-bearing number in §6.45.4
is correct:**

| Claim in doc | Datasheet | Verdict |
|---|---|---|
| 4.5–30 V input | 4.5–30 V | ✅ |
| 5 A output | 5 A continuous, 6 A peak | ✅ |
| SOIC-8-EP (SO8E) | SO8E | ✅ |
| RDS(on) 70/40 mΩ top/bottom | 70/40 mΩ | ✅ |
| 500 kHz | 500 kHz (pseudo-constant, CCM) | ✅ |
| V_REF = 0.6 V | 0.6 V (0.591–0.609) | ✅ |
| Soft-start `Tss = Css × 0.6 V / 10 µA` | identical formula | ✅ |
| Thermal shutdown 160 °C, auto-recovery | 160 °C, 20 °C hysteresis | ✅ |
| θ_JA = 36 °C/W (SO8E) | 36 °C/W | ✅ |
| Bottom-FET current limit 5 A | 5 A | ✅ |
| Abs-max PVIN 33 V | 33 V | ✅ |

The feedback divider math is correct: `Vout = 0.6 × (1 + R7/R8)`, R7/R8 = 9 → 90 kΩ / 10 kΩ
gives 6.00 V, and both values sit inside the datasheet's recommended 10 kΩ–1 MΩ window.

The soft-start arithmetic is correct: 100 nF → `100e-9 × 0.6 / 10e-6 = 6 ms`.

The thermal analysis is correct: at 2.5 A stall, ~0.5 W × 36 °C/W ≈ 18 °C rise → ~59 °C
junction at 40 °C ambient, against a 125 °C limit. **There is no thermal problem.**

The hot-plug analysis is correct: SMAJ18A clamps at 29.2 V worst case against the
SY8205's 33 V abs-max → 3.8 V headroom. The choice of a 30 V part over the cheaper
16 V/18 V alternatives (MT2492, SY8120) is the right call and is correctly justified.

### 1.2 The RS-485 transceiver — GM3085E

Verified against the GATEMODE datasheet and JLCPCB listing: **3–5.5 V, 1 Mbps, 256 nodes
(1/8 unit load), ±15 kV ESD, SOP-8, half-duplex.** All correct. The doc's claim that the
transceiver "does not constrain the MCU choice" (works at 3.3 V or 5 V) is correct, and
this is what removes the STM32's biggest hidden cost.

### 1.3 The MCU — STM32G030F6P6

Verified against DS12991: **TSSOP-20, 32 KB flash / 8 KB SRAM, Cortex-M0+ @ 64 MHz,
2× USART, 2× I²C, 2× SPI, 17 GPIO, 2.0–3.6 V.** The doc's headline specs are correct.

The PWM resolution check is correct: at 64 MHz with PSC=3 the timer ticks at 16 MHz
(0.0625 µs/tick); a 333 Hz period is 3003 µs = 48 048 ticks, comfortably inside 16 bits.

The `USART1_DE` hardware driver-enable claim is **correct and important**. The STM32G0
USART does have a DE output (mapped to the RTS pin), and the STM32duino pin map confirms
`USART1 RTS` on **PA12** or **PB3**. The doc's gotcha #3 (use hardware DE, not a
bit-banged GPIO) is genuinely better practice and correctly identified.

The §11.2 claim that the ROM bootloader cannot drive DE is correct — the STM32G0 ROM
bootloader uses full-duplex USART on PA9/PA10 (or PA2/PA3) and has no DE output, so it
cannot share a half-duplex RS-485 bus. Confirmed in DS12991 §3.5.

### 1.4 The reverse-polarity P-FET (Q1, AO3401A)

Verified against the AOS datasheet: **V_GS = ±12 V, V_DS = −30 V, RDS(on) < 50 mΩ @
V_GS=−10 V.** The doc's concern is valid — a 12 V bus (13.2 V on a generous supply) would
sit the gate at or beyond ±12 V if pulled straight to ground. The 10 V Zener gate clamp
(DZ1) is the correct, standard fix. The circuit (source→chain, drain→local, gate→GND via
R5, Zener gate-to-source) is correct.

The `+12V_CHAIN` vs `+12V_LOCAL` net separation is **the single most important detail in
the schematic and it is correct.** Putting Q1/F1 in the pass-through would force them to
carry 6.6 A instead of 0.66 A — a 100× dissipation error the doc correctly calls out.

### 1.5 The AS5600 encoder

Verified against the ams/Infineon datasheet:
- **I²C address 0x36** — confirmed ("0110110").
- **AGC full-scale 128 at 3.3 V / 255 at 5 V** — confirmed. The doc's "matches your bench
  exactly (AGC 128)" is correct.
- **3.3 V operation requires VDD5V and VDD3V3 tied together** — confirmed. The doc's plan
  to run at 3.3 V is correct and matches the bench.
- The 100 nF VDD decoupling and 4.7 kΩ I²C pull-ups are the datasheet's own recommended
  values.

### 1.6 The power architecture and math

- The daisy-chain voltage-drop table is arithmetically correct. At N=10, 12 V, 0.66 A/module,
  30 mΩ/hop: Σ drop = 0.03 × 0.66 × 55 = **1.09 V**, matching the doc. The last module sees
  ~10.9 V, well above the buck's ~4.5 V minimum.
- The "12 V reduces current 1.89×, not power" framing is correct (buck losses add ~3 %).
- The connector current math is correct: 6.6 A over 3 contacts = 2.2 A/contact vs 3 A rated.
- The negative-incremental-resistance check (|R_neg| = V²/P = 1.76 Ω vs 0.029 Ω bus) is
  correct and correctly concludes it is a non-issue below ~50 modules.
- The "feed both ends to halve the worst hop" upgrade path is correct.

### 1.7 Architecture decisions I endorse

- **RS-485 over I²C** — the doc's own correction (§4.1) is honest and right: the "8-module
  limit" was a mux artifact, but the *real* reasons to drop I²C (single-ended, capacitance
  limited, no error detection, one wedged slave kills the bus) are sound.
- **Chain auto-enumeration over DIP switches** — correct for a numeric display where
  physical position *is* the address, and it deletes the most expensive passive.
- **Stateless module, ESP32 owns all state** — correct, and it correctly neutralizes the
  STM32's missing-EEPROM disadvantage.
- **Cables over board-to-board/backplane for v0.1** — correct, because the pitch and
  enclosure are still unknown.
- **JLC populates everything except J_PSU/J_ESP** — correct; JLC assembles every board in
  an order identically, so head-board-only connectors must ship bare.

---

## 2. Things I know are wrong

### 2.1 ❌ The doc's own "fact-check" is itself wrong — the G030 has TWO I²C, not one

§7.6.5 ends with:

> "a generative-AI comparison Drew checked this against was broadly accurate, with one
> error — it credits the STM32G030 with 'multiple I2C'. The G030 has **one** I²C, two SPI
> and two USART."

**This is incorrect.** DS12991 §2 and Table 2 state the STM32G030 has **two I²C
interfaces** (I2C1 and I2C2), two SPI, and two USART. The STM32duino `PeripheralPins.c`
for the G030F6P confirms both `I2C1` and `I2C2` pin mappings exist. **The third-party AI
was right; the doc's "correction" is wrong.**

Impact: negligible for this design (only one I²C is needed for the encoder), but it matters
because the doc presents this as a verified fact-check, and because the *second* I²C is
actually the clean way to resolve the pin conflict in §2.4 below.

### 2.2 ❌ The AS5600 "Class B EMC certification" does not exist in the datasheet

§6.45.8 risk 1 states:

> "ams certifies the AS5600 to **Class B EMC, explicitly for operation near switching
> regulators**. Their required mitigation: 100 nF as close to VDD as physically possible,
> plus a 10 µF bulk cap in parallel — specifically called out for when the AS5600 sits
> near a switching regulator."

I read the full AS5600 datasheet (v1-06). **There is no "Class B EMC" certification, no
"operation near switching regulators" language, and no such mitigation prescription.**
What the datasheet actually says is:

- "To improve EMC and for remote applications, consider additional protection circuitry."
  (a single generic sentence, Figure 37 note)
- The recommended external components are **C1 = 100 nF** (VDD5V buffer) and **C2 = 1 µF**
  (LDO cap), plus 4.7 kΩ I²C pull-ups.
- The **10 µF** capacitor is "**Required for OTP programming only**" — it is *not* a
  switching-regulator mitigation.

So the doc has (a) invented a certification, and (b) misattributed the 10 µF OTP-programming
requirement as a switching-noise mitigation. **The mitigation *approach* is still correct
engineering** (decouple the sensor, filter the supply at the connector, separate the buck
from the encoder, keep the switching loop tight) — but it should be justified on its own
merits, not on a certification that does not exist. This matters because the doc leans on
the "certification" to downgrade the #1 risk from "blocking" to "mitigable."

### 2.3 ❌ Buck output capacitance is below the datasheet recommendation

§10 lists C9–C10 as "22 µF 10 V 0805" ×2 = **44 µF nominal**. The SY8205 datasheet
recommends "**greater than 47 µF**" of X5R-or-better output capacitance. Two further
problems compound this:

1. 44 µF < 47 µF even at nominal.
2. A 22 µF / 10 V / 0805 ceramic derates heavily under DC bias — at 6 V output it may
   deliver only ~50–60 % of rated capacitance, so the *effective* output capacitance could
   be ~22–26 µF, roughly half the recommendation.

**Fix:** use 2× 22 µF / 16 V (or 25 V) in 1206/1210, or 3× 22 µF, to land ≥47 µF *after*
derating. This is a stability/ripple margin issue, not a guaranteed failure, but it is a
real shortfall against the datasheet.

### 2.4 ❌ The USART1 / I2C1 pin conflict on PA9/PA10 is not called out

From the STM32duino pin map for the G030F6P:

- USART1 TX = **PA9** (or PB6); USART1 RX = **PA10** (or PB7)
- I2C1 SCL = **PA9** (or PB6/PB8); I2C1 SDA = **PA10** (or PB7/PB9)

**USART1 and I2C1 both default to PA9/PA10.** If the schematic assigns USART1 to PA9/PA10
(the natural default) and I2C1 to PA9/PA10 (also the natural default), they collide. The
doc's §7.4 says "let STM32CubeMX resolve the physical pin numbers" — which is the right
*process*, but the doc never flags that this specific collision is the one CubeMX will hit
first. The clean resolution is to put **I2C1 on PB6/PB7** (or PB8/PB9) and leave USART1 on
PA9/PA10 — which is exactly why the "two I²C" fact in §2.1 matters (I2C2 on PA11/PA12 is
another option). **This must be resolved explicitly during capture, not left to chance.**

### 2.5 ❌ The BOM omits three essential buck passives

§10's BOM and §12.5 Block B say "U4 per its datasheet reference design" but do not itemize
three capacitors the SY8205 **cannot function without**:

1. **Bootstrap cap — 100 nF between BS and LX.** Without it the high-side gate driver has
   no supply and the buck will not switch. (The datasheet: "A 100 nF low ESR ceramic
   capacitor connected between BS pin and LX pin is recommended.")
2. **VCC bypass — 1 µF to GND.** The internal 3.3 V LDO output.
3. **SVIN bypass — 1 µF to GND.** The analog supply input.

The §6.45.7 cost table lumps "100 nF / 10 nF / bootstrap / soft-start caps" into a $0.01
line, so the *cost* is accounted for, but the **BOM in §10 does not list them as
designators**, and Block B does not name them. They will be forgotten at capture time.

### 2.6 ❌ The SY8205 EN pin is never addressed

The SY8205 has an EN pin with a 1.2 V rising threshold; the device is off until EN is
driven above ~1.3 V. Neither Block B nor the BOM mentions how EN is connected. It must be
tied to `+12V_LOCAL` (or a divider) for the buck to enable. This is a one-line fix but a
guaranteed "board powers up dead" if omitted.

### 2.7 ❌ The inductor's 3.3 A rating quietly caps the "5 A current-agnostic" claim

§6.0 and §6.45 repeatedly sell the buck as "current-agnostic" and "absorbs whatever the
servo actually does" up to the IC's 5 A limit. But the BOM specifies a **6.8 µH / 3.3 A**
inductor. The datasheet's own rule is `ISAT > IOUT,MAX + ΔI/2`; at 5 A output the inductor
needs >5.35 A saturation. **The 3.3 A inductor, not the 5 A IC, is the real current
ceiling.**

For the *actual* load (2.5 A stall) the 3.3 A inductor is fine (~15 % margin), so this is
not a failure — but the doc should either (a) state plainly that the inductor is sized for
the 2.5 A stall, not the 5 A IC, or (b) up-spec the inductor if it wants the "5 A
current-agnostic" story to be literally true.

### 2.8 ❌ Pin count is understated ("~11 used" is really ~14)

§7.4 says "17 GPIO available, ~11 used." Counting the actual allocation table:

| Function | Pins |
|---|---|
| Servo PWM (TIM) | 1 |
| Encoder I²C (SDA/SCL) | 2 |
| Encoder DIR | 1 |
| RS-485 (USART1 TX/RX) | 2 |
| RS-485 DE | 1 |
| ENUM_IN | 1 |
| ENUM_OUT | 1 |
| Status LED | 1 |
| SWD (PA13/PA14) | 2 |
| Debug USART2 (TX/RX) | 2 |
| **Total** | **14** |

14 pins used, 17 available → 3 spare. It fits, but it is tighter than the doc implies, and
it leaves no room for the "spare GPIO" the doc assumes exists for the status LED and any
future need. Worth stating the real number so the capture doesn't run out of pins.

---

## 3. Things I am unsure about (need verification before Gerbers)

### 3.1 The exact TSSOP-20 pinout — which of PA12/PB3/PB6/PB7 are actually bonded out

I confirmed the G030F6 has 17 GPIOs and that USART1_DE is on PA12/PB3 and I2C1's
alternate pins are PB6/PB7/PB8/PB9. I could **not** confirm from the datasheet text I
retrieved whether all of PA12, PB3, PB6, PB7 are physically present on the 20-pin package
(the pinout table was truncated). **This is exactly what CubeMX is for** — but it must be
checked, because the §2.4 fix (I2C1 on PB6/PB7) and the §1.3 DE pin (PA12/PB3) both depend
on those pins existing.

### 3.2 KiCad 10.0.5 and the kicad-mcp tool names

The doc targets "KiCad 10.0.5 (installed)" and lists specific `kicad-mcp` tool names
(`create_project`, `download_jlcpcb_database`, `get_jlcpcb_part`, `add_gnd_stitching_vias`,
etc.). I could not verify the exact KiCad version or the exact tool surface of the
`kicad-mcp` server. These are plausible (KiCad 10 would be a 2026 release; the tool names
are consistent with a KiCad MCP wrapper), but the implementation plan should be treated as
a *starting point* and reconciled against the actual installed tool's help output before
Phase 1.

### 3.3 HT7333 LDO exact rating

The doc specifies HT7333 (`C19272223`) as "20 V in, 300 mA, SOT-89." I did not pull this
datasheet. The HT73xx family is a real, common low-dropout regulator, and the 20 V input
rating is plausible, but the exact LCSC part and its dropout/current specs should be
confirmed at BOM time. (The *design* choice — take the LDO from +6 V, not +12 V, to keep
dissipation at 135 mW — is correct regardless.)

### 3.4 Servo 3.3 V signal margin

The doc is honest that a 3.3 V signal against a ~3.0 V threshold (0.5 × 6 V rail) is "just
clears it," and T1/T1b passed on the bench. That bench result is strong evidence, but the
margin is ~0.3 V and the SPT is a digital servo with an undocumented input stage. I would
treat this as a **residual risk to re-verify on the first assembled board** (Phase 6 step
34 already does this), not as fully closed.

### 3.5 The SPT5525LV-360 current figures

The doc correctly labels the 1.2 A / 2.5 A figures as *vendor* figures, not bench
measurements, and correctly defers the real number to T2. I agree with that framing. The
board is over-spec'd either way (§6.0), so this does not block ordering — but the fuse
value and the inductor margin (§2.7) both ultimately rest on T2.

### 3.6 The 6.8 µH inductor's exact saturation rating (LCSC C168072)

The doc says "6.8 µH 3.3 A shielded, 6 × 6 mm" and notes it is the thinnest-stocked part
(810 units). I did not pull this specific part's datasheet to confirm the 3.3 A figure is
a *saturation* rating (not a thermal/DC rating). At 2.5 A stall this is fine either way,
but confirm at BOM time, and note the doc's own advice that any ≥3 A 6.8 µH part
substitutes.

---

## 4. Additional recommendations (not errors, but worth doing)

1. **Add the three missing buck passives to the BOM as named designators** (bootstrap
   100 nF BS–LX, VCC 1 µF, SVIN 1 µF) and to Block B. This is the highest-value fix in
   this review.
2. **State the EN connection explicitly** in Block B (tie to `+12V_LOCAL`).
3. **Bump output capacitance** to ≥47 µF *after* DC-bias derating (e.g. 2× 22 µF/16 V in
   1206, or 3× 22 µF).
4. **Resolve the USART1/I2C1 pin conflict explicitly** — assign I2C1 to PB6/PB7 (or use
   I2C2 on PA11/PA12) and record the final pin map in the doc, rather than leaving it to
   CubeMX.
5. **Correct the I²C peripheral count** in §7.6.5 (two I²C, not one) — it is currently
   asserting a falsehood as a fact-check.
6. **Reword the AS5600 EMC justification** to cite the datasheet's actual language
   ("consider additional protection circuitry") and the real 100 nF/1 µF decoupling
   requirement, and drop the "Class B certification" and the "10 µF for switching
   regulators" claims. Keep the mitigation (decouple, filter at connector, separate buck
   from encoder, tight loop) — it is correct on its own merits.
7. **Decide and document the inductor's true current ceiling** — either state it is sized
   for the 2.5 A stall (not the 5 A IC) or up-spec it.
8. **Correct the pin count** to "~14 used, 3 spare" so capture doesn't run out of pins.

---

## 5. Bottom line

**Proceed with Phase 1.** The architecture is right, the two riskiest parts are real and
correctly specified, and the power math holds. Before Gerbers, fix the buck-stage gaps
(§2.3, §2.5, §2.6), resolve the pin conflict (§2.4), and correct the two factual errors
(§2.1, §2.2). None of these change the architecture; all of them are cheap to fix now and
expensive to fix after fabrication.
