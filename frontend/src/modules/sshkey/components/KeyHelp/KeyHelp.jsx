import React, { useState } from 'react';
import { copyText } from '#src/shared/lib/clipboard.js';
import { useI18n } from '#src/shared/hooks/useI18n.js';
import Alert from '#src/shared/ui/Alert/Alert.jsx';
import Button from '#src/shared/ui/Button/Button.jsx';
import Tabs from '#src/shared/ui/Tabs/Tabs.jsx';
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

// id estable sin espacios (va en aria-controls/aria-labelledby) y `label` visible, que es también el nombre que entiende osSteps.
const SYSTEMS = [
  { id: 'windows', label: 'Windows' },
  { id: 'linux', label: 'Linux' },
];
const DISTROS = [
  { id: 'debian', label: 'Debian / Ubuntu' },
  { id: 'arch', label: 'Arch Linux' },
];
const idOf = (list, label) => list.find((x) => x.label === label).id;
const labelOf = (list, id) => list.find((x) => x.id === id).label;

// Los 3 pasos para dar de alta la clave, siempre visibles; los comandos por sistema (paso 2) se despliegan con un botón.
// `children`: intro sobre los pasos. `open`, `sys` y `distro` iniciales solo se usan para renderizar los comandos abiertos y en cada sistema en pruebas.
export function KeyHelp({
  pubKey,
  children,
  open: initialOpen = false,
  sys: initialSys = 'Linux',
  distro: initialDistro = DISTROS[0].label,
}) {
  const { t, rich } = useI18n();
  const PH = t('keyhelp.placeholder'); // marcador dentro de los comandos, hasta que haya clave
  const [open, setOpen] = useState(initialOpen);
  const [sysId, setSys] = useState(idOf(SYSTEMS, initialSys));
  const [distroId, setDistro] = useState(idOf(DISTROS, initialDistro));
  const sys = labelOf(SYSTEMS, sysId);
  const distro = labelOf(DISTROS, distroId);
  const k = pubKey || PH;
  const steps = osSteps(sys, distro, k);
  const commands = (
    <div className="keypanel">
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
  );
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
          <Tabs tabs={SYSTEMS} value={sysId} onChange={setSys} label={t('keyhelp.tabs.system')}>
            {sys === 'Linux' ? (
              <Tabs tabs={DISTROS} value={distroId} onChange={setDistro} label={t('keyhelp.tabs.distro')}>
                {commands}
              </Tabs>
            ) : (
              commands
            )}
          </Tabs>
        </div>
      )}
      <Alert variant="warn">{rich('keyhelp.warn')}</Alert>
    </div>
  );
}
