# DESIGN-1 independent design review — kimi-k3 (2026-08-23)

**Scope:** `pcb/v0.1/DESIGN-1.md`, reviewed end-to-end as a fabricatable PCB plan. I treated
every load-bearing claim as unproven and checked it against primary sources where possible:
Silergy AN_SY8205 datasheet, ST DS12991 (STM32G030x6/x8) plus the stm32duino
package-specific pin database for G030F6P, AOS AO3401A datasheet, JST XH series datasheet
and JLCPCB/JST listings, GATEMODE/JLC records for GM3085E, Holtek HT73xx / HT73xx-1
datasheets, Littelfuse-compatible SMAJ-series tables, Pololu SM-S4303R product page,
ESP32-C3 SuperMini board documentation, and IPC-2221 sizing equations recomputed from
scratch. Bench results (T1/T1b, AGC readings) belong to this repo and were accepted as
measured evidence, not re-derived.

---

## 0. Verdict

**The architecture is sound and unusually well-argued: per-module MCU + private encoder bus +
RS-485 broadcast + 12 V daisy chain + per-module 5 A synchronous buck is a legitimate,
industry-normal design, correctly sized for 8–10 modules, with honest thermal math and
cheap, available parts.** Nearly every component spec I could check independently checked
out at the datasheet level — the SY8205FCC section in particular matches the manufacturer's
application note line by line.

But there are **three must-fix problems before schematic capture**, and a set of smaller
corrections. None is fatal; two would otherwise surface at placement time (Phase 4) as
"why doesn't this fit", and one is a protocol wire that has no driver on the head board.

### Must-fix before Phase 2

