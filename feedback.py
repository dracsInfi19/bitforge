"""Feedback submission: validation and storage.

Entries are inserted into the Supabase table `feedback` (see setup/feedback.sql) using an insert-only policy, so the key used by
the app cannot read anything back. Settings (environment variable or Streamlit secret):
    SUPABASE_URL        project URL, for example https://xxxx.supabase.co
    SUPABASE_ANON_KEY   publishable (anon) key
Without them the app keeps the entry for the current session only."""
import requests

import config

CATEGORIES = ["General", "Bug report", "Feature request", "Accuracy of results", "Interface"]
MAX_LEN = 2000
MAX_PER_SESSION = 5
TIMEOUT_S = 8


def validate(rating, category, message):
    """Return (ok, error_message)."""
    message = (message or "").strip()
    if category not in CATEGORIES:
        return False, "Choose a topic."
    if rating is not None and rating not in (1, 2, 3, 4, 5):
        return False, "The rating must be between 1 and 5."
    if not rating and not message:
        return False, "Add a rating or a comment."
    if len(message) > MAX_LEN:
        return False, f"Comments are limited to {MAX_LEN} characters."
    return True, ""


def configured():
    return bool(config.get("SUPABASE_URL") and config.get("SUPABASE_ANON_KEY"))


def _headers(key):
    # new-style publishable keys go in the apikey header only; legacy JWT keys also need the Authorization header
    h = {"apikey": key, "Content-Type": "application/json", "Prefer": "return=minimal"}
    if key.startswith("eyJ"):
        h["Authorization"] = "Bearer " + key
    return h


def submit(entry, user):
    """Store one entry. Returns (status, message) with status 'saved', 'local' or 'error'."""
    row = {
        "name": (user.get("name") or "")[:120], "email": (user.get("email") or "")[:200], "role": (user.get("role") or "")[:40],
        "category": entry["category"], "rating": entry.get("rating") or None,
        "message": (entry.get("message") or "").strip()[:MAX_LEN], "page": (entry.get("page") or "")[:40],
    }
    if not configured():
        return "local", "Kept for this session only: feedback storage is not configured."
    url = config.get("SUPABASE_URL").rstrip("/") + "/rest/v1/feedback"
    try:
        r = requests.post(url, headers=_headers(config.get("SUPABASE_ANON_KEY")), json=row, timeout=TIMEOUT_S)
    except requests.RequestException:
        return "error", "The feedback service could not be reached. Try again in a moment."
    if r.status_code in (200, 201, 204):
        return "saved", "Thank you. Your feedback was sent."
    return "error", f"The feedback service returned an error (HTTP {r.status_code})."
