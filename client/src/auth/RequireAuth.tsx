import { Navigate, Outlet, useLocation } from 'react-router'
import { useTranslation } from 'react-i18next'
import LanguageSwitcher from '../components/LanguageSwitcher'
import { useAuth } from './useAuth'

/** Route wrapper: shows its child routes only to logged-in users, others go to /login. */
export default function RequireAuth() {
  const { t } = useTranslation()
  const { status } = useAuth()
  const location = useLocation()

  // A saved login is still being checked: wait instead of redirecting too early.
  if (status === 'loading') {
    return (
      <>
        <LanguageSwitcher />
        <section id="center">
          <p role="status">{t('common.loading')}</p>
        </section>
      </>
    )
  }

  // Remember the page they wanted, so Login can send them back to it.
  if (status === 'anonymous') return <Navigate to="/login" replace state={{ from: location }} />

  return <Outlet />
}