| # | Finding | Section |
|---|---|---|
| **F1** | Auto-enumeration cannot start: nothing drives module 1's `ENUM_IN`. `J_ESP` is 1x4 (6V, GND, A, B) — ENUM never reaches the head board. | §5, §9.1, §12.5-F |
| **F2** | `J_PWR_IN`+`J_DAT_IN` (17.4 mm + 12.4 mm of header body, before plug overhang) do not fit the 35 mm edge the document assigns them to — budget is 29 mm after rail keep-out (the doc's own number) or ~24.6 mm after corner-hole keep-outs. The orientation story across M5 / §7.5.2 / §9.3.3 / §12.7 is internally contradictory. | §3-M5, §7.5, §9.3.3 |
| **F3** | ESP32 SuperMini "5V accepts ~5-12 V" is wrong; 12 V destroys the on-board LDO outright (ME6211-class, abs-max ~6.5 V). Feeding the regulated 6.00 V is *at the ceiling*, not mid-range, and "USB works alongside it" back-feeds 6 V into a PC's USB port (SuperMini ties VBUS straight to the 5V pin). | §9.1 |

Everything else is refinement. Details below; the closing lists are in §5.

---

## 1. Must-fix findings

### F1 — Auto-enumeration has no head driver (FUNCTIONAL DEFECT)

§5's algorithm step is *"The host drives the first module's `ENUM_IN`"*, and §12.5 Block F
wires `ENUM_IN` ← `J_DAT_IN.4` with a 10 kΩ pull-down. But module 1's `J_DAT_IN` has
nothing plugged into it — the only host connection is `J_ESP` = `6.0V · GND · A · B`
(§9.1). With the pull-down, module 1 reads `ENUM_IN = 0` forever; the broadcast
"unaddressed module with ENUM_IN asserted" is never answered; the whole chain stays
unaddressed. The §1 diagram likewise draws `ENUM` only *between* modules.

**Fix (cheapest first):**
- Make `J_ESP` 1x5: `6.0V · GND · A · B · ENUM_HOST`, driven from an ESP32 GPIO. Boards
  stay identical (F8 preserved); the hand-soldered connector grows by one pin.
- Alternative: a pull-*up* on ENUM_IN instead of pull-down, with each module driving
  ENUM_OUT inactive-LOW until addressed, so the head module self-starts with no connector
  change. It inverts the protocol's polarity and is harder to reason about during
  bring-up — I prefer the extra pin.

Also note for §5: the head board's own transceiver (U2) and the host's transceiver both sit
on the A/B pair at effectively zero distance — fine, two nodes on one bus. But the
host-side transceiver, the fail-safe bias pair and the 120 Ω terminator exist **nowhere as
a BOM/schematic artifact** in this plan (§4.3 and the §1 diagram mention them; no §9/§10
object owns them). Add a host-side section or a tiny companion design doc so the ESP32
harness isn't improvised.

### F2 — Chain connectors do not fit the assigned edge (LAYOUT-BLOCKING)

Measured parts, not estimates:

| Connector | Body length (JST B_nB-XH-A, vertical) |
|---|---|
| 6-pin XH vertical (`B6B-XH-A`) | **17.4 mm** |
| 4-pin XH vertical (`B4B-XH-A`) | **12.4 mm** |
| **Both on one edge** | **29.8 mm** + inter-connector gap + XHP plug overhang (~1 mm per end, per plug) |

Available length on the 35 mm edge that §9.3.3/§12.7 assign to the pair:

- The doc's own accounting (§9.3.3): 35 − 2x3 mm rail keep-out = **29 mm**.
- With the decided corner holes (§7.5.1: dia 2.2 mm at 3.0 mm inset, 4.4 mm keep-out
  circle -> exclusion extends to 5.2 mm from each corner): 35 − 10.4 = **24.6 mm**.

29.8 mm of header body — before plug shrouds — into 29.0 or 24.6 mm: **does not fit.**
§9.3.3's "two connectors fit with room to spare" used header widths of 15 mm and 10 mm;
the real JST bodies are 17.4/12.4 mm, and mating plugs are longer than the headers.

Compounding this, the document disagrees with itself about *which* edges things are on:
M5 puts the keep-out "along both long edges"; §7.5.2's drawing shows the rails gripping
the same edges the IN/OUT connectors sit beside; §12.7 puts J_SERVO/J_ENC/J_DBG on a top
edge that M5's keep-out would also consume if the board is 50-wide; and §9.3.4's
"pitch − 12 mm" cable math only holds under one specific orientation. None of this blocks
the circuit — it blocks **placement**, which is Phase 4.

**Fix options (pick one, record it in §7.5, then re-derive §9.3.4 before Phase 3):**
1. Grow the connector-bearing edges: e.g. 35 mm (chain axis) x **40 mm** (connector
   axis) — fits 29.8 mm + clearances comfortably, still inside the 50x35 area budget
   (1400 vs 1750 mm²).
2. Split the pair: power connectors on left/right edges, **both data connectors on the
   top edge** near the corners.
3. Sacrifice corner-hole clearance on the connector edges (Drew said the holes are likely
   unused) — weak; keeps fighting DRC and the enclosure.
4. None of this argues against the v0.2 backplane, which removes the edge-budget problem
   entirely.

### F3 — The ESP32 power section needs rewriting (§9.1)

Three statements are wrong or unsafe:

1. *"The ESP32-C3 SuperMini's 5V pin accepts roughly 5-12 V"* — **False.** Vendor board
   documentation gives **3.3-6 V**; the fitted regulator is an **ME6211-class LDO
   (abs-max ≈ 6.5 V)**. There is no 12 V capability at all.
2. *"12 V straight to the ESP `5V` pin — works, but its LDO burns 2.6 W. Don't."* —
   understates it badly: 12 V exceeds the LDO's absolute maximum and typically **destroys
   the regulator and can take the module with it**. The correct row reads "kills it".
3. *"During development a USB cable to the ESP works alongside this"* — the SuperMini ties
   USB VBUS **directly** to the 5V pin. Powering the board at 6.0 V while USB is attached
   back-feeds 6 V into the PC's USB port. §9.1's P-FET suggestion protects the buck/ESP
   side, but the sentence must say plainly: **never connect USB while J_ESP is live**
   (or use a data-only USB cable).

The core plan — feed the regulated 6.00 V rail to the SuperMini — is **defensible but at
the edge of spec**: ME6211-class recommended input tops out around 6 V, and clone boards
vary (some ship a 250 mA regulator that struggles to run the radio at any voltage).
Combined with the buck's tolerance stack (M2 below, up to ~6.15 V worst case), headroom is
thin. Practical actions: state the constraint precisely; verify the actual regulator on
the boards in hand; consider targeting 5.90 V for the buck (keeps the servo strictly
in-spec *and* adds ESP margin); keep AMS1117-class 3.3 V feed of the ESP's 3V3 pin on the
table only if a ≥500 mA module LDO is chosen (HT7333's 250 mA won't run WiFi peaks).

---

## 2. Moderate corrections (before ordering; not all before capture)

### M1 — Buck output capacitance is below the datasheet recommendation

AN_SY8205 explicitly recommends **X5R ceramic ≥ 47 µF** at VOUT and characterises the EC
table at `COUT = 47 µF`. The BOM's 2x22 µF/10 V 0805 parts derate under 6 V DC bias to
roughly 20–30 µF effective. With a servo load stepping 0→2.5 A at frame rate, C-out is
what stands between the control loop and rail sag during the first tens of µs of every
move. **Bump to 2x47 µF/16 V (0805/1206 class) or 22+47 µF.** Pennies. Verify transient
response at bring-up step 30 with a real servo; consider the datasheet's optional ~100 pF
across the upper FB resistor for faster loop response.

### M2 — The 6.00 V tolerance stack pokes past the servo rating

SY8205 Vref is **0.6 V ±1.5 %** (0.591–0.609, EC table); with 1 % divider resistors the
band is 5.85–6.15 V. The SPT is specified 4.8–6.0 V, and the SuperMini's LDO wants a
6 V-class input ceiling. In practice a servo will not care about 150 mV; *formally* the
top of the band is out of spec on both ends. Cleanest: target **5.90 V** (R8 = 10.0 k,
R7 = 88.7 k, 1 %) so the whole band lands at 5.76–6.05 V. Cost: ~1.5 % servo
speed/torque — negligible given §2.3.

### M3 — HT7333 ratings are mis-stated

Genuine Holtek **HT7333 = 12 V max in / 250 mA** (HT73xx series); **HT7333-1 = 30 V /
250 mA**. The doc's "20 V in, 300 mA" matches neither. Functionally harmless (any variant
works from 6.0 V at our ~35 mA), but correct the BOM note and §6.6, and confirm what die
`C19272223` actually is. (The AMS1117-3.3 fallback: 15 V-class input, 800 mA — fine from
6 V; its ~5 mA quiescent is irrelevant here.)

