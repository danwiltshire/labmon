export interface ScreenRoute {
  readonly path: `/temperature/${string}`;
  readonly label: string;
  readonly key: 'F1' | 'F2';
}

export const SCREEN_ROUTES = [
  { path: '/temperature/current', label: 'Current', key: 'F1' },
  { path: '/temperature/historical', label: 'Historical', key: 'F2' },
] as const satisfies readonly ScreenRoute[];
