import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { mockApi } from '../mock/mockApi';
import { setCurrentDemoUser } from '../auth/demoUsers';
import { renderApp } from './renderApp';

describe('Produktdatenbank', () => {
  it('zeigt Aufbau und grenzwertnahe Chargen-QA des ICD-Loses', async () => {
    const user = userEvent.setup();
    renderApp('/products/DVL', 'dr.mueller');
    expect(await screen.findByRole('heading', { name: /Dunvoral ICD/ })).toBeInTheDocument();
    expect(screen.getByText(/nur für Demo\/Test/)).toBeInTheDocument();
    expect(screen.getByRole('table', { name: 'Stückliste' })).toHaveTextContent('Batteriezelle');

    await user.click(screen.getByRole('tab', { name: 'Chargen-QA' }));
    await user.click(await screen.findByRole('link', { name: 'DVL-2507-018' }));
    const qa = await screen.findByRole('table', { name: 'Chargenprüfungen' });
    expect(within(qa).getAllByText('grenzwertnah').length).toBeGreaterThan(0);
  });
});

describe('Technische Korrelation im Fall', () => {
  it('ordnet eine Stent-Thrombose aus Los JLD-2025-139 chargenbezogen zu und zitiert das Chargenprotokoll', async () => {
    const user = userEvent.setup();
    setCurrentDemoUser('dr.mueller');
    const sig = await mockApi.createSignal({
      sourceType: 'HOSPITAL',
      jurisdiction: 'EU',
      title: 'Klinikmeldung: Tod nach akuter Stent-Thrombose',
      narrative: 'Patient, 64 J., Jelmoran DES 3,0 x 18 mm. 9 Tage später akute Stent-Thrombose, Patient verstorben.',
      reporter: 'Klinikum Beispielhausen',
      device: { udiDi: '04260123450029', tradeName: 'Jelmoran DES', lot: 'JLD-2025-139' },
      awarenessDate: new Date().toISOString(),
    });
    expect(sig.caseId).toBeTruthy();
    renderApp(`/cases/${sig.caseId}`, 'dr.mueller');
    await user.click(await screen.findByRole('tab', { name: 'Korrelationen' }));
    expect(await screen.findByText('Technische Korrelation (Produktdatenbank)')).toBeInTheDocument();
    expect(screen.getByText('Ursache plausibel chargenbezogen')).toBeInTheDocument();
    expect(screen.getAllByText('LR-JLD-2025-139').length).toBeGreaterThan(0);
  });
});