### M4 — The §7.6.5 "fact-check" inverts the truth

The note correcting a third-party summary says: "The G030 has one I²C, two SPI and two
USART ... the claim is wrong." **ST DS12991 Table 2: all STM32G030 packages (J6/F6/K6/C6)
have two I2C, two SPI, two USART.** The third-party's "multiple I2C" was right. Zero design
impact (one encoder bus is all this board needs), but fix the note so the fact-check block
stays trustworthy.

### M5 — USART1 hardware DE on TSSOP-20 exists, but only via one awkward pin

Hardware DE is real and worth using (DEM mode drives the RTS pin with programmable guard
time — §7.4 gotcha 3 is correct advice). But the package pin map forces care: the natural
USART1 pair PA9/PA10 exists on TSSOP-20 **only via SYSCFG remap onto the shared PA11/PA9
and PA12/PA10 pads**, which consumes PA12 — the default `USART1_DE`. The surviving option
(from ST's own package pin DB, as mirrored in stm32duino's G030F6P pin map) is
**USART1 TX=PA9_R / RX=PA10_R / DE=PB3 (AF4)**, with I2C1 on PB8/PB9, TIM3_CH1 on PA6,
USART2 debug on PA2/PA3, and free GPIO PA0/PA1/PA4/PA5 (plus one of the quadruple-bonded
PB0/1/2/PA8 pin) — just enough for ENUM_IN, ENUM_OUT, LED and AS5600 DIR. Several pads on
this package are quadruple-bonded (one pin carries PB3/PB4/PB5/PB6), so **run CubeMX as
§12.5-D says and record the final pinout in the schematic** — but §7.4's "use USART1_DE"
should name PB3 explicitly or it will bounce back at capture. The bit-banged-DE fallback
is already documented and costs nothing.

### M6 — BOOT0 shares PA14/SWCLK on this package — document it

DS12991 §3.5 ("the boot pin is shared with a standard GPIO") plus ST community threads for
G030F6P6 confirm that pin is **PA14/SWCLK**. With default option bytes (`nBOOT_SEL = 1`)
the pin is ignored at reset and nothing needs strapping — the doc's "leave the option-byte
default" is the right answer — but Block D should say *why* no BOOT0 strap appears on the
schematic, and warn: if option bytes are ever changed to honour BOOT0, SWD and boot
selection fight over the same pin.

### M7 — Add a bleed resistor on the RS-485 direction net

`DE`/`RE` tied to one MCU pin floats while the MCU is in reset (power-on, brownout,
programming). A floating DE can glitch the driver onto the bus from every node,
simultaneously, on every boot — and with auto-enumeration pending, boot is exactly when a
quiet line matters most. **One 100 kΩ pull-down, DE net → GND.** Basic part, no setup fee.
(If the GM3085E datasheet turns out to specify an internal pull-down on DE, keep the
external one anyway — it costs a cent.)

### M8 — Inductor margin is thin but compliant

