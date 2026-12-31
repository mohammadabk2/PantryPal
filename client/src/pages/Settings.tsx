import { useState } from 'react'
import { Link } from 'react-router'
import { useTranslation } from 'react-i18next'
import DietForm from '../components/DietForm'
import LanguageSwitcher from '../components/LanguageSwitcher'
import LearnedWeights from '../components/LearnedWeights'
import TasteSettings from '../components/TasteSettings'
import { getTheme, setTheme, THEMES } from '../theme'
import '../styles/settings.css'

/** Language, light/dark mode, diet, tastes and what was learned from cooking. */
function Settings() {
  const { t } = useTranslation()
  const [theme, setThemeState] = useState(getTheme)
  // Bumped when "Reset my tastes" clears the learned weights, so that panel loads them again.
  const [learnedVersion, setLearnedVersion] = useState(0)

  return (
    <main className="settings-page">
      <header className="settings-header">
        <h1 className="settings-title">{t('settings.title')}</h1>
        <Link className="settings-link" to="/">
          {t('settings.backHome')}
        </Link>
      </header>

      <section className="settings-section" aria-labelledby="settings-appearance">
        <h2 id="settings-appearance">{t('settings.appearance')}</h2>
        <LanguageSwitcher />
        <fieldset className="settings-fieldset">
          <legend>{t('settings.theme.label')}</legend>
          {THEMES.map((option) => (
            <label key={option} className="settings-option">
              <input
                type="radio"
                name="theme"
                checked={theme === option}
                onChange={() => {
                  setTheme(option)
                  setThemeState(option)
                }}
              />
              {t(`settings.theme.${option}`)}
            </label>
          ))}
        </fieldset>
        <p className="field-hint">{t('settings.deviceOnly')}</p>
      </section>

      <section className="settings-section" aria-labelledby="settings-diet">
        <h2 id="settings-diet">{t('diet.title')}</h2>
        <DietForm />
      </section>

      <section className="settings-section" aria-labelledby="settings-tastes">
        <h2 id="settings-tastes">{t('settings.tastes.title')}</h2>
        <TasteSettings labelledBy="settings-tastes" onReset={() => setLearnedVersion((v) => v + 1)} />
      </section>

      <section className="settings-section" aria-labelledby="settings-learned">
        <h2 id="settings-learned">{t('settings.learned.title')}</h2>
        <LearnedWeights key={learnedVersion} />
      </section>
    </main>
  )
}

export default Settings
