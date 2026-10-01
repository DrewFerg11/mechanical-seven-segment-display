# DESIGN-1 — Aggregated review of all five AI analyses

**Compiled:** 2026-08-23, by Claude (Fable 5), with its own verification pass added.
**Inputs:** the five reviews in this folder plus an independent re-read of `DESIGN-1.md`:

| Code | Reviewer | File | Independence note |
|---|---|---|---|
| **PRO** | DeepSeek V4 Pro | `DESIGN-1-ANALYSIS-1-DEEPSEEK-V4-PRO.md` | independent |
| **GLM** | GLM-5.2 | `DESIGN-1-ANALYSIS-1-GLM-5_2.md` | independent |
| **FLASH** | DeepSeek V4 Flash | `DESIGN-1-ANALYSIS-1-DEEPSEEK-V4-FLASH.md` | ⚠ **read PRO and GLM first** — its confirmations of their findings are not independent votes |
| **QWEN** | Qwen3.5 | `DESIGN-1-ANALYSIS-1-QWEN3_5.md` | independent |
| **KIMI** | Kimi-K3 | `DESIGN-1-ANALYSIS-1-KIMI-K3.md` | independent |
| **CLAUDE** | this document | — | verified the two highest-impact single-reviewer claims directly against DESIGN-1 and the JST XH dimensions |

---

## 0. The headline

**All five reviewers independently endorse the architecture with zero dissent**: 12 V
daisy-chain + per-module SY8205 buck, RS-485 multi-drop, chain auto-enumeration,
stateless STM32G030F6 module with host-owned state, JST-XH cables for v0.1, JLC-populates-
everything-but-J_PSU/J_ESP. Nobody proposed an architectural change. Every reviewer that
pulled the Silergy, GATEMODE, AOS, and ST datasheets found the doc's numbers match —
the SY8205FCC section in particular checks out line by line across four independent pulls.

**But the reviews collectively found real defects the doc does not know about.** Three of
them (found only by KIMI, verified below) are the kind that would surface as a dead
feature, a board that can't be placed, or a destroyed ESP32 — after money was spent.
The consensus items (buck BOM gaps, fabricated AS5600 citation, output-voltage tolerance,
inductor ceiling, pin-map conflict) are all cheap fixes, but several are
"board doesn't work at all" class if missed.

**Verdict: proceed with the architecture. Do not start schematic capture until the Major
list below is folded back into DESIGN-1.** Nothing here requires re-litigating a decision.

---

## 1. What everyone agreed on (verified-correct consensus)

Condensed — these claims were checked by 3+ reviewers against primary sources and all
passed. They need no further attention.

