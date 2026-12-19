#!/usr/bin/env python3
"""Simulateur de terminal Linux pour l'examen de labo (AlmaLinux).

Lancement :  python3 simulateur.py        (option : --no-color)
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

if sys.version_info < (3, 8):
    sys.exit("Python 3.8 ou plus récent est nécessaire.")

from sim.app import main  # noqa: E402

if __name__ == "__main__":
    main()
