"""Fixed lists used across the app. Change them here and everything updates."""

CATEGORIES = ["Pothole", "Garbage", "Damaged Road", "Streetlight Problem", "Water Issue", "Other"]

STATUSES = ["Reported", "Verified", "Assigned", "In Progress", "Resolved", "Rejected"]

# Which statuses an admin may move an issue to, from its current status
TRANSITIONS = {
    "Reported":    ["Verified", "Rejected"],
    "Verified":    ["Assigned", "Rejected"],
    "Assigned":    ["In Progress", "Resolved"],
    "In Progress": ["Resolved"],
    "Resolved":    [],
    "Rejected":    [],
}

DEPARTMENTS = [
    "Roads & Highways Department",
    "Sanitation Department",
    "Electricity Department",
    "Water Supply Department",
    "General Administration",
]

# Suggested department for each category (pre-selected in the admin form)
CATEGORY_DEPT = {
    "Pothole": "Roads & Highways Department",
    "Damaged Road": "Roads & Highways Department",
    "Garbage": "Sanitation Department",
    "Streetlight Problem": "Electricity Department",
    "Water Issue": "Water Supply Department",
    "Other": "General Administration",
}

SUGGESTION_TOPICS = ["Roads", "Sanitation & Garbage", "Water Supply", "Street Lighting",
                     "Parks & Public Spaces", "Other"]

ALLOWED_IMAGE_TYPES = {
    "jpg": [b"\xff\xd8\xff"],
    "jpeg": [b"\xff\xd8\xff"],
    "png": [b"\x89PNG"],
    "gif": [b"GIF87a", b"GIF89a"],
    "webp": [b"RIFF"],
}
