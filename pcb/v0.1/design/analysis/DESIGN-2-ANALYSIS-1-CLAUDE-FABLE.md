# DESIGN-2 — Review 1 (Claude Fable 5.1, 2026-09-16)

**Scope:** `pcb/v0.1/DESIGN-2.md` as written. Every hard claim below was checked against a
primary source pulled during the review (ST DS12991 datasheet PDF, Silergy SY8205
application note/datasheet PDF, the kicad-mcp JLCPCB parts database snapshot). Items I
could not verify are marked as such.

**Verdict:** architecture stands; nothing here re-litigates a §2 decision. Two findings
would have produced a schematic that cannot be wired as drawn (F1, F2). The rest are
BOM corrections and cheap protections. **Schematic capture can start now** once F1 and
F2 are folded in; Gerbers stay gated on T3 and the cable/feed decision (D1).

---

## Findings — would have broken the schematic

### F1. Candidate pin map has a pad collision: PB3 and PB6 are the SAME package pin

DS12991, TSSOP20 pinout (verified from the PDF): the multi-bonded pads are

| TSSOP20 pin | Bonded port pins |
|---|---|
| 1 | **PB7 / PB8** |
| 2 | **PB9 / PC14-OSC32_IN** |
| 15 | PB0 / PB1 / PB2 / PA8 |
| 16 / 17 | PA11 [PA9] / PA12 [PA10] (remap) |
| 19 | PA15 / PA14-BOOT0 |
| 20 | **PB3 / PB4 / PB5 / PB6** |

DESIGN-2 §7.1 puts `USART1_DE` on **PB3** and `I2C1` on **PB6/PB7**. PB3 and PB6 share
pin 20, so that map cannot be drawn. It also lists "PB6/PB7 (or PB8/PB9)" as
interchangeable; they are not — PB7 and PB8 share pin 1.

**Fix (verified against the AF table):** keep DE on PB3 (pin 20, AF4 `USART1_RTS_DE`),
move I²C to **PB8 = I2C1_SCL (AF6, pin 1)** and **PB9 = I2C1_SDA (AF6, pin 2)**. Both
are on distinct pads. Resulting map, 14 of 17 pads used:

| Function | Pad | Signal |
|---|---|---|
| RS-485 TX / RX | 16 / 17 | PA9_R / PA10_R (SYSCFG remap must be set in firmware before USART1 init) |
| RS-485 DE | 20 | PB3 AF4 |
| Encoder SCL / SDA | 1 / 2 | PB8 / PB9 AF6 |
| Servo PWM | 13 | PA6 TIM3_CH1 |
| Debug TX / RX | 9 / 10 | PA2 / PA3 USART2 |
| SWDIO / SWCLK | 18 / 19 | PA13 / PA14 |
| ENUM_IN, ENUM_OUT, DIR, LED | 7, 8, 11, 12 | PA0, PA1, PA4, PA5 |
| Spare | 3, 14, 15 | PC15, PA7, PB0-quad |

Alternative that also checks out: RS-485 on **USART2** (PA2/PA3, DE = **PA1 AF1**),
debug on USART1 **PB6/PB7** (AF0, pins 20/1), encoder on **I2C2 = PA11/PA12** (AF6,
pins 16/17, no remap). Either is fine; CubeMX still gets the final word (§12.1 gate).

### F2. SY8205FCC SO8E pinout — no SVIN pin, and the doc's cap list doesn't match the package

From the Silergy datasheet pin table (SO8E column): **1 BS · 2 LX · 3 EN · 4 SS · 5 FB ·
6 VCC · 7,8 PVIN · exposed pad GND**. SVIN and PG exist only on the DFN4x3-12.

- Delete `C_SVIN` from §6.2 and §10. Keep **C_VCC 1 µF** (pin 6 — internal 3.3 V LDO,
  abs-max 4 V, so never connect anything else to it).
- Datasheet asks for **≥10 µF ceramic at PVIN** right at pins 7/8 — C7/C8 cover it, but
  place one of them within a few mm of pins 7–8.
- **EN tied straight to `+12V_LOCAL` is confirmed safe**: EN abs-max is 33 V (same row
  as PVIN/LX/BS). Threshold 1.2 V rising. No divider needed. (This was the item I most
  doubted; it checks out.)
- θ_JA for SO8E is **30 °C/W**; the 36 °C/W the doc uses is the DFN figure. Conservative,
  no action.

---

## Findings — would have shipped a wrong or missing part

### F3. `J_ENC` LCSC reference `C263757` is a RIGHT-ANGLE header (S5B-XH-A)

§9.1 says vertical. Vertical B5B-XH-A is **`C157991`** ($0.10, 36k stock). Same
correction applies wherever "C263757-class" appears.

### F4. `J_CHAIN` TBD can be filled today

**`C160318` — JST B5P-VH(LF)(SN)**, 19.74 mm body, 10 A/contact, $0.14, 10k stock in
the JLC snapshot. `C495699` is the same part in glass-filled PBT if the first is out.

### F5. L1 `C168072` (FNR6045S6R8MT) — meets the raised spec, barely, and stock is thin

3.3 A rated / **4.3 A Isat** / 40 mΩ. Satisfies "Isat ≥ 4 A" with 8 % margin; 810 in
stock. Nothing better in 6×6 came up in the snapshot search (`C135303` SMNR6045 is 3.9 A
sat, 85 in stock). Accept, but record the DCR (40 mΩ) as §6.2 asks, and be ready to
substitute a 7×7 part if JLC is out at order time.

