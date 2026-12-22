from core import profiles, work_queue,command_router
from concurrent.futures import ThreadPoolExecutor

def test_order_alias_default_and_similar(monkeypatch):
    rows=[("Default","Sam"),("Profile 1","Sam Jones"),("Profile 2","Sam")]
    monkeypatch.setattr(profiles, "labels", lambda browser:rows)
    monkeypatch.setattr(profiles,"settings",lambda b:{"aliases":{"college":"Profile 1"},"order":["Profile 2","Default"],"default":"Profile 1"})
    assert profiles.resolve("chrome","Sam")==""
    assert profiles.resolve("chrome","Sam J")==""
    assert profiles.resolve("chrome","college")=="Profile 1"
    assert profiles.resolve("chrome","first")=="Profile 2"
    assert profiles.resolve("chrome","second",["Default","Profile 1"])=="Profile 1"
    assert profiles.resolve("chrome","")=="Profile 1"
    rows.pop(1)
    assert not profiles.resolve("chrome","college")

def test_launch_slow():
    calls=[]
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(lambda i:profiles.reserve("synthetic-chrome.exe","Default","",lambda:calls.append(i)),range(50)))
    assert len(calls)==1

def test_commands():
    for command in ("Open my first Chrome profile.", "Open the second profile.", "Switch to my business profile.",
                   "Open my college profile.", "Open YouTube in my personal profile."):
        name,args=command_router.route(command)
        assert name=="open_app" and "chrome with " in args["app_name"].lower()
    pair=work_queue.plan("Open Chrome with my college profile and find my physics notes.")
    assert pair==[("open_app",{"app_name":"Chrome with my college profile"}),("search_files",{"query":"physics notes"})]
