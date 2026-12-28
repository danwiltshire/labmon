export type SensorCategory = 'Environment' | 'Hardware';

export interface DataPoint {
  readonly timestamp: string;
  readonly name: string;
  readonly category: SensorCategory;
  readonly value: number;
  readonly unit: string;
}

export interface VersionInfo {
  readonly version: string;
}

export type ThemeName = 'amber';
