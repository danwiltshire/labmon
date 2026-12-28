import { Routes } from '@angular/router';

export const routes: Routes = [
  {
    path: 'temperature/current',
    loadComponent: () =>
      import('./screens/current-screen').then(({ CurrentScreen }) => CurrentScreen),
  },
  {
    path: 'temperature/historical',
    loadComponent: () =>
      import('./screens/historical-screen').then(({ HistoricalScreen }) => HistoricalScreen),
  },
  { path: '', redirectTo: 'temperature/current', pathMatch: 'full' },
  { path: '**', redirectTo: 'temperature/current' },
];
