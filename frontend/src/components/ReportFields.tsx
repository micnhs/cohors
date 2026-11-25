import { useState } from 'react';
import {
  Badge,
  Button,
  Dropdown,
  Field,
  Input,
  Option,
  Table,
  TableBody,
  TableCell,
  TableHeader,
  TableHeaderCell,
  TableRow,
  Text,
  Textarea,
  makeStyles,
  tokens,
} from '@fluentui/react-components';
import { Edit16Regular, Eye16Regular } from '@fluentui/react-icons';
import { useTranslation } from 'react-i18next';
import type { ReportField, ReportSection } from '../api/types';
import { fmtDate, reportEnumLabel, reportFieldLabel, reportSectionTitle } from '../labels';
import { Markdown } from './Markdown';

const useStyles = makeStyles({
  section: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalM },
  grid: { display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(280px, 1fr))', gap: `${tokens.spacingVerticalM} ${tokens.spacingHorizontalL}` },
  full: { gridColumn: '1 / -1' },
  group: {
    gridColumn: '1 / -1',
    marginTop: tokens.spacingVerticalS,
    paddingBottom: tokens.spacingVerticalXXS,
    borderBottom: `1px solid ${tokens.colorNeutralStroke2}`,
    color: tokens.colorNeutralForeground2,
  },
  longText: { width: '100%', '& textarea': { minHeight: '96px', fieldSizing: 'content', resize: 'vertical', maxHeight: '70vh' } },
  readBox: {
    padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalM}`,
    border: `1px solid ${tokens.colorNeutralStroke2}`,
    borderRadius: tokens.borderRadiusMedium,
    backgroundColor: tokens.colorNeutralBackground2,
    whiteSpace: 'pre-wrap',
    overflowWrap: 'anywhere',
    minHeight: '32px',
  },
  mdBox: { whiteSpace: 'normal' },
  chips: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXXS },
  chip: { display: 'flex', gap: tokens.spacingHorizontalS, alignItems: 'baseline' },
  code: { fontFamily: tokens.fontFamilyMonospace, fontWeight: tokens.fontWeightSemibold, whiteSpace: 'nowrap' },
  tableWrap: { overflowX: 'auto' },
  cell: { overflowWrap: 'anywhere', verticalAlign: 'top' },
  hint: { color: tokens.colorNeutralForeground3 },
});

const LONG = new Set(['multiline', 'markdown', 'table']);

export const isLongField = (f: ReportField) => LONG.has(f.type ?? (f.multiline ? 'multiline' : 'text')) || !!f.multiline;

function splitCodes(v: string): string[] {
  return v
    .split(/[,;\n]/)
    .map((x) => x.trim())
    .filter(Boolean);
}

/** Read-only text of a field value (enum/boolean localised, dates formatted, never raw JSON). */
export function displayValue(f: ReportField): string {
  const type = f.type ?? 'text';
  if (!f.value) return '–';
  if (type === 'enum') return reportEnumLabel(f.enum, f.value);
  if (type === 'enumList') return splitCodes(f.value).map((c) => reportEnumLabel(f.enum, c)).join(', ');
  if (type === 'boolean') return f.display ?? f.value;
  if (type === 'date') return /^\d{4}-\d{2}-\d{2}/.test(f.value) ? fmtDate(f.value) : f.value;
  return f.value;
}

function FieldEditor({ f, editable, onChange }: { f: ReportField; editable: boolean; onChange: (v: string) => void }) {
  const s = useStyles();
  const { t } = useTranslation('case');
  const [editMd, setEditMd] = useState(false);
  const type = f.type ?? (f.multiline ? 'multiline' : 'text');
  const canEdit = editable && !f.readOnly && type !== 'table';
  const label = reportFieldLabel(f.key, f.label);

  if (type === 'table') {
    const cols = f.columns ?? [];
    return (
      <Field label={label} className={s.full}>
        {(f.rows ?? []).length === 0 ? (
          <Text className={s.hint}>–</Text>
        ) : (
          <div className={s.tableWrap}>
            <Table size="extra-small" aria-label={label}>
              <TableHeader>
                <TableRow>
                  {cols.map((c) => (
                    <TableHeaderCell key={c.key}>{reportFieldLabel(c.key, c.label)}</TableHeaderCell>
                  ))}
                </TableRow>
              </TableHeader>
              <TableBody>
                {(f.rows ?? []).map((r, i) => (
                  <TableRow key={i}>
                    {cols.map((c) => (
                      <TableCell key={c.key} className={s.cell}>
                        {r[c.key] || '–'}
                      </TableCell>
                    ))}
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        )}
      </Field>
    );
  }

  if (type === 'markdown') {
    const editing = canEdit && editMd;
    return (
      <Field
        label={
          <span>
            {label}{' '}
            {canEdit && (
              <Button
                size="small"
                appearance="subtle"
                icon={editing ? <Eye16Regular /> : <Edit16Regular />}
                onClick={() => setEditMd(!editing)}
                aria-label={editing ? t('report.preview') : t('report.edit')}
              >
                {editing ? t('report.preview') : t('report.edit')}
              </Button>
            )}
          </span>
        }
        className={s.full}
      >
        {editing ? (
          <Textarea className={s.longText} value={f.value} resize="vertical" onChange={(_, d) => onChange(d.value)} />
        ) : (
          <div className={`${s.readBox} ${s.mdBox}`}>{f.value ? <Markdown>{f.value}</Markdown> : '–'}</div>
        )}
      </Field>
    );
  }

  if (type === 'multiline') {
    return (
      <Field label={label} className={s.full}>
        {canEdit ? (
          <Textarea className={s.longText} value={f.value} resize="vertical" onChange={(_, d) => onChange(d.value)} />
        ) : (
          <div className={s.readBox}>{f.value || '–'}</div>
        )}
      </Field>
    );
  }

  if (type === 'imdrf') {
    const codes = splitCodes(f.value);
    return (
      <Field label={label} hint={canEdit ? t('report.codesHint') : undefined} className={s.full}>
        {canEdit && <Input value={f.value} onChange={(_, d) => onChange(d.value)} />}
        <div className={s.chips}>
          {codes.length === 0 && !canEdit && <Text className={s.hint}>–</Text>}
          {codes.map((c) => (
            <span key={c} className={s.chip}>
              <Badge appearance="tint" shape="rounded" className={s.code}>
                {c}
              </Badge>
              <Text size={200}>{f.terms?.[c] ?? t('report.termUnknown')}</Text>
            </span>
          ))}
        </div>
      </Field>
    );
  }

  if ((type === 'enum' || type === 'enumList') && canEdit && f.options?.length) {
    const multi = type === 'enumList';
    const selected = multi ? splitCodes(f.value) : f.value ? [f.value] : [];
    const optLabel = (code: string) => reportEnumLabel(f.enum, code) || f.options?.find((o) => o.value === code)?.label || code;
    return (
      <Field label={label}>
        <Dropdown
          multiselect={multi}
          selectedOptions={selected}
          value={selected.map(optLabel).join(', ')}
          onOptionSelect={(_, d) => onChange(multi ? d.selectedOptions.join(', ') : (d.optionValue ?? ''))}
        >
          {f.options.map((o) => (
            <Option key={o.value} value={o.value} text={optLabel(o.value)}>
              {optLabel(o.value)}
            </Option>
          ))}
        </Dropdown>
      </Field>
    );
  }

  if (type === 'boolean' && canEdit) {
    return (
      <Field label={label}>
        <Dropdown
          selectedOptions={[f.value]}
          value={f.value === 'true' ? t('common:yes') : t('common:no')}
          onOptionSelect={(_, d) => onChange(d.optionValue ?? 'false')}
        >
          <Option value="true">{t('common:yes')}</Option>
          <Option value="false">{t('common:no')}</Option>
        </Dropdown>
      </Field>
    );
  }

  return (
    <Field label={label}>
      {canEdit ? (
        <Input
          type={type === 'date' && /^\d{4}-\d{2}-\d{2}$/.test(f.value) ? 'date' : type === 'number' ? 'number' : 'text'}
          value={f.value}
          onChange={(_, d) => onChange(d.value)}
        />
      ) : (
        <div className={s.readBox}>{displayValue(f)}</div>
      )}
    </Field>
  );
}

/** Report content editor: localised labels, grouped sub-fields, auto-height long texts, Markdown read mode. */
export function ReportFields({
  sections,
  editable,
  onChange,
}: {
  sections: ReportSection[];
  editable: boolean;
  onChange: (sectionIndex: number, fieldIndex: number, value: string) => void;
}) {
  const s = useStyles();
  return (
    <>
      {sections
        .map((sec, si) => ({ sec, si }))
        .filter(({ sec }) => sec.fields.length > 0)
        .map(({ sec, si }) => {
          let lastGroup: string | null | undefined;
          return (
            <div key={sec.key} className={s.section}>
              <Text weight="semibold" size={400}>
                {reportSectionTitle(sec.key, sec.title)}
              </Text>
              <div className={s.grid}>
                {sec.fields.map((f, fi) => {
                  const heading = f.group && f.group !== lastGroup ? f.group : null;
                  lastGroup = f.group;
                  return (
                    <div key={f.key} className={isLongField(f) || f.type === 'imdrf' ? s.full : undefined} style={{ display: 'contents' }}>
                      {heading && (
                        <Text size={300} weight="semibold" className={s.group}>
                          {heading}
                        </Text>
                      )}
                      <FieldEditor f={f} editable={editable} onChange={(v) => onChange(si, fi, v)} />
                    </div>
                  );
                })}
              </div>
            </div>
          );
        })}
    </>
  );
}
