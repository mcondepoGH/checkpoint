import React, { useRef, useState } from 'react';
import { copyText } from '#src/shared/lib/clipboard.js';
import { nextTabIndex } from '#src/shared/lib/tabs.js';
import { useI18n } from '#src/shared/hooks/useI18n.js';
import Alert from '#src/shared/ui/Alert/Alert.jsx';
import Button from '#src/shared/ui/Button/Button.jsx';
import { osSteps } from '#src/modules/sshkey/lib/keyhelpSteps.js';
import './_keyhelp.scss';

function CodeBlock({ text }) {
  const { t } = useI18n();
  const [ok, setOk] = useState(false);
  const copy = async () => {
    const r = await copyText(text);
    setOk(r);
    if (r) setTimeout(() => setOk(false), 2000);
  };
  return (
    <div className="codeblock">
      <pre>
        <code>{text}</code>
      </pre>
      <Button onClick={copy}>{ok ? t('common.copied') : t('common.copy')}</Button>
    </div>
  );
}

// Pestañas accesibles: flechas, Inicio y Fin (lógica de teclado compartida en lib/tabs.js); tabindex itinerante.
// No usa ui/Tabs: aquí el panel va aparte y las pestañas tienen su propio estilo (keytabs).
function Tabs({ label, idBase, items, value, onChange, small }) {
  const refs = useRef({});
  const onKey = (e) => {
    const n = nextTabIndex(items.length, items.indexOf(value), e.key);
    if (n === null) return;
    e.preventDefault();
    onChange(items[n]);
    refs.current[items[n]]?.focus();
  };
  return (
    <div role="tablist" aria-label={label} className={'keytabs' + (small ? ' sub' : '')}>
      {items.map((o) => (
        <Button
          key={o}
          ref={(el) => {
            refs.current[o] = el;
          }}
          role="tab"
          id={`${idBase}-tab-${o}`}
          aria-selected={value === o}
          aria-controls={`${idBase}-panel`}
          tabIndex={value === o ? 0 : -1}
          className={'tab' + (value === o ? ' active' : '')}
          onClick={() => onChange(o)}
          onKeyDown={onKey}
        >
          {o}
        </Button>
      ))}
    </div>
  );
}

function Step({ n, title, hint, children }) {
  return (
    <li className="keystep">
      <span className="keystep-n" aria-hidden="true">
        {n}
      </span>
      <div className="keystep-body">
        <h4>{title}</h4>
        {hint && <p className="muted">{hint}</p>}
        {children}
      </div>
    </li>
  );
}

const SYSTEMS = ['Windows', 'Linux'];
const DISTROS = ['Debian / Ubuntu', 'Arch Linux'];

// Los 3 pasos para dar de alta la clave, siempre visibles; los comandos por sistema (paso 2) se despliegan con un botón.
// `children`: intro sobre los pasos. `open`, `sys` y `distro` iniciales solo se usan para renderizar los comandos abiertos y en cada sistema en pruebas.
export function KeyHelp({ pubKey, children, open: initialOpen = false, sys: initialSys = 'Linux', distro: initialDistro = DISTROS[0] }) {
  const { t, rich } = useI18n();
  const PH = t('keyhelp.placeholder'); // marcador dentro de los comandos, hasta que haya clave
  const [open, setOpen] = useState(initialOpen);
  const [sys, setSys] = useState(initialSys);
  const [distro, setDistro] = useState(initialDistro);
  const k = pubKey || PH;
  const steps = osSteps(sys, distro, k);
  return (
    <div className="keyhelp">
      {children && <div className="keyhelp-intro">{children}</div>}
      <ol className="keysteps">
        <Step n={1} title={t('keyhelp.s1.title')} hint={t('keyhelp.s1.hint')}>
          <p className="muted">{rich('keyhelp.s1.text', { copy: t('common.copy') })}</p>
        </Step>
        <Step n={2} title={t('keyhelp.s2.title')} hint={t('keyhelp.s2.hint')}>
          <Button className="keyhelp-toggle" aria-expanded={open} aria-controls="keyhelp-panel" onClick={() => setOpen(!open)}>
            {open ? t('keyhelp.commands.hide') : t('keyhelp.commands.show')}
          </Button>
        </Step>
        <Step n={3} title={t('keyhelp.s3.title')} hint={t('keyhelp.s3.hint')}>
          <p className="muted">{rich('keyhelp.s3.text', { test: t('device.test'), ok: t('err.transport.connection_ok') })}</p>
        </Step>
      </ol>
      {open && (
        <div id="keyhelp-panel" className="keyhelp-panel">
          <Tabs label={t('keyhelp.tabs.system')} idBase="ks-sys" items={SYSTEMS} value={sys} onChange={setSys} />
          {sys === 'Linux' && (
            <Tabs label={t('keyhelp.tabs.distro')} idBase="ks-distro" items={DISTROS} value={distro} onChange={setDistro} small />
          )}
          <div
            role="tabpanel"
            id={sys === 'Linux' ? 'ks-distro-panel' : 'ks-sys-panel'}
            aria-labelledby={sys === 'Linux' ? `ks-distro-tab-${distro}` : 'ks-sys-tab-Windows'}
            className="keypanel"
          >
            {!pubKey && <p className="muted">{rich('keyhelp.noKey', { placeholder: PH })}</p>}
            <ol className="keysubsteps">
              {steps.map(({ id, cmds, alt }, i) => (
                <li key={id} className="keysub">
                  <h5>
                    <span className="keysub-n" aria-hidden="true">
                      {String.fromCharCode(97 + i)}
                    </span>
                    {t(`keyhelp.step.${id}.title`)}
                  </h5>
                  <p className="muted">
                    {t(`keyhelp.step.${id}.hint`)}
                    {alt ? ` ${t('keyhelp.pickOne')}` : cmds.length > 1 ? ` ${t('keyhelp.inOrder')}` : ''}
                  </p>
                  <div className="keycmds">
                    {cmds.map((c) => (
                      <div key={c.text} className="keycmd">
                        {c.label && <p className="keycmd-label">{t(c.label)}</p>}
                        <CodeBlock text={c.text} />
                      </div>
                    ))}
                  </div>
                </li>
              ))}
            </ol>
            <p className="muted">{rich('keyhelp.oneLine')}</p>
            <CodeBlock text="ssh-ed25519 AAAAC3Nza...XXXX checkpoint" />
            {sys === 'Windows' && <p className="muted">{t('keyhelp.windowsNote')}</p>}
          </div>
        </div>
      )}
      <Alert variant="warn">{rich('keyhelp.warn')}</Alert>
    </div>
  );
}
