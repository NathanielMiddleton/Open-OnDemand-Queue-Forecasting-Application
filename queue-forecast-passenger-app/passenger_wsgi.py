"""
Open OnDemand entry point. Passenger (inside the per-user NGINX) imports `application`
from this file and runs it as the logged-in user, so every scontrol call and every
"my jobs" filter uses that user's identity. Nothing listens on a port.

Site settings live here; after changing anything run:  touch tmp/restart.txt
"""
import os
import sys

APP_ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(APP_ROOT, "lib"))

# --- site settings -------------------------------------------------------------
# Where scontrol lives. The PUN's PATH is minimal; set this explicitly if the app
# reports "scontrol not found". Leave unset to search PATH and common locations.
# os.environ.setdefault("QFORECAST_SCONTROL", "/usr/bin/scontrol")

# Make the usual Slurm locations visible even if the PUN environment is bare.
os.environ["PATH"] = ":".join(p for p in ["/usr/bin", "/bin", "/usr/local/bin", "/opt/slurm/bin",
                                          os.environ.get("PATH", "")] if p)

# Seconds between re-reads of scontrol per app process (each user has their own process).
os.environ.setdefault("QFORECAST_TTL", "30")

# Set to "1" to serve a synthetic cluster instead of Slurm (for trying the UI on a dev box).
# os.environ["QFORECAST_DEMO"] = "1"
# --------------------------------------------------------------------------------

from qforecast_web import application  # noqa: E402  (the WSGI callable Passenger looks for)
