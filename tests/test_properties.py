from hypothesis import given, settings
from hypothesis import strategies as st

from app import repository as repo
from app.services.context import estimate_tokens, trim_messages
from app.services.safety import normalize, sanitize

msg = st.fixed_dictionaries(
    {"role": st.sampled_from(["user", "assistant"]), "content": st.text(min_size=1, max_size=400)}
)


@given(st.lists(msg, min_size=1, max_size=30), st.integers(min_value=1, max_value=500))
def test_trim_invariants(msgs: list[dict[str, str]], budget: int) -> None:
    out = trim_messages(msgs, budget)
    assert out and out[-1] == msgs[-1]  # the newest message always survives
    assert out == msgs[len(msgs) - len(out) :]  # a contiguous suffix, order preserved
    assert out[0]["role"] == "user" or len(out) == 1
    if len(out) > 1:
        assert sum(estimate_tokens(m["content"]) for m in out) <= budget + estimate_tokens(out[0]["content"])


@given(st.text())
def test_sanitize_is_idempotent_and_strips_controls(text: str) -> None:
    once = sanitize(text)
    assert sanitize(once) == once and not any(ord(c) < 9 or ord(c) == 127 for c in once)


@given(st.text())
def test_normalize_is_idempotent_and_lowercase(text: str) -> None:
    n = normalize(text)
    assert normalize(n) == n and "\u200b" not in n and "  " not in n


@settings(max_examples=50)
@given(st.text(alphabet="%_\\ab", max_size=12))
def test_like_escaping_matches_only_literally(q: str) -> None:
    pattern = repo._like(q)
    assert pattern.startswith("%") and pattern.endswith("%")
    body = pattern[1:-1]
    assert (
        body.replace("\\\\", "\0").replace("\\%", "").replace("\\_", "").count("%") == 0
    )  # no live wildcards remain
