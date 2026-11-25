import { createLightTheme, type BrandVariants, type Theme } from '@fluentui/react-components';

export const COHORS_NAVY = '#13224A';
export const COHORS_ACCENT = '#C0612E';

/** Markenrampe um Cohors-Navy (#13224A = Stufe 80, Fluent-Standard für Primärflächen). */
export const cohorsBrand: BrandVariants = {
  10: '#020409',
  20: '#060B19',
  30: '#091024',
  40: '#0B142E',
  50: '#0E1937',
  60: '#101D40',
  70: '#0F1B3C',
  80: '#13224A',
  90: '#26345F',
  100: '#3B4874',
  110: '#525E89',
  120: '#6B769E',
  130: '#868FB4',
  140: '#A3AAC9',
  150: '#C2C7DE',
  160: '#E2E5F1',
};

export const cohorsTheme: Theme = {
  ...createLightTheme(cohorsBrand),
  // Links und Fokus etwas heller als Navy, damit sie auf Weiß klar als interaktiv erkennbar bleiben.
  colorBrandForegroundLink: '#26345F',
  colorBrandForegroundLinkHover: COHORS_NAVY,
};

/** CSS-Variablen für Komponenten außerhalb des Fluent-Token-Systems (Stepper, PII-Marker, Akzente). */
export const cohorsCssVars = {
  '--cohors-navy': COHORS_NAVY,
  '--cohors-accent': COHORS_ACCENT,
  '--cohors-accent-soft': '#F6E3D8',
} as Record<string, string>;
