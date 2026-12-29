"""Project settings and transparent sponsor-research scoring weights."""

API_BASE_URL = "https://clinicaltrials.gov/api/v2"
STUDIES_ENDPOINT = f"{API_BASE_URL}/studies"
VERSION_ENDPOINT = f"{API_BASE_URL}/version"

CONDITION_QUERY = "ulcerative colitis"
PHASE_FILTER_QUERY = "AREA[Phase]PHASE2"
PAGE_SIZE = 1000
REQUEST_TIMEOUT_SECONDS = 60
MAX_RETRIES = 5
RECENT_REGISTRY_UPDATE_DAYS = 730

ACTIVE_STATUSES = {
    "RECRUITING",
    "ENROLLING_BY_INVITATION",
    "ACTIVE_NOT_RECRUITING",
}
OTHER_ACTIVE_STATUSES = ACTIVE_STATUSES - {"RECRUITING"}
# Upcoming (not yet started) studies are reported separately rather than counted as active or weighted arbitrarily.
UPCOMING_STATUSES = {"NOT_YET_RECRUITING"}

# Transparent desk-research prioritisation heuristic, not a purchase-probability model.
# Recruiting and other-active counts are mutually exclusive so active trials are not double-counted.
# Sponsor class is used to segment the industry-only view rather than awarding flat bonus points.
WEIGHTS = {
    "trial_volume": 30.0,
    "recruiting_pipeline": 35.0,
    "other_active_pipeline": 25.0,
    "recent_registry_update": 10.0,
}

SCORE_CAPS = {
    "trial_volume_trials": 10,
    "recruiting_pipeline_trials": 4,
    "other_active_pipeline_trials": 4,
    "recent_registry_update_trials": 5,
}

assert abs(sum(WEIGHTS.values()) - 100.0) < 1e-9, "Ranking weights must sum to 100."
