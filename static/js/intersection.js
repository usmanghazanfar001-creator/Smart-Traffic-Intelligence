"use strict";
/* Animated canvas replay of a recorded simulation.
   Queue lengths, arrivals, departures and signal states all come from the timeline.
   Vehicle shapes, colours and motion between the 1 s steps are illustration only. */
const SIZE = 600, STOP = 218, GAP = 29, VISIBLE = 8;
const ANGLE = [0, Math.PI, Math.PI / 2, -Math.PI / 2]; // north, south, east, west (drawn as north, then rotated)
const PAINT = ["#2f81f7", "#22d3ee", "#e6eefc", "#fbbf24", "#a78bfa", "#34d399", "#fb7185"];
const LAMP_POS = [[208, 196], [392, 404], [404, 208], [196, 392]];
const LABEL_POS = [[120, 60], [480, 540], [500, 175], [100, 425]];

class Intersection {
  constructor(selector) {
    const host = document.querySelector(selector);
    this.canvas = document.createElement("canvas");
    this.canvas.setAttribute("role", "img");
    host.replaceChildren(this.canvas);
    const ratio = Math.min(window.devicePixelRatio || 1, 2);
    this.canvas.width = this.canvas.height = SIZE * ratio;
    this.ctx = this.canvas.getContext("2d");
    this.ctx.scale(ratio, ratio);
    this.calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    this.speed = () => 5;
    this.nextId = 0;
    this.reset({ t: 0, phase: "NS", state: "all_red", remaining: 0, queues: [0, 0, 0, 0] });
    this.idle = true;
    this.render();
  }

  car(y) { return { y, v: 0, colour: PAINT[(this.nextId++ * 3) % PAINT.length] }; }

  /* Place the queues instantly (first frame, scrubbing, restarting). */
  reset(f) {
    this.frame = f;
    this.queued = f.queues.map((q) => Array.from({ length: Math.min(q, VISIBLE) }, (_, i) => this.car(STOP - i * GAP)));
    this.leaving = [[], [], [], []];
  }

  /* Advance from the current frame, using every departure recorded in between. */
  apply(f, departed) {
    this.frame = f;
    for (let d = 0; d < 4; d++) {
      const queue = this.queued[d];
      for (let n = 0; n < departed[d]; n++) {
        const car = queue.shift() || this.car(150 - n * GAP); // arrived and left within the same step
        car.v = Math.max(car.v, 60);
        this.leaving[d].push(car);
      }
      const wanted = Math.min(f.queues[d], VISIBLE);
      queue.length = Math.min(queue.length, wanted);
      while (queue.length < wanted) {
        const last = queue[queue.length - 1];
        queue.push(this.car(Math.min(-20, last ? last.y - GAP : -20)));
      }
    }
  }

  step(dt) {
    const pace = Math.min(4, Math.max(1, Math.sqrt(this.speed())));
    const t = dt * pace;
    for (let d = 0; d < 4; d++) {
      this.queued[d].forEach((c, i) => {
        const room = STOP - i * GAP - c.y;
        if (room <= 0.5) { c.y += room; c.v = 0; return; }
        c.v = Math.min(c.v + 260 * t, 190, Math.sqrt(2 * 230 * room) + 12); // accelerate, then brake
        c.y += Math.min(room, c.v * t);
      });
      this.leaving[d].forEach((c) => { c.v = Math.min(c.v + 330 * t, 330); c.y += c.v * t; });
      this.leaving[d] = this.leaving[d].filter((c) => c.y < SIZE + 40);
    }
  }

  /* Runs only while playing, or briefly after a manual change, so pausing freezes the scene. */
  animate(ms = 900) {
    this.until = performance.now() + ms;
    if (this.raf) return;
    let before = performance.now();
    const loop = (now) => {
      this.step(Math.min(0.05, (now - before) / 1000));
      before = now;
      this.render();
      this.raf = this.timer || now < this.until ? requestAnimationFrame(loop) : null;
    };
    this.raf = requestAnimationFrame(loop);
  }

