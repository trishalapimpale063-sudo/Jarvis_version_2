from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
import asyncio
import numpy as np
import pytest
from core import delivery
from core.command_audio import CommandCapture, clean


def test_one_owner_and_explicit_repeat(tmp_path):
    db = tmp_path/"outcomes.db"
    def change(key):
        with delivery.scope(key), delivery.once("transfer", True, db) as allowed:
            return int(allowed)
    with ThreadPoolExecutor(8) as pool:
        assert sum(pool.map(change, ["same"]*20)) == 1
    assert change("same") == 0 and change("another") == 1
    with pytest.raises(TimeoutError), delivery.scope("crash"), delivery.once("transfer", True, db):
        raise TimeoutError
    assert change("crash") == 0


def test_live_duplicate_delivery_and_tool_repetition():
    from main import JarvisLive
    async def run():
        host = SimpleNamespace(receipts=delivery.Receipts(), _cancelled_calls=set(), _session_closed=asyncio.Event(),
                               session=AsyncMock(), _execute_tool=AsyncMock(return_value=object()))
        def batch(msg, turn):
            fc=SimpleNamespace(id=msg, name="open_app",args={"app_name":"chrome"})
            return JarvisLive._handle_tool_calls(host,host.session,[fc],turn=turn)
        await asyncio.gather(*[batch("a","turn1") for _ in range(10)])
        await batch("b","turn1")
        await batch("a","turn2")
        await batch("c","turn2")
        host._session_closed.set()
        await batch("d","turn3")
        assert host._execute_tool.await_count==2
    asyncio.run(run())


def test_capture_sessions():
    cap = CommandCapture()
    token = object()
    key = cap.begin()
    assert not cap.begin()
    frame = np.full(512,500,dtype=np.int16)
    cap.feed(token, frame)
    cap.feed(object(),frame)
    assert cap.finish(key).status=="interrupted"
    assert cap.finish(key) is None
    new = cap.begin()
    cap.cancel()
    assert cap.finish(new) is None
    with patch("core.command_audio.monotonic",return_value=2):
        key=cap.begin()
        rng=np.random.default_rng(19)
        for i in range(45):
            cap.feed(token,(rng.normal(size=512)*(1400 if 6<i<29 else 15)).astype(np.int16))
    with patch("core.command_audio.monotonic",return_value=3):
        assert cap.finish(key).status == "speech"
        assert cap.finish(key) is None


def test_silence_and_fan_are_empty():
    assert not clean(bytes(32000))
    assert not clean((1200*np.sin(2*np.pi*100*np.arange(32000)/16000)).astype(np.int16).tobytes())
