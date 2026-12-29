/* Perspective canvas layout, not a fabricated embedding projection or execution trace. */
export class SpatialScene {
  constructor(canvas, nodes, onSelect) {
    this.canvas = canvas;
    this.ctx = canvas.getContext("2d");
    this.nodes = nodes;
    this.onSelect = onSelect;
    this.yaw = 0.35;
    this.pitch = 0.25;
    this.zoom = 1;
    this.selected = 0;
    this.paused = matchMedia("(prefers-reduced-motion: reduce)").matches;
    this.abort = new AbortController();
    const options = { signal: this.abort.signal };
    canvas.addEventListener(
      "pointerdown",
      (e) => {
        this.pointer = {
          x: e.clientX,
          y: e.clientY,
          startX: e.clientX,
          startY: e.clientY,
        };
        canvas.setPointerCapture(e.pointerId);
      },
      options,
    );
    canvas.addEventListener(
      "pointermove",
      (e) => {
        if (!this.pointer) return;
        this.yaw += (e.clientX - this.pointer.x) * 0.006;
        this.pitch = Math.max(
          -0.7,
          Math.min(0.8, this.pitch + (e.clientY - this.pointer.y) * 0.004),
        );
        this.pointer.x = e.clientX;
        this.pointer.y = e.clientY;
      },
      options,
    );
    canvas.addEventListener(
      "pointerup",
      (e) => {
        if (
          this.pointer &&
          Math.hypot(
            e.clientX - this.pointer.startX,
            e.clientY - this.pointer.startY,
          ) < 5
        ) {
          const box = canvas.getBoundingClientRect();
          const hit = this.points?.find(
            (p) =>
              Math.hypot(
                p.x - (e.clientX - box.left),
                p.y - (e.clientY - box.top),
              ) <
              p.r + 10,
          );
          if (hit) {
            this.selected = hit.index;
            onSelect(hit.index);
          }
        }
        this.pointer = null;
      },
      options,
    );
    canvas.addEventListener(
      "wheel",
      (e) => {
        e.preventDefault();
        this.zoom = Math.max(0.45, Math.min(2, this.zoom - e.deltaY * 0.001));
      },
      { ...options, passive: false },
    );
    this.observer = new ResizeObserver(() => this.resize());
    this.observer.observe(canvas);
    this.resize();
    this.frame();
  }
  resize() {
    const box = this.canvas.getBoundingClientRect();
    this.w = box.width;
    this.h = box.height;
    const d = Math.min(devicePixelRatio, 2);
    this.canvas.width = this.w * d;
    this.canvas.height = this.h * d;
    this.ctx.setTransform(d, 0, 0, d, 0, 0);
  }
  project(x, y, z) {
    const a = x * Math.cos(this.yaw) - z * Math.sin(this.yaw),
      b = x * Math.sin(this.yaw) + z * Math.cos(this.yaw),
      c = y * Math.cos(this.pitch) - b * Math.sin(this.pitch),
      d = y * Math.sin(this.pitch) + b * Math.cos(this.pitch);
    const scale = (600 / (850 + d)) * this.zoom;
    return { x: this.w / 2 + a * scale, y: this.h * 0.44 + c * scale, scale };
  }
  reset() {
    this.yaw = 0.35;
    this.pitch = 0.25;
    this.zoom = 1;
  }
  frame() {
    if (this.disposed) return;
    this.animation = requestAnimationFrame(() => this.frame());
    if (!this.paused && !this.pointer) this.yaw += 0.0009;
    const c = this.ctx;
    c.clearRect(0, 0, this.w, this.h);
    c.strokeStyle = "#161c29";
    c.lineWidth = 0.6;
    for (let i = -700; i <= 700; i += 70) {
      for (const axis of [0, 1]) {
        const a = this.project(axis ? -700 : i, 210, axis ? i : -700),
          b = this.project(axis ? 700 : i, 210, axis ? i : 700);
        c.beginPath();
        c.moveTo(a.x, a.y);
        c.lineTo(b.x, b.y);
        c.stroke();
      }
    }
    this.points = this.nodes.map((node, index) => {
      const angle = index * 2.39996;
      const radius = index === 0 ? 0 : 200 + Math.sqrt(index) * 70;
      const p = this.project(
        Math.cos(angle) * radius,
        index === 0 ? -30 : Math.sin(index * 1.7) * 130,
        Math.sin(angle) * radius,
      );
      return { ...p, index, node, r: (index === 0 ? 100 : 24) * p.scale };
    });
    if (this.points.length) {
      const root = this.points[this.selected] || this.points[0];
      c.lineWidth = 1;
      for (const p of this.points) {
        c.strokeStyle = p.node.color + "55";
        c.beginPath();
        c.moveTo(root.x, root.y);
        c.lineTo(p.x, p.y);
        c.stroke();
      }
    }
    for (const p of [...this.points].sort((a, b) => a.scale - b.scale)) {
      c.save();
      c.translate(p.x, p.y);
      const color = p.node.color || "#22d3ee";
      c.strokeStyle = color;
      c.lineWidth = p.index === this.selected ? 2 : 1;
      if (p.index === 0) {
        const g = c.createRadialGradient(-p.r * 0.3, -p.r * 0.3, 0, 0, 0, p.r);
        g.addColorStop(0, "#93c5fd");
        g.addColorStop(0.6, "#657bb9");
        g.addColorStop(1, "#173443");
        c.fillStyle = g;
        c.beginPath();
        c.arc(0, 0, p.r, 0, Math.PI * 2);
        c.fill();
        for (let j = 0; j < 3; j++) {
          c.beginPath();
          c.ellipse(
            0,
            0,
            p.r * 1.25,
            p.r * (0.35 + j * 0.2),
            j + this.yaw,
            0,
            Math.PI * 2,
          );
          c.stroke();
        }
      } else {
        c.fillStyle = color + "88";
        c.beginPath();
        c.moveTo(0, -p.r);
        c.lineTo(p.r * 0.85, 0);
        c.lineTo(0, p.r);
        c.lineTo(-p.r * 0.85, 0);
        c.closePath();
        c.fill();
        c.stroke();
        c.beginPath();
        c.moveTo(-p.r * 0.85, 0);
        c.lineTo(p.r * 0.85, 0);
        c.lineTo(0, -p.r);
        c.lineTo(0, p.r);
        c.stroke();
      }
      if (p.index === this.selected) {
        c.strokeStyle = "#f4f4f5aa";
        c.beginPath();
        c.ellipse(0, 0, p.r * 1.5, p.r * 1.2, -0.5, 0, Math.PI * 2);
        c.stroke();
      }
      c.fillStyle = "#d4d4d8";
      c.font = "11px Consolas,monospace";
      c.textAlign = "center";
      c.fillText(p.node.short || p.node.label, 0, p.r + 21);
      c.restore();
    }
  }
  dispose() {
    this.disposed = true;
    cancelAnimationFrame(this.animation);
    this.observer.disconnect();
    this.abort.abort();
  }
}
