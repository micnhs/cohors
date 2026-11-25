import { render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { App } from '../App';
import { setCurrentDemoUser } from '../auth/demoUsers';
import { Providers, createQueryClient } from '../providers';

/** Rendert die komplette App im Mock-Modus als Demo-Benutzer an einer Route. */
export function renderApp(route: string, userId: string) {
  setCurrentDemoUser(userId);
  return render(
    <MemoryRouter initialEntries={[route]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <Providers client={createQueryClient()}>
        <App />
      </Providers>
    </MemoryRouter>,
  );
}