Datasheet rule: Isat > IOUT,max + ΔI/2 ≈ 2.5 + 0.45 ≈ **2.95 A** at stall for our numbers.
The nominated 3.3 A shielded 6.8 µH part passes, barely. At hard short the 5 A bottom-FET
limit plus short-circuit foldback protects the IC; a saturating inductor mostly costs
efficiency. At order time, prefer the same-footprint substitute with Isat ≥ 4 A /
Irms ≥ 3 A if stock permits (the doc's substitution note already allows it). Also record
its DCR: the datasheet suggests <10 mΩ-class parts for the headline efficiencies; cheap
6x6 mm shielded parts run 30–60 mΩ, adding ~0.1–0.2 W at stall — still thermally fine, but
belong in the loss table.

### M9 — J_DBG pin-count inconsistency

§9 defines J_DBG as 5-pin (SWDIO, SWCLK, TX, RX, GND); §12.5 Block D also lands NRST on
it. Decide once: 6-pin with NRST (connect-under-reset of a wedged part — nice on a first
spin) or 5-pin with the note "NRST not required for SWD".

### M10 — Documentation nits

- XH pitch is **2.50 mm**, not 2.54 mm (§9.3.2). The §12.6 footprint names (P2.50mm) are
  correct; the pre-made cables are the same part regardless.
- §6.6's bulk-cap rationale is backwards ("covers microsecond spikes only; ms needs
  farads"): electrolytics are precisely the ms-scale element; the µs-scale belongs to the
  MLCCs. No consequence — C1 is right-sized — but the sentence will confuse the next
  reader.
- Consider C1 (or a duplicate 220 µF) on **+6 V** rather than only on `+12V_LOCAL` (Block A):
  the servo is the load that sags; the input side already has 44 µF MLCC + the TVS. Not
  mandatory — the 500 kHz loop plus ~47 µF C-out mostly covers it.
- §6.45.8 risk 2's margin math is right; also state explicitly that each board's TVS
  clamps only its *local* input, and the pass-through copper is clamped collectively by
  the populated nodes — fine in practice since boards ship assembled.

---

## 3. Verified against primary sources (the spot-check evidence)

| Claim in DESIGN-1 | Source checked | Result |
|---|---|---|
| SY8205FCC: 4.5-30 V in, 5 A cont / 6 A peak, RDS(on) 70/40 mΩ, 500 kHz pseudo-constant, 0.6 V ref ±1.5 %, Tss = Css·0.6 V/10 µA, TSD 160 °C auto-recovery, abs-max PVIN 33 V, θJA 30-36 °C/W | Silergy AN_SY8205 | **exact match** |
| GM3085E: 3-5.5 V, 256 nodes (1/8 unit load), 1 Mbps, SOP-8, fail-safe receiver | GATEMODE datasheet + JLCPCB record C269864 | **confirmed** (JLC says ±15 kV ESD, vendor header says ±8 kV — quote the lower) |
| AO3401A: -30 V, -4.2 A, RDS(on) ≈47 mΩ @ -10 V gate, **VGS ±12 V** → the 10 V gate Zener is genuinely mandatory on a 12 V bus | AOS AO3401A datasheet | **confirmed** |
| SMAJ18A: Vrwm 18 V, Vbr 20.0–22.1 V, Vc 29.2 V @ 13.7 A | Littelfuse-compatible SMAJ tables | **confirmed** |
| STM32G030F6: M0+ 64 MHz, 32/8 KB, 2.0–3.6 V, TSSOP-20, 17 GPIO, 96-bit UID, hardware RS-485 DE (DEM on RTS), ROM bootloader = plain full-duplex UART (no DE control) | ST DS12991 | **confirmed** |
| JST XH: 3 A/contact (AWG22), 250 V, vertical THT headers incl. B6B/B4B | JST XH datasheet + JLC listing | **confirmed** |
| SM-S4303R: 5.1 kg·cm @ 6 V, continuous rotation | Pololu #1248 | **confirmed** |
| §6.1 drop table (30 mΩ/hop; N=10 → 1.09 V total drop, 6.6 A first hop) | re-derived: Σ I·R over hops at 0.66 A/module | **internally consistent** |
| Connector heating (≈0.44 W with 3 pins/rail, 1.31 W single pin at N=10) | re-derived at ~15 mΩ/contact | **consistent** |
| IPC-2221: 6.6 A / 10 °C rise → ~4.1 mm @ 1 oz external | re-derived (k = 0.048, external) | **confirmed** (doc says 4.0 mm / 2.0 mm at 2 oz — both check; the pour makes it moot) |
| §6.35 tapped-bus cells (e.g. N=10, 18 AWG → 0.202 V) | re-derived (2.94 mΩ per 70 mm segment incl. return) | **consistent** |
| Buck min input ≈ 7 V for 6 V out | min off-time 120 ns @ 500 kHz → ≤94 % duty → 6.4 V + switch drops | **confirmed** (~6.7–7 V) |
| Negative-R stability: 1.76 Ω chain vs 29 mΩ wiring at N=10 | re-derived; method and margins correct | **confirmed** |
| SuperMini 5V pin = ME6211-class LDO; USB VBUS tied directly to the 5V pin | board docs / schematic accounts | **confirmed** — drives F3 |
| TSSOP-20 pad sharing incl. PA11/PA9, PA12/PA10 (and multi-bonded PB clusters) | DS12991 §4 + stm32duino G030F6P pin DB | **confirmed** — drives M5/M6 |
| USB-PD default 5 V under 5.1 kΩ CC pulldowns (pHAT §6.7.3 analysis) | USB-C spec behaviour | **confirmed** |

---

## 4. Architecture-level agreement (judgement calls I endorse, not just facts)

- **RS-485 over I2C/UART-ring/CAN** for a parallel, broadcast-capable, fault-tolerant bus;
  single-point fail-safe bias at the host; termination at the two physical ends;
  CRC at the protocol layer. All correct calls.
- **Auto-enumeration is the right addressing scheme for this product** (positional
  semantics, identical boards, free module-count discovery) — *after* F1 is fixed so it
  can actually start.
- **12 V + per-module buck over 6 V direct.** Thermals are genuinely easy (Tj ≈ 59 °C at
  sustained stall recomputes within a few degrees), the hot-plug clamp pairing is properly
  engineered (29.2 V clamp vs 33 V abs-max), and the servo vendor recommending a BEC is a
  legitimate existence proof. T3-before-Gerbers is the right gate for the one real risk.
- **STM32G030F6 over ATtiny1616/PY32/CH32V003** for a solo 10-off build: 32/8 KB against a
  port of working Arduino code, $3 ST-Link, probeable TSSOP. The honest EEPROM-emulation
  discussion and its dissolution via §11.1 are both right.
- **Stateless module contract, host-pushed tables keyed by 96-bit UID** — clean and
  standard; and the correction that the ATtiny has a serial number too is itself true.
- **Cables > board-to-board headers > backplane for v0.1**, given unknown pitch and a WIP
  enclosure; IDC correctly killed by current, not vibes.
- **JLC THT assembly is real** (manual THT lines exist; minimising hand-solder to
  J_PSU/J_ESP is economically right at 5-off as well).
- **Two-cables-per-gap split (6p power / 4p data)** — good instinct: the two most-stocked
  pre-made sizes, and the size difference prevents power-into-data misplugs. (F2 is about
  fitting them, not about choosing them.)
- Bring-up order, gate checks, no-rework sizing posture (§6.0) — sound process throughout.

---

## 5. The three closing lists

### 5.1 AGREED AND VERIFIED

*Architecture & bus*
1. Overall per-module architecture: MCU + private AS5600 bus + on-board 6 V buck + RS-485 pass-through + one point-to-point ENUM wire. (§1, §4.4)
2. RS-485 half-duplex selection and §4.3's practical details (termination at ends only, fail-safe bias once at host, DE/RE tie, 115–250 kbaud ample).
3. Bus-vs-ring failure analysis: a dead module does not break A/B; it does break ENUM downstream — correctly framed as a useful diagnostic. (§4.4)
4. Protocol-level CRC on RS-485 — correct expectation-setting ("clean wire, not reliable message").

*Power*
5. 12 V + per-module buck decision, including the rejection of linear (correct arithmetic), the rejection of 5 V direct on droop budget, and the supply-sourcing argument. (§6.45–6.5)
6. Every SY8205FCC figure quoted in §6.45.4 — verified against the Silergy datasheet.
7. §6.45.5 thermal table — re-derived; claimed junction temps check within a few °C.
8. Hot-plug ring risk, 30 V part selection over 16/18 V parts, SMAJ18A pairing and margin math. (§6.45.8 #2)
9. Negative-incremental-resistance stability check — method and conclusion. (§6.45.8 #4)
10. Daisy-chain drop table arithmetic and first-hop currents (N=10 → 1.09 V, 6.6 A). (§6.1)
11. 3-pins-per-rail connector sizing and connector-heating figures. (§6.1)
12. "Feed both ends" upgrade path; tapped bus documented as the >20-module escape hatch. (§6.1–6.2)
13. P-FET ideal diode beats Schottky at 0.66 A; AO3401A ratings; the 10 V gate Zener being mandatory at 12 V; source→chain / drain→local orientation; Q1/F1 in the local branch only. (§6.6, §6.7.4, §10, §12.5-A)

*MCU & firmware*
14. Servo PWM direct from a 16-bit timer; the resolution math (0.0625 µs/step; 48 048 ticks @ 333 Hz). (§7.4)
15. STM32G030F6P6 selection and the toolchain rationale; flash/RAM headroom argument; $3 programmer economics. (§7)
16. Stateless module + UID-keyed host-owned tables; the consequence that no EEPROM emulation is needed. (§11.1)
17. ST-Link on J_DBG as v0.1's update path; STM32 ROM bootloader cannot drive DE — correct. (§11.2)

*Connectors & manufacturing*
18. JST XH family: 3 A/contact, pre-made 22 AWG cables, keying; IDC ribbon rejected on current. (§9.3)
19. JLC THT assembly exists; the J_PSU/J_ESP hand-solder split is right (and §9.2's three reasons hold).
20. Basic/Extended part strategy; $3/unique-Extended fee model; JLC BOM/CPL schemas; rotation-check warning in §12.8.

*Layout & process*
21. Trace-width table vs IPC-2221 — recomputed, matches; pours for chain nets and GND.
22. JLC 2-layer rules chosen (0.2 mm track, 0.3/0.6 via, 0.3 mm edge) — conservative and right.
23. §12.1 test queue logic: T1/T1b closed on bench evidence (accepted), T2/T3 gating, and the correct non-requirement of two simultaneous modules.
24. §12.9 bring-up order; §12.3 gate list; footprint names in §12.6 (present in KiCad libs).
25. The risk register's top risk (buck noise ↔ AS5600) is the right one, with the right mitigations.
26. The pHAT autopsy (no regulator; PD defaults to 5.1 V; never feed it 12 V) — PD mechanics independently confirmed. (§6.7)
27. SM-S4303R torque figure and the "size for SPT, both fit" posture. (§2.2)

### 5.2 KNOWN WRONG

| # | Severity | Item | Fix |
|---|---|---|---|
| W1 | **Critical** | Module 1's `ENUM_IN` has no driver: `J_ESP` lacks ENUM; `J_DAT_IN.4` is NC on the head board; §5 step 2 can never run. | `J_ESP` → 1x5 with `ENUM_HOST` (recommended) and update §5/§9.1/§12.5-F/§1 diagram. |
| W2 | **Critical (layout)** | 6p+4p XH = 29.8 mm bodies (~32 mm with plugs) cannot fit the 35 mm edge (29 mm after rail keep-out; 24.6 mm behind corner holes). Edge/orientation statements in M5, §7.5.2, §9.3.3, §12.7 contradict. | Settle orientation against enclosure CAD; likely grow connector edges to ≥40 mm or split data connectors to the top edge; re-derive §9.3.4 cable math afterward. |
| W3 | **Critical (docs)** | §9.1: "5V accepts 5-12 V" false; "12 V works but hot" false (destroys LDO); "USB alongside" unsafe (VBUS tied to 5V pin). | Rewrite §9.1: window ≈3.3–6.0 V, never 12 V, never USB+J_ESP together; verify the fitted regulator; adopt W5. |
| W4 | Moderate | Buck C-out 2x22 µF derates below the datasheet's ≥47 µF recommendation, feeding the board's most transient load. | 2x47 µF/16 V (or 22+47 µF); verify at bring-up; optional 100 pF over R7. |
| W5 | Moderate | 6.00 V nominal stacks to 6.15 V worst case — past the servo's 6.0 V rating and the ESP LDO's comfort ceiling. | Target 5.90 V (R7 = 88.7 k / R8 = 10.0 k, 1 %). |
| W6 | Moderate | §7.4's "use USART1_DE" is unnamed; default DE (PA12) collides with the PA9/PA10 remap pads. | Named pin-out (USART1 PA9_R/PA10_R, DE=PB3; I2C1 PB8/PB9; TIM3_CH1 PA6; USART2 PA2/PA3); validate in CubeMX FIRST in Phase 2. |
| W7 | Minor | §7.6.5 correction inverted: G030 has 2x I2C, 2x SPI, 2x USART (DS12991 Table 2). | Fix the note. |
| W8 | Minor | BOOT0 = PA14 = SWCLK on TSSOP-20, undocumented in Block D. | State it; forbid strapping PA14; keep default option bytes. |
| W9 | Minor | DE/RE net floats during every node's reset. | 100 kΩ pull-down on the DE net. |
| W10 | Minor-mod | Inductor Isat 3.3 A vs ~2.95 A required at stall; DCR unquoted. | Prefer Isat ≥4 A / Irms ≥3 A substitute; record DCR in the loss table. |
| W11 | Minor | J_DBG 5-pin (§9) vs NRST pad (Block D) inconsistency. | Decide 5 or 6 pins; document once. |
| W12 | Minor | HT7333 quoted as "20 V in, 300 mA" — genuinely 12 V/250 mA (30 V/250 mA for HT7333-1). | Correct BOM note; confirm C19272223's die. |
| W13 | Trivial | "JST-XH 2.54 mm" — XH is 2.50 mm. | Fix wording (footprints already right). |
| W14 | Trivial | §6.6 bulk-cap rationale inverted (electrolytics = ms-scale, MLCC = µs-scale); C1 lives on 12 V while the servo is the sagging load. | Fix wording; consider duplicating bulk on +6 V. |
| W15 | Minor | GM3085E ESD ±15 kV (JLC) vs ±8 kV (vendor). | Quote ±8 kV. |
| W16 | Bookkeeping | Host-side RS-485 parts (transceiver, bias pair, 120 Ω) are owned by no BOM/schematic anywhere in the plan. | Add a host-side section or companion doc. |

### 5.3 UNSURE / UNVERIFIED (with when to resolve)

1. **`C168072` inductor record** — could not retrieve; confirm shielding/Isat/Irms/DCR/footprint and stock at Phase 1 (doc already flags its 810-unit stock).
2. **`C19272223` identity** — which HT7333-class die it is (12 V vs 30 V input); harmless from 6 V, confirm at BOM lock.
3. **ams' AS5600 EMC wording** ("Class B near switching regulators", 100 nF + 10 µF at VDD) — language unconfirmed; the mitigation specified is correct practice regardless; **T3 remains the empirical gate before Gerbers**.
4. **SPT5525LV-360 vendor currents** (50 mA / 1.2 A / 2.5 A stall) — vendor-only; run T2 before buying cable/PSU and locking the polyfuse value; the board already absorbs any error.
5. **JLC stock/price snapshot** of 2026-08-23 (§7.6.2, §10) — re-verify at order time; Extended/Basic reclassification can move economics.
6. **kicad-mcp tool inventory against KiCad 10.0.5** — several distinct kicad-mcp servers exist (9- and 10-targeted); names like `download_jlcpcb_database`, `add_gnd_stitching_vias`, `check_placement_clearance` are plausible but verify against the installed server before executing §12 literally.
7. **Real mated contact resistance over the connectors' life** — 30 mΩ/hop is a fair planning figure (JST initial/environmental specs back ~10–20 mΩ per mated pair); fine at N≤13, do not extrapolate to 40+ without measurement.
8. **Servo-pin heating at stall** — 2.5 A through one 2.54 mm contact (3 A class) is standard practice and polyfuse-backed; no bench data exists yet.
9. **Encoder-cable EMI in the physical enclosure** — schematic mitigations are right; only T3 + first-board AGC comparison (bring-up step 33, expect ≈128 at 3.3 V) settles it.
10. **Rail depth vs the 3 mm keep-out (§13 Q1) and final module pitch** — enclosure CAD; feeds W2's resolution and cable lengths, not the circuit.
11. **HSI16 clock accuracy at temperature extremes for 115.2 kbaud** — ±1 % class is comfortable; if comms ever suspect, drop baud before adding a crystal.
12. **JLC THT assembly pricing at 5-off vs hand-fitting** — verify at quote; §9.2's split is right either way.
13. **Bulk electrolytic height vs slot clearance** (envelope is 2-D; ⌀8–10 mm cans are ~10 mm tall — XH plugs are taller, so likely fine, but confirm in the enclosure drawing).
14. **§6.2 tapped-bus ceiling table** — spot-checked, not cell-by-cell re-derived; the method is standard and the checked cells matched.

---

## 6. Recommended action order

1. **Fix W1/F1 on paper now** (J_ESP → 1x5 + `ENUM_HOST`) — touches §5, §9.1, §12.5-F, §1.
2. **Resolve W2/F2 with the enclosure open in CAD** — choose edges/orientation, then re-run cable arithmetic with real XH dimensions (17.4/12.4 mm bodies).
3. **Rewrite §9.1** per W3; adopt 5.90 V (W5) in the same edit.
4. **Fold W4 (C-out), W9 (DE pull-down), W11 (J_DBG), W6 (named pins) into the BOM/Blocks** — all one-line changes.
5. Run CubeMX against the named pins as the **first act of Phase 2**, not as a side quest (M5/M6).
6. Keep the gates exactly as written: **T3 before Gerbers, T2 before buying cable/PSU, rotation check in JLC's preview before paying.**

*Bottom line: this plan is materially better than most first PCBs. The buck selection and
power-chain analysis are careful and mostly exactly right. Fix the three F-items — one
missing wire, one edge that cannot fit the chosen parts, one power claim that will brick
an ESP32 — and v0.1 will answer the architecture questions it sets out to answer.*

---

## Addendum 2026-08-23 — layout mockup review (temp/docs/pcb-v01-layout-mockup.html)

Mockup geometry decoded at 17 units/mm (850x595 viewBox = 50x35 mm) and checked
numerically. Rail keep-outs are exactly 3.0 mm; mounting holes are exactly dia 2.2 mm at
3.0 mm inset with 4.4 mm keep-outs (§7.5.1 as drawn, machine-consistent).

### What it changes: F2 is largely resolved — adopt the mockup's arrangement

The mockup rotates the four chain connectors 90 degrees, so each connector's long axis
runs along the board's 35 mm axis and the IN/OUT pairs **march inward** instead of lining
up along the 35 mm edge: `J_PWR_IN` (inset 4.5 mm from the left edge) then `J_DAT_IN`
beside it, IN pair consuming x = 4.5..20.3 mm of the 50 mm axis; OUT pair mirrored on the
right. Verified clearances:

- Inset 4.5 mm vs the 3 mm rail keep-out: clears by 1.5 mm (before plug overhang).
- All four corner-hole keep-outs: no overlap with any connector (all connectors clear the
  keep-out circles in y; J_ESP's is the tightest — see below).
- Pin-1 dots are top-left on all four chain connectors, satisfying §9.3.3's
  same-rotational-orientation rule with straight 1:1 female-female cables.
- Buck sits bottom-centre-right, encoder top-left: ~30 mm separation. EMI intent
  (§12.7 step 15) is met in practice.

**So the "two XH headers cannot fit on a 35 mm edge" finding (W2/F2) no longer blocks
layout** — the rotated, marching-inward placement is the fix. What remains is making the
*text* say so:

1. §7.5.2/§12.7 should adopt this arrangement explicitly ("chain connectors on the left
   and right, rotated, marching inward, inset ~5 mm") rather than "inset 6 mm" at the
   edge.
2. §9.3.3's edge-fit arithmetic (15/10 mm bodies against a 29 mm edge budget) is obsolete
   — delete it or replace with the rotated scheme.
3. M5's "keep-out along both long edges" is textually wrong for this orientation: the
   rails grip the 35 mm (short) edges when the 50 mm axis runs along the module row. Fix
   one version everywhere.
4. Re-derive §9.3.4 cable length with the rotated geometry: at 70 mm pitch the wire path
   is ~70 mm + up-and-over; the 15 cm pre-made cable remains comfortably correct.

### One re-check once the real footprint is in CAD

The mockup draws the XH bodies at 15x5.8 / 10x5.8 mm; the real B6B/B4B-XH-A envelopes are
17.4x6.15 / 12.4x6.15 mm. Rotated, the long axis points along y and still clears the
corner-hole keep-outs comfortably; but in x the effective inset shrinks to ~4.1 mm and the
mating plug's ~1 mm overhang leaves ~0 mm of slack against the 3 mm rail zone. **Bump the
inset to 5.0 mm in Phase 4** — that is the only dimension the mockup is genuinely
optimistic about.

### What it does NOT change

- **F1 stands:** J_ESP is drawn as 10.2 mm = 1x4. Still no ENUM_HOST. The mockup is
  faithful to the doc and inherits the gap.
- **F3 stands:** electrical, not geometric.
- W1/W3–W16 and the §5.3 unsure list are unaffected.

### New mockup-specific notes (minor)

1. **C1 silently downsized:** the figure uses 100-220 µF in a 5x5.4 mm SMD envelope;
   §6.6/§10 say 470-1000 µF. Pick deliberately (a 470 µF V-chip still fits that spot) and
   reconcile doc vs figure — see W14 for placement-on-6V consideration.
2. **"Longest separation the board can offer" is overstated:** ~30 mm actual
   (encoder-connector to inductor) vs ~61 mm true diagonal. Electrically fine; fix the
   caption. If free, cornering the buck harder into the bottom-right buys ~10 mm more.
3. **J_ENC sits 1.2 mm from the top edge;** plug shroud overhang ~1 mm leaves ~0.2 mm to
   the outline. Acceptable given the seat-first-plug-second assembly order, but nudge to
   >=1.5 mm if the CAD allows.
4. **J_PSU on the bottom edge:** a 5.08 mm screw terminal takes its wire in horizontally —
   the one exception to "all cables exit upward". Acceptable on the head board (or use
   direct-soldered wire per §9.2); note it in §12.7 so placement guidance stays truthful.
5. **"Turned end-for-end without rewiring" overreaches:** flipping a board 180 degrees
   in-plane puts pin 1 at its bottom on the flipped module, so a straight 1:1 cable would
   swap 12 V/GND into it. That module's Q1 blocks it (the chain passes through unharmed),
   but the flipped module is dead until re-plugged correctly. Safe by design; soften the
   caption.

### Positive confirmations from the drawing

- Protection chain (Q1/DZ1/D2/F1) sits between PWR IN and the buck, matching Block A's
  local-branch topology.
- C7/C8 adjacent to U4 with L1 beside it — the hot loop can be kept tight as placed.
- C11a/C11b are at J_ENC, where §6.45.8 risk 1 wants them.
- 39 % utilisation / 684 mm² is plausible with real envelopes; the pass-through pour
  (4 mm of 1 oz) will fit the centre band around the logic ICs on a 2-layer board.
