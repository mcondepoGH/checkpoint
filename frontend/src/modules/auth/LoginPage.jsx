import React, { useEffect, useRef, useState } from 'react';
import AppIcon from '#src/shared/ui/AppIcon/AppIcon.jsx';
import { errText, useI18n } from '#src/shared/hooks/useI18n.js';
import Alert from '#src/shared/ui/Alert/Alert.jsx';
import Button from '#src/shared/ui/Button/Button.jsx';
import { login } from '#src/shared/api/session.js';

export default function Login({ onDone }) {
  const { t } = useI18n();
  const [user, setUser] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState(null); // error de la API (se traduce al pintar)
  const [busy, setBusy] = useState(false);
  const userRef = useRef(null);
  // Foco inicial en el usuario al abrir la pantalla de acceso (gestionado aquí, sin el atributo autoFocus).
  useEffect(() => {
    userRef.current?.focus();
  }, []);

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(user, password);
      await onDone(); // el formulario sigue ocupado hasta que la app está lista
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
      setPassword('');
    }
  };

  return (
    <div className="center">
      <form className="card login" onSubmit={submit}>
        <h1>
          <AppIcon className="login-logo" />
          Checkpoint
        </h1>
        <label>
          {t('login.user')}
          <input ref={userRef} value={user} onChange={(e) => setUser(e.target.value)} autoComplete="username" required />
        </label>
        <label>
          {t('login.password')}
          <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" required />
        </label>
        {error && <Alert variant="error">{errText(error)}</Alert>}
        <Button type="submit" variant="primary" disabled={busy}>
          {t('login.submit')}
        </Button>
      </form>
    </div>
  );
}
