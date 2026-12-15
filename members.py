"""Group members. Every output prints STAMP (required by the brief)."""
from oel_instance import stamp

MEMBERS = [
    ("Syed Muhammad Ali Jawwad", "510557"),
    ("Muhammad Aashir Aslam", "506616"),
    ("Ameer Usman", "509042"),
]

CMS_IDS = [cms for _, cms in MEMBERS]
STAMP = stamp(MEMBERS)
