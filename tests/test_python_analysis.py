from app.tools.python_analysis import run_analysis


async def test_basic_computation():
    out = await run_analysis("result = sum(x['n'] for x in data)", [{"n": 1}, {"n": 2}, {"n": 4}])
    assert out["ok"] is True
    assert out["result"] == 7


async def test_counter_reduce():
    code = (
        "from collections import Counter\n"
        "c = Counter(d['cause'] for d in data)\n"
        "result = c.most_common()\n"
    )
    out = await run_analysis(code, [{"cause": "a"}, {"cause": "a"}, {"cause": "b"}])
    assert out["ok"] is True
    assert out["result"][0][0] == "a"


async def test_blocked_import_fails():
    out = await run_analysis("import os\nresult = os.listdir('/')", [])
    assert out["ok"] is False
    assert "blocked" in out["error"]


async def test_timeout():
    out = await run_analysis("while True:\n    pass", [], timeout=1.0)
    assert out["ok"] is False
