from app.config import ENGINES, get_settings


def test_settings_demo_without_key() -> None:
    assert get_settings().demo is True
    assert "Unity C#" in ENGINES