### F6. HT7333 `C19272223` die caveat is moot

The JLC record is **Minos HT7333, 20 V in, 300 mA** — exactly what DESIGN-1 said. The
DESIGN-2 §6.4 note that "20 V / 300 mA matched neither" die was wrong about this listing.
No action beyond deleting the caveat.

### F7. RE pin of the GM3085E is never specified

§4/§12.3-E only mention DE. State it: **tie RE to the DE net** (same pad as R9's
pull-down). Idle = DE low / RE low = driver off, receiver on — exactly the boot-quiet
state R9 is there to guarantee. (Datasheet PDF could not be fetched; this is standard
MAX3085-family pinout and the GM3085E is a clone of it.)

---

## Findings — cheap protections worth adding before capture

### P1. ENUM_IN / ENUM_OUT cross a cable with no series impedance

When a downstream board is plugged in (or its 3.3 V is not yet up), the upstream
`ENUM_OUT` can drive 3.3 V into an unpowered STM32 input through its clamp diode. Add
**1 kΩ series on ENUM_OUT at `J_CHAIN_OUT.5`** and **1 kΩ series on ENUM_IN** ahead of
R6. Two 0603s, zero impact on a signal that only has to be a static level.

### P2. F1 sits downstream of Q1, so Q1 is unfused

A short on `+12V_LOCAL` pulls several amps through the AO3401A (4 A rated, 47 mΩ) for
the seconds a polyfuse takes to trip. Move **F1 upstream of Q1** (chain tap → F1 →
Q1 source). Same part count, and R5/DZ1 are unaffected.

### P3. ESP32 SuperMini feed: 6.05 V worst case is not "inside the window"

§2 says the 5.76–6.05 V band "stays inside the ESP LDO's window"; the ME6211-class
window is 3.3–**6.0** V recommended, ~6.5 V abs-max. Not destructive, but the claim is
wrong as written. Cheapest fix: a **Schottky (SS14-class, `C2480`) in the `J_ESP.1`
feed** — drops ~0.3 V to ~5.6 V, keeps the servo rail untouched, and as a bonus blocks
USB VBUS from ever back-feeding the head board's +6 V rail (it does not remove the §2
"never both at once" rule — the SuperMini's own LDO input is still exposed to VBUS).

### P4. Consider 2 oz copper

6.6 A steady on the 12 V pass-through pour, 7.2 A transient. 1 oz needs ~4 mm of pour;
2 oz is a small JLC upcharge and halves the drop in the one place the doc's budget is
tight. Optional.

---

## Decisions still open (the actual answer to "what still needs deciding")

| # | Decision | Blocks | Recommendation |
|---|---|---|---|
| **D1** | **Chain cable gauge / feed topology.** Pre-made 5-pin VH F-F cables at 16 AWG (SVH-41T) are not a stock item anywhere I could find; every listing is 18–22 AWG. | `J_CHAIN` footprint commit — but only via the XH fallback | **Decide now to feed the chain from both ends.** Worst hop falls to ~3.6 A, inside VH's 7 A / 18 AWG rating, and it needs **no board change**: `J_PSU` is on `+12V_CHAIN` on every board — populate it on the tail board too. Then 18 AWG cables (common) pass the gate and the XH fallback can be retired. |
| D2 | Final pin map | schematic | F1 above, confirmed in CubeMX |
| D3 | T3 — buck noise vs AS5600 | **Gerbers only** | run it in parallel with capture; it only changes FB1/C11 values |
| D4 | T2 — servo current metered | F1 hold value, cable/PSU purchase | not a capture blocker; F1 footprint is fixed regardless |
| D5 | T4 — servo lead order | `J_SERVO` pin order | GND/V+/SIG is universal on both listed servos; capture with it, confirm when the servo is in hand |
| D6 | T5 — breakout pull-ups | R1/R2 population | capture as DNP footprints now; populate decision at order time |
| D7 | Rail depth (3 mm assumed) | connector Y positions only | layout can proceed; re-check before Gerbers |
| D8 | Which servo | nothing on this board | none |

---

## Readiness for kicad-mcp

- Server is up (`swig` backend, no project loaded), JLCPCB DB present (7.16 M parts,
  685 k in stock). Tool set covers the whole §12.2 flow: `create_project`,
  `create_schematic`, `batch_add_and_connect`, `run_erc`, `create_board_from_schematic`,
  `set_design_rules`, `add_copper_pour`, `run_drc`, `export_gerbers`, `export_bom`,
  `export_pos`, `search_jlcpcb_parts`.
- **Go for Phase 1–2 (schematic) now** with F1–F7 applied. **Go for Phase 3–4 (layout)**
  with D1 decided. **Phase 5 (Gerbers) waits for T3.**
- Suggest capturing the corrections as `DESIGN-3.md` per the repo's versioning rule, or
  as a short "§17 Errata" appended to DESIGN-2 — Drew's call.

## Minor / cosmetic

- §12.4 bring-up steps are numbered 30–37; §12.2 skips "Phase 2" (it lives in §12.3).
- §10 BOM lacks lines for the LDO's own input/output caps, `JP_TERM` header, and the six
  test points; add so the CPL is complete.
- §6.2 table says "C_VCC / C_SVIN as bonded on SO8E, verify" — now verified (F2); state
  the SO8E pin numbers in the doc so capture doesn't re-derive them.
