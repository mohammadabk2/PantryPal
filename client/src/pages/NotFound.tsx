import { Link } from 'react-router'
import { useTranslation } from 'react-i18next'
import LanguageSwitcher from '../components/LanguageSwitcher'

export default function NotFound() {
  const { t } = useTranslation()

  return (
    <>
      <LanguageSwitcher />
      <section id="center">
        <h1 className="title">{t('notFound.title')}</h1>
        <p>{t('notFound.message')}</p>
        <Link to="/">{t('notFound.backHome')}</Link>
      </section>
    </>
  )
}
