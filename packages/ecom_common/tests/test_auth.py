import pytest

from ecom_common import auth


def test_principal_model():
    p = auth.Principal(
        user_id="u-1",
        actor=auth.Actor(type="agent", id="agent-buyer", on_behalf_of="u-1"),
        scopes=["cart:write"],
    )
    assert p.roles == []
    assert p.actor.on_behalf_of == "u-1"


@pytest.mark.parametrize(
    "call",
    [
        lambda: auth.current_principal(),
        lambda: auth.require_role("buyer"),
        lambda: auth.require_scope("cart:write"),
        lambda: auth.require_delegation(2),
    ],
)
def test_not_implemented_until_identity(call):
    with pytest.raises(NotImplementedError):
        call()
