from datetime import date

import pytest


@pytest.fixture
def make_study():
    def _make_study(
        nct_id="NCT00000001",
        conditions=None,
        phases=None,
        sponsor="Example Pharma",
        sponsor_class="INDUSTRY",
        status="RECRUITING",
        update=None,
        title="Synthetic study",
    ):
        if conditions is None:
            conditions = ["Ulcerative Colitis"]
        if phases is None:
            phases = ["PHASE2"]
        if update is None:
            update = date.today().isoformat()
        status_module = {
            "overallStatus": status,
            "studyStartDateStruct": {"date": "2024-01-01"},
            "primaryCompletionDateStruct": {"date": "2025-01-01"},
        }
        if update is not None:
            status_module["lastUpdatePostDateStruct"] = {"date": update}
        return {
            "protocolSection": {
                "identificationModule": {"nctId": nct_id, "briefTitle": title},
                "conditionsModule": {"conditions": conditions},
                "designModule": {"phases": phases},
                "sponsorCollaboratorsModule": {
                    "leadSponsor": {"name": sponsor, "class": sponsor_class},
                    "collaborators": [{"name": "Collaborator Inc", "class": "INDUSTRY"}],
                },
                "statusModule": status_module,
            }
        }
    return _make_study
