"""Tests the emulator through the bq command-line tool.

bq generates its client at run time from the discovery document the emulator serves, so
these tests cover that document as well as the routes each command calls.
"""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from utils.big_query_emulator_container import BQ_EMULATOR_PROJECT_ID

_BQ = shutil.which("bq")

_DATASET = "bq_cli_dataset"
_TABLE = f"{_DATASET}.people"


@pytest.fixture(scope="class")
def bq(bq_emulator, tmp_path_factory):
    """Returns a function that runs one bq command against the emulator and returns its
    stdout."""
    if _BQ is None:
        # CI installs the Cloud SDK, so a missing bq there means the suite lost coverage.
        if os.environ.get("CI"):
            pytest.fail("bq is not on PATH")
        pytest.skip("bq is not on PATH; install the Google Cloud SDK to run these tests")

    # An empty gcloud configuration keeps the developer's own account and default project
    # out of the test.
    env = {
        **os.environ,
        "CLOUDSDK_CONFIG": str(tmp_path_factory.mktemp("gcloud")),
        "CLOUDSDK_CORE_DISABLE_PROMPTS": "1",
    }
    bigqueryrc: Path = tmp_path_factory.mktemp("bq") / "bigqueryrc"
    bigqueryrc.touch()

    def run(*args: str) -> str:
        command = [
            _BQ,
            f"--bigqueryrc={bigqueryrc}",
            # bq refuses to run without credentials. The emulator ignores the token.
            "--oauth_access_token=placeholder",
            f"--api=http://localhost:{bq_emulator.port}",
            f"--project_id={BQ_EMULATOR_PROJECT_ID}",
            *args,
        ]
        result = subprocess.run(
            command, env=env, capture_output=True, text=True, timeout=120, check=False
        )
        assert result.returncode == 0, (
            f"bq {' '.join(args)} exited with {result.returncode}:\n"
            f"{result.stdout}{result.stderr}"
        )
        return result.stdout

    return run


class TestBqCli:
    """Tests the commands a developer runs by hand against the emulator."""

    def test_query(self, bq) -> None:
        """Run a query that reads no tables."""
        rows = json.loads(
            bq(
                "--format=json",
                "query",
                "--use_legacy_sql=false",
                "SELECT 17 AS x, 'seventeen' AS name",
            )
        )
        assert rows == [{"x": "17", "name": "seventeen"}]

    def test_dataset_and_table_lifecycle(self, bq) -> None:
        """Create a dataset and a table, write and read rows, then delete the table."""
        bq("mk", "--dataset", _DATASET)
        bq("mk", "--table", _TABLE, "name:STRING,age:INTEGER")

        datasets = json.loads(bq("--format=json", "ls"))
        assert [d["datasetReference"]["datasetId"] for d in datasets] == [_DATASET]

        tables = json.loads(bq("--format=json", "ls", _DATASET))
        assert [t["tableReference"]["tableId"] for t in tables] == ["people"]

        table = json.loads(bq("--format=json", "show", _TABLE))
        assert table["schema"]["fields"] == [
            {"name": "name", "type": "STRING"},
            {"name": "age", "type": "INTEGER"},
        ]

        bq(
            "query",
            "--use_legacy_sql=false",
            f"INSERT INTO {_TABLE} (name, age) VALUES ('Ada', 36), ('Grace', 45)",
        )
        rows = json.loads(
            bq(
                "--format=json",
                "query",
                "--use_legacy_sql=false",
                f"SELECT name, age FROM {_TABLE} ORDER BY age",
            )
        )
        assert rows == [
            {"name": "Ada", "age": "36"},
            {"name": "Grace", "age": "45"},
        ]

        bq("rm", "-f", "-t", _TABLE)
        assert json.loads(bq("--format=json", "ls", _DATASET) or "[]") == []
