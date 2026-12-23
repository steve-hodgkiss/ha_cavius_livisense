"""Constants for Cavius LiviSense."""
from datetime import timedelta

DOMAIN = "cavius_livisense"
PLATFORMS = ("binary_sensor", "sensor")
UPDATE_INTERVAL = timedelta(minutes=5)

# Confirmed LiviSense API model identifiers.
FIRE_DETECTOR_MODELS = ("SMOKECAVIUS", "SMOKECAVIUS_BLACK", "MAINSSMOKECAVIUS", "HEATCAVIUS")
SUPPORTED_MODELS = FIRE_DETECTOR_MODELS + ("REMOTECAVIUS",)

# Fire drill lifecycle event codes and the states they establish.
DRILL_STATES = {9811: "planned", 1119: "active", 3119: "ended", 9812: "cancelled"}
