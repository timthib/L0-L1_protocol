import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { makeStage, type Stage } from "./engine";

export type Chapter = { t: number; title: string; text: string };
export type Label = { anchor: THREE.Object3D; text: string; tone: string; show: (t: number) => number };
export type BuiltScene = {
  duration: number;
  chapters: Chapter[];
  labels: Label[];
  update: (t: number, stage: Stage, portrait: boolean) => void;
};

/**
 * Plays a timeline-driven three.js scene: play/pause, scrub, chapters, labels that follow 3D objects.
 * Renders only while visible on screen and playing. With reduced motion it opens on the last frame.
 */
export function ScenePlayer({ build, title }: { build: (stage: Stage) => BuiltScene; title: string }) {
  const host = useRef<HTMLDivElement>(null);
  const labelsRef = useRef<HTMLDivElement>(null);
  const api = useRef<{ seek: (t: number) => void; play: (p: boolean) => void } | null>(null);
  const [time, setTime] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [duration, setDuration] = useState(1);
  const [chapters, setChapters] = useState<Chapter[]>([]);
  const [failed, setFailed] = useState(false);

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
    const tags = built.labels.map((l) => {
      const d = document.createElement("span");
      d.className = `scene-tag tone-${l.tone}`;
      d.textContent = l.text;
      lab.appendChild(d);
      return d;
    });
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let t = reduce ? built.duration : 0;
    let isPlaying = false;
    let onScreen = true;
    let last = performance.now();
    let raf = 0;
    let lastUi = 0;
    const v = new THREE.Vector3();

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
          return;
        }
        l.anchor.getWorldPosition(v);
        v.project(stage.camera);
        if (v.z > 1) {
          tag.style.opacity = "0";
          return;
        }
        tag.style.opacity = String(k);
        const half = tag.offsetWidth / 2 + 6;
        const x = Math.min(w - half, Math.max(half, ((v.x + 1) / 2) * w));
        const y = Math.max(tag.offsetHeight + 6, ((1 - v.y) / 2) * h - 10);
        tag.style.transform = `translate(-50%, -100%) translate(${x}px, ${y}px)`;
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
      if (now - lastUi > 100 || !isPlaying) {
        setTime(t);
        lastUi = now;
      }
      if (isPlaying && onScreen) raf = requestAnimationFrame(loop);
    };
    const kick = () => {
      if (!raf) {
        last = performance.now();
        raf = requestAnimationFrame(loop);
      }
    };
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
    };

    const ro = new ResizeObserver(() => {
      stage.resize();
      kick();
    });
    ro.observe(el);
    const io = new IntersectionObserver(
      (entries) => {
        onScreen = entries[0]?.isIntersecting ?? true;
        if (onScreen) {
          if (!reduce && t === 0 && !isPlaying) api.current?.play(true);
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
      if (raf) cancelAnimationFrame(raf);
      tags.forEach((d) => d.remove());
      stage.dispose();
      api.current = null;
    };
  }, [build]);

  const current = [...chapters].reverse().find((c) => time >= c.t - 0.001) ?? chapters[0];
  const idx = current ? chapters.indexOf(current) : 0;

  if (failed) {
    return <p className="note">This animation needs WebGL, which this browser does not offer.</p>;
  }

  return (
    <figure className="scene" aria-label={title}>
      <div className="scene-canvas" ref={host}>
        <div className="scene-labels" ref={labelsRef} aria-hidden="true" />
      </div>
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
    </figure>
  );
}
