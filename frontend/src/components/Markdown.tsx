import { makeStyles, mergeClasses, tokens } from '@fluentui/react-components';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';

const useStyles = makeStyles({
  root: {
    fontSize: tokens.fontSizeBase300,
    lineHeight: tokens.lineHeightBase400,
    overflowWrap: 'anywhere',
    '& h1, & h2, & h3, & h4': { marginTop: tokens.spacingVerticalL, marginBottom: tokens.spacingVerticalS, fontWeight: tokens.fontWeightSemibold },
    '& h1': { fontSize: tokens.fontSizeBase500 },
    '& h2': { fontSize: tokens.fontSizeBase400 },
    '& h3, & h4': { fontSize: tokens.fontSizeBase300 },
    '& > :first-child': { marginTop: 0 },
    '& p': { marginTop: 0, marginBottom: tokens.spacingVerticalS },
    '& ul, & ol': { marginTop: 0, paddingLeft: '1.4em' },
    '& table': { borderCollapse: 'collapse', marginBottom: tokens.spacingVerticalS },
    '& th, & td': { border: `1px solid ${tokens.colorNeutralStroke2}`, padding: '2px 8px', textAlign: 'left', verticalAlign: 'top' },
    '& th': { backgroundColor: tokens.colorNeutralBackground3 },
    '& blockquote': { margin: 0, paddingLeft: tokens.spacingHorizontalM, borderLeft: `3px solid ${tokens.colorBrandStroke1}`, color: tokens.colorNeutralForeground2 },
    '& code': { fontFamily: tokens.fontFamilyMonospace, fontSize: tokens.fontSizeBase200 },
  },
});

/** Sichere Markdown-Darstellung (kein Roh-HTML) für Agenten-Texte. */
export function Markdown({ children, className }: { children: string; className?: string }) {
  const s = useStyles();
  return (
    <div className={mergeClasses(s.root, className)}>
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={{ a: ({ node: _n, ...p }) => <a {...p} target="_blank" rel="noreferrer noopener" /> }}>
        {children}
      </ReactMarkdown>
    </div>
  );
}
