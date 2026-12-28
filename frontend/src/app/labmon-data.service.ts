import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { DestroyRef, Injectable, computed, inject, signal } from '@angular/core';
import { DataPoint, VersionInfo } from './models';

@Injectable({ providedIn: 'root' })
export class LabmonDataService {
  private readonly http = inject(HttpClient);
  private readonly destroyRef = inject(DestroyRef);
  private readonly clock = signal(Date.now());
  private readonly readings = signal<readonly DataPoint[]>([]);
  private readonly versionInfo = signal<VersionInfo | null>(null);

  readonly data = this.readings.asReadonly();
  readonly error = signal<string | null>(null);
  readonly version = computed(() => {
    const version = this.versionInfo()?.version;
    return version ? `v${version}` : '';
  });
  readonly now = this.clock.asReadonly();
  readonly latestTimestamp = computed(() => {
    const values = this.readings();
    if (values.length === 0) {
      return null;
    }

    return Math.max(...values.map(({ timestamp }) => Date.parse(timestamp)));
  });

  constructor() {
    this.http.get<VersionInfo>('/version.json').subscribe({
      next: (version) => this.versionInfo.set(version),
      error: (error: unknown) => this.error.set(this.messageFor(error, 'version data')),
    });

    const loadData = () =>
      this.http.get<readonly DataPoint[]>('/data.json').subscribe({
        next: (data) => this.readings.set(data),
        error: (error: unknown) =>
          this.error.set(this.messageFor(error, 'sensor data')),
      });

    loadData();
    const dataInterval = window.setInterval(loadData, 60_000);
    const interval = window.setInterval(() => this.clock.set(Date.now()), 30_000);
    this.destroyRef.onDestroy(() => {
      window.clearInterval(dataInterval);
      window.clearInterval(interval);
    });
  }

  readonly relativeLatestUpdate = computed(() => {
    const latest = this.latestTimestamp();
    if (latest === null) {
      return 'No update available';
    }

    const minutes = Math.max(0, Math.floor((this.clock() - latest) / 60_000));
    if (minutes === 0) {
      return 'now';
    }
    if (minutes < 60) {
      return `${minutes} minute${minutes === 1 ? '' : 's'} ago`;
    }

    const hours = Math.floor(minutes / 60);
    if (hours < 24) {
      return `${hours} hour${hours === 1 ? '' : 's'} ago`;
    }

    const days = Math.floor(hours / 24);
    return `${days} day${days === 1 ? '' : 's'} ago`;
  });

  readonly compactLatestUpdate = computed(() => {
    const latest = this.latestTimestamp();
    if (latest === null) {
      return '--';
    }

    const minutes = Math.max(0, Math.floor((this.clock() - latest) / 60_000));
    if (minutes < 1) {
      return '-<1m';
    }
    if (minutes < 60) {
      return `-${minutes}m`;
    }

    const hours = Math.floor(minutes / 60);
    if (hours < 24) {
      return `-${hours}h`;
    }

    return `-${Math.floor(hours / 24)}d`;
  });

  private messageFor(error: unknown, source: string): string {
    if (error instanceof HttpErrorResponse) {
      return `Unable to load ${source}: HTTP ${error.status || 'network error'}.`;
    }
    return `Unable to load ${source}.`;
  }
}
