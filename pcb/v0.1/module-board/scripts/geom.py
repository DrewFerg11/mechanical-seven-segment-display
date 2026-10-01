"""Board geometry shared by every board script.

The layout coordinates in placement.py / routes.py / zones.py / silk.py were first drawn for
the 50 x 40 board.  Revision 4b grows the board to 50 x 45 by inserting DY mm between the top
connector strip (y <= TOP_STRIP, unchanged) and everything below it (shifted down by DY).
Y() applies that shift; write coordinates in the original 40 mm frame and wrap them in Y().
"""
W, H = 50.0, 45.0
DY = 5.0                 # extra height, inserted below the top strip
TOP_STRIP = 7.45         # y at or above this stays put (J_ENC, J_DBG, J_SERVO, region A)
HOLES = [(3.0, 3.0), (W - 3.0, 3.0), (3.0, H - 3.0), (W - 3.0, H - 3.0)]


def Y(y):
    return y + DY if y > TOP_STRIP else y


def P(x, y):
    return (x, Y(y))
