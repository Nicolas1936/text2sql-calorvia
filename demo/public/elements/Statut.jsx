// Sous la réponse : ce que fait l'agent pendant le calcul, puis le bilan (étapes, durée, bases).
// Les props viennent de details.Turn.status_props ; Chainlit fournit `props` et `callAction`.
// data-calorvia-turn dit à Details.jsx que la question est encore à l'écran.
import { useEffect, useState } from 'react';

const seconds = (ms) => (Math.max(0, ms) / 1000).toFixed(1).replace('.', ',') + ' s';

const Spinner = () => (
  <svg className="cv-spin" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor"
       strokeWidth="2.6" strokeLinecap="round" aria-hidden="true"><path d="M12 3a9 9 0 1 0 9 9" /></svg>
);

export default function Statut() {
  const live = ['thinking', 'tool', 'writing'].includes(props.phase);
  // L'horloge du serveur et celle du navigateur peuvent différer : on mesure l'écart à l'arrivée des props
  const [offset] = useState(() => Date.now() - props.now);
  const [, tick] = useState(0);
  useEffect(() => {
    if (!live) return undefined;
    const id = setInterval(() => tick((n) => n + 1), 100);
    return () => clearInterval(id);
  }, [live]);

  // Sans texte de réponse (arrêt, erreur), le bilan n'a pas de trait au-dessus
  const footer = 'cv-footer' + (props.hasText ? '' : ' cv-footer-alone');
  const toggle = (
    <button className={live ? 'cv-link' : 'cv-btn'} aria-expanded={props.panelOpen}
            onClick={() => Promise.resolve(callAction({ name: 'toggle_details', payload: { turn: props.turn } })).catch(() => {})}>
      {props.panelOpen ? 'Masquer le détail' : 'Voir le détail'}
    </button>
  );

  if (live) {
    const steps = props.steps + (props.steps > 1 ? ' étapes' : ' étape');
    return (
      <div className="cv-status" role="status" data-calorvia-turn={props.turn}>
        <span className="cv-live-icon"><Spinner /></span>
        <div className="cv-status-text">
          <span className="cv-status-label">{props.label}…</span>
          <div className="cv-status-line">
            <span className="cv-mono cv-muted">{steps} · {seconds(Date.now() - offset - props.started)}</span>
            {toggle}
          </div>
        </div>
      </div>
    );
  }
  if (props.phase === 'stopped') {
    return (
      <div className={footer} data-calorvia-turn={props.turn}>
        <svg width="16" height="16" viewBox="0 0 24 24" fill="#5E6168" aria-hidden="true"><rect x="6" y="6" width="12" height="12" rx="2" /></svg>
        <span>Arrêtée à {props.stoppedAt}. Les étapes déjà faites restent dans le détail.</span>
        {toggle}
      </div>
    );
  }
  if (props.phase === 'error') {
    return (
      <div className={footer + ' cv-error-text'} data-calorvia-turn={props.turn}>
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4"
             strokeLinecap="round" aria-hidden="true"><circle cx="12" cy="12" r="9" /><path d="M12 7v6M12 16.5v.5" /></svg>
        <span>{props.error}</span>
        {props.steps > 0 && toggle}
      </div>
    );
  }
  // La réponse montre une requête qui n'a pas été exécutée : un avertissement à la place de la coche
  if (props.warning) {
    return (
      <div className={footer} role="alert" data-calorvia-turn={props.turn}>
        <span className="cv-warn-text"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor"
          strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M12 3.5L22 20.5H2L12 3.5z" /><path d="M12 10v4.5M12 17.4v.1" /></svg></span>
        <span><strong className="cv-warn-text">{props.warning}</strong> {props.summary}</span>
        {toggle}
      </div>
    );
  }
  return (
    <div className={footer} data-calorvia-turn={props.turn}>
      <span className="cv-ok-text"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor"
        strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M5 12l5 5L20 7" /></svg></span>
      <span>{props.summary}</span>
      {toggle}
    </div>
  );
}
