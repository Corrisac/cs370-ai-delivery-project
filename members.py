"""Group members. Every output prints STAMP (required by the brief).

TODO before submission: replace the placeholder names with real full names,
then rerun `python run_all.py` so every table and figure carries them.
"""
from oel_instance import stamp

MEMBERS = [
    ("Member A", "510557"),
    ("Member B", "506616"),
    ("Member C", "509042"),
]

CMS_IDS = [cms for _, cms in MEMBERS]
STAMP = stamp(MEMBERS)
