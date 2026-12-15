import os, subprocess, tempfile, json, re, time, shutil, statistics
from pathlib import Path
import av
binary=Path("apps/desktop-gpui/target",os.environ["TARGET"],"debug").resolve()
source=Path("apps/web/public/illustrations/homepage-animation.mp4").resolve()

def run(side,n):
    with tempfile.TemporaryDirectory() as temp:
        root=Path(temp)
        project=root/"recordings"/"Editor.cap"
        segments=[]
        clips=[]
        with av.open(str(source)) as media:
            video=media.streams.video[0]
            fps=round(float(video.average_rate))
            duration=min(45,int(video.duration*video.time_base)-1)
            print("fixture",side,n,video.width,video.height,fps,duration)
        for i in range(n):
            path=project/f"content/segments/segment-{i}/display.mp4"
            path.parent.mkdir(parents=True)
            os.link(source,path)
            segments.append(dict(display=dict(path=str(path.relative_to(project)),fps=fps,start_time=0.0)))
            clips.append(dict(recordingSegment=i,start=0,end=duration,timescale=1))
        (project/"recording-meta.json").write_text(json.dumps(dict(pretty_name="Editor",segments=segments,status=dict(status="Complete"))))
        timeline=dict(segments=clips,zoomSegments=[],transitions=[])
        (project/"project-config.json").write_text(json.dumps(dict(timeline=timeline)))
        for folder in ["logs","data","updates"]:
            (root/folder).mkdir()
        store=root/"data/store"
        store.write_text(json.dumps(dict(general_settings=dict(hasCompletedOnboarding=True,hasCompletedStartup=True,enableTelemetry=False,enableNotifications=False,autoCheckForUpdates=False))))
        output=root/"out.mp4"
        env=dict(os.environ,CAP_GPUI_APP_DATA_DIR=str(root/"data"),CAP_GPUI_LOG_DIR=str(root/"logs"),CAP_GPUI_TAURI_STORE=str(store),CAP_GPUI_RECORDINGS_DIR=str(root/"recordings"),CAP_GPUI_UPDATE_STAGING_DIR=str(root/"updates"),CAP_GPUI_AUTO_NO_MIC="1",CAP_DISABLE_STORED_AUTH="1",CAP_SERVER_URL="http://127.0.0.1:9",CAP_GPUI_AUTO_EDITOR=str(project),CAP_GPUI_AUTO_LATENCY_BENCH="1",CAP_GPUI_AUTO_LATENCY_SCENARIOS="scrub-fast,scrub-fine",CAP_GPUI_NO_MENUS="1",CAP_GPUI_NO_TRAY="1",CAP_GPUI_MUTE_AUDIO="1",RUST_LOG="cap_gpui=info,cap_rendering=info",NO_COLOR="1")
        log=root/"app.log"
        with log.open("w") as stream:
            proc=subprocess.run([str(binary/("cap-gpui-"+side))],env=env,stdout=stream,stderr=subprocess.STDOUT,timeout=150)
        data=log.read_text(errors="replace")
        stamps={k:int(v) for k,v in re.findall(r'CAPSTAMP (\w+) (\d+)',data)}
        if proc.returncode or "paint" not in stamps or "open" not in stamps:
            print(stamps,data[-5000:])
            raise RuntimeError("missing startup signals")
        print("elapsed_ms", {k:round((v-stamps["open"])/1000,2) for k,v in stamps.items()})
        samples=[tuple(map(int,m)) for m in re.findall(r'CAPRENDER (\d+) (\d+) (\d+)',data)]
        for line in data.splitlines():
            if "latency-bench:" in line:print(line)
        print("confirmed",len(samples),"first_us",samples[:1])
        if samples:
            totals=[sum(row) for row in zip(*[(a,b-a,c-b) for a,b,c in samples])]
            print("aggregate_us through_decode/prep/render",totals)
        return (stamps["paint"]-stamps["open"])/1000
for n in [1,8]:
    results=[]
    for side in ["base"]*4:
        results.append(run(side,n))
    print("start_ms",n,results,statistics.median(results))
