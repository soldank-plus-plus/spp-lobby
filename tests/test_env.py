import os

import pytest

import shared.env
from shared.env import load_local_env

NAME = "SPP_ENV_TEST_VALUE"
URL = "SPP_ENV_TEST_URL"


@pytest.fixture
def root(tmp_path, monkeypatch):
    monkeypatch.setattr(shared.env, "ROOT", tmp_path)
    monkeypatch.delenv(NAME, raising=False)
    monkeypatch.delenv(URL, raising=False)
    yield tmp_path
    os.environ.pop(NAME, None)
    os.environ.pop(URL, None)


def test_falls_back_to_the_example(root):
    (root / ".env.example").write_text(f"{NAME}=example\n")

    load_local_env()

    assert os.environ[NAME] == "example"


def test_env_file_wins_over_the_example(root):
    (root / ".env.example").write_text(f"{NAME}=example\n")
    (root / ".env").write_text(f"{NAME}=local\n")

    load_local_env()

    assert os.environ[NAME] == "local"


def test_variable_already_set_wins_over_both_files(root, monkeypatch):
    (root / ".env.example").write_text(f"{NAME}=example\n")
    (root / ".env").write_text(f"{NAME}=local\n")
    monkeypatch.setenv(NAME, "shell")

    load_local_env()

    assert os.environ[NAME] == "shell"


def test_missing_files_change_nothing(root):
    load_local_env()

    assert NAME not in os.environ


def test_example_references_pick_up_values_from_env_file(root):
    (root / ".env.example").write_text(f"{NAME}=example\n{URL}=db://${{{NAME}}}\n")
    (root / ".env").write_text(f"{NAME}=local\n")

    load_local_env()

    assert os.environ[URL] == "db://local"


def test_env_file_references_pick_up_values_from_the_example(root):
    (root / ".env.example").write_text(f"{NAME}=example\n")
    (root / ".env").write_text(f"{URL}=db://${{{NAME}}}\n")

    load_local_env()

    assert os.environ[URL] == "db://example"


def test_reference_falls_back_to_its_default(root):
    (root / ".env.example").write_text(f"{URL}=db://${{SPP_ENV_TEST_MISSING:-fallback}}\n")

    load_local_env()

    assert os.environ[URL] == "db://fallback"


def test_bare_key_in_env_file_keeps_the_example_value(root):
    (root / ".env.example").write_text(f"{NAME}=example\n")
    (root / ".env").write_text(f"{NAME}\n")

    load_local_env()

    assert os.environ[NAME] == "example"
