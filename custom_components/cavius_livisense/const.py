"""Constants for Cavius LiviSense."""
from datetime import timedelta

DOMAIN = "cavius_livisense"
PLATFORMS = ("binary_sensor", "sensor")
UPDATE_INTERVAL = timedelta(minutes=5)
# The health request appears to make the cloud refresh its record, so ask rarely.
HEALTH_INTERVAL = timedelta(minutes=30)

# Confirmed LiviSense API model identifiers.
FIRE_DETECTOR_MODELS = ("SMOKECAVIUS", "SMOKECAVIUS_BLACK", "MAINSSMOKECAVIUS", "HEATCAVIUS")
SUPPORTED_MODELS = FIRE_DETECTOR_MODELS + ("REMOTECAVIUS",)

# Fire drill lifecycle event codes and the states they establish.
DRILL_STATES = {9811: "planned", 1119: "active", 3119: "ended", 9812: "cancelled"}

# Values of a device's `state.warning`, from the `device.warning.*` keys in the
# cloud's own label catalogue. Only null has been captured for signalLost,
# testFailed and notTested. Null means the cloud has no warning.
WARNINGS = {
    None: "ok",
    "lowBattery": "low_battery",
    "signalLost": "signal_lost",
    "testFailed": "test_failed",
    "notTested": "not_tested",
}
