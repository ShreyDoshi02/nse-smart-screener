"""Interactive 3D WebGL / Three.js Financial Telemetry Stage for Streamlit.

Visual identity: Dark Obsidian Glass HUD from supplied reference images.
Motion choreography: Inspired by alendei.com/media (staggered expo.out bar
entrances, back.out orbital ring pop-in, pulsing radar beacon nodes, flowing
quadratic Bezier signal arcs, gentle ambient float, and smooth damped mouse
parallax). Respects prefers-reduced-motion and disposes WebGL cleanly on unload.
"""

from __future__ import annotations

import json
from typing import Any

import streamlit.components.v1 as components


def render_3d_telemetry_stage(
    *,
    title: str,
    subtitle: str,
    bars: list[dict[str, Any]],
    ring_label: str,
    ring_pct: float,
    height: int = 270,
) -> None:
    """Render an interactive 3D financial stage driven strictly by live DB metrics."""
    safe_bars = bars[:12] if bars else [{"label": "No Data", "value": 0.0, "highlight": False}]
    clamped_pct = max(0.0, min(100.0, float(ring_pct)))
    payload_json = json.dumps(
        {
            "title": title,
            "subtitle": subtitle,
            "bars": safe_bars,
            "ringLabel": ring_label,
            "ringPct": round(clamped_pct, 1),
        }
    )

    html = f"""
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  :root {{ --ease: cubic-bezier(0.22, 1, 0.36, 1); }}
  html, body {{
    width: 100%;
    height: 100%;
    background: transparent;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    overflow: hidden;
    color: #f1f5f9;
  }}
  .stage-shell {{
    position: relative;
    width: 100%;
    height: {height - 6}px;
    border-radius: 16px;
    border: 1px solid rgba(56, 189, 248, 0.32);
    background:
      radial-gradient(circle at 20% 20%, rgba(56, 189, 248, 0.14), transparent 45%),
      radial-gradient(circle at 82% 75%, rgba(251, 113, 133, 0.11), transparent 48%),
      linear-gradient(145deg, rgba(12, 20, 44, 0.94) 0%, rgba(6, 10, 23, 0.97) 100%);
    box-shadow: inset 0 1px 0 rgba(255,255,255,0.08), 0 18px 40px rgba(2, 6, 23, 0.75);
    overflow: hidden;
    animation: stageEnter 0.75s var(--ease) both;
  }}
  @keyframes stageEnter {{
    from {{ opacity: 0; transform: translateY(14px) scale(0.988); }}
    to {{ opacity: 1; transform: translateY(0) scale(1); }}
  }}
  @keyframes dotPulse {{
    0%, 100% {{ opacity: 1; transform: scale(1); }}
    50% {{ opacity: 0.45; transform: scale(0.6); }}
  }}
  @keyframes badgeFloat {{
    0%, 100% {{ transform: translateY(0px) rotate(0deg); }}
    50% {{ transform: translateY(-5px) rotate(-0.8deg); }}
  }}
  canvas#scene-canvas, svg#radar-overlay {{
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    display: block;
  }}
  svg#radar-overlay {{
    pointer-events: none;
    opacity: 0.62;
    z-index: 1;
  }}
  canvas#scene-canvas {{
    z-index: 1;
  }}
  .hud-overlay {{
    position: relative;
    z-index: 2;
    pointer-events: none;
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    padding: 16px 20px;
    height: 100%;
  }}
  .hud-left {{ max-width: 60%; }}
  .hud-kicker {{
    display: inline-flex;
    align-items: center;
    gap: 7px;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.12em;
    text-transform: uppercase;
    color: #38bdf8;
    margin-bottom: 4px;
  }}
  .kicker-dot {{
    width: 7px;
    height: 7px;
    border-radius: 999px;
    background: #38bdf8;
    box-shadow: 0 0 10px #38bdf8;
    animation: dotPulse 2s ease-in-out infinite;
  }}
  .hud-title {{
    font-size: 18px;
    font-weight: 700;
    color: #f8fafc;
    text-shadow: 0 2px 16px rgba(56, 189, 248, 0.32);
    margin-bottom: 4px;
  }}
  .hud-sub {{
    font-size: 12.5px;
    color: #94a3b8;
    line-height: 1.4;
  }}
  .hud-pill {{
    display: inline-block;
    margin-top: 10px;
    padding: 4px 10px;
    border-radius: 999px;
    font-size: 11px;
    font-weight: 600;
    background: rgba(56, 189, 248, 0.12);
    border: 1px solid rgba(56, 189, 248, 0.35);
    color: #bae6fd;
  }}
  .hud-right {{
    text-align: right;
    background: rgba(9, 15, 34, 0.68);
    border: 1px solid rgba(99, 102, 241, 0.36);
    border-radius: 12px;
    padding: 10px 14px;
    backdrop-filter: blur(8px);
    animation: badgeFloat 5.5s ease-in-out infinite;
  }}
  .ring-val {{
    font-size: 24px;
    font-weight: 800;
    color: #38bdf8;
    line-height: 1.1;
  }}
  .ring-lbl {{
    font-size: 11px;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: #cbd5e1;
    margin-top: 2px;
  }}
  .hud-legend {{
    position: absolute;
    left: 20px;
    bottom: 12px;
    z-index: 2;
    pointer-events: none;
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
    font-size: 11px;
    color: #94a3b8;
  }}
  .legend-chip {{
    background: rgba(15, 23, 46, 0.74);
    border: 1px solid rgba(56, 189, 248, 0.24);
    padding: 2px 8px;
    border-radius: 6px;
  }}
  @media (prefers-reduced-motion: reduce) {{
    .stage-shell, .kicker-dot, .hud-right {{ animation: none !important; }}
  }}
  @media (max-width: 640px) {{
    .hud-left {{ max-width: 58%; }}
    .hud-title {{ font-size: 15px; }}
    .hud-legend {{ display: none; }}
  }}
</style>
</head>
<body>
<div class="stage-shell" id="stage-shell">
  <svg id="radar-overlay" viewBox="0 0 900 260" preserveAspectRatio="xMidYMid slice" aria-hidden="true"></svg>
  <canvas id="scene-canvas"></canvas>
  <div class="hud-overlay">
    <div class="hud-left">
      <div class="hud-kicker"><span class="kicker-dot"></span>3D Telemetry Stage · Kinetic HUD</div>
      <div class="hud-title" id="hud-title"></div>
      <div class="hud-sub" id="hud-sub"></div>
      <div class="hud-pill" id="render-mode-pill">Initializing 3D Scene...</div>
    </div>
    <div class="hud-right">
      <div class="ring-val" id="ring-val">0.0%</div>
      <div class="ring-lbl" id="ring-lbl"></div>
    </div>
  </div>
  <div class="hud-legend" id="hud-legend"></div>
</div>

<script>
(function() {{
  const DATA = {payload_json};
  document.getElementById("hud-title").textContent = DATA.title;
  document.getElementById("hud-sub").textContent = DATA.subtitle;
  document.getElementById("ring-lbl").textContent = DATA.ringLabel;

  const reducedMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // Kinetic count-up for ring percentage (expo.out feel)
  const ringValEl = document.getElementById("ring-val");
  if (reducedMotion) {{
    ringValEl.textContent = DATA.ringPct.toFixed(1) + "%";
  }} else {{
    const countStart = performance.now();
    function tickCount(now) {{
      const p = Math.min(1, (now - countStart) / 950);
      const eased = p === 1 ? 1 : 1 - Math.pow(2, -10 * p);
      ringValEl.textContent = (DATA.ringPct * eased).toFixed(1) + "%";
      if (p < 1) requestAnimationFrame(tickCount);
    }}
    requestAnimationFrame(tickCount);
  }}

  const legend = document.getElementById("hud-legend");
  DATA.bars.slice(0, 6).forEach(function(b) {{
    const chip = document.createElement("span");
    chip.className = "legend-chip";
    chip.textContent = b.label + ": " + Number(b.value || 0).toFixed(1);
    legend.appendChild(chip);
  }});

  // Alendei-inspired concentric radar rings + traveling signal particles on Bezier arcs
  (function buildTelemetryRadar() {{
    const svg = document.getElementById("radar-overlay");
    const ns = "http://www.w3.org/2000/svg";
    const cx = 685, cy = 148;
    [52, 92, 134].forEach(function(r) {{
      const c = document.createElementNS(ns, "circle");
      c.setAttribute("cx", cx);
      c.setAttribute("cy", cy);
      c.setAttribute("r", r);
      c.setAttribute("fill", "none");
      c.setAttribute("stroke", "rgba(56, 189, 248, 0.16)");
      c.setAttribute("stroke-dasharray", "4 5");
      svg.appendChild(c);
    }});
    const targets = [
      [420, 65], [470, 195], [560, 52], [815, 78], [825, 205]
    ];
    targets.forEach(function(pt, idx) {{
      const mx = (cx + pt[0]) / 2;
      const my = (cy + pt[1]) / 2 + (idx % 2 === 0 ? -24 : 24);
      const d = "M" + cx + "," + cy + " Q" + mx + "," + my + " " + pt[0] + "," + pt[1];
      const path = document.createElementNS(ns, "path");
      path.setAttribute("d", d);
      path.setAttribute("fill", "none");
      path.setAttribute("stroke", idx % 2 === 0 ? "rgba(56,189,248,0.22)" : "rgba(251,113,133,0.20)");
      path.setAttribute("stroke-width", "1.2");
      svg.appendChild(path);

      const node = document.createElementNS(ns, "circle");
      node.setAttribute("cx", pt[0]);
      node.setAttribute("cy", pt[1]);
      node.setAttribute("r", "3");
      node.setAttribute("fill", idx % 2 === 0 ? "#38bdf8" : "#fb7185");
      svg.appendChild(node);

      if (!reducedMotion) {{
        const sig = document.createElementNS(ns, "circle");
        sig.setAttribute("r", "2.6");
        sig.setAttribute("fill", "#bae6fd");
        const anim = document.createElementNS(ns, "animateMotion");
        anim.setAttribute("dur", (2.4 + (idx % 3) * 0.6) + "s");
        anim.setAttribute("repeatCount", "indefinite");
        anim.setAttribute("begin", (idx * 0.4) + "s");
        anim.setAttribute("path", d);
        sig.appendChild(anim);
        svg.appendChild(sig);
      }}
    }});
  }})();

  const shell = document.getElementById("stage-shell");
  const canvas = document.getElementById("scene-canvas");
  const modePill = document.getElementById("render-mode-pill");
  let pointerX = 0, pointerY = 0;

  shell.addEventListener("mousemove", function(e) {{
    const rect = shell.getBoundingClientRect();
    pointerX = ((e.clientX - rect.left) / rect.width) * 2 - 1;
    pointerY = ((e.clientY - rect.top) / rect.height) * 2 - 1;
  }});
  shell.addEventListener("mouseleave", function() {{
    pointerX = 0;
    pointerY = 0;
  }});

  function easeOutExpo(x) {{
    return x >= 1 ? 1 : 1 - Math.pow(2, -10 * x);
  }}
  function easeOutBack(x) {{
    const c1 = 1.70158;
    const c3 = c1 + 1;
    return 1 + c3 * Math.pow(x - 1, 3) + c1 * Math.pow(x - 1, 2);
  }}

  function startCanvasFallback(reasonText) {{
    modePill.textContent = reasonText;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    let rafId = null;
    const startTime = performance.now();

    function resize() {{
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = shell.clientWidth * dpr;
      canvas.height = shell.clientHeight * dpr;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }}
    resize();
    window.addEventListener("resize", resize);

    function draw(now) {{
      const elapsed = ((now || performance.now()) - startTime) / 1000.0;
      const w = shell.clientWidth;
      const h = shell.clientHeight;
      ctx.clearRect(0, 0, w, h);

      ctx.strokeStyle = "rgba(56, 189, 248, 0.12)";
      ctx.lineWidth = 1;
      for (let i = -6; i <= 6; i++) {{
        ctx.beginPath();
        ctx.moveTo(w * 0.5 + i * 55 + pointerX * 14, h * 0.92);
        ctx.lineTo(w * 0.5 + i * 24, h * 0.44);
        ctx.stroke();
      }}

      const bars = DATA.bars;
      const maxV = Math.max(1, ...bars.map(b => Math.abs(Number(b.value || 0))));
      const baseX = w * 0.20;
      const spanW = Math.min(w * 0.54, bars.length * 52);
      const step = spanW / Math.max(1, bars.length);

      bars.forEach(function(b, idx) {{
        const prog = reducedMotion ? 1 : Math.min(1, Math.max(0, (elapsed - idx * 0.055) / 0.75));
        const eased = easeOutExpo(prog);
        const floatOff = reducedMotion ? 0 : Math.sin(elapsed * 1.4 + idx * 0.5) * 2.2;
        const norm = Math.max(0.08, Math.abs(Number(b.value || 0)) / maxV);
        const bh = Math.max(4, norm * (h * 0.42) * eased);
        const bx = baseX + idx * step + pointerX * 8;
        const by = h * 0.80 + pointerY * 4 + floatOff;
        const bw = Math.max(14, step * 0.56);
        const depth = 10;

        const grad = ctx.createLinearGradient(bx, by - bh, bx, by);
        if (b.highlight) {{
          grad.addColorStop(0, "#fb7185");
          grad.addColorStop(1, "#f59e0b");
        }} else {{
          grad.addColorStop(0, "#38bdf8");
          grad.addColorStop(1, "#4f46e5");
        }}
        ctx.fillStyle = grad;
        ctx.fillRect(bx, by - bh, bw, bh);

        ctx.fillStyle = b.highlight ? "rgba(253, 164, 175, 0.85)" : "rgba(125, 211, 252, 0.85)";
        ctx.beginPath();
        ctx.moveTo(bx, by - bh);
        ctx.lineTo(bx + depth, by - bh - depth * 0.6);
        ctx.lineTo(bx + bw + depth, by - bh - depth * 0.6);
        ctx.lineTo(bx + bw, by - bh);
        ctx.closePath();
        ctx.fill();
      }});

      const ringProg = reducedMotion ? 1 : Math.min(1, elapsed / 0.9);
      const ringScale = easeOutBack(ringProg);
      const cx = w * 0.84 + pointerX * 6;
      const cy = h * 0.60 + pointerY * 5 + (reducedMotion ? 0 : Math.sin(elapsed * 1.2) * 3.5);
      const rad = Math.min(48, h * 0.22) * ringScale;
      if (rad > 1) {{
        ctx.beginPath();
        ctx.arc(cx, cy, rad, 0, Math.PI * 2);
        ctx.strokeStyle = "rgba(99, 102, 241, 0.25)";
        ctx.lineWidth = 8;
        ctx.stroke();

        const endAng = -Math.PI / 2 + (Math.PI * 2 * (DATA.ringPct / 100.0) * easeOutExpo(ringProg));
        ctx.beginPath();
        ctx.arc(cx, cy, rad, -Math.PI / 2, endAng);
        ctx.strokeStyle = "#38bdf8";
        ctx.lineWidth = 8;
        ctx.lineCap = "round";
        ctx.stroke();
      }}

      if (!reducedMotion) {{
        rafId = requestAnimationFrame(draw);
      }}
    }}
    draw();
    window.addEventListener("beforeunload", function() {{
      if (rafId) cancelAnimationFrame(rafId);
      window.removeEventListener("resize", resize);
    }});
  }}

  function startThreeScene() {{
    if (typeof THREE === "undefined") {{
      startCanvasFallback("Isometric 3D Canvas Active");
      return;
    }}
    let renderer;
    try {{
      renderer = new THREE.WebGLRenderer({{ canvas: canvas, alpha: true, antialias: true, powerPreference: "high-performance" }});
    }} catch (err) {{
      startCanvasFallback("2D/3D Fallback (WebGL unavailable)");
      return;
    }}

    modePill.textContent = "Three.js WebGL 3D Active · Kinetic HUD";
    const scene = new THREE.Scene();
    const width = shell.clientWidth || 800;
    const height = shell.clientHeight || 260;
    const camera = new THREE.PerspectiveCamera(42, width / height, 0.1, 100);
    camera.position.set(0.6, 4.1, 9.2);
    camera.lookAt(0, 0.6, 0);

    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(width, height, false);

    const ambient = new THREE.AmbientLight(0x8ab4f8, 0.78);
    scene.add(ambient);
    const keyLight = new THREE.PointLight(0x38bdf8, 2.7, 28);
    keyLight.position.set(-4, 6, 6);
    scene.add(keyLight);
    const warmLight = new THREE.PointLight(0xfb7185, 2.1, 26);
    warmLight.position.set(5, 4, 4);
    scene.add(warmLight);

    const grid = new THREE.GridHelper(16, 22, 0x38bdf8, 0x1e293b);
    grid.position.y = -0.8;
    grid.material.opacity = 0.34;
    grid.material.transparent = true;
    scene.add(grid);

    const group = new THREE.Group();
    scene.add(group);

    const geometries = [];
    const materials = [];
    const barEntries = [];
    const bars = DATA.bars;
    const maxV = Math.max(1, ...bars.map(b => Math.abs(Number(b.value || 0))));
    const spacing = 0.68;
    const startX = -((bars.length - 1) * spacing) / 2 - 0.9;

    bars.forEach(function(b, idx) {{
      const norm = Math.max(0.12, Math.abs(Number(b.value || 0)) / maxV);
      const targetH = norm * 2.75;
      const geo = new THREE.BoxGeometry(0.42, 1.0, 0.42);
      const mat = new THREE.MeshStandardMaterial({{
        color: b.highlight ? 0xfb7185 : 0x38bdf8,
        emissive: b.highlight ? 0x9f1239 : 0x0369a1,
        emissiveIntensity: 0.45,
        roughness: 0.25,
        metalness: 0.55,
      }});
      geometries.push(geo);
      materials.push(mat);
      const mesh = new THREE.Mesh(geo, mat);
      mesh.position.set(startX + idx * spacing, -0.8, (idx % 2) * 0.22 - 0.11);
      group.add(mesh);
      barEntries.push({{ mesh: mesh, targetH: targetH, idx: idx }});
    }});

    const ringGroup = new THREE.Group();
    ringGroup.position.set(3.55, 0.85, 0.2);
    group.add(ringGroup);

    const ringBgGeo = new THREE.TorusGeometry(1.15, 0.08, 16, 64);
    const ringBgMat = new THREE.MeshStandardMaterial({{
      color: 0x334155,
      emissive: 0x1e1b4b,
      roughness: 0.4,
      metalness: 0.6,
    }});
    const ringBg = new THREE.Mesh(ringBgGeo, ringBgMat);
    ringGroup.add(ringBg);
    geometries.push(ringBgGeo);
    materials.push(ringBgMat);

    const arcAngle = Math.max(0.15, Math.PI * 2 * (DATA.ringPct / 100.0));
    const ringFgGeo = new THREE.TorusGeometry(1.15, 0.11, 18, 64, arcAngle);
    const ringFgMat = new THREE.MeshStandardMaterial({{
      color: 0x38bdf8,
      emissive: 0x0ea5e9,
      emissiveIntensity: 0.78,
      roughness: 0.2,
      metalness: 0.7,
    }});
    const ringFg = new THREE.Mesh(ringFgGeo, ringFgMat);
    ringFg.rotation.z = Math.PI / 2;
    ringGroup.add(ringFg);
    geometries.push(ringFgGeo);
    materials.push(ringFgMat);

    function onResize() {{
      const w = shell.clientWidth || 800;
      const h = shell.clientHeight || 260;
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h, false);
    }}
    window.addEventListener("resize", onResize);

    let rafId = null;
    const startTime = performance.now();

    function animate(now) {{
      const elapsed = ((now || performance.now()) - startTime) / 1000.0;

      // Staggered expo.out rise for each 3D bar + subtle ambient float
      barEntries.forEach(function(entry) {{
        const prog = reducedMotion ? 1 : Math.min(1, Math.max(0, (elapsed - entry.idx * 0.055) / 0.8));
        const eased = easeOutExpo(prog);
        const hCurr = Math.max(0.02, entry.targetH * eased);
        const floatY = reducedMotion ? 0 : Math.sin(elapsed * 1.3 + entry.idx * 0.45) * 0.035;
        entry.mesh.scale.y = hCurr;
        entry.mesh.position.y = -0.8 + hCurr / 2 + floatY;
      }});

      // Back.out pop-in + gentle float on orbital ring
      const ringProg = reducedMotion ? 1 : Math.min(1, Math.max(0, (elapsed - 0.15) / 0.85));
      const rScale = Math.max(0.01, easeOutBack(ringProg));
      ringGroup.scale.set(rScale, rScale, rScale);

      if (!reducedMotion) {{
        group.rotation.y += ((pointerX * 0.28 + Math.sin(elapsed * 0.55) * 0.07) - group.rotation.y) * 0.06;
        group.rotation.x += ((-pointerY * 0.12) - group.rotation.x) * 0.06;
        ringGroup.position.y = 0.85 + Math.sin(elapsed * 1.1) * 0.10;
        ringGroup.rotation.y = Math.sin(elapsed * 0.75) * 0.28;
        ringGroup.rotation.z = Math.sin(elapsed * 0.6) * 0.05;
      }} else {{
        group.rotation.y = 0.08;
      }}

      renderer.render(scene, camera);
      if (!reducedMotion) {{
        rafId = requestAnimationFrame(animate);
      }}
    }}
    animate();

    window.addEventListener("beforeunload", function() {{
      if (rafId) cancelAnimationFrame(rafId);
      window.removeEventListener("resize", onResize);
      geometries.forEach(g => g.dispose());
      materials.forEach(m => m.dispose());
      renderer.dispose();
    }});
  }}

  const script = document.createElement("script");
  script.src = "https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.min.js";
  script.async = true;
  script.onload = startThreeScene;
  script.onerror = function() {{
    startCanvasFallback("Isometric 3D Canvas Active");
  }};
  document.head.appendChild(script);
}})();
</script>
</body>
</html>
"""
    components.html(html, height=height, scrolling=False)
