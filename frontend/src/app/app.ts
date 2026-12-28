import { Component, HostListener, inject } from '@angular/core';
import { Router, RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { LabmonDataService } from './labmon-data.service';
import { SCREEN_ROUTES } from './screen-routes';

@Component({
  imports: [RouterLink, RouterLinkActive, RouterOutlet],
  selector: 'app-root',
  styleUrl: './app.css',
  templateUrl: './app.html',
})
export class App {
  protected readonly data = inject(LabmonDataService);
  protected readonly router = inject(Router);
  protected readonly screens = SCREEN_ROUTES;
  protected readonly theme = 'amber' as const;

  @HostListener('window:keydown', ['$event'])
  protected handleKeyboard(event: KeyboardEvent): void {
    if (event.key === 'Tab') {
      event.preventDefault();
      this.navigateToAdjacent(event.shiftKey ? -1 : 1);
      return;
    }

    const screen = this.screens.find(({ key }) => key === event.key);
    if (screen) {
      event.preventDefault();
      void this.router.navigateByUrl(screen.path);
    }
  }

  private navigateToAdjacent(offset: number): void {
    const activeIndex = this.screens.findIndex(({ path }) => path === this.router.url);
    const nextIndex = (activeIndex + offset + this.screens.length) % this.screens.length;
    void this.router.navigateByUrl(this.screens[nextIndex].path);
  }
}
