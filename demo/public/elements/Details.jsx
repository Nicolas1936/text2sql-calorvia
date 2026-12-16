// Le panneau Détails : les étapes de l'agent, le SQL et le journal d'une question.
// Les props viennent de details.Turn.details_props ; Chainlit fournit `props` et `callAction`.
//
// Chainlit réévalue ce fichier à chaque mise à jour des props : le composant est remonté.
// L'onglet choisi et les étapes ouvertes sont donc gardés hors du composant, par question.
import { useEffect, useState } from 'react';

const store = (window.__calorviaDetails = window.__calorviaDetails || {});

function useStored(turn, key, initial) {
  const ui = (store[turn] = store[turn] || {});
  const [value, setValue] = useState(key in ui ? ui[key] : initial);
  return [value, (v) => { ui[key] = v; setValue(v); }];
}

const seconds = (ms) => (Math.max(0, ms) / 1000).toFixed(1).replace('.', ',') + ' s';

const Check = () => (
  <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3"
       strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M5 12l5 5L20 7" /></svg>
);

const StatusIcon = ({ status }) => {
  if (status === 'ok') return <span className="cv-icon cv-icon-ok"><Check /></span>;
  return <span className={'cv-icon ' + (status === 'error' ? 'cv-icon-error' : 'cv-icon-refused')}>!</span>;
};

const Chevron = () => (
  <svg className="cv-chev" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#5E6168" strokeWidth="2"
       strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M6 9l6 6 6-6" /></svg>
);

const Spinner = () => (
  <svg className="cv-spin" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor"
       strokeWidth="2.6" strokeLinecap="round" aria-hidden="true"><path d="M12 3a9 9 0 1 0 9 9" /></svg>
);

// **gras** et `mono`, dans les lignes de résumé écrites par details.py
function Rich({ text }) {
  return text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g).map((part, i) => {
    if (part.startsWith('**')) return <strong key={i}>{part.slice(2, -2)}</strong>;
    if (part.startsWith('`')) return <span key={i} className="cv-mono cv-ink">{part.slice(1, -1)}</span>;
    return part;
  });
}

