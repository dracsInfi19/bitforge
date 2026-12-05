"""BitForge visual theme: global stylesheet, application-shell helpers, 3D scene and card tilt effect.

All presentation code lives here and in the ui package. The 3D scene (three.js) and the tilt effect run in small
component iframes; if a script cannot load, the pages render normally without them."""
import streamlit as st

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
:root{
  --bf-panel:rgba(255,255,255,.045); --bf-panel2:rgba(255,255,255,.08); --bf-line:rgba(255,255,255,.10);
  --bf-text:#F2F4F8; --bf-mute:#8A93A6; --bf-a:#7C83FF; --bf-b:#22D3EE;
  --bf-grad:linear-gradient(135deg,#6366F1 0%,#22D3EE 100%); --bf-ok:#34D399; --bf-bad:#FB7185;
}
.stApp, .stMarkdown, .stMarkdown p, .stCaption {font-family:'Inter',system-ui,-apple-system,'Segoe UI',sans-serif;}
.stApp{background:
  radial-gradient(1100px 560px at 12% -8%, rgba(99,102,241,.16), transparent 60%),
  radial-gradient(900px 520px at 98% 2%, rgba(34,211,238,.10), transparent 55%), #07080D;}
header[data-testid="stHeader"]{background:transparent;}
.block-container{max-width:1560px;padding:1.1rem 1.8rem 3rem;}
h1,h2,h3,h4,h5{letter-spacing:-.02em;}

/* ---------- sidebar (navigation) ---------- */
[data-testid="stSidebar"]{background:#080A10;border-right:1px solid var(--bf-line);min-width:272px !important;max-width:272px !important;}
[data-testid="stSidebar"] [data-testid="stSidebarUserContent"]{padding:1rem .85rem 1.5rem;}
.bf-brand{display:flex;align-items:center;gap:12px;padding:.2rem .4rem .6rem;}
.bf-logo{width:38px;height:38px;border-radius:11px;background:var(--bf-grad);display:grid;place-items:center;box-shadow:0 8px 24px rgba(99,102,241,.45);}
.bf-name{font-weight:800;font-size:1.2rem;letter-spacing:-.03em;line-height:1;}
.bf-tag{font-size:.66rem;color:var(--bf-mute);letter-spacing:.14em;text-transform:uppercase;font-weight:600;margin-top:4px;}
.bf-navh{font-size:.66rem;letter-spacing:.16em;text-transform:uppercase;color:var(--bf-mute);font-weight:700;margin:1.2rem 0 .3rem .6rem;}
[data-testid="stSidebar"] .stButton>button{justify-content:flex-start;gap:.65rem;min-height:40px;border:0;background:transparent;
  box-shadow:none;color:#AEB6C8;font-weight:600;border-radius:10px;padding:0 .8rem;transform:none;}
[data-testid="stSidebar"] .stButton>button:hover{background:rgba(255,255,255,.06);color:#fff;transform:none;box-shadow:none;}
[data-testid="stSidebar"] button[data-testid="stBaseButton-primary"]{background:rgba(124,131,255,.16);color:#fff;box-shadow:inset 3px 0 0 #7C83FF;}
.bf-user{display:flex;align-items:center;gap:11px;padding:.8rem;margin-top:1.4rem;border:1px solid var(--bf-line);border-radius:14px;background:var(--bf-panel);}
.bf-avatar{width:36px;height:36px;border-radius:50%;background:var(--bf-grad);display:grid;place-items:center;font-weight:700;font-size:.8rem;color:#fff;flex:none;}
.bf-user .n{font-weight:650;font-size:.9rem;line-height:1.2;word-break:break-word;}
.bf-user .r{font-size:.72rem;color:var(--bf-mute);letter-spacing:.08em;text-transform:uppercase;font-weight:600;}
.bf-ver{color:var(--bf-mute);font-size:.72rem;margin:.8rem .4rem 0;}

/* ---------- top bar, titles ---------- */
.bf-crumb{font-size:.88rem;color:var(--bf-mute);padding-top:.55rem;}
.bf-crumb b{color:var(--bf-text);font-weight:650;}
.bf-title{font-size:1.9rem;font-weight:800;letter-spacing:-.035em;line-height:1.1;margin:.6rem 0 .25rem;}
.bf-sub{color:var(--bf-mute);font-size:.98rem;margin-bottom:1rem;max-width:46rem;line-height:1.5;}

/* ---------- info panel (right) ---------- */
[data-testid="stColumn"]:has(.bf-panel-anchor){position:sticky;top:3.4rem;align-self:flex-start;}
.bf-panel{border:1px solid var(--bf-line);border-radius:16px;background:var(--bf-panel);padding:1rem 1.1rem;margin-bottom:.9rem;}
.bf-panel h4{margin:0 0 .55rem;font-size:.68rem;letter-spacing:.16em;text-transform:uppercase;color:var(--bf-mute);font-weight:700;}
.kv{display:flex;justify-content:space-between;gap:10px;padding:.38rem 0;border-bottom:1px solid rgba(255,255,255,.05);font-size:.86rem;}
.kv:last-child{border-bottom:0;}
.kv span:first-child{color:var(--bf-mute);}
.kv span:last-child{font-weight:600;text-align:right;}
.dot{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:9px;}
.bf-list{margin:0;padding-left:1.05rem;color:#C9CFDC;font-size:.84rem;line-height:1.55;}
.bf-list li{margin-bottom:.35rem;}

/* ---------- steps, section titles ---------- */
.step{display:flex;align-items:center;gap:.75rem;font-weight:700;font-size:1.02rem;margin:1.5rem 0 .6rem;letter-spacing:-.01em;}
.step b{display:inline-grid;place-items:center;width:1.7rem;height:1.7rem;border-radius:9px;font-size:.82rem;color:#fff;background:var(--bf-grad);box-shadow:0 6px 16px rgba(99,102,241,.4);}
.stMarkdown h5{font-size:1.05rem;font-weight:700;margin-top:1.8rem;padding-left:12px;border-left:3px solid var(--bf-a);}

/* ---------- selection buttons (segmented controls) ---------- */
[data-testid="stButtonGroup"]{gap:10px;flex-wrap:wrap;}
[data-testid="stButtonGroup"] button{height:44px;padding:0 20px;border-radius:12px;border:1px solid var(--bf-line);background:var(--bf-panel);
  color:var(--bf-text);font-weight:600;letter-spacing:.01em;transition:all .18s ease;}
[data-testid="stButtonGroup"] button:hover{transform:translateY(-2px);border-color:rgba(124,131,255,.65);background:var(--bf-panel2);box-shadow:0 10px 26px rgba(99,102,241,.20);}
[data-testid="stButtonGroup"] button[data-testid="stBaseButton-segmented_controlActive"],
[data-testid="stButtonGroup"] button[aria-checked="true"],[data-testid="stButtonGroup"] button[aria-pressed="true"]{
  background:var(--bf-grad);border-color:transparent;color:#fff;box-shadow:0 10px 30px rgba(99,102,241,.42);}

/* ---------- action buttons, popovers ---------- */
.stButton>button,.stDownloadButton>button,a[data-testid^="stBaseLinkButton"],[data-testid="stPopover"]>div>button{min-height:42px;border-radius:12px;
  border:1px solid var(--bf-line);background:var(--bf-panel);color:var(--bf-text);font-weight:600;transition:all .18s ease;}
.stButton>button:hover,.stDownloadButton>button:hover,a[data-testid^="stBaseLinkButton"]:hover,[data-testid="stPopover"]>div>button:hover{transform:translateY(-2px);
  border-color:rgba(124,131,255,.65);box-shadow:0 10px 26px rgba(99,102,241,.22);color:#fff;}
button[data-testid="stBaseButton-primary"],a[data-testid="stBaseLinkButton-primary"]{background:var(--bf-grad);border-color:transparent;color:#fff;box-shadow:0 10px 28px rgba(99,102,241,.40);}
[data-testid="stPopoverBody"]{background:#0E1018;border:1px solid var(--bf-line);border-radius:14px;}

/* ---------- inputs, expanders, tables, alerts ---------- */
[data-baseweb="select"]>div,.stTextInput input,.stTextArea textarea,.stNumberInput input{border-radius:12px;background:rgba(255,255,255,.04);border-color:var(--bf-line);}
.stTextArea textarea{font-family:'JetBrains Mono',ui-monospace,Menlo,Consolas,monospace;font-size:.86rem;line-height:1.5;}
[data-testid="stExpander"] details{border:1px solid var(--bf-line);border-radius:16px;background:var(--bf-panel);}
[data-testid="stExpander"] summary{padding:.7rem 1rem;font-weight:600;}
[data-testid="stDataFrame"]{border-radius:14px;overflow:hidden;border:1px solid var(--bf-line);}
[data-testid="stAlert"]{border-radius:14px;}
[data-testid="stMetric"]{background:var(--bf-panel);border:1px solid var(--bf-line);border-radius:14px;padding:12px 16px;}
button[data-baseweb="tab"]{font-weight:600;}
[data-testid="stFileUploader"] section{border-radius:14px;}

/* ---------- cards ---------- */
.winner,.card,.bf-kpi{transition:transform .18s ease-out,box-shadow .25s ease;transform-style:preserve-3d;will-change:transform;}
.winner{position:relative;border-radius:22px;padding:1.7rem 1.9rem;margin:1.4rem 0 1rem;border:1px solid transparent;
  background:linear-gradient(#0E1018,#0E1018) padding-box,linear-gradient(135deg,rgba(124,131,255,.85),rgba(34,211,238,.55)) border-box;
  box-shadow:0 24px 60px rgba(99,102,241,.20),inset 0 1px 0 rgba(255,255,255,.06);}
.winner::before{content:"";position:absolute;inset:0;border-radius:22px;pointer-events:none;
  background:radial-gradient(420px circle at var(--mx,30%) var(--my,0%),rgba(124,131,255,.16),transparent 60%);}
.kicker{font-size:.74rem;letter-spacing:.14em;font-weight:700;color:#A5ABFF;text-transform:uppercase;}
.name{font-size:2.2rem;font-weight:800;letter-spacing:-.035em;margin:.25rem 0 .35rem;line-height:1.1;}
.desc{color:var(--bf-mute);margin-bottom:1.3rem;max-width:46rem;line-height:1.55;}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:.9rem;}
.stat{border-radius:14px;padding:.85rem 1rem;background:rgba(255,255,255,.05);border:1px solid var(--bf-line);transition:all .18s ease;}
.stat:hover{transform:translateY(-3px);background:rgba(255,255,255,.08);border-color:rgba(124,131,255,.5);}
.stat .l,.bf-kpi .l{font-size:.7rem;color:var(--bf-mute);font-weight:700;text-transform:uppercase;letter-spacing:.1em;}
.stat .v{font-size:1.5rem;font-weight:750;letter-spacing:-.02em;margin:2px 0;}
.stat .d{font-size:.8rem;font-weight:600;}
.good{color:var(--bf-ok);} .bad{color:var(--bf-bad);} .flat{color:var(--bf-mute);}
.card,.bf-kpi{border-radius:16px;padding:1.05rem 1.25rem;border:1px solid var(--bf-line);background:var(--bf-panel);}
.card:hover,.bf-kpi:hover{border-color:rgba(124,131,255,.55);box-shadow:0 16px 40px rgba(99,102,241,.18);}
.card .r{font-size:.75rem;color:var(--bf-mute);font-weight:700;letter-spacing:.1em;text-transform:uppercase;}
.card .t{font-weight:700;font-size:1.15rem;margin:.2rem 0;}
.card .m{color:var(--bf-mute);font-size:.9rem;}
.bf-kpi .v{font-size:1.55rem;font-weight:750;letter-spacing:-.02em;margin:.25rem 0 .1rem;word-break:break-word;}
.bf-kpi .d{font-size:.8rem;color:var(--bf-mute);}
.bf-empty{border:1px dashed rgba(255,255,255,.18);border-radius:16px;padding:2.2rem 1rem;text-align:center;color:var(--bf-mute);margin-bottom:1rem;line-height:1.6;}
.bf-hello{border:1px solid var(--bf-line);border-radius:20px;padding:1.6rem 1.8rem;background:linear-gradient(135deg,rgba(99,102,241,.14),rgba(34,211,238,.07));}
.bf-hello .t{font-size:1.5rem;font-weight:800;letter-spacing:-.03em;margin-bottom:.4rem;}
.bf-hello .s{color:var(--bf-mute);line-height:1.6;max-width:34rem;}
.bf-check{display:flex;align-items:center;gap:.7rem;padding:.55rem .2rem;border-bottom:1px solid rgba(255,255,255,.05);font-size:.92rem;}
.bf-check i{display:inline-grid;place-items:center;width:20px;height:20px;border-radius:50%;font-style:normal;font-size:.7rem;font-weight:800;border:1px solid var(--bf-line);color:var(--bf-mute);}
.bf-check.done i{background:var(--bf-ok);border-color:transparent;color:#052e1c;}
.bf-check.done span{color:var(--bf-mute);text-decoration:line-through;}
.pill{display:inline-block;padding:4px 13px;border-radius:999px;font-size:.78rem;font-weight:600;margin:0 8px 6px 0;background:rgba(124,131,255,.16);border:1px solid rgba(124,131,255,.3);}
.pill.good{background:rgba(52,211,153,.16);border-color:rgba(52,211,153,.4);color:var(--bf-text);}
.pill.warn{background:rgba(245,158,11,.16);border-color:rgba(245,158,11,.4);}
.muted{color:var(--bf-mute);font-size:.88rem;}
.bf-foot{margin-top:3rem;padding-top:1.2rem;border-top:1px solid var(--bf-line);color:var(--bf-mute);font-size:.8rem;display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px;}
</style>
"""

LOGO = ('<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="1.8" stroke-linecap="round" '
        'stroke-linejoin="round"><rect x="6" y="6" width="12" height="12" rx="2"/><path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4"/>'
        '<path d="M10 12h4"/></svg>')

TILT_JS = """<script>
(function () {
  try {  // 3D tilt for result cards in the parent page
    var doc = window.parent.document;
    var bind = function (el) {
      if (el.__bf) return; el.__bf = 1;
      el.addEventListener('mousemove', function (e) {
        var r = el.getBoundingClientRect(), x = (e.clientX - r.left) / r.width - .5, y = (e.clientY - r.top) / r.height - .5;
        el.style.transform = 'perspective(900px) rotateX(' + (-y * 5).toFixed(2) + 'deg) rotateY(' + (x * 7).toFixed(2) + 'deg)';
        el.style.setProperty('--mx', ((x + .5) * 100).toFixed(1) + '%'); el.style.setProperty('--my', ((y + .5) * 100).toFixed(1) + '%');
      });
      el.addEventListener('mouseleave', function () { el.style.transform = ''; });
    };
    var scan = function () { doc.querySelectorAll('.winner,.card').forEach(bind); };
    scan(); new MutationObserver(scan).observe(doc.body, { childList: true, subtree: true });
  } catch (e) {}
})();
</script>
"""

SCENE_JS = """<style>html,body{margin:0;background:transparent;overflow:hidden}canvas{display:block;width:100%;height:100%}</style>
<div id="c" style="width:100%;height:260px"></div>
<script src="https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js"></script>
<script>
(function () {
  if (typeof THREE === 'undefined') return;
  var box = document.getElementById('c'), W = box.clientWidth, H = 260;
  var renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2)); renderer.setSize(W, H); renderer.setClearColor(0, 0);
  box.appendChild(renderer.domElement);
  var scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(40, W / H, 0.1, 100); camera.position.set(0, 0, 9.5);
  scene.add(new THREE.AmbientLight(0xffffff, 0.55));
  var key = new THREE.DirectionalLight(0xffffff, 0.9); key.position.set(4, 5, 6); scene.add(key);
  var rim = new THREE.PointLight(0x22d3ee, 1.1, 30); rim.position.set(-5, -3, 4); scene.add(rim);
  var N = 6, S = 0.78, COUNT = N * N * N;
  var mesh = new THREE.InstancedMesh(new THREE.BoxGeometry(0.46, 0.46, 0.46), new THREE.MeshStandardMaterial({ roughness: 0.35, metalness: 0.4 }), COUNT);
  var group = new THREE.Group(); group.add(mesh); scene.add(group);
  var dummy = new THREE.Object3D(), col = new THREE.Color(), ON = 0x2dd4bf, OFF = 0x4a4fb8;
  var px = [], py = [], pz = [], st = [], sc = [], i = 0, x, y, z, o = (N - 1) / 2;
  for (x = 0; x < N; x++) for (y = 0; y < N; y++) for (z = 0; z < N; z++) {
    px[i] = (x - o) * S; py[i] = (y - o) * S; pz[i] = (z - o) * S;
    st[i] = Math.random() < 0.35 ? 1 : 0; sc[i] = st[i] ? 1 : 0.5; mesh.setColorAt(i, col.set(st[i] ? ON : OFF)); i++;
  }
  var mx = 0, my = 0, rx = 0.35, ry = 0, last = 0;
  window.addEventListener('mousemove', function (e) { mx = e.clientX / window.innerWidth - 0.5; my = e.clientY / window.innerHeight - 0.5; });
  window.addEventListener('resize', function () { W = box.clientWidth; renderer.setSize(W, H); camera.aspect = W / H; camera.updateProjectionMatrix(); });
  function frame(t) {
    requestAnimationFrame(frame);
    if (document.hidden) return;
    if (t - last > 140) {
      last = t;
      for (var k = 0; k < 4; k++) { var j = (Math.random() * COUNT) | 0; st[j] ^= 1; mesh.setColorAt(j, col.set(st[j] ? ON : OFF)); }
      mesh.instanceColor.needsUpdate = true;
    }
    for (var n = 0; n < COUNT; n++) {
      sc[n] += ((st[n] ? 1 : 0.5) - sc[n]) * 0.12;
      dummy.position.set(px[n], py[n], pz[n]); dummy.scale.setScalar(sc[n]); dummy.updateMatrix(); mesh.setMatrixAt(n, dummy.matrix);
    }
    mesh.instanceMatrix.needsUpdate = true;
    ry += 0.0045; group.rotation.y = ry + mx * 1.2; group.rotation.x = rx + my * 0.9;
    renderer.render(scene, camera);
  }
  requestAnimationFrame(frame);
})();
</script>
"""


def apply():
    """Inject the global stylesheet (call right after set_page_config so the sign-in page is styled too)."""
    st.markdown(CSS, unsafe_allow_html=True)


def _html(src, height):
    try:
        import streamlit.components.v1 as components
        components.html(src, height=height)
    except Exception:
        pass            # no component support (e.g. test stand-in): the page renders without the effect


def fx():
    """Mount the pointer-tilt effect for result cards (zero-height component)."""
    _html(TILT_JS, 0)


def scene(height=262):
    """Interactive 3D bit-lattice used on the Overview page."""
    _html(SCENE_JS, height)


def panel(content):
    """Render the right-hand info panel (sticky; the anchor lets the stylesheet pin its column)."""
    st.markdown('<div class="bf-panel-anchor"></div>' + content, unsafe_allow_html=True)


def footer():
    st.markdown('<div class="bf-foot"><span>BitForge &middot; arithmetic circuit analysis</span>'
                '<span>Cell data is illustrative unless a Liberty file is loaded</span></div>', unsafe_allow_html=True)
