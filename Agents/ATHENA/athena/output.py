"""Internal academic output. Rich data is carried by the protocol's open inputs object."""


def answer(text, *, data=None, steps=(), checks=(), assumptions=(), limitations=(), sources=()):
    return dict(
        answer=str(text),
        data=data or {},
        steps=list(steps),
        checks=list(checks),
        assumptions=list(assumptions),
        limitations=list(limitations),
        sources=list(sources),
    )


def source(
    identifier, name, kind, url=None, date=None, limitation="Applies to the stated educational model."
):
    return dict(id=identifier, name=name, kind=kind, url=url, date=date, limitation=limitation)


def verified(detail, name="Verification"):
    return dict(check=name, status="passed", detail=detail)