function Block({ b }) {
  if (b.t === 'line') return <div className="cv-block"><Rich text={b.text} /></div>;
  if (b.t === 'muted') return <div className="cv-block cv-muted"><Rich text={b.text} /></div>;
  if (b.t === 'rule') {
    return (
      <div className="cv-card cv-block">
        <div className="cv-lbl">Règle de l'ontologie</div>
        <div className="cv-strong">{b.name}</div>
        <div className="cv-clamp">{b.description}</div>
        {b.same && <div className="cv-same"><Check /> Même formule que la requête de l'agent</div>}
      </div>
    );
  }
  if (b.t === 'chips') {
    return (
      <div className="cv-block">
        {b.label && <div className="cv-lbl">{b.label}</div>}
        <div className="cv-chips">
          {b.chips.map((c) => (
            <span key={c.name} className="cv-chip"><span className="cv-mono">{c.name}</span>
              {c.hint && <span className="cv-muted">{c.hint}</span>}</span>
          ))}
        </div>
        {b.more && <div className="cv-muted cv-block">{b.more}</div>}
      </div>
    );
  }
  if (b.t === 'table') {
    return (
      <div className="cv-block cv-scroll">
        <table className="cv-table">
          <thead><tr>{b.columns.map((c, i) => (
            <th key={i} scope="col" className={b.vertical ? (i ? 'cv-right' : '') : 'cv-mono'}>{c}</th>
          ))}</tr></thead>
          <tbody>{b.rows.map((r, j) => (
            <tr key={j}>{r.map((v, i) => (b.vertical && i === 0
              ? <th key={i} scope="row" className="cv-mono cv-normal">{v}</th>
              : <td key={i} className={'cv-mono' + (b.vertical ? ' cv-right' : '')}>{v}</td>))}</tr>
          ))}</tbody>
        </table>
      </div>
    );
  }
  return null;
}

function Step({ step, turn, index }) {
  const [open, setOpen] = useStored(turn, 'step' + index, false);
  const [raw, setRaw] = useStored(turn, 'raw' + index, false);
  return (
    <div className="cv-step">
      <button className="cv-stepbtn" aria-expanded={open} onClick={() => setOpen(!open)}>
        <StatusIcon status={step.status} />
        <span className="cv-grow">
          <span className="cv-mono cv-tool">{step.tool}</span>
          <span className="cv-sub">{step.label}</span>
        </span>
        <span className="cv-mono cv-time">{step.duration}</span>
        <Chevron />
      </button>
      {open && (
        <div className="cv-stepbody">
          {step.blocks.map((b, i) => <Block key={i} b={b} />)}
          <button className="cv-rawbtn" aria-expanded={raw} onClick={() => setRaw(!raw)}>
            {raw ? 'Masquer la réponse brute' : 'Voir la réponse brute'}
          </button>
          {raw && <pre className="cv-raw">{step.raw}</pre>}
        </div>
      )}
    </div>
  );
}

// La requête en couleurs. Les morceaux [genre, texte] viennent de details.highlight_sql.
// tabIndex : la boîte se parcourt aussi au clavier, avec les flèches.
function Sql({ code }) {
  return (
    <pre className="cv-sql" tabIndex={0} aria-label="Requête SQL">
      {code.tokens.map(([kind, text], i) => (kind ? <span key={i} className={'cv-sql-' + kind}>{text}</span> : text))}
    </pre>
  );
}

function Copy({ text }) {
  const [done, setDone] = useState(false);
  return (
    <button className="cv-link cv-push" onClick={() => {
      navigator.clipboard.writeText(text).then(() => { setDone(true); setTimeout(() => setDone(false), 1500); }).catch(() => {});
    }}>{done ? 'Copiée' : 'Copier'}</button>
  );
}

const Resize = ({ wide }) => (
  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2"
       strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d={wide ? 'M4 14h6v6M20 10h-6V4M14 10l7-7M3 21l7-7' : 'M15 3h6v6M9 21H3v-6M21 3l-7 7M3 21l7-7'} /></svg>
);

const SQL_STATE = {
  running: ['cv-pill-live', 'en vérification'],
  ok: ['cv-pill-ok', 'acceptée'],
  refused: ['cv-pill-refused', 'refusée'],
  error: ['cv-pill-error', 'erreur de la base'],
};

export default function Details() {
  const turn = props.turn;
  const [tab, setTab] = useStored(turn, 'tab', 'etapes');
  // « Agrandir » élargit tout le panneau, qui est hors de ce composant : style.css lit cet attribut
  const [wide, setWide] = useStored(turn, 'wide', false);
  useEffect(() => {
    document.documentElement.toggleAttribute('data-calorvia-wide', tab === 'sql' && wide);
  }, [tab, wide]);
  const [offset] = useState(() => Date.now() - props.now);
  const [, tick] = useState(0);
  useEffect(() => {
    if (!props.live) return undefined;
    const id = setInterval(() => tick((n) => n + 1), 100);
    return () => clearInterval(id);
  }, [props.live]);
  // Le composant disparaît à chaque mise à jour, puis revient aussitôt. S'il ne revient pas alors que
  // sa question est toujours à l'écran, l'utilisateur a fermé le panneau : on le signale, pour qu'il reste fermé.
  // Après « Nouvelle discussion », la question a disparu avec la session : il n'y a rien à signaler.
  useEffect(() => () => {
    setTimeout(() => {
      if (!document.querySelector('[data-calorvia-details]')
          && document.querySelector(`[data-calorvia-turn="${turn}"]`)) {
        Promise.resolve(callAction({ name: 'details_closed', payload: { turn } })).catch(() => {});
      }
    }, 300);
  }, []);

  const tabs = [['etapes', 'Étapes'], ['sql', 'SQL'], ['journal', 'Journal']];
  const run = props.running;
  const sql = props.sql;
  return (
    <div data-calorvia-details="" className="cv-details">
      <div role="tablist" aria-label="Détails de la réponse" className="cv-tabs">
        {tabs.map(([key, label]) => (
          <button key={key} role="tab" className="cv-tab" aria-selected={tab === key} onClick={() => setTab(key)}>
            {label}
          </button>
        ))}
        {props.live && <span className="cv-pill cv-pill-live cv-push">en direct</span>}
      </div>

      {tab === 'etapes' && (
        <div>
          {props.steps.map((s, i) => <Step key={i} step={s} turn={turn} index={i} />)}
          {run && (
            <div className="cv-running">
              <span className="cv-icon cv-live-text"><Spinner /></span>
              <div className="cv-grow">
                {run.tool && <span className="cv-mono cv-tool">{run.tool}</span>}
                <span className="cv-live-label">{run.label}…</span>
              </div>
              <span className="cv-mono cv-time cv-live-text">{seconds(Date.now() - offset - run.since)}</span>
            </div>
          )}
          {props.writing && (
            <div className="cv-running">
              <span className="cv-icon cv-icon-ok"><Check /></span>
              <div className="cv-grow cv-strong cv-small">Rédaction de la réponse</div>
              <span className="cv-mono cv-time">{props.writing}</span>
            </div>
          )}
          {props.note && <p className="cv-note">{props.note}</p>}
          {props.stoppedAt && <p className="cv-note">Arrêtée à {props.stoppedAt}. Les étapes déjà faites restent ci-dessus.</p>}
          {props.error && <p className="cv-note cv-error-text">{props.error}</p>}
        </div>
      )}

      {tab === 'sql' && (
        !sql ? <p className="cv-note">{props.live ? "La requête apparaîtra ici dès que l'agent l'aura écrite."
          : "L'agent n'a écrit aucune requête pour cette question."}</p> : (
          <div>
            <div className="cv-sqlbar">
              <span className="cv-strong">{sql.queries.length > 1 ? sql.queries.length + ' requêtes' : 'Requête envoyée'}</span>
              <button className="cv-btn cv-resize cv-push" aria-pressed={wide} onClick={() => setWide(!wide)}>
                <Resize wide={wide} />{wide ? 'Réduire' : 'Agrandir'}
              </button>
            </div>
            {sql.queries.map((q, i) => (
              <div key={i} className="cv-query">
                <div className="cv-sqlhead">
                  <span className="cv-muted">{sql.queries.length > 1 && (i + 1) + '. '}{q.header}</span>
                  <span className={'cv-pill ' + SQL_STATE[q.state][0]}>{SQL_STATE[q.state][1]}</span>
                  <Copy text={q.text} />
                </div>
                <Sql code={q} />
              </div>
            ))}
            {sql.refused.length > 0 && (
              <div className="cv-refused">
                <div className="cv-lbl">Refusées, puis corrigées par l'agent</div>
                {sql.refused.map((r, i) => (
                  <div key={i} className="cv-query">
                    <div className="cv-reason">{r.reason}</div>
                    <Sql code={r} />
                  </div>
                ))}
              </div>
            )}
          </div>
        )
      )}

      {tab === 'journal' && (
        <div>
          <p className="cv-note cv-first">Ce que le serveur MCP inscrit dans query_log pour cette question. Ni résultats ni noms.</p>
          {props.journal.length > 0 && (
            <table className="cv-table">
              <thead><tr>
                <th scope="col">Heure</th><th scope="col">Outil</th><th scope="col">Statut</th>
                <th scope="col" className="cv-right">Lignes</th><th scope="col" className="cv-right">Durée</th>
              </tr></thead>
              <tbody>{props.journal.map((j, i) => (
                <tr key={i}>
                  <td className="cv-nums">{j.time}</td>
                  <td className="cv-mono">{j.tool}</td>
                  <td><span className={'cv-pill ' + (j.status === 'ok' ? 'cv-pill-ok' : j.status === 'erreur' ? 'cv-pill-error' : 'cv-pill-refused')}>{j.status}</span></td>
                  <td className="cv-right">{j.rows}</td>
                  <td className="cv-right">{j.duration}</td>
                </tr>
              ))}</tbody>
            </table>
          )}
          <p className="cv-note">{props.journalNote}</p>
        </div>
      )}
    </div>
  );
}