  lamp(group) {
    const f = this.frame;
    if (this.idle || f.phase !== group || f.state === "all_red") return "red";
    return f.state === "green" ? "green" : "amber";
  }

  box(x, y, w, h, r, fill) {
    const c = this.ctx;
    c.fillStyle = fill; c.beginPath(); c.roundRect(x, y, w, h, r); c.fill();
  }
  text(value, x, y, size, colour, weight = 400, align = "center") {
    const c = this.ctx;
    c.fillStyle = colour; c.textAlign = align; c.font = `${weight} ${size}px system-ui, sans-serif`; c.fillText(value, x, y);
  }

  road() {
    const c = this.ctx;
    this.box(0, 0, SIZE, SIZE, 0, "#081427");
    // scenery
    [[22, 110, 70, 80], [105, 120, 55, 60], [420, 20, 60, 50], [530, 90, 50, 70], [30, 470, 80, 55], [130, 520, 60, 55], [400, 420, 55, 45], [520, 400, 55, 90]].forEach(([x, y, w, h]) => {
      this.box(x, y, w, h, 6, "#0f2140");
      for (let wy = y + 10; wy < y + h - 8; wy += 16) for (let wx = x + 9; wx < x + w - 10; wx += 16) this.box(wx, wy, 6, 6, 1, (wx + wy) % 3 ? "#1d3a68" : "#3b6ea8");
    });
    this.box(230, 0, 140, SIZE, 0, "#1c2942");
    this.box(0, 230, SIZE, 140, 0, "#1c2942");
    ANGLE.forEach((angle) => {
      c.save(); c.translate(300, 300); c.rotate(angle); c.translate(-300, -300);
      c.strokeStyle = "#fbbf24"; c.lineWidth = 2; c.setLineDash([12, 10]);
      c.beginPath(); c.moveTo(300, 0); c.lineTo(300, 196); c.stroke(); c.setLineDash([]);
      for (let x = 236; x < 364; x += 18) this.box(x, 225, 10, 16, 1, "#ffffff2e"); // crossing
      this.box(232, 220, 66, 3, 1, "#e6eefc");
      c.restore();
    });
  }

  vehicle(car, moving) {
    const x = 255, y = car.y - 25; // y marks the front bumper; cars drive towards +y
    if (moving) {
      const beam = this.ctx.createLinearGradient(0, car.y, 0, car.y + 34);
      beam.addColorStop(0, "#fff6c455"); beam.addColorStop(1, "#fff6c400");
      this.ctx.fillStyle = beam; this.ctx.beginPath();
      this.ctx.moveTo(x + 2, car.y); this.ctx.lineTo(x - 5, car.y + 34); this.ctx.lineTo(x + 25, car.y + 34); this.ctx.lineTo(x + 18, car.y); this.ctx.fill();
    }
    this.box(x + 2, y + 3, 20, 25, 6, "#00000066");                    // shadow
    [[-2, 3], [18, 3], [-2, 16], [18, 16]].forEach(([a, b]) => this.box(x + a, y + b, 4, 7, 2, "#05080f"));
    this.box(x, y, 20, 25, 6, car.colour);
    this.box(x + 3, y + 5, 14, 4, 2, "#0b1730");                       // rear window
    this.box(x + 4, y + 10, 12, 5, 1, "#ffffff40");                    // roof
    this.box(x + 3, y + 15, 14, 6, 2, "#0b1730");                      // windscreen
    this.box(x + 2, y + 23, 4, 2, 1, "#fff6c4"); this.box(x + 14, y + 23, 4, 2, 1, "#fff6c4");
    const braking = !moving && car.v < 5;
    this.ctx.shadowColor = "#ff3b3b"; this.ctx.shadowBlur = braking ? 7 : 0;
    this.box(x + 2, y, 4, 2, 1, braking ? "#ff4d4d" : "#7f1d1d"); this.box(x + 14, y, 4, 2, 1, braking ? "#ff4d4d" : "#7f1d1d");
    this.ctx.shadowBlur = 0;
  }

