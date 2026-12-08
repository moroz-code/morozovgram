#!/usr/bin/env python3
import json, os, secrets, socket, subprocess, sys, tempfile, time, urllib.error, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
def request(url, method="GET", token=None, body=None):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, method=method, headers={"Content-Type":"application/json", **({"Authorization":"Bearer "+token} if token else {})})
    try:
        with urllib.request.urlopen(req, timeout=3) as r: return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e: return e.code, json.loads(e.read())

def main():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0)); port=sock.getsockname()[1]
    with tempfile.TemporaryDirectory() as td:
        env=os.environ.copy()
        env.update(MOROZ_RELAY_HOST="127.0.0.1", MOROZ_RELAY_PORT=str(port), MOROZ_RELAY_DB=str(Path(td)/"test.sqlite3"), MOROZ_RELAY_PEPPER=secrets.token_urlsafe(48))
        proc=subprocess.Popen([sys.executable,str(ROOT/"server.py")],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        base=f"http://127.0.0.1:{port}"
        try:
            for _ in range(50):
                try:
                    if request(base+"/health")[0]==200: break
                except Exception: time.sleep(.1)
            else: raise AssertionError("server did not start")
            sa,a=request(base+"/v1/register","POST",body={})
            sb,b=request(base+"/v1/register","POST",body={"user_id":20202})
            assert sa==sb==201 and len(a["token"])>=32 and a["device_id"]
            assert request(base+"/v1/pair","POST",a["token"],{"code":b["pair_code"]})[0]==200
            assert request(base+"/v1/peers",token=a["token"])[1]["peers"]==[b["device_id"]]
            assert request(base+"/v1/peers",token=b["token"])[1]["peers"]==[a["device_id"]]
            payload={"kind":"star_gift","gift_blob":"AQID","caption":"test"}
            status,sent=request(base+"/v1/send","POST",a["token"],{"recipient_device_id":b["device_id"],"payload":payload})
            assert status==201
            status,inbox=request(base+"/v1/inbox?after=0",token=b["token"])
            assert status==200 and inbox["items"][0]["payload"]==payload
            assert request(base+"/v1/ack","POST",b["token"],{"ids":[sent["id"]]})[0]==200
            assert request(base+"/v1/inbox?after=0",token=b["token"])[1]["items"]==[]
            sc,c=request(base+"/v1/register","POST",body={"user_id":30303})
            assert sc==201
            assert request(base+"/v1/send","POST",c["token"],{"recipient_device_id":b["device_id"],"payload":payload})[0]==403
            assert request(base+"/v1/pair","POST",c["token"],{"code":b["pair_code"]})[0]==404
            assert request(base+"/v1/inbox",token="bad-token")[0]==401
            print("relay API tests: OK")
        finally:
            proc.terminate()
            try: proc.wait(timeout=5)
            except subprocess.TimeoutExpired: proc.kill()

if __name__=="__main__": main()
