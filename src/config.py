"""Project settings and transparent sponsor-priority scoring weights."""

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
    "NOT_YET_RECRUITING",
    "ENROLLING_BY_INVITATION",
    "ACTIVE_NOT_RECRUITING",
}

# A 100-point prioritisation heuristic, not a purchase-probability model.
WEIGHTS = {
    "trial_volume": 40.0,
    "active_pipeline": 25.0,
    "recent_registry_update": 20.0,
    "commercial_relevance": 15.0,
}

assert abs(sum(WEIGHTS.values()) - 100.0) < 1e-9, "Ranking weights must sum to 100."
