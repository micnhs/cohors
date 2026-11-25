import { screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { renderApp } from './renderApp';

describe('Lernkreislauf-Seiten', () => {
  it('zeigt die Abweichungsanalyse', async () => {
    renderApp('/learning/dashboard', 'qa.horgan');
    expect(await screen.findByRole('heading', { name: /Abweichungsanalyse/ })).toBeInTheDocument();
  });

  it('zeigt Änderungsvorschläge mit Hinweis auf Change Control', async () => {
    renderApp('/learning/proposals', 'qa.horgan');
    expect(await screen.findByRole('heading', { name: /Änderungsvorschläge/ })).toBeInTheDocument();
    expect(screen.getByText(/Vier-Augen-Freigabe/)).toBeInTheDocument();
  });

  it('zeigt Gold-Set mit Versionierung für QA', async () => {
    renderApp('/learning/gold', 'qa.horgan');
    expect(await screen.findByRole('heading', { name: /Gold-Set & Präzedenzfälle/ })).toBeInTheDocument();
    expect(await screen.findByRole('button', { name: 'Neue Version einfrieren' })).toBeDisabled();
  });
});
