"""Repeatable local specialist checks. Uses packaged workers, no provider or personal inputs."""
import asyncio
from pathlib import Path
import tempfile,sys,json,time,threading
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools.prime_acceptance import CASES
from core.prime.registry import Registry,VERSIONS
from core.prime.router import Route
from core.prime.runtime import Budget,Coordinator,snapshot,TaskStop
from core.prime.sdk import Limits

VARIANTS={
"atlas":["Explain photosynthesis.","Explain Newton's second law."],
"athena":["Calculate force for mass 12 kg and acceleration 3 m/s^2.",
          "Find angular momentum for I=4 kg*m^2 and angular velocity 5 rad/s"],
"forge":["Review this code for input validation.","Review the function for correctness."],
"oracle":["What does the bulletin say about caching?","Summarize the bulletin on backup."],
"quantum":["Analyze the CSV for missing values.","Analyze the CSV dataset and summarize units."],
"chronos":["Plan the development of an offline homework application.","Plan a science exhibition."],
"muse":["Design a minimal education website interface.","Design a dark dashboard website interface."],
"nexus":["Compare two study strategies.","Compare two software architectures."],
"sentinel":["Review the permissions of this notes application.","Review this application's storage permissions."],
"titan":["Evaluate a startup idea for local tutoring.","Evaluate a business idea for a solar lamp."],
}

def inputs(name,index):
    query,file=CASES[name]
    if index:
        query=VARIANTS[name][index-1]
        if name=="quantum":
            file=("values.csv",("day,units\n"+"".join(f"{i},{i%31}\n" for i in range(100 if index==1 else 5000))).encode())
        if name=="forge":
            file=("utils.py","".join(f"def scale_{i}(n):\n    return n / {i+1}\n" for i in range(10 if index==1 else 130)).encode())
        if name=="oracle":
            file=("bulletin.txt",("Orchid supports offline caching and daily backup.\n"* (10 if index==1 else 140)).encode())
        if name=="sentinel":
            file=(file[0],file[1].replace(b"CAMERA",b"READ_CALENDAR" if index==1 else b"READ_EXTERNAL_STORAGE"))
    return query,file

async def main(path):
    with tempfile.TemporaryDirectory(prefix="jarvis-native-") as d:
        host=Coordinator(Registry(settings=Path(d)/"agents.json"))
        report={}
        async def run(name,index=0,**kwargs):
            query,file=inputs(name,index)
            scopes=[snapshot(name,*file)] if file else []
            value=await host.run(Route("C",(name,),query),scopes=scopes,**kwargs)
            result=(value["results"] or [{}])[0]
            return dict(task=query,status=value["status"],ms=value["elapsed_ms"],
                        errors=[r["code"] for r in value["errors"]],
                        checks=len(result.get("verification",[])),agent=result.get("agent_id"),
                        tools=len(result.get("granted_tools",[])),summary=result.get("summary","")[:260],
                        evidence=bool(result.get("summary") and result.get("agent_id")==name and
                                      (result.get("verification") or result.get("findings") or result.get("calculations") or result.get("sources"))))
        def save():
            path.write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding="utf8")
        for name in VERSIONS:
            record=report[name]={}
            try:
                await host.run(Route("C",(name,),""))
            except ValueError:
                record["invalid"]=True
            stop=threading.Event()
            stop.set()
            record["cancelled"]=(await run(name,cancel=stop))["status"]=="cancelled"
            record["timeout"]="deadline" in (await run(name,limits=Limits(seconds=.000001)))["errors"]
            try:
                await Budget(Limits(model_calls=1),threading.Event()).model(None,{})
            except TaskStop as exc:
                record["missing_gateway"]=exc.code=="budget"
            record["work"]=[]
            for i in range(3):
                record["work"].append(await run(name,i))
            print(name,[x["status"] for x in record["work"]],flush=True)
            save()
        report["concurrency"]={}
        for n,agents in [(2,["quantum","forge"]),(3,["quantum","oracle","forge"]),(5,["forge","quantum","oracle","athena","chronos"])]:
            gate=asyncio.Semaphore(2 if n==5 else n)
            async def task(agent):
                async with gate:
                    return await run(agent,2)
            start=time.monotonic()
            rows=await asyncio.gather(*(task(a) for a in agents))
            report["concurrency"][n]=dict(ms=round((time.monotonic()-start)*1000),statuses=[x["status"] for x in rows])
            save()
        token=threading.Event()
        asyncio.get_running_loop().call_later(.06,token.set)
        cancelled,other=await asyncio.gather(run("forge",cancel=token),run("quantum"))
        report["concurrency"]["cancel_one"]=[cancelled["status"],other["status"]]
        save()

if __name__=="__main__":
    asyncio.run(main(Path(sys.argv[1])))
