import { Component, computed, inject } from '@angular/core';
import { LabmonDataService } from '../labmon-data.service';
import { DataPoint, SensorCategory } from '../models';

interface SensorGroup {
  readonly category: SensorCategory;
  readonly readings: readonly DataPoint[];
}

@Component({
  selector: 'app-current-screen',
  templateUrl: './current-screen.html',
})
export class CurrentScreen {
  protected readonly data = inject(LabmonDataService);
  protected readonly groups = computed<readonly SensorGroup[]>(() => {
    const latest = new Map<string, DataPoint>();
    for (const reading of this.data.data()) {
      const previous = latest.get(reading.name);
      if (!previous || Date.parse(reading.timestamp) > Date.parse(previous.timestamp)) {
        latest.set(reading.name, reading);
      }
    }

    const categories: readonly SensorCategory[] = ['Environment', 'Hardware'];
    return categories
      .map((category) => ({
        category,
        readings: [...latest.values()].filter((reading) => reading.category === category),
      }))
      .filter(({ readings }) => readings.length > 0);
  });
}