| Claim | Checked by |
|---|---|
| **SY8205FCC**: 4.5–30 V in, 5 A/6 A peak, 70/40 mΩ, 500 kHz, V_REF 0.6 V, Tss formula, 160 °C TSD w/ auto-recovery, θ_JA 36 °C/W, abs-max PVIN 33 V | PRO, GLM, FLASH, QWEN, KIMI — **exact match, all five** |
| Buck thermal math: ~59 °C junction at sustained 2.5 A stall — no thermal problem | PRO, GLM, FLASH, KIMI (re-derived) |
| Hot-plug pairing: SMAJ18A clamps 29.2 V vs 33 V abs-max → 3.8 V headroom; rejecting 16/18 V bucks was right | PRO, FLASH, QWEN, KIMI |
| **GM3085E**: 3–5.5 V, 1 Mbps, 256 nodes (1/8 UL), SOP-8, half-duplex — and it genuinely doesn't constrain the MCU choice | all five |
| **AO3401A**: V_GS abs-max ±12 V → the 10 V gate Zener (DZ1) is genuinely **mandatory** on a 12 V bus; topology (source→chain, drain→local) correct | PRO, GLM, FLASH, QWEN, KIMI |
| **`+12V_CHAIN` vs `+12V_LOCAL` net separation** — correctly identified by the doc as the single most important schematic detail; Q1/F1/TVS in the local branch only | all five |
| Daisy-chain drop table (N=10 → 1.09 V, 6.6 A first hop), 3 pins/rail → 2.2 A vs JST-XH's real 3 A rating, negative-R stability check, "1.89× current not power" | PRO, GLM, FLASH, QWEN, KIMI (KIMI re-derived IPC-2221 from scratch — matches) |
| PWM math: 16 MHz tick, 0.0625 µs, 48 048 ticks @ 333 Hz < 16-bit | PRO, GLM, FLASH, KIMI |
| STM32 ROM bootloader cannot drive RS-485 DE → ST-Link for v0.1, custom bootloader later | PRO, GLM, KIMI |
| Feedback divider math Vout = 0.6 × (1 + R7/R8) | all five (but see Major #4 — the *tolerance band* is the problem, not the math) |
| JLC assembles THT; the J_PSU/J_ESP hand-solder split; rotation-check warning; 2-layer design rules | GLM, QWEN, KIMI |
| RS-485 practice: terminate both physical ends only, bias once at host, protocol CRC | all five |
| Stateless module + UID-keyed host tables; ATtiny-has-SERNUM-too correction is itself correct | PRO, GLM, FLASH, KIMI |
| pHAT autopsy (no regulator, PD defaults to 5.1 V under 5.1 kΩ Rd pulldowns) | KIMI (independently confirmed PD mechanics) |

**Also unanimously endorsed as judgment calls:** RS-485 over I²C/UART-ring/CAN (including
the doc's honest §4.1 premise-correction), auto-enumeration over DIP switches, cables
over backplane for v0.1 with backplane flagged for v0.2, 12 V over 6 V direct, STM32G030F6
over ATtiny1616/PY32/CH32V003 for a solo 10-off port of working Arduino code, and the
T1/T1b bench gate methodology.

---

## 2. MAJOR criticisms

Ordered by consequence. "Found by" lists who raised it; "CLAUDE" notes my own check.

### M1. Auto-enumeration cannot start — nothing drives module 1's `ENUM_IN` ⚠ functional defect

- **Found by:** KIMI only (its F1/W1). **CLAUDE: verified against DESIGN-1 — real.**
- §5 step 2 requires "the host drives the first module's ENUM_IN." But `ENUM_IN` comes
  from `J_DAT_IN.4` (§12.5 Block F), and the head module's `J_DAT_IN` has **nothing
  plugged into it** — the host connects via `J_ESP`, which is 1×4: `6.0V · GND · A · B`
  (§9.1). With the 10 kΩ pull-down, module 1 reads ENUM_IN = 0 forever and the whole
  chain stays unaddressed. The §1 diagram confirms ENUM only runs *between* modules.
- **Fix (KIMI's, endorsed):** grow `J_ESP` to 1×5 — `6.0V · GND · A · B · ENUM_HOST`,
  driven from an ESP32 GPIO. Boards stay identical (F8 preserved); only the hand-soldered
  head connector grows. Update §1, §5, §9.1, §12.5-F together.
- Only one of five reviewers caught this. It would have shipped.

### M2. The chain connectors do not fit the edge they're assigned to ⚠ layout-blocking

- **Found by:** KIMI (F2/W2); QWEN grazed it (#13, "verify connector fits") without doing
  the arithmetic. **CLAUDE: verified — JST B*B-XH-A body length is (n−1)×2.5 + 4.9 mm,
  so B6B = 17.4 mm and B4B = 12.4 mm. 29.8 mm of header body, before inter-connector gap
  and plug overhang, into the 35 mm edge's 29 mm budget (the doc's own §9.3.3 number) —
  or ~24.6 mm once the corner-hole keep-outs are honored. Does not fit.**
- The doc's §9.3.3 "fit with room to spare" used 15 mm and 10 mm connector widths — wrong
  by ~2.4 mm each. KIMI also documents that M5 / §7.5.2 / §9.3.3 / §12.7 contradict each
  other about which edges carry what.
- **Fix options (KIMI's, pick one against the enclosure CAD):** (a) grow the connector
  edges to ≥40 mm (still inside the 50×35 area budget); (b) keep power on left/right and
  move both data connectors to the top edge; (c) encroach on the corner-hole keep-outs
  (weakest). Then re-derive the §9.3.4 cable-length math.

### M3. The ESP32 SuperMini power claims are wrong and one is destructive ⚠ hardware-killing

- **Found by:** KIMI (F3/W3). FLASH flagged the same section as "unsure, confirm the
  regulator" (its 3.3) but did not catch the error. **CLAUDE: KIMI is corroborated by
  DESIGN-1's own §6.6, which says "a 6 V-max LDO such as the ME6211 has zero margin from
  a 6.0 V rail" — the SuperMini's 5V-pin regulator is exactly that ME6211 class
  (abs-max ≈ 6.5 V).**
- Three statements in §9.1 need rewriting:
  1. "5V pin accepts roughly 5–12 V" — false; the window is ~3.3–6 V.
  2. "12 V straight to the pin works, but burns 2.6 W" — false; 12 V exceeds the LDO's
     absolute maximum and **destroys it**, possibly the module with it.
  3. "a USB cable works alongside this" — unsafe; the SuperMini ties USB VBUS directly to
     the 5V pin, so a live `J_ESP` back-feeds 6 V into the PC's USB port. Rule: **never
     both at once** (or data-only USB cable).
- Feeding the regulated 6.00 V is at the *ceiling* of spec, not mid-range — which is one
  of two independent reasons to retarget the buck (M4).

### M4. The 6.00 V buck target tolerances past the servo's 6.0 V maximum

- **Found by:** QWEN (its Critical #2) and KIMI (M2/W5), independently. They disagree on
  magnitude — QWEN says ±4 % → 6.24 V worst case (using V_REF ±2 %); KIMI, reading the
  EC table's ±1.5 % V_REF plus 1 % resistors, gets 5.85–6.15 V. **KIMI's number is the
  better-sourced one, but the direction is the same either way:** the top of the band
  formally exceeds both the SPT5525LV-360's 4.8–6.0 V rating and the ESP LDO's comfort
  ceiling (M3).
- **Fix (both converge):** retarget to **5.90 V** — R7 = 88.7 kΩ / R8 = 10.0 kΩ, 1 % —
  so the whole band lands ~5.76–6.05 V. Costs ~1.7 % servo speed, which §2.3 already
  established doesn't matter. One resistor value change; also buys ESP headroom.

### M5. The AS5600 "Class B EMC certification" was fabricated — and it props up the #1 risk mitigation

- **Found by:** PRO (2.2) and GLM (B1) independently, both after reading the full
  ams/Infineon datasheet; FLASH concurs (having read them); QWEN independently "couldn't
  verify" and flagged it its highest-risk uncertainty; KIMI left it unconfirmed.
  **Three confirmed reads, zero found the claim. Treat as fabricated.**
- What the datasheet actually says: 100 nF at VDD (plus 1 µF at VDD3V3 in 5 V mode); the
  **10 µF cap is "required for OTP programming only"**, not a switching-noise mitigation;
  the only EMC language is one generic sentence ("consider additional protection
  circuitry"). There is no Class B certification and no switching-regulator guidance.
- **Consequences (consensus):**
  1. Keep the mitigation anyway — decoupling, a ferrite/RC filter on the encoder supply
     at the connector, buck at the opposite end, tight hot loop — it is sound engineering
     on its own merits. Re-justify it as the project's own judgment in §6.45.8/§6.5/§14.
  2. **T3 gets promoted** (GLM and FLASH, explicitly): with no vendor safety net, the
     buck-noise bench test should inform the *encoder-filter component values*
     (bead impedance, cap sizing), not just placement — so run it before those parts are
     finalized, not merely before Gerbers.
- This is also a process lesson: the doc's most confident-sounding citation was its only
  invented one. (See §5, reviewer reliability.)

### M6. The buck stage as drawn will not run — missing support parts and the EN pin

- **Found by:** PRO (2.5, 2.6), GLM (B3), QWEN (#8), FLASH concurs. Cross-cutting with M7.
- Definite gaps:
  - **Bootstrap cap, 100 nF BS→LX** — without it the high-side driver has no supply and
    the buck never switches. Lumped into a $0.01 BOM line, never named as a designator.
  - **EN pin never addressed** (PRO/FLASH) — ~1.2 V rising threshold; must be tied to
    `+12V_LOCAL` (or a divider) or the board powers up dead. One wire, guaranteed failure
    if omitted.
  - **VCC 1 µF and SVIN 1 µF bypasses** (GLM, PRO) — **CLAUDE caveat:** GLM itself notes
    the SO8E pin map must be confirmed; the 8-pin SOIC variant may not bond SVIN
    separately (the app-note pinouts differ between DFN and SO8E). Add these *as the SO8E
    pinout actually requires* — check the package drawing during capture rather than
    copying the DFN reference design blindly.
- **Fix:** give every buck passive a named designator in §10 and §12.5 Block B, and state
  the EN connection explicitly.

### M7. Buck output capacitance is roughly half the datasheet recommendation

- **Found by:** PRO (2.3), GLM (B2), KIMI (M1/W4) — three independent datasheet pulls
  agree; FLASH concurs; QWEN raised the adjacent ESR/stability question.
- AN_SY8205 recommends **C_OUT ≥ 47 µF X5R**. The BOM's 2×22 µF/10 V 0805 is 44 µF
  nominal and, after DC-bias derating at 6 V, roughly **22–26 µF effective** — feeding
  the board's most transient load (a servo stepping 0→2.5 A). Risks loop instability and
  transient droop.
- **Fix:** 2×47 µF/16 V (1206-class) or 22+47 µF, targeting ≥47 µF *after* derating.
  KIMI adds: consider the datasheet's optional ~100 pF across R7 for loop response, and
  verify transient behavior at bring-up step 30. QWEN's ESR worry is answered by the app
  note itself recommending ceramics — no ESR problem, just capacitance.

### M8. Requirement E4 (jam protection) is not actually implemented

- **Found by:** FLASH (2.7, its own headline finding) and QWEN (#6), independently.
  **CLAUDE: the arithmetic is right.** A jammed servo stalls at 2.5 A on the 6 V side =
  15 W; the buck input draws only ~1.3 A at 12 V — *below* the polyfuse's own specified
  ~1.4 A hold. The buck's 5 A limit never trips (2.5 A load), its 160 °C shutdown never
  engages (59 °C junction). **A sustained jam cooks the servo indefinitely and nothing
  trips.** The buck's constant-power behavior is precisely what keeps the input-side
  fuse below hold.
- **Fix — the reviewers split, and FLASH's answer is the right one:**
  - FLASH: a **firmware stall watchdog** — encoder count static while command ≠ neutral
    for N ms → cut PWM, report fault (which F3 already wants). Uses hardware already on
    the board, zero BOM cost.
  - QWEN: hardware current sense (50 mΩ shunt + amp into the ADC). Works, but adds parts
    and board area to solve what the encoder already observes.
  - **Adopt FLASH's:** rewrite E4 as a firmware responsibility; demote the polyfuse to
    short-circuit protection (which it genuinely does well).

### M9. The STM32 pin map must be locked before capture — PA9/PA10 is a real collision

- **Found by:** all five in some form. PRO (2.4): USART1 and I2C1 both default to
  PA9/PA10. GLM (C1): rated it the single highest-priority verification. FLASH (1.7):
  went further and resolved it — the allocation is feasible, I2C1 goes to PB6/PB7,
  hardware DE exists. KIMI (M5/W6): the deepest read — on TSSOP-20, PA9/PA10 exist only
  as remaps onto the shared PA11/PA12 pads, which **consumes PA12, the default
  USART1_DE**, leaving **DE = PB3 (AF4)** as the surviving option; several pads are
  quadruple-bonded.
- **Where FLASH and KIMI disagree:** FLASH says DE = "PA12 or PB3"; KIMI says the PA10
  remap eats the PA12 pad, so PB3 only. KIMI's reasoning is the more detailed and
  package-aware; either way the resolution is the same:
- **Fix:** run **CubeMX as the first act of Phase 2, not a side quest**, with a candidate
  map of: USART1 TX/RX = PA9_R/PA10_R, **DE = PB3**, I2C1 = PB6/PB7 or PB8/PB9,
  TIM3_CH1 = PA6, USART2 = PA2/PA3, SWD = PA13/PA14 reserved, ENUM/LED/DIR from
  PA0/PA1/PA4/PA5 + spares — and **record the named pinout in the doc**. If hardware DE
  genuinely has no home, the documented GPIO-DE fallback is acceptable; but decide it
  deliberately. Related: PRO and FLASH both note the doc's "~11 pins used" is really
  **~14 of 17** — it fits with 3 spare, but capture must know the real number.

### M10. The host side of the bus exists in prose only

- **Found by:** FLASH (3.2) and KIMI (F1 note / W16), independently.
- The ESP32-C3 SuperMini has no RS-485 transceiver — it speaks 3.3 V TTL. The host-side
  transceiver, the fail-safe bias pair, the host-end 120 Ω termination, and (after M1)
  the ENUM_HOST GPIO are all *mentioned* in §4.3/§1 but **owned by no BOM, no schematic,
  no section**. As written, the first bring-up of the chain stalls on an improvised
  perfboard nobody designed.
- **Fix:** add a short host-side section (or companion doc): a second GM3085E between the
  ESP and `J_ESP`, the bias resistors, the terminator, the ENUM_HOST line. It can be
  hand-wired for v0.1 — but it must be specified.

### M11. The inductor, not the IC, is the real current ceiling

- **Found by:** all five. PRO (2.7), GLM (B4), FLASH (2.5): the 3.3 A-saturation
  inductor caps the "5 A current-agnostic" story, making the true stall margin ~1.3×,
  not the advertised 2×. KIMI (M8) ran the datasheet rule — Isat > 2.5 + ΔI/2 ≈ 2.95 A —
  and calls the part *compliant but thin*, also noting cheap 6×6 shielded parts carry
  30–60 mΩ DCR that belongs in the loss table. QWEN flagged it for verification
  (nobody could actually retrieve the `C168072` datasheet — its Isat spec is
  itself unverified, see §4).
- **Fix:** at order time prefer a same-footprint substitute with **Isat ≥ 4 A** (the
  doc's substitution note already permits this); record its DCR. Or keep the part and
  delete the "5 A / 2× margin" claims from the doc. Either is honest; the current text
  is not. T2 (metered servo current) is what ultimately grounds this — digital servos
  can spike past their rated stall.

---

## 3. MINOR criticisms

All real, all cheap, none architecture-touching. Grouped and attributed.

### Schematic-capture traps

| # | Item | Found by | Fix |
|---|---|---|---|
| m1 | **Block-A ASCII draws the TVS in series.** Captured literally, the board never powers. A TVS is a shunt clamp (cathode → +12V_LOCAL, anode → GND, downstream of F1). | GLM (B5), FLASH (2.8) | One-line note in Block A; capture as shunt. |
| m2 | **RS-485 A/B pin assignment ambiguous.** "Pins 2 and 3" without saying which is which; swapped A/B = dead bus. GM3085E: pin 6 = A (non-inv), pin 7 = B (inv). | QWEN (#5) | Assign explicitly, silkscreen A/B, match the host end. |
| m3 | **DZ1 orientation unstated.** Obvious to anyone placing a gate-clamp Zener, but state it (clamping V_GS, across gate–source). | QWEN (#1, over-rated "critical") | One schematic note. |
| m4 | **DE/RE net floats during every MCU reset** — all nodes can glitch their drivers onto the bus at boot, exactly when enumeration needs a quiet line. | KIMI (M7/W9) | 100 kΩ pull-down on the DE net. Basic part, no setup fee. Good catch. |
| m5 | **J_DBG: 5-pin (§9) vs NRST also landing on it (Block D)** — internally inconsistent. | KIMI (M9/W11), QWEN (#7) | Make it 6-pin with NRST (connect-under-reset is worth having on a first spin) and document the pin order. |
| m6 | **BOOT0 shares the PA14/SWCLK pin on this package.** Default option bytes (nBOOT_SEL=1) ignore it — the doc's advice is right — but Block D should say *why* no strap appears, and warn against ever honoring BOOT0. | KIMI (M6/W8) | Documentation note. |
| m7 | **C11 (encoder filter) has no voltage/dielectric/placement spec.** | QWEN (#4) | 100 nF X7R ≥16 V + 10 µF X5R ≥10 V, within ~5 mm of J_ENC. |
| m8 | **Buck input caps are 25 V; the TVS clamps at up to 29.2 V** on a worst-case surge — transiently out of rating. Typical ring (~24 V) is fine, so marginal rather than broken. | FLASH (3.7) | 35 V input caps remove the question for pennies. |

### Factual corrections to the doc

| # | Item | Found by | Fix |
|---|---|---|---|
| m9 | **The doc's own "fact-check" is inverted: the STM32G030 has TWO I²C**, not one. DS12991 Table 2: 2× I2C, 2× SPI, 2× USART on every G030 package. The third-party AI it "corrected" was right. | PRO (2.1), FLASH (2.1), KIMI (M4/W7) — **GLM got this wrong** (endorsed the doc's claim) | Fix §7.6.5. Zero design impact; nonzero trust impact. |
| m10 | **HT7333 quoted as "20 V in, 300 mA" matches no variant** — genuine HT7333 is 12 V/250 mA; HT7333-1 is 30 V/250 mA. (QWEN claims it "confirmed 30 V/250 mA"; KIMI's variant breakdown is the more precise.) Harmless from a 6 V input either way. | KIMI (M3/W12) vs QWEN (§4 disagreement) | Correct the BOM note; confirm which die `C19272223` actually is at BOM lock. |
| m11 | **GM3085E ESD: vendor datasheet header says ±8 kV; JLC says ±15 kV.** Likely HBM vs IEC air-discharge. | GLM (B6), KIMI (W15) — QWEN "verified ±15 kV" from the JLC listing | Quote the lower vendor figure. |
| m12 | **JST-XH pitch is 2.50 mm, not 2.54 mm** (twice in §9.3.2). Footprint names in §12.6 are already correct. | FLASH (3.6), KIMI (W13) | Wording fix. |
| m13 | **Bulk-cap rationale inverted** — electrolytics are the ms-scale element, MLCCs the µs-scale; §6.6 says the opposite. Also consider duplicating bulk on **+6 V**, where the sagging load actually lives. | KIMI (M10/W14) | Fix wording; optional +6 V bulk. |
| m14 | **"Feeding both ends quarters the drop"** is the ideal-symmetry limit; it halves the worst hop, and reduces drop substantially but not guaranteed ×4. | GLM (C9), FLASH (3.10) | Soften the claim. |
| m15 | **Per-module P-FET does not protect downstream modules from a backwards mid-chain insertion** — reverse polarity propagates down the pass-through copper by design. Doc wording slightly oversells the protection. | GLM (C10) | Fix wording; Phase 6 step 31 should test a *mid-chain* backwards insertion too. |
| m16 | **Pin usage is ~14 of 17, not ~11.** | PRO (2.8), FLASH (2.6) | State the real number (folded into M9). |

### Cheap pre-order verifications

| # | Item | Found by |
|---|---|---|
| m17 | **Servo lead order** — confirm GND/+6V/SIG against the actual SPT/SM-S4303R leads (wire colors + continuity), not the word "Futaba." A swap fries a servo. | FLASH (3.1) |
| m18 | **AS5600 breakout at 3.3 V** — confirm its I²C pull-ups pull to the *supplied* rail, not a fixed 5 V (which would over-drive the STM32's pins), and that no 5 V-only regulator/LED misbehaves. | GLM (C2), FLASH (3.4) |
| m19 | **Encoder cable length / I²C speed unspecified** — 400 kHz over 10–20 cm is fine; specify both. | QWEN (#6, #11) |
| m20 | **Parallel XH contacts don't share current perfectly** — 2.2 A average per contact has margin against 3 A, but don't treat the average as worst-case. | FLASH (3.9), KIMI (unsure #7) |
| m21 | **Second sources**: identify a fallback buck and transceiver (MAX3485-class); `C168072` at 810 units is the thinnest link and its Isat/DCR were never actually retrieved by anyone. | QWEN (#16–18), KIMI (unsure #1) |
| m22 | **kicad-mcp tool names in §12 are plausible but unverified** against the installed server — reconcile before executing the plan literally. | PRO (3.2), KIMI (unsure #6) |
| m23 | **Routing density on 2 layers at ≤50×35 with a 6.6 A pour, dual GND pours, 7 connectors and rail keep-outs is tight** — a layout-effort risk, not an error. Budget for the full envelope. | GLM (C7), FLASH (3.8) |
| m24 | **Bulk electrolytic height vs. slot clearance** — confirm can height in the enclosure drawing. | KIMI (unsure #13) |

---

## 4. Where the reviewers disagreed — and the resolutions

| Topic | Positions | Resolution |
|---|---|---|
| **G030 I²C count** | PRO/FLASH/KIMI: two I²C (doc wrong). GLM: doc's "one I²C" correction "is accurate." | **GLM is wrong**, 3-to-1 with DS12991 Table 2 behind the majority. Two I²C. A useful calibration point: even a reviewer that verified the buck line-by-line dropped one here. |
| **GM3085E ESD** | QWEN: "verified ±15 kV." GLM/KIMI: vendor datasheet says ±8 kV; ±15 kV is the JLC listing. | Quote ±8 kV (vendor beats catalog). QWEN's "verification" was the JLC attribute, not the datasheet. |
| **HT7333 ratings** | QWEN: "confirmed 30 V / 250 mA." KIMI: HT7333 = 12 V, HT7333-1 = 30 V, both 250 mA. Doc: "20 V / 300 mA." | The doc matches *no* variant — that much is settled. Which die `C19272223` carries is genuinely open; harmless from 6 V regardless. Confirm at BOM lock. |
| **USART1_DE pin on TSSOP-20** | FLASH: PA12 or PB3 both available. KIMI: the PA9_R/PA10_R remap consumes the PA12 pad → PB3 only. | KIMI's package-level analysis is the more careful; plan on **PB3** and let CubeMX be the referee (M9). |
| **FB tolerance band** | QWEN: ±4 % → 6.24 V (V_REF ±2 %). KIMI: ±2.5 % → 6.15 V (EC-table ±1.5 %). | KIMI's figure is better sourced. Both agree on the fix: retarget 5.90 V (M4). |
| **E4 fix** | QWEN: hardware current-sense into the ADC. FLASH: firmware stall watchdog on the encoder. | **Firmware** (M8) — the encoder already observes the stall; hardware sense adds parts to duplicate it. |
| **Buck efficiency 96.9 %** | GLM: optimistic; use 95 % for margin math. Others: accepted. | Use 95 % in any margin-sensitive calc; shifts nothing material. |
| **T3 timing** | Doc: "informs layout, not the schematic," deferred. GLM/FLASH: must inform the encoder-filter *component values*, so it precedes finalizing those parts. | Promote T3 (M5). Still not a blocker for starting capture — but it now gates the filter values *and* Gerbers. |
| **Inductor adequacy** | GLM/PRO/FLASH: mismatch worth fixing or confessing. KIMI: compliant-but-thin, prefer ≥4 A. QWEN: unverified. | Substitute at ≥4 A Isat at order time; delete the "2× margin" language (M11). |

---

## 5. Reviewer reliability (worth knowing when weighing the above)

- **KIMI (Kimi-K3)** was the strongest review by a wide margin: it re-derived the power
  math from scratch, checked physical connector dimensions, and found the **only three
  structural defects** (M1, M2, M3) — all verified real. When KIMI and another reviewer
  disagree on a package/pin detail, KIMI's version has earned the benefit of the doubt.
- **PRO and GLM** did honest, thorough datasheet verification; PRO's buck-BOM findings and
  both of their AS5600 reads are the backbone of M5–M7. GLM made one clear factual error
  (the I²C count) — a reminder that agreement with the doc is not evidence.
- **FLASH** read PRO and GLM before writing, so its confirmations of shared findings are
  echoes, not votes. Its *original* contributions (M8's E4 analysis, the host-transceiver
  gap, the 25 V input caps, the servo-lead check) are genuine and good.
- **QWEN** cast the widest net (36 tracked items) but with inflated severities (a Zener
  orientation as "critical") and two "confirmed" claims contradicted by vendor datasheets
  (ESD, HT7333). Useful as a checklist generator; treat its verifications as unverified.
- **Net lesson from the ensemble:** consensus caught the datasheet-level errors, but every
  one of the three worst defects was found by exactly one model. Redundant review earns
  its cost at the tails, not the middle — and "verified" claims need a second source.

---

## 6. The consolidated plan forward

The architecture is ratified; nothing below reopens a decision. Order matters.

### Step 1 — Paper fixes to DESIGN-1 (before Phase 1)

1. **M1:** `J_ESP` → 1×5 with `ENUM_HOST`; update §1 diagram, §5, §9.1, §12.5-F.
2. **M2:** with the enclosure CAD open, settle connector edges/orientation (grow the
   connector edges to ≥40 mm, or move data connectors to the top edge); reconcile
   M5/§7.5.2/§9.3.3/§12.7; re-derive the §9.3.4 cable math with real XH dimensions.
3. **M3:** rewrite §9.1 — window 3.3–6 V, 12 V destroys, never USB + J_ESP together;
   verify the actual regulator on the SuperMini boards in hand.
4. **M4:** retarget the buck to **5.90 V** (R7 = 88.7 k / R8 = 10.0 k, 1 %).
5. **M5:** strip the fabricated ams citation; re-justify the encoder filter as project
   judgment; promote T3 in §12.1/§13/§14.
6. **M8:** rewrite E4 as a firmware stall watchdog; demote F1 to short-circuit duty.
7. **M10:** add the host-side section (transceiver, bias, termination, ENUM_HOST).
8. **Corrections batch:** m9–m16 (I²C count, TVS-shunt note, HT7333, ESD, XH 2.5 mm,
   bulk-cap wording, both-ends claim, mid-chain reverse note, pin count 14/17).

### Step 2 — CubeMX before capture (first act of Phase 2)

9. **M9:** lock the named pin map (candidate: USART1 PA9_R/PA10_R, DE = PB3, I2C1 =
   PB6/PB7 or PB8/PB9, TIM3_CH1 = PA6, USART2 = PA2/PA3, SWD reserved) and record it in
   §7.4. If DE has no home, adopt the GPIO fallback deliberately.

### Step 3 — BOM pass (with capture)

10. **M6/M7:** named designators for bootstrap 100 nF, EN tie, VCC/SVIN 1 µF as the SO8E
    pinout requires; C_OUT ≥ 47 µF post-derating (2×47 µF/16 V); input caps to 35 V (m8);
    DE-net 100 kΩ pull-down (m4); DZ1 orientation note (m3); A/B labels (m2);
    J_DBG → 6-pin with NRST (m5); C11 specs (m7).
11. **M11:** inductor substitute at Isat ≥ 4 A, record DCR; resolve remaining TBDs;
    confirm `C19272223` die (m10); second-source notes (m21).

### Step 4 — Bench gates (unchanged in spirit, re-weighted)

12. **T2 (servo current, metered)** before buying cable, PSU, or locking F1 — it now also
    underwrites the inductor margin (M11).
13. **T3 (buck noise vs AS5600)** before finalizing encoder-filter component values, and
    absolutely before Gerbers — promoted by M5. First-board AGC comparison (bring-up
    step 33, expect ≈128) is the confirming measurement.
14. **m17/m18:** servo lead order and breakout pull-up rail — bench-minutes each.

### Then

15. Proceed with §12's Phases 1–6 as written — the process itself (block order, ERC/DRC
    gates, rotation check, bring-up sequence) was endorsed by every reviewer.

---

## 7. Bottom line

Five reviews, zero architectural objections, and a defect list that splits cleanly:
a consensus tier of datasheet-level fixes (buck BOM, output caps, voltage target,
fabricated citation, pin-map discipline, inductor honesty) and a singleton tier of
structural defects (dead enumeration, connectors that don't fit, an ESP-killing power
claim) that only the deepest review caught and that this aggregation has independently
verified. All of it is fixable on paper in one editing session. Fix the Major list,
lock the pin map in CubeMX, run T2/T3 at their promoted gates — and v0.1 goes to fab
with every known defect already behind it.