  signal(d) {
    const c = this.ctx, [x, y] = LAMP_POS[d], state = this.lamp(d < 2 ? "NS" : "EW");
    this.box(x - 11, y - 28, 22, 56, 8, "#02060d");
    [["red", "#ff4d4d"], ["amber", "#fbbf24"], ["green", "#34f59a"]].forEach(([name, colour], i) => {
      const on = state === name;
      c.shadowColor = colour; c.shadowBlur = on ? 18 : 0;
      c.fillStyle = on ? colour : "#1b2638"; c.beginPath(); c.arc(x, y - 17 + i * 17, 6.5, 0, 7); c.fill();
    });
    c.shadowBlur = 0;
  }

  render() {
    const c = this.ctx, f = this.frame;
    this.road();
    ANGLE.forEach((angle, d) => {
      c.save(); c.translate(300, 300); c.rotate(angle); c.translate(-300, -300);
      this.queued[d].forEach((car) => this.vehicle(car, car.v > 20));
      this.leaving[d].forEach((car) => this.vehicle(car, true));
      c.restore();
    });
    for (let d = 0; d < 4; d++) {
      this.signal(d);
      const [x, y] = LABEL_POS[d], name = DIRS[d][0].toUpperCase() + DIRS[d].slice(1);
      this.box(x - 56, y - 22, 112, 52, 10, "#050d1bd9");
      this.text(name, x, y, 17, "#e6eefc", 700);
      this.text(`queue ${f.queues[d]}`, x, y + 21, 14, f.queues[d] > VISIBLE ? "#fbbf24" : "#8ea3c4");
    }
    const state = this.idle ? "idle" : f.state === "all_red" ? "ALL RED" : `${f.phase} ${f.state.toUpperCase()}`;
    const accent = this.idle || f.state === "all_red" ? "#ff4d4d" : f.state === "green" ? "#34f59a" : "#fbbf24";
    this.box(440, 38, 120, 72, 12, "#050d1be6");
    this.text(this.idle ? "–" : `${f.remaining}s`, 500, 76, 30, "#fff", 800);
    this.text(state, 500, 98, 12, accent, 700);
    this.text(`t = ${f.t}s`, 12, 590, 13, "#8ea3c4", 400, "left");
    this.canvas.setAttribute("aria-label", `four-way intersection, ${state}, queues ${f.queues.join(", ")}`);
  }

  load(timeline, onFrame) {
    this.stop(); this.timeline = timeline; this.onFrame = onFrame; this.idle = false; this.index = 0;
    this.reset(timeline[0]); this.render(); this.onFrame?.(0);
  }

  show(i) {
    const next = Math.max(0, Math.min(i, this.timeline.length - 1));
    const jump = next - this.index;
    if (jump < 0 || jump > 20 || this.calm) this.reset(this.timeline[next]);
    else if (jump > 0) {
      const departed = [0, 0, 0, 0];
      for (let k = this.index + 1; k <= next; k++) this.timeline[k].departed.forEach((n, d) => (departed[d] += n));
      this.apply(this.timeline[next], departed);
    }
    this.index = next;
    if (this.calm) this.render(); else this.animate();
    this.onFrame?.(next);
  }

  play(speed) {
    this.stop();
    this.speed = speed;
    if (this.index >= this.timeline.length - 1) this.show(0);
    const rate = speed();
    this.timer = setInterval(() => {
      this.show(this.index + (rate <= 5 ? 1 : Math.round(rate / 5)));
      if (this.index >= this.timeline.length - 1) { this.stop(); this.animate(1500); this.onStop?.(); }
    }, rate === 1 ? 1000 : 200);
    if (!this.calm) this.animate();
  }

  stop() { clearInterval(this.timer); this.timer = null; this.until = 0; }
}
