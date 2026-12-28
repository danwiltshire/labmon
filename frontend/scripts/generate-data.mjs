import { mkdir, writeFile } from 'node:fs/promises';

const generatedAt = new Date();
generatedAt.setSeconds(0, 0);
const latest = generatedAt.getTime() - 60 * 60 * 1000;
const sensors = [
  { name: 'Sensor 1', category: 'Environment', unit: 'C', base: 16.3, amplitude: 0.4 },
  { name: 'Sensor 2', category: 'Environment', unit: 'C', base: 17.1, amplitude: 0.5 },
  { name: 'Sensor 3', category: 'Hardware', unit: 'C', base: 42.1, amplitude: 0.7 },
];
const readings = [];

for (let minute = 780; minute >= 60; minute -= 1) {
  const time = new Date(latest - (minute - 60) * 60 * 1000);
  for (const [index, sensor] of sensors.entries()) {
    const wave = Math.sin((minute + index * 47) / 37) * sensor.amplitude;
    const jitter = Math.sin((minute + index * 101) * 1.7) * 0.16;
    readings.push({
      timestamp: time.toISOString(),
      name: sensor.name,
      category: sensor.category,
      value: Number((sensor.base + wave + jitter).toFixed(1)),
      unit: sensor.unit,
    });
  }
}

await mkdir(new URL('../public/', import.meta.url), { recursive: true });
await writeFile(
  new URL('../public/data.json', import.meta.url),
  `${JSON.stringify(readings, null, 2)}\n`,
);
