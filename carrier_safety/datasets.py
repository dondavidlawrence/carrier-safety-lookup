"""FMCSA open datasets used by this tool, and the code tables needed to read them.

All four datasets are published by FMCSA on the U.S. DOT Open Data Portal
(data.transportation.gov) and listed on FMCSA's Open Data Program page:
https://www.fmcsa.dot.gov/registration/fmcsa-data-dissemination-program
"""
from __future__ import annotations

BASE_URL = "https://data.transportation.gov/resource/{dataset}.json"

CENSUS = "az4n-8mr2"        # Company Census File (one row per USDOT number), updated daily
INSPECTIONS = "fx4q-ay7w"   # Vehicle Inspection File (one row per roadside inspection), updated daily
CRASHES = "aayw-vxb3"       # Crash File (one row per reported crash), updated daily
OOS_ORDERS = "p2mt-9ige"    # New Entrant out-of-service orders

DATASET_NAMES = {
    CENSUS: "Company Census File",
    INSPECTIONS: "Vehicle Inspection File",
    CRASHES: "Crash File",
    OOS_ORDERS: "Out of Service Orders (New Entrant program)",
}

# National average out-of-service rates shown on FMCSA's SAFER Company Snapshot
# (as displayed on snapshots current as of November 8, 2026). FMCSA updates these
# occasionally; pass --vehicle-avg / --driver-avg / --hazmat-avg to override.
NATIONAL_AVG_OOS = {"vehicle": 22.26, "driver": 6.67, "hazmat": 4.44}
NATIONAL_AVG_SOURCE = "FMCSA SAFER Company Snapshot, national averages as shown November 8, 2026"

# Inspection levels (CVSA). SAFER counts a vehicle inspection for levels 1, 2, 5, 6
# and a driver inspection for levels 1, 2, 3, 6.
INSPECTION_LEVELS = {
    "1": "Full (North American Standard)",
    "2": "Walk-around",
    "3": "Driver/credential only",
    "4": "Special study",
    "5": "Vehicle only",
    "6": "Radioactive materials",
    "7": "Jurisdictional mandated",
    "8": "Electronic",
}
VEHICLE_LEVELS = {"1", "2", "5", "6"}
DRIVER_LEVELS = {"1", "2", "3", "6"}

STATUS = {"A": "Active", "I": "Inactive", "P": "Pending"}
OPERATION = {"A": "Interstate", "B": "Intrastate hazmat", "C": "Intrastate non-hazmat"}
SAFETY_RATING = {"S": "Satisfactory", "C": "Conditional", "U": "Unsatisfactory"}
REVIEW_TYPE = {
    "C": "Compliance review",
    "N": "Non-ratable review",
    "R": "Rating review",
    "S": "Safety audit",
    "U": "Unknown",
}
