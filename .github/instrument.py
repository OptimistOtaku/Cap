from pathlib import Path
import sys

app = Path("apps/desktop-gpui/src")
window = app / "app_windows.rs"
instance = Path("crates/editor/src/editor_instance.rs")
probe = app / "editor_latency.rs"
sources = {p: p.read_text(encoding="utf8") for p in (window, instance, probe)}

def mark(label):
    return 'eprintln!("CAPSTAMP ' + label + ' {}", std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap().as_micros());'

def before(path, needle, snippet, start=""):
    src = sources[path]
    offset = src.index(needle, src.index(start))
    indent = src[src.rindex("\n",0,offset)+1:offset]
    assert not indent.strip(), needle
    sources[path] = src[:offset]+snippet+"\n"+indent+src[offset:]

for label, needle in [
    ("open","let key = editor_key(&project_path);"),
    ("load","let ordinary_open = finalization.is_none()"),
    ("preflight","let preflight_path = path.clone();"),
    ("validated","log_timeline_model(&summary.timeline);"),
    ("device","let shared_device = shared_wgpu_device().await;"),
    ("construct","let instance = cap_editor::EditorInstance::new_with_startup_inputs("),
    ("ready",'tracing::info!(path = %path.display(), "editor instance ready");')
]:
    before(window, needle, mark(label), "fn open_editor_window(")

for label, needle in [
    ("segments","let segments_task = tokio_util::task::AbortOnDropHandle"),
    ("constants","let render_constants = if let Some(shared) = shared_device"),
    ("layers","let layers_rx = editor::start_renderer_layers_creation"),
    ("await_segments","let segments = segments_task"),
    ("await_layers","let (render_constants, layers_rx) ="),
    ("spawn","let renderer = Arc::new(editor::Renderer::spawn_with_format(")
]:
    before(instance, needle, mark(label), "let segments_task = tokio_util::task::AbortOnDropHandle")
before(probe, "let at = Instant::now();", 'if stage == Stage::Painted { static FIRST: std::sync::Once = std::sync::Once::new(); FIRST.call_once(|| { '+mark("paint")+' }); }')
before(instance, "let still_now =", "let cap_start = std::time::Instant::now();")
before(instance, "if segment_frames_opt.is_none()", "let cap_decoded = cap_start.elapsed().as_micros();")
before(instance, "let render_confirmed = if let Some((", "let cap_prepared = cap_start.elapsed().as_micros();")
before(instance, "rendered = true;", 'eprintln!("CAPRENDER {} {} {}", cap_decoded, cap_prepared, cap_start.elapsed().as_micros());', "if render_confirmed {")
for p,source in sources.items():
    print(p, source.count("CAPSTAMP"), source.count("CAPRENDER"))
    if sys.argv[1:] == ["--apply"]:
        p.write_text(source,encoding="utf8")
