(() => {
  const colors = [
    ['#227c97', '#55bad0', '#b7e9ed'],
    ['#ad5346', '#e98061', '#ffd4ae']
  ];
  const cueColors = ['#f2c270', '#b8a0e5', '#86d2ad', '#8dcde7'];

  function paint(canvas, {index, start, span, position, beats = [], downbeat = 0, wave, cues = []}) {
    const ctx = canvas.getContext('2d');
    const {width, height} = canvas;
    const ruler = height - 22;
    const center = ruler / 2;
    const end = start + span;
    const x = seconds => (seconds - start) * width / span;
    const shades = colors[index];

    ctx.fillStyle = '#15181b';
    ctx.fillRect(0, 0, width, height);
    ctx.fillStyle = '#101315';
    ctx.fillRect(0, ruler, width, height - ruler);
    ctx.fillStyle = '#30363b';
    ctx.fillRect(0, center, width, 1);
    ctx.fillRect(0, ruler, width, 1);

    for (let i = 0; i < beats.length; i++) {
      const beat = beats[i];
      if (beat < start) continue;
      if (beat > end) break;
      const major = (i - downbeat) % 4 === 0;
      ctx.fillStyle = major ? '#535c63' : '#2d343a';
      ctx.fillRect(Math.round(x(beat)), 0, major ? 2 : 1, ruler);
    }

    if (wave?.seconds > 0) {
      wave.bands.forEach((band, layer) => {
        if (!band.length) return;
        const step = wave.seconds / band.length;
        const first = Math.max(0, Math.floor((start - wave.start) / step));
        const last = Math.min(band.length - 1, Math.ceil((end - wave.start) / step));
        if (last < first) return;
        const sampleX = i => x(wave.start + (i + .5) * step);
        const amplitude = i => Math.min(1, band[i] * 3) * center * (.89 - layer * .2);
        ctx.fillStyle = shades[layer];
        ctx.beginPath();
        ctx.moveTo(x(wave.start + first * step), center);
        for (let i = first; i <= last; i++) ctx.lineTo(sampleX(i), center - amplitude(i));
        ctx.lineTo(x(wave.start + (last + 1) * step), center);
        for (let i = last; i >= first; i--) ctx.lineTo(sampleX(i), center + amplitude(i));
        ctx.fill();
      });
    }

    ctx.font = '14px ui-monospace, monospace';
    ctx.textBaseline = 'middle';
    for (let second = Math.max(0, Math.ceil(start)); second <= end; second++) {
      const at = Math.round(x(second));
      ctx.fillStyle = '#697379';
      ctx.fillRect(at, ruler, 1, second % 2 === 0 ? 6 : 3);
      if (second % 2 !== 0 || at < 85 || at > width - 50) continue;
      ctx.fillStyle = '#a0aab2';
      ctx.fillText(Math.floor(second / 60) + ':' + String(second % 60).padStart(2, '0'), at + 5, ruler + 13);
    }

    for (const {slot, time} of cues) {
      if (time < start || time > end) continue;
      const at = x(time);
      ctx.fillStyle = cueColors[(slot - 1) % cueColors.length];
      ctx.fillRect(at, 0, 2, ruler);
      const badge = at > width - 25 ? at - 24 : at + 2;
      ctx.fillRect(badge, 1, 22, 20);
      ctx.fillStyle = '#15181b';
      ctx.fillText(String(slot), badge + 7, 11);
    }
    if (Number.isFinite(position) && position >= start && position <= end) {
      const at = Math.min(width - 2, Math.max(0, Math.round(x(position))));
      ctx.fillStyle = '#f1f2ee';
      ctx.fillRect(at, 0, 2, ruler + 7);
      ctx.beginPath();
      ctx.moveTo(at - 6, 0);
      ctx.lineTo(at + 8, 0);
      ctx.lineTo(at + 1, 8);
      ctx.fill();
    }
  }

  window.mixmasterWaveforms = {paint};
})();
