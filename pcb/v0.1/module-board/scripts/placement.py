# Placement table, exec'd by gen_board.py.  place(ref, x, y, rot, side, anchor)
#
# Floorplan (drawn in the 50 x 40 frame; geom.Y() inserts 5 mm below the top strip -> 50 x 45):
#   * J1 (CHAIN_IN) left edge, J2 (CHAIN_OUT) right edge, same rotation, pin 1 (+12V) at the
#     bottom (y 25.42), pin 5 (ENUM) at the top (y 9.58).
#   * top strip (y < 7): J_ENC top-left (quiet corner), J_DBG + J_SERVO top-right.
#   * logic zone (y 7..24): J_ESP beside J1, MCU, RS-485, LDO, termination.
#   * B.Cu +12V_CHAIN band along the pin-1 row (y 23.9..27.2) -- see zones.py.
#   * power zone (y > 27.5): J_PSU bottom-left (wire entry facing the bottom edge),
#     protection, buck bottom-right -- diagonally opposite J_ENC (DESIGN-3 s6.7).

# ---- top strip -----------------------------------------------------------------------------
place("J6", 18.6, 4.1, 180, anchor="1")          # J_ENC, pin 1 (3V3) on the right
place("C11", 22.45, 1.8, 90)                     # C11a 100n at J_ENC
place("C18", 22.45, 5.2, 90)                     # C11b 10u at J_ENC
place("FB1", 24.1, 1.8, 270)                     # ENC_3V3 top, +3V3 bottom
place("R1", 24.1, 5.2, 270)                      # DNP I2C pull-ups (T5); ENC_3V3 top
place("R2", 25.75, 5.2, 270)


place("J7", 30.1, 1.95, 90, anchor="1")          # J_DBG, pads run +x
place("J5", 30.1, 5.6, 90, anchor="1")           # J_SERVO  GND / +6V / SIG
place("R10", 38.7, 5.45, 0)                      # servo series R, beside J5.3
place("R11", 35.7, 9.6, 0)                       # ENUM_OUT series R, straight run to J2.5

# ---- the 5 mm gap below the top strip (revision 4b, absolute 45 mm coordinates) ----------
place_abs("R4", 38.5, 10.0, 0)                   # LED series R: LED left, LED_A right
place_abs("D1", 41.6, 10.0, 180)                 # status LED above J2: anode left, cathode right

# ---- logic zone ------------------------------------------------------------------------------
place("J4", 14.5, 19.46, 180, anchor="1")        # J_ESP; pad 5 (ENUM_HOST) at top beside J1.5
place("C2", 17.11, 14.5, 270)                   # U1 VDD: +3V3 top (pin 4), GND bottom (pin 5)
place_abs("C3", 20.0, 11.8, 0)                  # NRST cap, in the gap above U1 (GND left, NRST right)
place("U1", 21.8, 15.2, 0)
place("R12", 19.3, 9.6, 0)                       # ENUM_IN series
place("R6", 22.5, 9.6, 0)                        # ENUM_IN pull-down
place("U2", 29.9, 15.2, 0)
place("R9", 28.0, 10.9, 0)                       # DE pull-down
place("C4", 32.4, 10.9, 180)                    # U2 VCC: +3V3 right, GND left
place("JP1", 35.5, 16.08, 180, anchor="1")       # TERM; pad 2 (B) up, pad 1 (TERM_B) down
place("R3", 35.5, 18.9, 0)                       # 120R, A <-> TERM_B
place("U3", 21.3, 21.9, 0)                       # LDO
place("C12", 24.9, 21.9, 90)
place("C13", 14.6, 22.8, 90)
place("C6", 14.6, 25.9, 270)
place("D3", 17.1, 23.7, 270)                     # +6V -> ESP_5V, K at top toward J4.1
place("C1", 31.4, 23.3, 180)                     # 220u bulk on +6V, + pad on the right

# ---- power zone ------------------------------------------------------------------------------
# flow, left to right:  J3.1 / band -> F1 -> Q1 -> D2 (TVS) -> C7 -> U4 PVIN ... LX -> L1 -> C9/C10
place("J3", 8.3, 34.8, 0, anchor="1")            # J_PSU: pad 1 (+12V) on the band tab
place("F1", 18.35, 30.5, 270)                    # pad 1 up, into the band via
place("Q1", 18.35, 35.5, 90)                     # D top (from F1.2), S right-bottom, G left-bottom
place("DZ1", 18.75, 38.75, 180)                  # K right -> S, A left -> G
place("D2", 22.2, 31.9, 90)                      # TVS shunt: K bottom (+12V_LOCAL), A top (GND)
place("C17", 24.8, 26.4, 0)                      # FF cap: +6V left, FB right
place("R7", 24.8, 29.5, 270)                     # FB top resistor: +6V top, FB bottom
place("R8", 26.6, 28.7, 90)                      # FB bottom resistor: FB bottom, GND top
place("C16", 24.8, 32.6, 270)                    # SY8205 VCC: VCC top, GND bottom
place("R5", 22.7, 39.2, 0)                       # Q1 gate pull-down
place("U4", 29.5, 33.0, 180)                     # left col FB,VCC,PVIN,PVIN; right col SS,EN,LX,BS
place("C7", 28.5, 37.9, 0)                       # Cin: + under PVIN, GND under the exposed pad
place("C8", 30.0, 28.6, 180)                     # second Cin above U4; + on the right feeds EN
place("C15", 34.5, 31.2, 270)                    # SS: SS top, GND bottom
place("C14", 34.5, 34.3, 90)                     # bootstrap: BS bottom, LX top
place("L1", 39.3, 32.9, 0)                       # LX left, +6V right
place("C9", 44.05, 32.9, 90)                     # +6V bottom (toward L1.2), GND top
place("C10", 40.0, 38.4, 180)                    # +6V right (under L1.2), GND left

# ---- test points on the bottom side (bare pads, nothing to assemble) --------------------------
place("TP1", 23.0, 36.3, 0, "B")                 # +12V_LOCAL (via on the trunk)
place("TP2", 44.0, 28.9, 0, "B")                 # +6V (via on the trunk)
place("TP3", 18.15, 23.0, 0, "B")                # +3V3 (via on the backbone)
place("TP4", 38.0, 19.8, 0, "B")                 # A (on the B.Cu A riser)
place("TP5", 37.5, 13.54, 0, "B")                # B (on the B.Cu JP1 -> J2.4 run, clear of J2 labels)
place("TP6", 27.0, 19.0, 0, "B")                 # SERVO_PWM
