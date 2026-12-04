from prices import subtotal, adjustment


def test_subtotal():
    assert subtotal(3, 7) == 21
    assert subtotal(0, 7) == 0


def test_adjustment_accepts_negative_delta():
    assert adjustment(20, -3) == 17
