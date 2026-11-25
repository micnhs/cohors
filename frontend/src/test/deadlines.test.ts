import { describe, expect, it } from 'vitest';
import { escalationFor, formatRemaining, deadlineConsumedPct } from '../components/ui';
import { deadlineDaysFor } from '../review';

const H = 3_600_000;

describe('Fristen-Hilfsfunktionen', () => {
  it('formatiert Restzeit und Überfälligkeit', () => {
    expect(formatRemaining(2 * 24 * H + 5 * H)).toMatch(/^noch 2 T 5 h/);
    expect(formatRemaining(-3 * H)).toMatch(/^überfällig/);
  });

  it('eskaliert bei 50 / 75 / 90 % Fristverbrauch', () => {
    expect(escalationFor(49)).toBe(0);
    expect(escalationFor(50)).toBe(1);
    expect(escalationFor(75)).toBe(2);
    expect(escalationFor(90)).toBe(3);
  });

  it('berechnet den Fristverbrauch relativ zum Kenntnisdatum', () => {
    const start = Date.UTC(2025, 0, 1);
    const d = { startDate: new Date(start).toISOString(), dueDate: new Date(start + 10 * 24 * H).toISOString() };
    expect(Math.round(deadlineConsumedPct(d, start + 7.5 * 24 * H))).toBe(75);
  });

  it('leitet Meldefristen nach Art. 87 MDR aus der Kategorie ab', () => {
    expect(deadlineDaysFor('SPHT')).toBe(2);
    expect(deadlineDaysFor('DEATH_OR_SERIOUS_DETERIORATION')).toBe(10);
    expect(deadlineDaysFor('SERIOUS_INCIDENT')).toBe(15);
    expect(deadlineDaysFor('NON_SERIOUS')).toBeNull();
  });
});
