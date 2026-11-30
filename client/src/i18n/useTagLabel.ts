import { useTranslation } from 'react-i18next'
import en from '../locales/en/translation.json'

/** Translates a tag. One the client has no translation for yet still shows, as readable text. */
export function useTagLabel() {
  const { t } = useTranslation()
  return (tag: string) =>
    tag in en.tags ? t(`tags.${tag as keyof typeof en.tags}`) : tag.replaceAll('_', ' ')
}
