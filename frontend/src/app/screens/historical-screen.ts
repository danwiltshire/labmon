import {
  AfterViewInit,
  Component,
  ElementRef,
  ViewChild,
  computed,
  inject,
  signal,
} from '@angular/core';
import { LabmonDataService } from '../labmon-data.service';
import { DataPoint, SensorCategory } from '../models';

interface Plot {
  readonly name: string;
  readonly lines: string;
}

interface HistoricalGroup {
  readonly category: SensorCategory;
  readonly plots: readonly Plot[];
}

@Component({
  selector: 'app-historical-screen',
  templateUrl: './historical-screen.html',
})
export class HistoricalScreen implements AfterViewInit {
  @ViewChild('scroller') private scroller?: ElementRef<HTMLElement>;

  protected readonly data = inject(LabmonDataService);
  protected readonly atTop = signal(true);
  protected readonly atBottom = signal(false);
  protected readonly groups = computed<readonly HistoricalGroup[]>(() => {
    const now = this.data.now();
    const categories: readonly SensorCategory[] = ['Environment', 'Hardware'];
    return categories
      .map((category) => {
        const readings = this.data.data().filter((reading) => reading.category === category);
        const names = [...new Set(readings.map(({ name }) => name))];
        return {
          category,
          plots: names.map((name) =>
            this.makePlot(name, readings.filter((reading) => reading.name === name), now),
          ),
        };
      })
      .filter(({ plots }) => plots.length > 0);
  });

  ngAfterViewInit(): void {
    this.scroller?.nativeElement.focus({ preventScroll: true });
  }

  protected onScroll(event: Event): void {
    const scroller = event.currentTarget as HTMLElement;
    this.atTop.set(scroller.scrollTop === 0);
    this.atBottom.set(
      Math.abs(scroller.scrollTop + scroller.clientHeight - scroller.scrollHeight) <= 1,
    );
  }

  private makePlot(name: string, readings: readonly DataPoint[], now: number): Plot {
    const hour = 60 * 60 * 1000;
    const endHour = Math.floor(now / hour) * hour;
    const buckets = Array.from({ length: 12 }, (_, index) => {
      const start = endHour - (11 - index) * hour;
      const values = readings
        .filter(({ timestamp }) => {
          const time = Date.parse(timestamp);
          return time >= start && time < start + hour;
        })
        .map(({ value }) => value);
      return values.length
        ? values.reduce((total, value) => total + value, 0) / values.length
        : null;
    });
    const available = buckets.filter((value): value is number => value !== null);
    if (available.length === 0) {
      return {
        name,
        lines: ['- - - - -', '- - - - -', '- - - - -', '- - - - -', '- - - - -'].join('\n'),
      };
    }

    const minimum = Math.min(...available);
    const maximum = Math.max(...available);
    const range = maximum - minimum || 1;
    const grid = Array.from({ length: 5 }, () =>
      Array.from({ length: 12 }, () => ' '),
    );

    buckets.forEach((value, index) => {
      if (value !== null) {
        const row = 4 - Math.round(((value - minimum) / range) * 4);
        grid[row][index] = '*';
      }
    });

    const lines = grid.map((row, index) => {
      const value = maximum - (range / 4) * index;
      return `${value.toFixed(1)}  ${row.join('  ')}`;
    });
    const hours = Array.from({ length: 12 }, (_, index) => {
      const time = new Date(endHour - (11 - index) * hour);
      return time.getUTCHours().toString().padStart(2, '0');
    });
    lines.push(`      ${hours.join(' ')}`);

    return {
      name,
      lines: lines.join('\n'),
    };
  }
}
