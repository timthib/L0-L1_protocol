import { useEffect, useRef, useState, type ReactNode } from "react";
import * as THREE from "three";
import { makeStage, type Stage } from "./engine";

export type Chapter = { t: number; title: string; text: string };
export type Label = {
  anchor: THREE.Object3D;
  text: string;
  tone: string;
  show: (t: number) => number;
  /** Centre the tag on the anchor instead of above it. */
  center?: boolean;
  /** Index into `hotspots`: hovering or tapping the tag shows that explanation. */
  hotspot?: number;
  /** Extra class names. */
  cls?: string;
  /** World size (w, h) the tag should cover; the font scales with it. */
  fit?: [number, number];
  /** text is trusted HTML built by the scene (KaTeX output), not user input. */
  html?: boolean;
};
export type Hotspot = { object: THREE.Object3D; title: string; text: string; tone?: string };
export type BuiltScene = {
  duration: number;
  chapters: Chapter[];
  labels: Label[];
  update: (t: number, stage: Stage, portrait: boolean) => void;
  hotspots?: Hotspot[];
  /** Called when the hovered hotspot changes (null: none). */
  onHover?: (i: number | null) => void;
  /** For still scenes: switch a variant (for example the arm shown). */
  setVariant?: (v: string) => void;
  /** True while a transition still needs frames. */
  busy?: () => boolean;
  /** Live text for a label, read each frame (for numbers that change). */
  labelText?: (i: number, t: number) => string | null;
  /** Live extra class names for a label. */
  labelClass?: (i: number) => string | null;
};

type Props = {
  build: (stage: Stage) => BuiltScene;
  title: string;
  /** A still scene: no timeline, no caption bar; it renders when something changes. */
  still?: boolean;
  variant?: string;
  /** Controls shown above the canvas (for example a toggle). */
  controls?: ReactNode;
  /** Shown under a still scene. */
  note?: ReactNode;
  /** Aspect ratios for wide and narrow screens. */
  aspect?: { wide: string; narrow: string };
};

/**
 * Plays a timeline-driven three.js scene: play/pause, scrub, chapters, labels that follow 3D
 * objects, and explanations on hover (tap on a phone). Renders only while visible and needed.
 * With reduced motion it opens on the last frame.
 */
