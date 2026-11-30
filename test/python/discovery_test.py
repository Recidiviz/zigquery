"""Tests clients that build their whole surface from the discovery document, as bq does."""

import json
import urllib.request

import httplib2
import pytest
from googleapiclient import discovery

from utils.big_query_emulator_container import BQ_EMULATOR_PROJECT_ID

# bq 2.1 requests the second path; earlier releases request the first.
_DISCOVERY_PATHS = [
    "/discovery/v1/apis/bigquery/v2/rest",
    "/$discovery/rest?version=v2",
]


class TestDiscovery:
    """Tests the document the emulator serves to discovery-built clients."""

    @pytest.mark.parametrize("path", _DISCOVERY_PATHS)
    def test_built_client_runs_a_query(self, bq_emulator, path: str) -> None:
        """Build a client from the served document and run jobs.query through it."""
        # The emulator binds 0.0.0.0. Reaching it by another name shows that the document
        # sends the client back to the address it used.
        address = f"http://localhost:{bq_emulator.port}"
        with urllib.request.urlopen(address + path) as response:
            document = response.read()
        assert json.loads(document)["rootUrl"] == address + "/"

        client = discovery.build_from_document(document, http=httplib2.Http())
        result = (
            client.jobs()
            .query(
                projectId=BQ_EMULATOR_PROJECT_ID,
                body={"query": "SELECT 17 AS x", "useLegacySql": False},
            )
            .execute()
        )

        assert result["jobComplete"] is True
        assert result["rows"] == [{"f": [{"v": "17"}]}]
