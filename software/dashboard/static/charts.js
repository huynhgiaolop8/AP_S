// Canvas sizes follow their panel, including when the user moves between monitors.
export function plot(canvas, series, kind, empty, threshold = null) {
  const width = canvas.clientWidth, height = canvas.clientHeight;
  if (!width || !height) return;
  const ratio = window.devicePixelRatio || 1;
  canvas.width = Math.round(width * ratio);
  canvas.height = Math.round(height * ratio);
  const ctx = canvas.getContext("2d");
  ctx.scale(ratio, ratio);
  const csi = kind === "csi", signal = kind === "rssi";
  const color = csi ? "#7758ce" : "#008d80";
  const left = 36, right = width - 19, top = 12, bottom = height - 30;
  const x = v => csi ? left + v / 63 * (right-left) : right - v / 30 * (right-left);
  let min = 0;
  const values = series.map(item => item[1]);
  let max;
  if (signal) {
    min = values.length ? Math.floor((Math.min(...values)-3) / 5) * 5 : -100;
    max = values.length ? Math.min(0, Math.ceil((Math.max(...values)+3) / 5)*5) : -20;
    min = Math.min(min, max - 15);
  } else if (csi) {
    max = values.length ? Math.max(4, Math.ceil(Math.max(...values) / 4)*4) : 64;
  } else {
    max = Math.ceil(5 * Math.max(0.5, threshold * 1.25, ...values)) / 5;
  }
  const y = v => bottom - (v - min) / (max - min) * (bottom-top);
  ctx.font = '12px "Segoe UI", sans-serif';
  ctx.textAlign = "right";
  ctx.textBaseline = "middle";
  ctx.fillStyle = "#708295";
  for (let i = 0; i <= 4; i++) {
    const level = min + (max-min)*i/4;
    const py = Math.round(y(level)) + 0.5;
    ctx.fillStyle = "#e8edf1";
    ctx.fillRect(left, py, right-left, 1);
    ctx.fillStyle = "#708295";
    ctx.fillText(kind === "score" ? level.toFixed(2) : Math.round(level), left - 8, py);
  }
  ctx.textAlign = "center";
  const ticks = csi ? [0, 16, 32, 48, 63] : [30, 20, 10, 0];
  for (const tick of ticks) {
    ctx.fillText(csi ? tick : `${-tick} s`, x(tick), bottom + 17);
  }
  if (threshold !== null) {
    ctx.setLineDash([5, 4]);
    ctx.strokeStyle = "#d08928";
    ctx.beginPath();
    ctx.moveTo(left, y(threshold));
    ctx.lineTo(right, y(threshold));
    ctx.stroke();
    ctx.setLineDash([]);
  }
  if (!series.length) {
    ctx.font = '14px "Segoe UI", sans-serif';
    const length = Math.min(width - 16, ctx.measureText(empty).width + 24);
    const middle = (left + right) / 2;
    ctx.fillStyle = "white";
    ctx.fillRect(middle - length/2, (top+bottom)/2 - 17, length, 34);
    ctx.fillStyle = "#66798d";
    ctx.fillText(empty, middle, (top+bottom)/2, length - 16);
    return;
  }

  const fill = ctx.createLinearGradient(0, top, 0, bottom);
  fill.addColorStop(0, color + "38");
  fill.addColorStop(1, color + "03");
  ctx.strokeStyle = color;
  ctx.lineWidth = 2;
  ctx.lineJoin = "round";
  const points = series.map(([v, strength]) => [x(v), y(strength)]);
  let first = 0;
  for (let i = 0; i < points.length; i++) {
    // Leave a gap where no frames arrived, rather than inventing intermediate samples.
    if (i + 1 < points.length && (csi || series[i][0] - series[i+1][0] < 2)) continue;
    ctx.beginPath();
    ctx.moveTo(...points[first]);
    for (let j = first + 1; j <= i; j++) ctx.lineTo(...points[j]);
    ctx.stroke();
    ctx.lineTo(points[i][0], bottom);
    ctx.lineTo(points[first][0], bottom);
    ctx.closePath();
    ctx.fillStyle = fill;
    ctx.fill();
    if (first === i || !csi) {
      ctx.fillStyle = color;
      ctx.beginPath();
      ctx.arc(...points[i], 3, 0, Math.PI*2);
      ctx.fill();
    }
    first = i+1;
  }
}
