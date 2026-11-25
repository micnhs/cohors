import { Tooltip, tokens } from '@fluentui/react-components';
import { splitPii } from '../docUtils';

/** Text mit hervorgehobenen Pseudonymisierungs-Token ([PATIENT], [NAME], [DATUM] …). */
export function PiiText({ text }: { text: string }) {
  return (
    <>
      {splitPii(text ?? '').map((seg, i) =>
        seg.pii ? (
          <Tooltip key={i} content="pseudonymisiert" relationship="description">
            <span
              className="cohors-pii"
              data-pii="true"
              tabIndex={0}
              style={{
                background: tokens.colorNeutralBackground4,
                color: tokens.colorNeutralForeground2,
                border: `1px dashed ${tokens.colorNeutralStroke1}`,
                borderRadius: 3,
                padding: '0 3px',
                fontFamily: tokens.fontFamilyMonospace,
                fontSize: '0.9em',
              }}
            >
              {seg.text}
            </span>
          </Tooltip>
        ) : (
          <span key={i}>{seg.text}</span>
        ),
      )}
    </>
  );
}