export function ScenePlayer({ build, title, still, variant, controls, note, aspect }: Props) {
  const host = useRef<HTMLDivElement>(null);
  const labelsRef = useRef<HTMLDivElement>(null);
  const api = useRef<{ seek: (t: number) => void; play: (p: boolean) => void; variant: (v: string) => void } | null>(null);
  const [time, setTime] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [duration, setDuration] = useState(1);
  const [chapters, setChapters] = useState<Chapter[]>([]);
  const [failed, setFailed] = useState(false);
  const [tip, setTip] = useState<{ i: number; x: number; y: number; title: string; text: string; tone?: string } | null>(null);

  useEffect(() => {
    const el = host.current;
    const lab = labelsRef.current;
    if (!el || !lab) return;
    let stage: Stage;
    try {
      stage = makeStage(el);
    } catch {
      setFailed(true);
      return;
    }
    const built = build(stage);
    setDuration(built.duration);
    setChapters(built.chapters);
    const hotspots = built.hotspots ?? [];
    let hovered: number | null = null;

    const showTip = (i: number | null, x = 0, y = 0) => {
      if (i !== hovered) {
        hovered = i;
        built.onHover?.(i);
        kick();
      }
      if (i == null) setTip(null);
      else setTip({ i, x, y, ...hotspots[i] });
    };

    const baseCls = built.labels.map(
      (l) => `scene-tag tone-${l.tone}${l.center ? " center" : ""}${l.hotspot != null ? " hot" : ""}${l.cls ? ` ${l.cls}` : ""}`,
    );
    const tags = built.labels.map((l, li) => {
      const d = document.createElement("span");
      d.className = baseCls[li];
      if (l.html) d.innerHTML = l.text;
      else d.textContent = l.text;
      if (l.hotspot != null) {
        const i = l.hotspot;
        const at = (ev: PointerEvent | MouseEvent) => {
          const r = el.getBoundingClientRect();
          showTip(i, ev.clientX - r.left, ev.clientY - r.top);
        };
        d.addEventListener("pointerenter", at);
        d.addEventListener("click", (ev) => {
          ev.stopPropagation();
          at(ev);
        });
      }
      lab.appendChild(d);
      return d;
    });
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let t = reduce || still ? built.duration : 0;
    let isPlaying = false;
    let onScreen = true;
    let last = performance.now();
    let raf = 0;
    let lastUi = 0;
    const v = new THREE.Vector3();
    const v2 = new THREE.Vector3();

    const render = () => {
      const portrait = el.clientHeight > el.clientWidth * 0.9;
      built.update(t, stage, portrait);
      stage.renderer.render(stage.scene, stage.camera);
      const w = el.clientWidth;
      const h = el.clientHeight;
      built.labels.forEach((l, i) => {
        const k = l.show(t);
        const tag = tags[i];
        if (k <= 0.01 || !l.anchor.visible) {
          tag.style.opacity = "0";
          tag.style.pointerEvents = "none";
          return;
        }
        const live = built.labelText?.(i, t);
        if (live != null && tag.textContent !== live) tag.textContent = live;
        const extra = built.labelClass?.(i);
        if (extra != null) {
          const cls = `${baseCls[i]} ${extra}`.trim();
          if (tag.className !== cls) tag.className = cls;
        }
        l.anchor.getWorldPosition(v);
        v.project(stage.camera);
        if (v.z > 1 || Math.abs(v.x) > 1.02 || Math.abs(v.y) > 1.02) {
          tag.style.opacity = "0";
          tag.style.pointerEvents = "none";
          return;
        }
        tag.style.opacity = String(k);
        tag.style.pointerEvents = l.hotspot != null ? "auto" : "none";
        let x = ((v.x + 1) / 2) * w;
        let y = ((1 - v.y) / 2) * h;
        if (l.fit) {
          l.anchor.getWorldPosition(v2);
          v2.x += 1;
          v2.project(stage.camera);
          const ppu = Math.abs(((v2.x + 1) / 2) * w - x);
          tag.style.width = `${l.fit[0] * ppu}px`;
          tag.style.height = `${l.fit[1] * ppu}px`;
          tag.style.fontSize = `${Math.max(7.5, Math.min(14, ppu * 0.27))}px`;
        }
        if (l.center) {
          tag.style.transform = `translate(-50%, -50%) translate(${x}px, ${y}px)`;
        } else {
          const half = tag.offsetWidth / 2 + 6;
          x = Math.min(w - half, Math.max(half, x));
          y = Math.max(tag.offsetHeight + 6, y - 10);
          tag.style.transform = `translate(-50%, -100%) translate(${x}px, ${y}px)`;
        }
      });
    };

    const loop = (now: number) => {
      raf = 0;
      const dt = Math.min(0.05, (now - last) / 1000);
      last = now;
      if (isPlaying) {
        t += dt;
        if (t >= built.duration) {
          t = built.duration;
          isPlaying = false;
          setPlaying(false);
        }
      }
      render();
      if (!still && (now - lastUi > 100 || !isPlaying)) {
        setTime(t);
        lastUi = now;
      }
      if (onScreen && (isPlaying || built.busy?.())) raf = requestAnimationFrame(loop);
    };
    function kick() {
      if (!raf) {
        last = performance.now();
        raf = requestAnimationFrame(loop);
      }
    }
    api.current = {
      seek: (x) => {
        t = Math.min(built.duration, Math.max(0, x));
        kick();
      },
      play: (p) => {
        if (p && t >= built.duration) t = 0;
        isPlaying = p;
        setPlaying(p);
        kick();
      },
      variant: (x) => {
        built.setVariant?.(x);
        kick();
      },
    };

    // Hover and tap on 3D objects.
    const ray = new THREE.Raycaster();
    const ndc = new THREE.Vector2();
    const targets = hotspots.map((h) => h.object);
    const pick = (ev: PointerEvent) => {
      if (!targets.length) return;
      const tgt = ev.target as HTMLElement | null;
      if (tgt?.closest?.(".scene-tag.hot, .scene-tip")) return;
      const r = el.getBoundingClientRect();
      ndc.set(((ev.clientX - r.left) / r.width) * 2 - 1, -((ev.clientY - r.top) / r.height) * 2 + 1);
      ray.setFromCamera(ndc, stage.camera);
      const hit = ray.intersectObjects(targets, true).find((x) => x.object.visible);
      if (!hit) {
        if (ev.type === "pointerdown" || ev.pointerType === "mouse") showTip(null);
        return;
      }
      let o: THREE.Object3D | null = hit.object;
      let i = -1;
      while (o && i < 0) {
        i = targets.indexOf(o);
        o = o.parent;
      }
      if (i >= 0) showTip(i, ev.clientX - r.left, ev.clientY - r.top);
    };
    const leave = () => showTip(null);
    el.addEventListener("pointermove", pick);
    el.addEventListener("pointerdown", pick);
    el.addEventListener("pointerleave", leave);

    const ro = new ResizeObserver(() => {
      stage.resize();
      kick();
    });
    ro.observe(el);
    const io = new IntersectionObserver(
      (entries) => {
        onScreen = entries[0]?.isIntersecting ?? true;
        if (onScreen) {
          if (!still && !reduce && t === 0 && !isPlaying) api.current?.play(true);
          kick();
        }
      },
      { threshold: 0.35 },
    );
    io.observe(el);
    kick();
    return () => {
      ro.disconnect();
      io.disconnect();
      el.removeEventListener("pointermove", pick);
      el.removeEventListener("pointerdown", pick);
      el.removeEventListener("pointerleave", leave);
      if (raf) cancelAnimationFrame(raf);
      tags.forEach((d) => d.remove());
      stage.dispose();
      api.current = null;
    };
  }, [build, still]);

  useEffect(() => {
    if (variant != null) api.current?.variant(variant);
  }, [variant]);

  const current = [...chapters].reverse().find((c) => time >= c.t - 0.001) ?? chapters[0];
  const idx = current ? chapters.indexOf(current) : 0;

  if (failed) {
    return <p className="note">This animation needs WebGL, which this browser does not offer.</p>;
  }

  const style = aspect
    ? ({ "--scene-aspect": aspect.wide, "--scene-aspect-narrow": aspect.narrow } as React.CSSProperties)
    : undefined;

  return (
    <figure className={`scene${still ? " scene-still" : ""}`} aria-label={title} style={style}>
      {controls ? <div className="scene-controls">{controls}</div> : null}
      <div className="scene-canvas" ref={host}>
        <div className="scene-labels" ref={labelsRef} aria-hidden="true" />
        {tip ? (
          <div
            className={`scene-tip tone-${tip.tone ?? "plain"}`}
            style={{ "--x": `${tip.x}px`, "--y": `${tip.y}px` } as React.CSSProperties}
            role="tooltip"
          >
            <button type="button" className="scene-tip-close" aria-label="Close" onClick={() => setTip(null)}>
              ×
            </button>
            <h4>{tip.title}</h4>
            <p>{tip.text}</p>
          </div>
        ) : null}
      </div>
      {still ? (
        note ? <figcaption className="scene-note">{note}</figcaption> : null
      ) : (
        <>
          {current ? (
            <div className="scene-caption" key={current.title} aria-live="polite">
              <p className="scene-step">
                {idx + 1} / {chapters.length}
              </p>
              <h3>{current.title}</h3>
              <p>{current.text}</p>
            </div>
          ) : null}
          <div className="scene-bar">
            <button type="button" className="scene-btn" onClick={() => api.current?.play(!playing)} aria-label={playing ? "Pause" : "Play"}>
              {playing ? "❚❚" : "▶"}
            </button>
            <div className="scene-track">
              <input
                type="range"
                min={0}
                max={duration}
                step={0.01}
                value={time}
                aria-label="Position in the animation"
                onChange={(e) => {
                  api.current?.play(false);
                  api.current?.seek(Number(e.target.value));
                }}
              />
              <div className="scene-marks" aria-hidden="true">
                {chapters.map((c) => (
                  <span key={c.t} style={{ left: `${(c.t / duration) * 100}%` }} />
                ))}
              </div>
            </div>
            <div className="scene-chapters">
              {chapters.map((c, i) => (
                <button
                  key={c.t}
                  type="button"
                  aria-current={i === idx}
                  aria-label={`Chapter ${i + 1}: ${c.title}`}
                  onClick={() => {
                    api.current?.seek(c.t + 0.01);
                    api.current?.play(true);
                  }}
                >
                  {i + 1}
                </button>
              ))}
            </div>
          </div>
        </>
      )}
    </figure>
  );
}
