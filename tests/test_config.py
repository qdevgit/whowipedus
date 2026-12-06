import pytest

from whowipedus.config import Settings, load_settings


def test_reads_required_and_optional_values() -> None:
    env = {
        "WCL_CLIENT_ID": "id",
        "WCL_CLIENT_SECRET": "secret",
        "DISCORD_TOKEN": "discord",
        "OPENAI_API_KEY": "",
    }

    assert load_settings(env) == Settings(
        wcl_client_id="id", wcl_client_secret="secret", discord_token="discord"
    )


def test_names_missing_required_values() -> None:
    with pytest.raises(SystemExit, match="WCL_CLIENT_SECRET"):
        load_settings({"WCL_CLIENT_ID": "id"})
