import type { Me, Role } from '../api/types';
import { tr } from '../i18n';

/** Demo-Benutzer für den lokalen Modus (Header X-Demo-User). Muss mit den Seed-Benutzern des Backends übereinstimmen. */
export interface DemoUser extends Me {
  /** Localised job description (resolved at access time). */
  readonly title: string;
}

function demoUser(id: string, displayName: string, titleKey: string, roles: Role[]): DemoUser {
  return {
    id,
    displayName,
    roles,
    get title() {
      return tr(`pages:demoUsers.${titleKey}`);
    },
  };
}

export const DEMO_USERS: DemoUser[] = [
  demoUser('dr.mueller', 'Dr. Anna Müller', 'mueller', ['MedicalReviewer']),
  demoUser('dr.fischer', 'Dr. Tobias Fischer', 'fischer', ['MedicalReviewer']),
  demoUser('s.schmidt', 'Sabine Schmidt', 'schmidt', ['RAReviewer']),
  demoUser('j.keller', 'Jonas Keller', 'keller', ['RAReviewer', 'PRRC']),
  demoUser('dr.weber', 'Dr. Petra Weber', 'weber', ['PRRC']),
  demoUser('k.becker', 'Klaus Becker', 'becker', ['Auditor']),
  demoUser('qa.horgan', 'Maria Horgan', 'horgan', ['QA']),
  demoUser('admin', 'Admin', 'admin', ['Admin']),
];

const STORAGE_KEY = 'pms.demoUser';
let currentId: string = DEMO_USERS[0].id;
try {
  const stored = typeof localStorage !== 'undefined' ? localStorage.getItem(STORAGE_KEY) : null;
  if (stored && DEMO_USERS.some((u) => u.id === stored)) currentId = stored;
} catch {
  /* ignore */
}

export function getCurrentDemoUser(): DemoUser {
  return DEMO_USERS.find((u) => u.id === currentId) ?? DEMO_USERS[0];
}

export function setCurrentDemoUser(id: string) {
  currentId = id;
  try {
    localStorage.setItem(STORAGE_KEY, id);
  } catch {
    /* ignore */
  }
}

export function demoUserName(id: string): string {
  return DEMO_USERS.find((u) => u.id === id)?.displayName ?? id;
}

export function hasRole(me: { roles: Role[] } | null | undefined, ...roles: Role[]): boolean {
  if (!me) return false;
  return roles.some((r) => me.roles.includes(r));
}
