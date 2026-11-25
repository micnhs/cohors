/**
 * Minimaler PDF-Generator für den Mock (einseitig, Helvetica, WinAnsi).
 * Erzeugt gültige PDF-1.4-Bytes mit korrekter xref-Tabelle – ausreichend für iframe-Vorschau und Download.
 */
function esc(s: string): string {
  return s.replace(/\\/g, '\\\\').replace(/\(/g, '\\(').replace(/\)/g, '\\)');
}

function wrap(line: string, width = 92): string[] {
  if (line.length <= width) return [line];
  const out: string[] = [];
  let cur = '';
  for (const w of line.split(/\s+/)) {
    if ((cur + ' ' + w).trim().length > width) {
      if (cur) out.push(cur);
      cur = w;
    } else cur = (cur + ' ' + w).trim();
  }
  if (cur) out.push(cur);
  return out;
}

/** Latin-1-Bytes (Umlaute bleiben über WinAnsiEncoding erhalten). */
function latin1(s: string): Uint8Array<ArrayBuffer> {
  const b = new Uint8Array(s.length);
  for (let i = 0; i < s.length; i++) {
    const c = s.charCodeAt(i);
    b[i] = c < 256 ? c : 63;
  }
  return b;
}

export function makePdfBytes(title: string, lines: string[]): Uint8Array<ArrayBuffer> {
  const all = [title, '', ...lines].flatMap((l) => wrap(l)).slice(0, 60);
  const ops = ['BT', '/F1 10 Tf', '13 TL', '50 800 Td'];
  all.forEach((l, i) => {
    if (i === 0) ops.push('/F1 14 Tf', `(${esc(l)}) Tj`, '/F1 10 Tf', 'T*');
    else ops.push(`(${esc(l)}) Tj`, 'T*');
  });
  ops.push('ET');
  const stream = ops.join('\n');
  const objs = [
    '<< /Type /Catalog /Pages 2 0 R >>',
    '<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
    '<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>',
    '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>',
    `<< /Length ${latin1(stream).length} >>\nstream\n${stream}\nendstream`,
  ];
  let body = '%PDF-1.4\n';
  const offsets: number[] = [];
  objs.forEach((o, i) => {
    offsets.push(latin1(body).length);
    body += `${i + 1} 0 obj\n${o}\nendobj\n`;
  });
  const xref = latin1(body).length;
  body += `xref\n0 ${objs.length + 1}\n0000000000 65535 f \n`;
  for (const off of offsets) body += `${off.toString().padStart(10, '0')} 00000 n \n`;
  body += `trailer\n<< /Size ${objs.length + 1} /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`;
  return latin1(body);
}

export function makePdfBlob(title: string, lines: string[]): Blob {
  return new Blob([makePdfBytes(title, lines)], { type: 'application/pdf' });
}
