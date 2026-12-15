import os, subprocess, tempfile, json, re, time, shutil, statistics
from pathlib import Path
import av
binary=Path("apps/desktop-gpui/target",os.environ["TARGET"],"debug").resolve()
source=Path("apps/web/public/illustrations/homepage-animation.mp4").resolve()
def run(side,fade):
    with tempfile.TemporaryDirectory() as temp:
        root=Path(temp)
        project=root/"recordings"/"Fade.cap"
        clips=[]
        segments=[]
        with av.open(str(source)) as media:
            fps=round(float(media.streams.video[0].average_rate))
        for i in range(3):
            path=project/f"content/segments/segment-{i}/display.mp4"
            path.parent.mkdir(parents=True)
            shutil.copyfile(source,path)
            segments.append(dict(display=dict(path=str(path.relative_to(project)),fps=fps,start_time=0.0)))
            clips.append(dict(recordingSegment=i,start=3*i,end=3*i+2,timescale=1))
        (project/"recording-meta.json").write_text(json.dumps(dict(pretty_name="Fade",segments=segments,status=dict(status="Complete"))))
        timeline=dict(segments=clips,zoomSegments=[],transitions=[dict(segmentIndex=i+1,type="fade-through-"+color,duration=1) for i,color in enumerate(["black","white"])])
        if not fade: timeline["transitions"]=[]
        (project/"project-config.json").write_text(json.dumps(dict(timeline=timeline)))
        for folder in ["logs","data","updates"]:
            (root/folder).mkdir()
        store=root/"data/store"
        store.write_text(json.dumps(dict(general_settings=dict(hasCompletedOnboarding=True,hasCompletedStartup=True,enableTelemetry=False,enableNotifications=False,autoCheckForUpdates=False))))
        output=root/"out.mp4"
        env=dict(os.environ,CAP_GPUI_APP_DATA_DIR=str(root/"data"),CAP_GPUI_LOG_DIR=str(root/"logs"),CAP_GPUI_TAURI_STORE=str(store),CAP_GPUI_RECORDINGS_DIR=str(root/"recordings"),CAP_GPUI_UPDATE_STAGING_DIR=str(root/"updates"),CAP_GPUI_AUTO_NO_MIC="1",CAP_DISABLE_STORED_AUTH="1",CAP_SERVER_URL="http://127.0.0.1:9",CAP_GPUI_AUTO_EDITOR=str(project),CAP_GPUI_AUTO_PLAYBACK="3.8",CAP_GPUI_AUTO_EXPORT=str(output),CAP_GPUI_NO_MENUS="1",CAP_GPUI_NO_TRAY="1",CAP_GPUI_MUTE_AUDIO="1",RUST_LOG="cap_gpui=info,cap_rendering=info",NO_COLOR="1")
        log=root/"app.log"
        with log.open("w") as stream:
            proc=subprocess.Popen([str(binary/("cap-gpui-"+side))],env=env,stdout=stream,stderr=subprocess.STDOUT)
            try:
                deadline=time.monotonic()+150
                start=None
                while True:
                    data=log.read_text(errors="replace")
                    now=time.monotonic()
                    if start is None and "auto editor export requested" in data:start=now
                    if "editor export completed" in data:break
                    if proc.poll() is not None or now>deadline or "editor export failed" in data:
                        print(data[-5000:])
                        raise RuntimeError("Cap did not complete export")
                    time.sleep(.01)
                print([line for line in data.splitlines() if "playback fps=" in line or "editor timeline model" in line])
                stats=re.findall(r"playback fps=([\d.]+) frames=(\d+) dropped=(\d+)",data)
                assert stats and start is not None
                with av.open(str(output)) as media:
                    stream=media.streams.video[0]
                    rate=float(stream.average_rate)
                    frames=list((f.pts,float(f.time)) for f in media.decode(video=0))
                    print(side,stream.codec_context.width,stream.codec_context.height,rate,len(frames))
                    assert abs(len(frames)/rate-(4 if fade else 6))<.1
                return [*map(float,stats[-1]),round(now-start,3)]
            finally:
                if proc.poll() is None:proc.terminate()
                proc.wait(timeout=20)
for fade in [True,False]:
    results={"head":[],"base":[]}
    for side in ["base","head","head","base","base","head","head","base"]:
        results[side].append(run(side,fade))
        print("RUN",fade,side,results[side][-1])
    print("RESULTS",fade,results)
    for side,rows in results.items():print("MEDIAN",fade,side,list(map(statistics.median,zip(*rows))))

