"""Refill all zones and save.   "C:/Program Files/KiCad/10.0/bin/python.exe" fill.py"""
import os, pcbnew
PCB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "m7sd-module-v0.1.kicad_pcb")
b = pcbnew.LoadBoard(PCB)
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
pcbnew.SaveBoard(PCB, b)
print("filled", b.Zones().size() if hasattr(b.Zones(), "size") else len(b.Zones()), "zones")
